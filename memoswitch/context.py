"""Local context intake. All roots and identities are supplied by the operator."""
import argparse, csv, hashlib, io, json, os, sqlite3, tempfile, urllib.parse, urllib.request, zipfile
from pathlib import Path
from .adapters import normalize, blocks
from .takeout import import_parts
from ._vendor.archive_incremental import atomic

GROUPS = {
    "对话": "chatgpt claude gemini deepseek kimi qwen doubao grok copilot yuanbao perplexity chatbot",
    "本地": "codex claude-code openclaw pi hermes opencode cursor workbuddy qoder personal-agent",
    "办公": "wecom dingtalk feishu",
    "行为": "douyin rednote bilibili meituan jd taobao github youtube",
}
SOURCES = " ".join(GROUPS.values()).split()
NATIVE = {
    "codex": "codex-rollout",
    "chatgpt": "chatgpt-export",
    "claude": "claude-export",
}


def dump(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def verify_original(path, expected):
    """Re-open the local file after replacement, tolerating a short Windows lock."""
    import time
    for attempt in range(5):
        try:
            actual = digest(path.read_bytes())
            break
        except PermissionError:
            if os.name != "nt" or attempt == 4:
                raise
            time.sleep(0.025 * 2**attempt)
    if actual != expected:
        raise ValueError("original changed")


def digest(x):
    return hashlib.sha256(x if isinstance(x, bytes) else dump(x).encode()).hexdigest()


def save(path, x):
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic(path, (x if isinstance(x, str) else dump(x)).encode())


def pick(d, *keys):
    return next((str(d[k]) for k in keys if d.get(k) not in (None, "")), "")


def rows(data, source, me=""):
    if source in GROUPS["办公"].split()+GROUPS["行为"].split():
        from .connect import entries
        data=list(entries(data,source))
    if isinstance(data, dict):
        if isinstance(data.get("data"), (list, dict)) and not any(
            k in data
            for k in ("role", "sender", "senderId", "from", "message", "action")
        ):
            data = data["data"]
        if isinstance(data, dict):
            for key in [
                "threads",
                "conversations",
                "items",
                "list",
                "events",
                "orders",
                "records",
            ]:
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
    if not isinstance(data, list):
        data = [data]

    def unpack(seq, session=""):
        for x in seq:
            if not isinstance(x, dict):
                raise ValueError("expected an object per record")
            if isinstance(x.get("mapping"), dict):
                for node_id, node in x["mapping"].items():
                    msg = node.get("message")
                    if not isinstance(msg, dict):
                        continue
                    author = msg.get("author", {})
                    role = author.get("role") if isinstance(author, dict) else author
                    if role not in ("user", "assistant") or msg.get("channel") in (
                        "analysis",
                        "reasoning",
                    ):
                        continue
                    content = msg.get("content", "")
                    if isinstance(content, dict):
                        content = content.get("parts", content.get("text", ""))
                    text, assets = blocks(content)
                    fragments = msg.get("fragments") or []
                    if not text:
                        text = "\n".join(
                            f.get("content", "")
                            for f in fragments
                            if f.get("type") in ("REQUEST", "RESPONSE")
                        )
                    if text or assets:
                        yield dict(
                            role=role,
                            text=text,
                            assets=assets,
                            id=node_id,
                            session=pick(x, "id") or digest(x),
                            time=msg.get("inserted_at") or msg.get("create_time"),
                            branch=dict(
                                parent=node.get("parent"), children=node.get("children")
                            ),
                        )
                continue
            if isinstance(x.get("messages"), list):
                yield from unpack(
                    x["messages"],
                    pick(x, "session_id", "conversation_id", "id", "title")
                    or digest(x),
                )
                continue
            if source=="deepseek" and x.get("type") in ("user/message","assistant/message"):
                event=x["type"]
                data=x.get("data") or {}
                msg=data if event=="user/message" else data.get("message") or {}
                role=event.split("/")[0]
                if msg.get("role")!=role or msg.get("visibility","public")!="public" or msg.get("channel") in ("analysis","reasoning"):
                    continue
                if role=="user" and (msg.get("source") or {}).get("kind")!="user":
                    continue
                text,assets=blocks(msg.get("content",[]))
                if text or assets:
                    yield dict(role=role,text=text,assets=assets,session=session,id=msg.get("id") or str(x.get("seq","")),
                               time=x.get("time"),turn_id=data.get("turn"))
                continue
            if source=="deepseek" and "seq" in x and "data" in x:
                continue
            if x.get("type") == "session":
                session = pick(x, "id")
                continue
            if source == "bilibili" and x.get("view_at") and x.get("title"):
                x = dict(x, action=x.get('action') or "观看", time=x["view_at"])
            m = x.get("message") if isinstance(x.get("message"), dict) else x
            if x.get("isMeta") or x.get("channel") in ("analysis", "reasoning"):
                continue
            if (
                m.get("visibility", "public") != "public"
                or m.get("channel") in ("analysis", "reasoning")
                or m.get("role") in ("system", "developer", "tool")
                or m.get("isMeta")
            ):
                continue
            sender = x.get("sender") or {}
            who = (
                pick(sender, "id", "staffId", "userId")
                if isinstance(sender, dict)
                else str(sender)
            )
            who = who or pick(
                x, "from", "sender_id", "发送人", "发送者", "senderId", "senderStaffId"
            )
            role = pick(m, "role", "角色", "sender_type") or pick(x, "type")
            if source in GROUPS["办公"].split():
                role = "user" if me and who == me else "other"
            role = {
                "human": "user",
                "用户": "user",
                "助手": "assistant",
                "model": "assistant",
                "ai": "assistant",
            }.get(role, role)
            body = m.get("body", {})
            v = body.get("content") if isinstance(body, dict) else None
            if v and isinstance(v, str):
                try:
                    v = json.loads(v)
                except ValueError:
                    pass
            if not v:
                v = (
                    m.get("content")
                    or m.get("text")
                    or pick(m, "正文", "消息内容", "内容", "message", "msg")
                )
            if isinstance(v, dict):
                v = v.get("content") or v.get("text") or dump(v)
            text, assets = blocks(v)
            action = pick(
                x, "action", "行为", "动作", "event", "行为类型", "订单状态", "交易状态", "操作类型"
            )
            item = pick(
                x,
                "item",
                "title",
                "商品名称",
                "商品标题",
                "商品",
                "视频标题",
                "笔记标题",
                "对象",
                "product",
                "视频名称",
                "作品名称",
                "笔记名称",
                "商家名称",
                "店铺名称",
                "商品信息",
                "链接",
            )
            event = bool(action and item and source not in GROUPS["办公"].split())
            if event:
                role = "event"
                text = action + " · " + item + ("\n" + text if text else "")
            if role not in ("user", "assistant", "other", "event") or not (
                text or assets
            ):
                continue
            yield dict(
                role=role,
                text=text,
                assets=assets,
                sender=who,
                action=action,
                item=item,
                **({"topic":str(x['topic'])} if event and x.get("topic") else {}),
                session=pick(
                    x,
                    "sessionId",
                    "chat_id",
                    "roomid",
                    "conversationId",
                    "会话ID",
                    "session_id",
                )
                or session,
                id=pick(
                    x,
                    "message_id",
                    "msgid",
                    "msgId",
                    "uuid",
                    "id",
                    "订单编号",
                    "订单号",
                    "消息ID",
                ),
                time=pick(
                    x,
                    "time",
                    "timestamp",
                    "create_time",
                    "created_at",
                    "msgtime",
                    "createAt",
                    "时间",
                    "下单时间",
                    "创建时间",
                    "观看时间",
                    "支付时间",
                    "点赞时间",
                    "收藏时间",
                ),
            )

    yield from unpack(data)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def feishu(chat, kind="chat", start=None, end=None):
    token = os.environ["MEMOSWITCH_FEISHU_TOKEN"]
    params = dict(
        container_id_type=kind,
        container_id=chat,
        page_size=50,
        sort_type="ByCreateTimeAsc",
    )
    if kind=="chat" and end:
        params["end_time"]=str(end)
        if start:params["start_time"]=str(start)
    seen = set()
    while True:
        req = urllib.request.Request(
            "https://open.feishu.cn/open-apis/im/v1/messages?"
            + urllib.parse.urlencode(params),
            headers={"Authorization": "Bearer " + token},
        )
        with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as r:
            page = json.load(r)
        if page.get("code") != 0:
            raise ValueError("Feishu API code " + str(page.get("code")))
        d = page["data"]
        if type(d.get("has_more")) is not bool or not isinstance(d.get("items"),list):
            raise ValueError("Unknown pagination status")
        yield d["items"]
        if not d["has_more"]:
            break
        key = d.get("page_token")
        if not key or key in seen:
            raise ValueError("incomplete pagination")
        params["page_token"] = key
        seen.add(key)


def parse(path, src, me, data, fmt):
    if src=="deepseek" and path.name.lower().endswith((".jsonl.zstd",".jsonl.zst")):
        try:
            import zstandard
        except ImportError:
            raise ValueError("压缩的会话需安装 zstandard。")
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data),read_across_frames=True) as stream:
            data=stream.read(128*1024*1024+1)
        if len(data)>128*1024*1024:
            raise ValueError("解压后超过 128 MB，请先分批。")
        path=path.with_suffix("")
    if fmt == "native":
        for t in normalize(path, NATIVE[src]):
            for m in t["messages"]:
                yield dict(m, session=t["id"])
        return
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        if path.suffix.lower() != ".csv":
            raise
        text = data.decode("gb18030")
    if path.suffix.lower() in (".txt", ".md"):
        yield dict(role="document", text=text, session=path.name)
        return
    if path.suffix.lower() == ".csv":
        obj = list(csv.DictReader(io.StringIO(text, newline="")))
    elif path.suffix.lower() == ".jsonl":
        obj = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        obj = json.loads(text)
    yield from rows(obj, src, me)


def context_window(root, src, account, chat=None, kind="chat", live=False):
    from datetime import datetime, timezone
    if src not in SOURCES or not account or not account.strip():
        raise ValueError("source/account")
    key = digest([src, account, kind if chat else ("snapshot" if live else "files"), chat])
    previous = None
    for receipt in (root / "receipts").glob("*.json"):
        info = json.loads(receipt.read_text("utf8"))
        if info.get("stream") == key and info.get("complete_input"):
            previous = max(previous or "", info["observed_until"])
    return dict(stream=key, previous_observation=previous,
                observed_until=datetime.now(timezone.utc).isoformat(),
                coverage="supplied input only")


def collect(root, src, account, paths, me="", fmt="auto", chat=None, kind="chat", live=False):
    from .connect import LIVE
    if (live or chat) and (paths or src not in LIVE or (src in ("feishu","dingtalk"))!=bool(chat)):
        raise ValueError("Choose one authorized live source and its scope")
    if chat and src=="feishu" and kind not in ("chat","thread"):
        raise ValueError("Expected Feishu chat or thread")
    if not account.strip() or src not in SOURCES:
        raise ValueError("source/account")
    if any(p.is_symlink() or root.resolve() in p.resolve().parents for p in paths):
        raise ValueError("recursive or linked input")
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "context.db")
    db.execute(
        "create table if not exists evidence(id text primary key, platform text, account text, blob text, ordinal integer, payload text)"
    )
    result = {
        "source": src,
        "account": account,
        "coverage": "partial",
        "added": 0,
        "files": [],
    }

    window = context_window(root, src, account, chat, kind, live)
    result.update({k: v for k, v in window.items() if k != "coverage"})

    def one(path, data, records=None):
        input_hash = digest(data)
        if src=="codex" and path.name.lower().endswith(".jsonl.zst"):
            from .recover import read_input
            with tempfile.TemporaryDirectory() as td:
                copy=Path(td)/"input.zst"
                copy.write_bytes(data)
                threads,_=read_input(copy,"codex")
            records=[dict(m,session=t["id"]) for t in threads for m in t["messages"]]
            data=dump(records).encode()
        elif (src in GROUPS["本地"].split() and path.suffix.lower() in (".jsonl", ".json")
              or src=="deepseek" and path.name.lower().endswith((".jsonl.zstd",".jsonl.zst",".jsonl"))):
            mode = "native" if src == "codex" and fmt == "auto" else "generic"
            records = list(parse(path, src, me, data, mode))
            data = dump(records).encode()
        h = digest(data)
        dest = root / "originals" / h
        if not dest.exists():
            savebytes(dest, data)
        verify_original(dest, h)
        info = {"name": path.name, "sha256": h, "observed": 0, "added": 0}
        if input_hash != h:
            info.update(input_sha256=input_hash, storage="public-records-only")
        result["files"].append(info)
        if records is None:
            mode = (
                "native"
                if fmt == "auto"
                and src in NATIVE
                and path.suffix.lower() in (".json", ".jsonl")
                else fmt
            )
            records = parse(path, src, me, data, mode)
        with db:
            for n, m in enumerate(records):
                if not m.get("session"):
                    m["session"] = chat or (src if m.get("id") and src in GROUPS["行为"].split()+GROUPS["办公"].split() else h)
                rid = digest(
                    [src, account, m] if m.get("id") else [src, account, h, n, m]
                )
                info["observed"] += 1
                info["added"] += db.execute(
                    "insert or ignore into evidence values(?,?,?,?,?,?)",
                    (rid, src, account, h, n, dump(m)),
                ).rowcount
        result["added"] += info["added"]
        if not info["observed"] and not (live or chat):
            info["gap"] = "no recognized public records"

    try:
        if chat or live:
            from datetime import datetime
            from .connect import ding,snapshots
            prev=window["previous_observation"]
            low=max(0,int(datetime.fromisoformat(prev).timestamp())-2) if prev else 0
            high=int(datetime.fromisoformat(window["observed_until"]).timestamp())
            if high<low:raise ValueError("Check clock")
            if src=="feishu":
                pages=feishu(chat,kind,low,high)
            elif src=="dingtalk":
                pages=ding(chat,kind,low,high)
            else:
                pages=snapshots(src)
            result["mode"]="bounded" if src=="dingtalk" or (src=="feishu" and kind=="chat") else "visible snapshot"
            result["unreadable"]=0
            for i,page in enumerate(pages):
                records=list(rows(page,src,me))
                result["unreadable"]+=max(0,len(page)-len(records))
                one(Path(f"page-{i}.json"),dump(page).encode(),records)
            if not result["files"]:raise ValueError("No page receipt")
        elif (
            src == "gemini" and paths and all(p.suffix.lower() == ".zip" for p in paths)
        ):
            with tempfile.TemporaryDirectory() as tmp:
                stage = Path(tmp) / "takeout"
                result["takeout"] = import_parts(paths, stage)
                for p in paths:
                    import shutil

                    with p.open("rb") as f:
                        h = hashlib.file_digest(f, "sha256").hexdigest()
                    dest = root / "originals" / h
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if not dest.exists():
                        shutil.copyfile(p, dest)
                    result.setdefault("zip_files", []).append(h)
                p = stage / "threads.json"
                one(
                    p,
                    p.read_bytes(),
                    (
                        dict(m, session=t["id"])
                        for t in json.loads(p.read_text("utf8"))["threads"]
                        for m in t["messages"]
                    ),
                )
                save(
                    root / "takeout" / digest(result["takeout"]) / "activities.json",
                    json.loads((stage / "activities.json").read_text("utf8")),
                )
        else:
            if not paths:
                raise ValueError("select files")
            for p in paths:
                if p.is_symlink() or root.resolve() in p.resolve().parents:
                    raise ValueError("recursive or linked input")
                if p.suffix.lower() == ".zip":
                    if src not in ("chatgpt", "claude"):
                        raise ValueError("select supported JSON, JSONL or CSV files")
                    with p.open("rb") as f:
                        zh = hashlib.file_digest(f, "sha256").hexdigest()
                    import shutil

                    zpath = root / "originals" / zh
                    zpath.parent.mkdir(parents=True, exist_ok=True)
                    if not zpath.exists():
                        shutil.copyfile(p, zpath)
                    result.setdefault("zip_files", []).append(zh)
                    with zipfile.ZipFile(p) as z, tempfile.TemporaryDirectory() as td:
                        for entry in z.infolist():
                            if Path(entry.filename).name not in (
                                "conversations.json",
                                "conversations-000.json",
                            ) and not Path(entry.filename).name.startswith(
                                "conversations-"
                            ):
                                continue
                            if (
                                not entry.filename.endswith(".json")
                                or entry.file_size > 512 * 1024**2
                            ):
                                continue
                            tmp = Path(td) / "conversations.json"
                            tmp.write_bytes(z.read(entry))
                            one(tmp, tmp.read_bytes())
                        if not tmp_exists(td):
                            raise ValueError("no supported conversations JSON")
                else:
                    one(p, p.read_bytes())
        result["complete_input"] = not result.get("unreadable") and not any(f.get("gap") for f in result["files"])
    except Exception as exc:
        result.update(complete_input=False, error=type(exc).__name__)
        raise
    finally:
        db.close()
        save(root / "receipts" / (digest(result) + ".json"), result)
    return result


def tmp_exists(td):
    return (Path(td) / "conversations.json").exists()


def savebytes(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    atomic(p, data)


def jobs(root, limit=12000):
    inspect_store(root)
    if limit < 256:
        raise ValueError("limit")
    groups = {}
    from contextlib import closing

    with closing(sqlite3.connect(root / "context.db")) as db:
        for rid, src, acct, blob, n, payload in db.execute(
            "select * from evidence order by rowid"
        ):
            m = json.loads(payload)
            key = (src, acct, m["session"])
            text = m.get("text") or ""
            for off in range(0, max(len(text), 1), limit):
                groups.setdefault(key, []).append(
                    dict(
                        ref=rid + "-" + str(off),
                        role=m["role"],
                        time=m.get("time"),
                        text=text[off : off + limit],
                        branch=m.get("branch"),
                        turn=m.get("turn_id"),
                        origin=blob,
                        ordinal=n,
                    )
                )
    for (src, acct, sid), seq in groups.items():
        batch = []
        size = 0
        for r in seq + [None]:
            if batch and (not r or size + len(r["text"]) > limit or len(batch) >= 80):
                j = dict(
                    platform=src,
                    account=acct,
                    session=sid,
                    records=batch,
                )
                j["job"] = digest(j)
                yield j
                batch = []
                size = 0
            if r:
                batch.append(r)
                size += len(r["text"])


def discover(src, folders):
    if src not in GROUPS["本地"].split()+["deepseek"] or not folders:
        raise ValueError("select an agent and directory")
    hits = []
    for base in folders:
        if not base.is_dir() or base.is_symlink():
            raise ValueError("choose a real session directory")
        for folder, dirs, files in os.walk(base, followlinks=False):
            parent = Path(folder)
            dirs[:] = [
                d
                for d in dirs
                if d
                not in (
                    ".git",
                    "node_modules",
                    "originals",
                    "reviews",
                    "jobs",
                    "responses",
                    "backups",
                )
                and not (parent / d).is_symlink()
                and not getattr((parent / d).stat(), "st_file_attributes", 0) & 1024
            ]
            for f in files:
                p = parent / f
                if p.is_symlink() or any(k in f.lower() for k in ("token","credential","cookie","auth.json","secret","password","keyring")):
                    continue
                if (
                    p.suffix.lower() == ".jsonl"
                    or f.lower().endswith(".jsonl.zst") and src=="codex"
                    or src=="deepseek" and f.lower().endswith((".jsonl.zstd",".jsonl.zst"))
                    or src=="deepseek" and p.suffix.lower()==".json" and any(k in f.lower() for k in ("chat","conversation","session","history"))
                    or f.lower()
                    in (
                        "memory.md",
                        "agents.md",
                        "user.md",
                        "claude.md",
                        "soul.md",
                        "skill.md",
                    )
                    or (
                        p.suffix.lower() == ".md"
                        and parent.name in ("memory", "memories")
                    )
                ):
                    hits.append(str(p.resolve()))
    return sorted(set(hits))


def inspect_store(root):
    from contextlib import closing

    summary = []
    with closing(sqlite3.connect(root / "context.db")) as db:
        for src, acct, n, blobs in db.execute(
            "select platform,account,count(*),count(distinct blob) from evidence group by platform,account"
        ):
            summary.append(dict(source=src, account=acct, records=n, originals=blobs))
        broken = []
        hashes = {row[0] for row in db.execute("select distinct blob from evidence")}
        for receipt in (root / "receipts").glob("*.json"):
            record = json.loads(receipt.read_text("utf8"))
            hashes.update(record.get("zip_files", []))
            hashes.update(f["sha256"] for f in record["files"])
        for h in hashes:
            if len(h) != 64 or any(x not in "0123456789abcdef" for x in h):
                raise ValueError("bad digest")
            p = root / "originals" / h
            if not p.is_file() or p.is_symlink():
                broken.append(h)
                continue
            with p.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != h:
                    broken.append(h)
        if broken:
            raise ValueError("missing or damaged originals: " + str(broken))
        signals = {}
        for rid, src, acct, payload in db.execute(
            "select id,platform,account,payload from evidence"
        ):
            m = json.loads(payload)
            if m.get("role") != "event":
                continue
            k = (src, acct, m["item"])
            s = signals.setdefault(
                k,
                dict(
                    source=src,
                    account=acct,
                    item=m["item"],
                    actions={},
                    evidence=[],
                    confirmed=False,
                ),
            )
            action = m["action"]
            s["actions"][action] = s["actions"].get(action, 0) + 1
            s["evidence"].append(dict(id=rid, time=m["time"]))
        save(root / "signals.json", list(signals.values()))
    return summary


def main():
    p = argparse.ArgumentParser(prog="memoswitch context")
    p.add_argument(
        "action",
        choices=["scan","status","collect","guide","archive","window","preferences"],
    )
    p.add_argument("root", type=Path)
    p.add_argument("--source", choices=SOURCES)
    p.add_argument("--account")
    p.add_argument("--me", default="")
    p.add_argument("--chat")
    p.add_argument("--live",action="store_true",help="Request a supported authorized snapshot")
    p.add_argument("--kind", choices=["chat", "thread", "group", "user"], default="chat")
    p.add_argument("--format", choices=["auto", "generic"], default="auto")
    p.add_argument("--files", nargs="+", type=Path, default=[])
    p.add_argument("--workspace", type=Path)
    a = p.parse_args()
    root = a.root.resolve()
    if a.action in ("collect","guide","preferences","archive","scan","status","restore"):
        from .douyin import private_root
        private_root(root)
    if a.action == "guide":
        print("选择自己的导出文件。数据保存在", root, "，不会自动上传。")
        for k, v in GROUPS.items():
            print(k, v)
        a.source = input("来源代码 > ").strip()
        a.account = input("账号别名 > ").strip()
        if a.source in GROUPS["办公"].split():
            a.me = input("本人发送者 ID（未知留空） > ").strip()
        print("选择 JSON、JSONL、CSV、Markdown、TXT 或官方 ZIP。仅选择可信的公开会话导出。")
        while True:
            path = input("文件绝对路径（空行结束） > ").strip().strip('"')
            if not path:
                break
            a.files.append(Path(path))
        if input("确认保存所选原件到本地？[y/N] ").lower() != "y":
            return
        a.action = "collect"
    if a.action == "preferences":
        from .connect import preferences
        out=preferences(root,a.source,a.account)
    elif a.action == "window":
        out=context_window(root,a.source,a.account,a.chat,a.kind,a.live)
    elif a.action=="archive":
        if not a.workspace:
            p.error("choose a workspace")
        from .recover import Desk
        from .sources import bridge
        out=bridge(root,Desk(a.workspace))
    elif a.action == "scan":
        out = discover(a.source, a.files)
        save(root / "inventory.json", out)
    elif a.action == "status":
        out = inspect_store(root)
    elif a.action == "collect":
        out = collect(
            root, a.source, a.account or "", a.files, a.me, a.format, a.chat, a.kind, a.live
        )
    print(dump(out))
