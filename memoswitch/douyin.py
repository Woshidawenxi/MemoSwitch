"""Private, read-only Douyin collection. Only explicit live scans can advance a window."""
import argparse
import html
import json
import re
import sqlite3
import subprocess
import time
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from .context import atomic, digest, dump, save, verify_original
from .window import moment


def field(obj, *names):
    if not isinstance(obj, dict):
        return None
    for key in names:
        if obj.get(key) is not None:
            return obj[key]


def private_root(root):
    root = root.expanduser().resolve()
    for parent in [root, *root.parents]:
        if (parent / ".git").exists() or (parent / "SKILL.md").is_file():
            raise ValueError(
                "Choose a private directory outside repositories and skills"
            )
    if root.is_relative_to(Path(__file__).resolve().parent):
        raise ValueError("Keep private records outside the application directory")
    return root


def stamp(us):
    return (
        datetime.fromtimestamp(us / 1000000, timezone.utc).isoformat() if us else None
    )


def decode_page(page):
    if not isinstance(page, dict):
        raise ValueError("Invalid envelope")
    body = page
    for _ in range(3):
        if (
            not isinstance(body, dict)
            or any(
                body.get(k) not in (None, 0, "0")
                for k in (
                    "err_no",
                    "error_code",
                    "ErrorCode",
                    "code",
                    "status_code",
                    "StatusCode",
                )
            )
            or (
                body.get("success") is False
                or body.get("ok") is False
                or body.get("error")
            )
        ):
            raise ValueError("Unverified response, check authorization and CLI version")
        if field(body, "HasMore", "has_more", "hasMore") is not None:
            break
        body = field(body, "data", "Data", "result")
    items = field(
        body,
        "Items",
        "ItemList",
        "VideoList",
        "CollectList",
        "AwemeList",
        "List",
        "list",
        "items",
        "aweme_list",
        "video_list",
        "item_list",
    )
    more = field(body, "HasMore", "has_more", "hasMore")
    if (
        not isinstance(items, list)
        or type(more) not in (bool, int)
        or more not in (0, 1)
    ):
        raise ValueError("Unknown page format or missing HasMore")
    return body, items, bool(more)


def cli_page(low, high, extra):
    cmd = [
        "douyin-open-cli",
        "user",
        "favorites",
        "--count",
        "30",
        "--min-time",
        str(low),
        "--max-time",
        str(high),
        "--output",
        "json",
    ]
    if extra:
        cmd.append("--extra=" + extra)
    try:
        data = subprocess.run(cmd, capture_output=True, timeout=60, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError(
            "Check official CLI installation and auth status locally"
        ) from None
    return data


def record(row, kind):
    if not isinstance(row, dict):
        return None
    d = (
        field(
            row,
            "Item",
            "Video",
            "Aweme",
            "ItemInfo",
            "VideoInfo",
            "Detail",
            "item_info",
        )
        or row
    )
    if not isinstance(d, dict):
        return None
    key = field(
        d, "ItemId", "ItemID", "AwemeId", "VideoId", "id", "item_id", "aweme_id"
    ) or field(row, "ItemId", "id")
    desc = field(d, "Desc", "Title", "Description", "desc", "title", "caption")
    author = field(d, "Author", "author", "AuthorName", "nickname")
    if isinstance(author, dict):
        author = field(author, "Nickname", "NickName", "nickname", "Name", "name")
    if (
        not isinstance(key, (int, str))
        or not key
        or not isinstance(desc, str)
        or not desc.strip()
        or not isinstance(author, str)
        or not author.strip()
    ):
        return None
    stats = field(d, "Statistics", "Stats", "statistics", "stats") or d
    metrics = {}
    for k, names in {
        "likes": ("DiggCount", "LikeCount", "digg_count", "likes"),
        "comments": ("CommentCount", "comment_count", "comments"),
        "shares": ("ShareCount", "share_count", "shares"),
        "favorites": ("CollectCount", "FavoriteCount", "collect_count", "favorites"),
    }.items():
        v = field(stats, *names)
        if str(v).isdigit():
            metrics[k] = int(v)
    ts = field(
        row,
        *(
            ["CollectTime", "FavoriteTime", "collect_time", "favorite_time"]
            if kind == "favorites"
            else ["LikeTime", "DiggTime", "like_time", "digg_time"]
        ),
        "action_time",
    )
    try:
        if not ts:
            when = None
        elif str(ts).isdigit():
            n = int(ts)
            when = stamp(
                n if n >= 10**15 else n * 1000 if n >= 10**12 else n * 1000000
            )
        else:
            when = moment(str(ts)).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        when = None
    cover = field(d, "Cover", "CoverUrl", "cover", "cover_url") or field(
        d.get("Video"), "Cover"
    )
    if isinstance(cover, dict):
        cover = field(cover, "UrlList", "url_list", "Url", "url")
    if isinstance(cover, list):
        cover = next(iter(cover), None)
    link = field(d, "ShareUrl", "ShareURL", "share_url")
    link = (
        link.split("?")[0].split("#")[0]
        if isinstance(link, str)
        and re.match(r"^https://(?:[\w-]+\.)*douyin\.com/", link)
        else ""
    )
    return (
        dict(
            id=str(key),
            caption=desc,
            author=author,
            time=when,
            metrics=metrics,
            tags=list(dict.fromkeys(re.findall(r"[#＃]([\w-]+)", desc))),
            link=link,
        ),
        cover,
    )


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(url):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or u.username
        or u.password
        or u.port not in (None, 443)
        or not (u.hostname or "").endswith(
            (".douyinpic.com", ".byteimg.com", ".douyinvod.com", ".douyin.com")
        )
    ):
        raise ValueError("Unsupported CDN")
    with build_opener(NoRedirect).open(url, timeout=8) as r:
        data = r.read(5_000_001)
    if len(data) > 5_000_000 or not (
        data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
        or data.startswith(b"RIFF")
        and data[8:12] == b"WEBP"
    ):
        raise ValueError("Invalid cover")
    return data


def render(folder, records, report):
    tags = Counter(t for r in records for t in r["tags"])

    def topic(r):
        return max(r["tags"], key=tags.get, default="未标注")

    esc = html.escape
    out = [
        """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>MemoSwitch · 私人记录</title><style>body{font:16px/1.7 system-ui;margin:4% auto;width:90%;max-width:920px;background:#f3f6f2;color:#173d37}
article,input{border:1px solid #d2e1da;border-radius:14px;background:white;padding:16px;margin:10px 0;overflow-wrap:anywhere}
input{width:100%;box-sizing:border-box;font:inherit}img{width:80px;float:right;margin-left:14px}article{display:flow-root}a,b{color:#006553}</style>""",
        "<h1>MemoSwitch · "
        + ("收藏" if report["kind"] == "favorites" else "点赞")
        + "</h1>",
        f"累计可用作品 {len(records)} · 本批新增 {report['added']} · 仅限已取得的可见记录",
        "<p>按常见标签分组，每件作品只归入一组。与账号总量的差距可能未知。</p>",
        '<input type="search" placeholder="搜索文案、标签、作者" aria-label="搜索">',
    ]
    groups = {}
    for r in records:
        groups.setdefault(topic(r), []).append(r)
    for tag, group in sorted(groups.items(), key=lambda x: -len(x[1])):
        count = len(group)
        authors = Counter(r["author"] for r in group)
        out.append(
            "<section><h2>"
            + esc(tag)
            + f" · {count} / {len(records)} · {count/len(records):.1%}</h2><p>"
            + "、".join(esc(a) + f" ({n})" for a, n in authors.most_common(3))
            + "</p>"
        )
        for r in group:
            out.append("<article>")
            if r.get("cover"):
                out.append('<img alt="" src="' + esc(r["cover"]) + '">')
            out.append(
                "<b>" + esc(r["author"]) + "</b><p>" + esc(r["caption"]) + "</p>"
            )
            if r["link"]:
                out.append(
                    '<a rel="noreferrer noopener" href="' + esc(r["link"]) + '">原作品</a>'
                )
            out.append("</article>")
        out.append("</section>")
    out.append(
        """<script>document.querySelector('input').oninput=e=>{
    for(const s of document.querySelectorAll('section')){
      for(const a of s.querySelectorAll('article'))a.hidden=!a.textContent.toLowerCase().includes(e.target.value.trim().toLowerCase());
      s.hidden=!s.querySelector('article:not([hidden])')
    }}</script>"""
    )
    save(folder / "index.html", "\n".join(out))


def sync(
    root,
    account,
    kind="favorites",
    *,
    live=False,
    files=(),
    plan=False,
    covers=False,
    total=None,
    fetch=cli_page,
    now=None,
):
    if (
        not account.strip()
        or kind not in ("favorites", "likes")
        or (total is not None and total < 0)
    ):
        raise ValueError("Invalid account alias, activity or total")
    root = private_root(root)
    root.mkdir(parents=True, exist_ok=True)
    ident = digest(["douyin", account, kind])
    folder = root / "private-activity" / ident
    with closing(sqlite3.connect(root / "context.db", timeout=5)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS activity_checkpoint(key TEXT PRIMARY KEY, until_us INTEGER, last_seen INTEGER)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS activity_items(key TEXT, item TEXT, payload TEXT, PRIMARY KEY(key,item))"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS evidence(id text primary key, platform text, account text, blob text, ordinal integer, payload text)"
        )
        db.execute("BEGIN IMMEDIATE")
        last, seen = db.execute(
            "SELECT until_us,last_seen FROM activity_checkpoint WHERE key=?", (ident,)
        ).fetchone() or (0, 0)
        end = now or time.time_ns() // 1000
        low = max(0, last - 1000000)
        report = dict(
            kind=kind,
            previous=stamp(last),
            last_import=stamp(seen),
            end=stamp(end),
            from_us=low,
            to_us=end,
            coverage="visible subset only",
            account_total=total,
        )
        if plan:
            return report
        if (
            live == bool(files)
            or (live and kind != "favorites")
            or end <= max(last, seen)
        ):
            raise ValueError("Select live favorites or offline pages and check clock")
        report.update(
            added=0,
            scanned=0,
            usable=0,
            missing=0,
            pages=0,
            files=[],
            filtered_by_source=None,
            missing_reasons={},
            unknown_time=0,
        )
        high = end
        extra = None
        cursors = set()
        old = {
            key: json.loads(data)
            for key, data in db.execute(
                "SELECT item,payload FROM activity_items WHERE key=?", (ident,)
            )
        }
        batch = set()
        action = "收藏" if kind == "favorites" else "点赞"
        while True:
            i = report["pages"]
            if i >= 10000 or (high, extra) in cursors and live:
                raise ValueError("Pagination repeated or exceeded limit")
            cursors.add((high, extra))
            raw = fetch(low, high, extra) if live else files[i].read_bytes()
            page = json.loads(raw)
            body, items, more = decode_page(page)
            h = digest(raw)
            dest = root / "originals" / h
            atomic(dest, raw)
            verify_original(dest, h)
            count = field(body, "FilteredCount", "filtered_count")
            if type(count) is int and count >= 0:
                report["filtered_by_source"] = (
                    report["filtered_by_source"] or 0
                ) + count
            report["files"].append(dict(sha256=h, observed=len(items)))
            report["pages"] += 1
            report["scanned"] += len(items)
            for n, row in enumerate(items):
                parsed = record(row, kind)
                if not parsed:
                    report["missing"] += 1
                    reason = "缺少作品编号、作者或文案" if isinstance(row, dict) else "无法解析条目"
                    report["missing_reasons"][reason] = (
                        report["missing_reasons"].get(reason, 0) + 1
                    )
                    continue
                report["usable"] += 1
                data, url = parsed
                report["unknown_time"] += int(data["time"] is None)
                key = data["id"]
                batch.add(key)
                prev = old.get(key, {})
                data["cover"] = prev.get("cover")
                if covers and isinstance(url, str) and not data["cover"]:
                    try:
                        img = download(url)
                        name = "covers/" + digest(img) + ".img"
                        atomic(folder / name, img)
                        data["cover"] = name
                    except (ValueError, OSError):
                        pass
                if not prev:
                    report["added"] += 1
                if not data["time"]:
                    data["time"] = prev.get("time")
                old[key] = data
                db.execute(
                    "INSERT OR REPLACE INTO activity_items VALUES (?,?,?)",
                    (ident, key, dump(data)),
                )
                rec = dict(
                    id=key,
                    role="event",
                    item=key,
                    action=action,
                    time=data["time"],
                    session=kind,
                    text=action + " · " + data["author"] + " · " + data["caption"],
                )
                db.execute(
                    "INSERT OR IGNORE INTO evidence VALUES(?,?,?,?,?,?)",
                    (
                        digest([ident, key, data["time"]]),
                        "douyin",
                        account,
                        h,
                        n,
                        dump(rec),
                    ),
                )
            if not live:
                if i + 1 == len(files):
                    report["offline_tail_unread"] = more
                    break
                continue
            if not more:
                break
            nxt = field(body, "NextExtra", "next_extra", "Extra", "extra")
            if isinstance(nxt, str) and nxt and nxt != extra:
                extra = nxt
                continue
            bound = field(body, "NextMaxTime", "next_max_time")
            if not str(bound).isdigit() or not low < int(bound) < high:
                raise ValueError(
                    "Unrecognized or stagnant next page. Check CLI response locally."
                )
            high = int(bound)
            extra = None
        report.update(
            unique_in_batch=len(batch),
            known=len(old),
            missing_covers=sum(not d.get("cover") for d in old.values()),
            cursor=stamp(end if live else last),
            account_gap=total - len(old) if total is not None else None,
        )
        data = list(old.values())
        save(folder / "records.json", data)
        render(folder, data, report)
        report["stream"] = ident
        save(root / "receipts" / (digest(report) + ".json"), report)
        db.execute(
            "INSERT OR REPLACE INTO activity_checkpoint VALUES(?,?,?)",
            (ident, end if live else last, end),
        )
        return dict(report, library=str(folder / "index.html"))


def main():
    p = argparse.ArgumentParser(prog="memoswitch douyin")
    p.add_argument("root", type=Path)
    p.add_argument("--account", required=True)
    p.add_argument("--kind", choices=["favorites", "likes"], default="favorites")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--files", type=Path, nargs="+")
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--plan", action="store_true")
    p.add_argument("--covers", action="store_true")
    p.add_argument("--total", type=int)
    print(dump(sync(**vars(p.parse_args()))))
