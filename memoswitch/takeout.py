"""Import only Gemini Apps activity from user-supplied Takeout ZIP parts, offline."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
import posixpath
from .core import archive


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def key(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def scoped(path):
    parts = [p.casefold() for p in PurePosixPath(path).parts]
    if ".." in parts or "\\" in path or PurePosixPath(path).is_absolute():
        return False
    return any(a in {"my activity", "我的活动", "我的活動", "我的活動記錄"}
               and b in {"gemini apps", "gemini", "gemini 应用", "gemini 應用程式", "bard"}
               for a, b in zip(parts, parts[1:]))


def thread_id(url):
    try:
        loc = urlsplit(url)
    except ValueError:
        return None
    if loc.scheme == "https" and loc.netloc.lower() == "gemini.google.com":
        match = re.fullmatch(r"/(?:u/\d+/)?app/([\w-]+)/?", loc.path)
        if match:
            return match[1]


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.links = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if not self.hidden:
            attrs = dict(attrs)
            link = attrs.get("src") or attrs.get("href")
            if link:
                self.links.append(link)
            if tag in {"br", "p", "div", "li", "tr", "pre"}:
                self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1
        elif tag in {"p", "div", "li", "tr", "pre"}:
            self.text.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


class ActivityCells(HTMLParser):
    """Export HTML can mix prompt, date and response in a single display cell."""
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.cells = []
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if self.depth:
            if tag == "div":
                self.depth += 1
            self.parts.append(self.get_starttag_text())
        elif tag == "div" and "outer-cell" in dict(attrs).get("class", "").split():
            self.depth = 1
            self.parts = []

    def handle_endtag(self, tag):
        if self.depth:
            if tag == "div":
                self.depth -= 1
            if self.depth:
                self.parts.append(f"</{tag}>")
            else:
                self.cells.append("".join(self.parts))

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)

    def handle_entityref(self, name):
        self.handle_data(f"&{name};")

    def handle_charref(self, name):
        self.handle_data(f"&#{name};")


def parse_activity(raw, suffix):
    if suffix == ".html":
        cells = ActivityCells()
        cells.feed(raw)
        cells.close()
        if not cells.cells or cells.depth:
            raise ValueError("Unrecognized or incomplete Takeout HTML layout")
        for cell in cells.cells:
            view = VisibleText()
            view.feed(cell)
            yield {"display_text": "".join(view.text).strip(), "links": view.links,
                   "messages": [], "thread_id": None, "time": None}, cell
        return
    records = json.loads(raw)
    if not isinstance(records, list):
        raise ValueError("Expected a My Activity JSON array")
    for item in records:
        if not isinstance(item, dict):
            raise ValueError("Expected a My Activity JSON object")
        title = item.get("title", "")
        title = title if isinstance(title, str) else ""
        stamp = item.get("time")
        url = item.get("titleUrl")
        url = url if isinstance(url, str) else ""
        messages = []
        prompt = re.match(r"^(?:Prompted\s+|提示词[：:]\s*|提示詞[：:]\s*)(.+)", title, re.S | re.I)
        if prompt:
            messages.append({"role": "user", "text": prompt[1], "time": stamp,
                             "time_source": "activity.time" if stamp else None})
        view = VisibleText()
        fragments = item.get("safeHtmlItem", [])
        if isinstance(fragments, list):
            for frag in fragments:
                if isinstance(frag, dict) and isinstance(frag.get("html"), str):
                    view.feed(frag["html"])
                    view.text.append("\n")
        body = "".join(view.text).strip()
        if prompt and body:
            messages.append({"role": "assistant", "text": body, "time": None, "time_source": None})
        details = item.get("details")
        urls = [url]
        if isinstance(details, list):
            urls.extend(d["url"] for d in details if isinstance(d, dict) and isinstance(d.get("url"), str))
        ids = {sid for link in urls if (sid := thread_id(link))}
        attachments = item.get("attachmentInfo")
        if isinstance(attachments, list):
            for attachment in attachments:
                if isinstance(attachment, dict) and isinstance(attachment.get("name"), str):
                    view.links.append(attachment["name"])
        yield {"display_text": "\n".join(filter(None, [title, body])),
               "links": view.links, "messages": messages, "time": stamp,
               "thread_id": next(iter(ids)) if len(ids) == 1 else None}, item


def import_parts(sources, output):
    output = Path(output).resolve()
    if output.exists():
        raise ValueError("Choose a new output folder for this import")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "result"
        raw = stage / "originals"
        raw.mkdir(parents=True)
        files = defaultdict(list)
        rows = {}
        gaps = []
        inputs = []
        for source in map(Path, sources):
            with source.open("rb") as handle:
                inputs.append({"part": source.name, "sha256": hashlib.file_digest(handle, "sha256").hexdigest()})
            with zipfile.ZipFile(source) as z:
                for info in z.infolist():
                    name = info.filename
                    if info.is_dir() or not scoped(name):
                        continue
                    p = PurePosixPath(name)
                    tmp = stage / "member.tmp"
                    with z.open(info) as src, tmp.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    with tmp.open("rb") as handle:
                        digest = hashlib.file_digest(handle, "sha256").hexdigest()
                    suffix = p.suffix.lower() if p.suffix.lower() in {
                        ".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".mp3", ".wav",
                        ".mp4", ".webm", ".txt", ".json", ".csv"} else ""
                    dest = raw / (digest + suffix)
                    if dest.exists():
                        tmp.unlink()
                    else:
                        tmp.rename(dest)
                    files[name].append({"part": source.name, "sha256": digest, "path": "originals/" + dest.name})
                    if p.stem.casefold().replace(" ", "").replace("_", "") not in {
                        "myactivity", "我的活动", "我的活動", "我的活動記錄"} or p.suffix.lower() not in {".html", ".json"}:
                        continue
                    try:
                        batch = list(parse_activity(dest.read_text("utf-8-sig"), p.suffix.lower()))
                    except (ValueError, UnicodeError) as exc:
                        gaps.append({"member": name, "reason": str(exc)})
                        continue
                    repeats = Counter()
                    for index, (row, evidence) in enumerate(batch, 1):
                        fingerprint = key([p.suffix.lower(), evidence])
                        repeats[fingerprint] += 1
                        rid = key([fingerprint, repeats[fingerprint]]) if row["time"] else key([digest, index])
                        record = rows.setdefault(rid, dict(row, id=rid, sources=[]))
                        record["sources"].append({"member": name, "part": source.name, "path": "originals/" + dest.name,
                                                  "sha256": digest, "position": index})
        if not files:
            raise ValueError("No recognized My Activity/Gemini Apps folder. Check product selection, ZIP parts and language.")
        threads = defaultdict(list)
        counts = Counter()
        for row in rows.values():
            refs = []
            for url in row["links"]:
                try:
                    loc = urlsplit(url)
                except ValueError:
                    continue
                if loc.scheme or loc.netloc or not loc.path:
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(row["sources"][0]["member"]), unquote(loc.path)))
                matches = sorted({f["path"] for f in files.get(target, [])})
                refs.append({"reference": url, "matching_files": matches})
                counts["resolved_references" if len(matches) == 1 else "unresolved_references"] += 1
            row["local_references"] = refs
            if row["thread_id"]:
                threads[row["thread_id"]].append(row)
            if not row["messages"]:
                counts["without_attributed_message"] += 1
        normalized = []
        for sid, events in threads.items():
            messages = []
            for event in sorted(events, key=lambda e: e["time"] or ""):
                for message in event["messages"]:
                    messages.append(dict(message, id=event["id"] + "-" + message["role"], assets=[],
                                         takeout_activity=event["id"]))
            if messages:
                normalized.append(dict(id=sid, source="gemini", title=sid, messages=messages,
                                       coverage="partial: only role-attributed messages with an explicit thread URL"))
        write_json(stage / "activities.json", list(rows.values()))
        write_json(stage / "threads.json", {"threads": normalized})
        write_json(stage / "files.json", files)
        with (stage / "activity.md").open("w", encoding="utf-8") as md:
            for i, row in enumerate(rows.values(), 1):
                md.write(f"## {i} · {row['time'] or '—'} · {row['thread_id'] or '—'}\n\n")
                location = row["sources"][0]
                md.write(f"[Original · {location['position']}]({location['path']})\n\n")
                sections = [(m["role"], m["text"]) for m in row["messages"]]
                if not sections:
                    sections.append(("Activity", row["display_text"] or "[See original record]"))
                for label, text in sections:
                    body = archive.clean(text)
                    fence = "`" * max([3] + [len(run) + 1 for run in re.findall(r"`+", body)])
                    md.write(f"**{label}**\n\n{fence}text\n{body}\n{fence}\n\n")
                for ref in row["local_references"]:
                    for path in ref["matching_files"]:
                        md.write(f"[Referenced file]({path})\n\n")
        receipt = dict(parts=inputs, coverage="partial", account_total=None,
                       activity_records=len(rows), explicit_threads=len(threads),
                       ungrouped_records=sum(not row["thread_id"] for row in rows.values()),
                       attributed_messages=sum(len(row["messages"]) for row in rows.values()),
                       records_without_attributed_message=counts["without_attributed_message"],
                       matched_local_references=counts["resolved_references"],
                       unmatched_or_ambiguous_local_references=counts["unresolved_references"],
                       normalized_threads=len(normalized), scoped_file_paths=len(files),
                       unique_file_bodies=len({f["sha256"] for group in files.values() for f in group}),
                       gaps=gaps, cursor_advanced=False)
        if not rows:
            receipt["gaps"].append({"reason": "No activity records decoded. Check remaining ZIP parts, file names or format."})
        write_json(stage / "receipt.json", receipt)
        os.rename(stage, output)
        return receipt

