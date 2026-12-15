"""Translate interface text and generated labels only. Never translate source material."""
import json
from pathlib import Path
import re

CATALOG = json.loads(Path(__file__).with_name("en.json").read_text("utf-8"))
LABELS = CATALOG["labels"]


def template(page, lang):
    if lang != "en":
        return page
    # Only static text between tag/JS boundaries is looked up. User input is loaded later.
    def localize(match):
        key = match.group()
        return CATALOG["ui"].get(key, key)
    lines = []
    for line in page.splitlines():
        if line.startswith("const prompts="):
            line = "const prompts=" + json.dumps(CATALOG["prompts"])
        elif line.strip().startswith("const apps="):
            line = " const apps=" + json.dumps(CATALOG["apps"])
        elif line.strip().startswith("$('instruction').value="):
            line = " $('instruction').value=" + json.dumps(CATALOG["capture"])
        else:
            line = re.sub(r"""[^<>'"\n]+""", localize, line)
        lines.append(line)
    return "\n".join(lines).replace('lang="zh-CN"', 'lang="en"').replace(
        'id=language>English', 'id=language>简体中文')


def display(sessions, lang):
    if lang == "en":
        for session in sessions:
            session["signals"] = [LABELS.get(x, x) for x in session.get("signals", [])]
            for message in session["messages"]:
                for item in message["items"]:
                    item["name"] = generated_name(item, lang)
                    for key in ("kind", "state", "reason"):
                        item[key] = LABELS.get(item[key], item[key])
    return sessions


def preference(workspace, chosen=None):
    path = workspace / ".memoswitch-language"
    if chosen is not None:
        if chosen not in ("en", "zh"):
            raise ValueError("Choose English or Chinese.")
        from .core import archive
        archive.atomic(path, chosen.encode())
        return chosen
    return "zh" if path.is_file() and path.read_bytes() == b"zh" else "en"


def error_message(message, lang):
    if lang != "en":
        return message
    if message in CATALOG["errors"]:
        return CATALOG["errors"][message]
    return "Unable to read this item. Check the source, format and workspace." if re.search(
        r"[\u4e00-\u9fff]", message) else message

def generated_name(item, lang):
    """Localize synthetic names without touching imported or supplied filenames."""
    name = item["name"]
    if lang == "en" and item["reason"] == "正文提取" and not item["versions"] and item["state"] == "已提取":
        if re.fullmatch(r"片段-\d+\.\w+", name):
            return name.replace("片段-", "snippet-", 1)
        return {"长文.md": "long-text.md", "页面.html": "page.html"}.get(name, name)
    return name
