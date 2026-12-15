"""Read only selected records. A snapshot is not an account-wide history."""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, build_opener
from urllib.parse import urlencode
import html
import json
import os
import re
import sqlite3
import subprocess

OFFICE = ("feishu", "wecom", "dingtalk")
SHOP = ("jd", "meituan", "taobao")
MEDIA = ("douyin", "rednote", "bilibili", "github", "youtube")
LIVE = ("feishu", "dingtalk", "github", "youtube")


def first(x, *keys):
    if isinstance(x, dict):
        return next((x[k] for k in keys if x.get(k) not in (None, "")), None)


def entries(data, src, action=""):
    if isinstance(data, list):
        for x in data:
            yield from entries(x, src, action)
        return
    if not isinstance(data, dict):
        raise ValueError("Expected structured export rows")
    x = dict(data)
    if src not in OFFICE + MEDIA + SHOP:
        raise ValueError("Unsupported activity source")
    if src == "wecom" and ("encrypt_chat_msg" in x or "encrypt_random_key" in x):
        raise ValueError("Use an organization-approved plaintext export")
    if isinstance(x.get("data"), (dict, list)) and not any(
        k in x for k in ("sender", "message", "action", "from", "msgid")
    ):
        yield from entries(x["data"], src, action)
        return
    if src in OFFICE:
        for key in (
            "items",
            "list",
            "chatdata",
            "messageList",
            "messages",
            "records",
            "events",
        ):
            if isinstance(x.get(key), list):
                for m in x[key]:
                    for row in entries(m, src):
                        if not first(
                            row, "sessionId", "chat_id", "conversationId", "roomid"
                        ):
                            row["sessionId"] = first(
                                x,
                                "sessionId",
                                "chat_id",
                                "conversationId",
                                "roomid",
                                "id",
                            )
                        yield row
                return
        if x.get("deleted") is True or x.get("action") in (
            "recall",
            "revoke",
            "switch",
        ):
            return
        x.setdefault(
            "senderId",
            first(
                x, "senderUserId", "senderOpenDingTalkId", "senderStaffId", "sendUserId"
            ),
        )
        x.setdefault("message_id", first(x, "openMessageId", "messageId"))
        x.setdefault("time", first(x, "createTime", "sendTime"))
        text = first(x, "text", "msgContent", "messageContent")
        if isinstance(text, str) and text.startswith("{"):
            try:
                text = json.loads(text)
            except ValueError:
                pass
        if isinstance(text, dict):
            text = first(text, "content", "text")
        if isinstance(text, str) and text:
            x["text"] = text
        yield x
        return
    groups = {
        "收藏记录": "收藏",
        "收藏夹": "收藏",
        "点赞记录": "点赞",
        "浏览历史": "浏览",
        "观看历史": "观看",
        "观看记录": "观看",
        "不感兴趣": "不感兴趣",
        "订单列表": "订单记录",
        "购买记录": "购买",
        "orders": "订单记录",
        "favorites": "收藏",
        "likes": "点赞",
    }
    found = False
    for k, v in groups.items():
        if isinstance(x.get(k), list):
            found = True
            yield from entries(x[k], src, v)
    if found:
        return
    for k in ("items", "records", "events", "list", "notes", "noteList", "orderList"):
        if isinstance(x.get(k), list) and not first(
            x, "orderId", "订单号", "order_id", "订单编号"
        ):
            yield from entries(x[k], src, action)
            return
    if src in SHOP:
        lines = first(
            x,
            "products",
            "items",
            "skuList",
            "productList",
            "菜品列表",
            "商品列表",
            "foods",
            "dishes",
        )
        status = (
            first(
                x,
                "action",
                "动作",
                "订单状态",
                "orderStatus",
                "status",
                "行为",
                "交易状态",
                "event",
                "行为类型",
                "操作类型",
            )
            or action
        )
        oid = first(x, "orderId", "order_id", "订单编号", "订单号", "id")
        when = first(
            x,
            "time",
            "orderTime",
            "createTime",
            "payTime",
            "created_at",
            "时间",
            "下单时间",
            "支付时间",
            "创建时间",
        )
        for line in lines if isinstance(lines, list) and lines else [x]:
            if not isinstance(line, dict):
                continue
            item = first(
                line,
                "name",
                "title",
                "item",
                "skuName",
                "productName",
                "foodName",
                "商品名称",
                "菜品名称",
                "商品标题",
                "商品",
                "商品信息",
                "对象",
                "product",
                "商家名称",
                "店铺名称",
                "shopName",
                "poiName",
            )
            if not item:
                continue
            label = first(line, "refundStatus", "售后状态") or status
            yield dict(
                id=oid,
                time=when,
                action=label or ("订单记录" if oid else ""),
                item=item,
                topic=first(line, "category", "categoryName", "品类", "分类", "菜系")
                or first(x, "category", "品类", "分类"),
            )
        return
    if src == "github" and isinstance(x.get("repo"), dict):
        r = x["repo"]
        if r.get("private") is not False:
            return
        yield dict(
            id=r.get("id"),
            item=r.get("full_name"),
            action="星标",
            time=x.get("starred_at"),
            topic=r.get("language"),
        )
        return
    if src == "youtube" and isinstance(x.get("snippet"), dict):
        r = x["snippet"]
        yield dict(
            id=x.get("id"),
            item=r.get("title"),
            action="点赞",
            topic=r.get("channelTitle"),
        )
        return
    if src in MEDIA:
        note = first(x, "noteCard", "note_card", "note")
        if isinstance(note, dict):
            x = {**note, **x}
        x.setdefault(
            "item",
            first(
                x,
                "笔记名称",
                "笔记标题",
                "笔记内容",
                "displayTitle",
                "display_title",
                "desc",
                "caption",
                "视频标题",
                "作品名称",
                "视频名称",
                "对象",
                "name",
            ),
        )
        x.setdefault(
            "id", first(x, "note_id", "noteId", "笔记ID", "bvid", "item_id", "aweme_id")
        )
        x.setdefault(
            "time",
            first(x, "actionTime", "likedAt", "collectedAt", "操作时间", "收藏时间", "点赞时间"),
        )
        x.setdefault(
            "action",
            first(x, "行为", "动作", "event", "行为类型", "操作类型", "actionType") or action,
        )
        x.setdefault(
            "topic", first(x, "标签", "话题", "tag", "category", "分区", "tname", "分类")
        )
        if not x.get("topic") and isinstance(x.get("tags"), list) and x["tags"]:
            tag = x["tags"][0]
            x["topic"] = first(tag, "name", "title") if isinstance(tag, dict) else tag
        if not x.get("topic"):
            tag = re.search(r"[#＃]([\w-]+)", str(first(x, "desc", "item", "title")))
            if tag:
                x["topic"] = tag[1]
    yield x


def request(url, params, env, accept="application/json"):
    from .context import NoRedirect

    token = os.environ.get(env)
    if not token:
        raise ValueError("Set the local credential variable " + env)
    req = Request(
        url + "?" + urlencode(params),
        headers={
            "Authorization": "Bearer " + token,
            "Accept": accept,
            "User-Agent": "MemoSwitch",
        },
    )
    with build_opener(NoRedirect).open(req, timeout=30) as r:
        return json.load(r)


def snapshots(src):
    seen = set()
    token = None
    if src not in ("github", "youtube"):
        raise ValueError("Unknown snapshot source")
    for index in range(1, 1001):
        if src == "github":
            page = request(
                "https://api.github.com/user/starred",
                dict(per_page=100, page=index, sort="created", direction="desc"),
                "MEMOSWITCH_GITHUB_TOKEN",
                "application/vnd.github.star+json",
            )
            if not isinstance(page, list) or any(
                not isinstance(x.get("repo"), dict) or "private" not in x["repo"]
                for x in page
            ):
                raise ValueError("Invalid stars response")
            visible = [x for x in page if x["repo"]["private"] is False]
            yield list(entries(visible, src))
            if len(page) < 100:
                return
            marker = tuple(x["repo"]["id"] for x in page)
        else:
            params = dict(
                part="snippet",
                myRating="like",
                maxResults=50,
                fields="nextPageToken,items(id,snippet(title,channelTitle))",
            )
            if token:
                params["pageToken"] = token
            page = request(
                "https://www.googleapis.com/youtube/v3/videos",
                params,
                "MEMOSWITCH_YOUTUBE_TOKEN",
            )
            if not isinstance(page.get("items"), list) or page.get("error"):
                raise ValueError("Invalid ratings response")
            yield list(entries(page["items"], src))
            token = marker = page.get("nextPageToken")
            if not token:
                return
        if marker in seen:
            raise ValueError("Repeated page")
        seen.add(marker)
    raise ValueError("Page limit reached")


def ding_page(chat, kind, bound):
    if not re.fullmatch(r"[a-zA-Z0-9_.+/=@:-]{1,300}", chat) or chat.startswith("-"):
        raise ValueError("Invalid conversation selector")
    when = datetime.fromtimestamp(bound).strftime("%Y-%m-%d %H:%M:%S")
    cmd = [
        "dws",
        "chat",
        "message",
        "list",
        "--" + kind,
        chat,
        "--time",
        when,
        "--direction",
        "older",
        "--format",
        "json",
    ]
    try:
        return json.loads(
            subprocess.run(cmd, check=True, capture_output=True, timeout=60).stdout
        )
    except (subprocess.SubprocessError, OSError, ValueError):
        raise RuntimeError("Check authorized dws CLI and local time zone") from None


def ding(chat, kind, low, high):
    if kind not in ("group", "user"):
        raise ValueError("Choose group or user")
    bound = high
    for _ in range(1000):
        p = ding_page(chat, kind, bound)
        if p.get("success") is False or p.get("error") or p.get("ok") is False:
            raise ValueError("DWS error")
        d = p.get("data", p)
        msgs = first(d, "messages", "messageList", "items", "list")
        if (
            not isinstance(msgs, list)
            or type(d.get("hasMore")) is not bool
            or d.get("truncatedByResultLimit")
        ):
            raise ValueError("Unrecognized or truncated DWS response")
        oldest = bound
        keep = []
        for m in msgs:
            ts = m.get("createTime")
            if str(ts).isdigit():
                ts = int(ts)
                if ts >= 10**12:
                    ts /= 1000
            else:
                ts = datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
            oldest = min(oldest, ts)
            if low <= ts <= high:
                keep.append(m)
        yield keep
        if not d["hasMore"] or oldest < low:
            return
        if int(oldest) + 1 >= bound:
            raise ValueError("DWS time cursor stalled")
        bound = int(oldest) + 1
    raise ValueError("DWS page limit reached")


def classify(m):
    if m["role"] == "user":
        s = m.get("text", "").strip()
        if (
            not s
            or len(s) > 400
            or re.search(r"[?？“”「」]|https?://|转发|引用|代发|他说|她说|客户说", s)
        ):
            return
        match = re.search(
            r"(?:^|[。！\n])我(?:个人)?(更喜欢|喜欢|希望|偏好|习惯|不喜欢|不想要|不接受|讨厌)([^。！？\n]{2,50})(?:[。！\n]|$)",
            s,
        )
        if match:
            return (
                "本人表达 · 反向" if match[1].startswith(("不", "讨")) else "本人表达 · 待核",
                match[2].strip(),
            )
        return
    if m["role"] != "event":
        return
    a = m.get("action", "").strip().lower()
    topic = m.get("topic") or m.get("item")
    if not topic:
        return
    if re.search(r"退|取消|关闭|撤销|不感兴趣|dislike|cancel|refund|unlike", a):
        return "取消、负反馈或售后", topic
    if a in ("收藏", "点赞", "星标", "favorite", "like", "star", "已收藏", "关注"):
        return a, topic
    if a in (
        "支付",
        "购买",
        "交易成功",
        "订单完成",
        "已完成",
        "已支付",
        "已签收",
        "已收货",
        "paid",
        "completed",
    ):
        return "消费记录 · 可能代购", topic
    if a in ("观看", "浏览", "view", "浏览记录", "播放"):
        return "浏览 · 仅曝光", topic
    return "行为待核", topic


def preferences(root, src, account):
    from .context import digest, save

    if not account or src not in OFFICE + MEDIA + SHOP:
        raise ValueError("Choose an app and account")
    dbpath = root / "context.db"
    if not dbpath.is_file():
        raise ValueError("Import records first")
    groups = defaultdict(dict)
    evidence = {}
    details = {}
    with closing(sqlite3.connect(dbpath.as_uri() + "?mode=ro", uri=True)) as db:
        records = db.execute(
            "SELECT id,payload FROM evidence WHERE platform=? AND account=? ORDER BY rowid",
            (src, account),
        )
        total = 0
        for rid, payload in records:
            total += 1
            m = json.loads(payload)
            if src in OFFICE and m["role"] != "user":
                continue
            if src not in OFFICE and m["role"] != "event":
                continue
            pair = classify(m)
            if not pair:
                continue
            kind, topic = pair
            if re.search(
                r"https?://|[\w.+-]+@[\w.-]+|\d{7,}|密码|密钥|住址|手机号|验证码|token|secret",
                topic,
                re.I,
            ):
                continue
            unit = (
                m.get("session") if src in OFFICE else None,
                m.get("id") or m.get("item") or m["text"],
                m.get("item") if src in SHOP else None,
            )
            groups[kind, topic][unit] = rid
            when = str(m.get("time") or "")
            if not re.fullmatch(r"[0-9T:Z. +/-]{4,35}",when):when="时间未知"
            item = str(m.get("item") or "")
            if src in OFFICE or re.search(r"@|https?:|\d{7,}|住址|密码|密钥|电话|token",item,re.I):item=""
            details[rid] = (when,item[:75])
    denominator = Counter()
    for (kind, _), items in groups.items():
        denominator[kind] += len(items)
    rows = []
    for (kind, topic), items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        ids = list(items.values())
        refs = []
        for rid in ids:
            key = "E" + str(len(evidence) + 1)
            evidence[key] = rid
            refs.append(key)
        rows.append(
            dict(
                signal=kind,
                topic=topic,
                count=len(ids),
                of=denominator[kind],
                evidence=refs,
            )
        )
    folder = root / "private-activity" / digest([src, account, "review"])
    save(
        folder / "review.json",
        dict(
            source=src, observed=total, confirmed=False, groups=rows, local_ids=evidence
        ),
    )
    esc = html.escape
    out = [
        """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name=viewport content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>MemoSwitch · 偏好核对</title><style>body{font:16px/1.75 system-ui;color:#123832;background:#f4f7f3;width:92%;max-width:840px;margin:40px auto}
article,input{padding:16px 20px;border-radius:14px;border:1px solid #dae6e0;margin:10px 0;background:white;overflow-wrap:anywhere}input{width:100%;box-sizing:border-box;font:inherit}b{color:#006657}summary{cursor:pointer}small{color:#48635e}h2{font-size:19px;margin:6px 0}</style>
<b>MemoSwitch　/　仅限本机</b><h1>偏好线索待核对</h1>""",
        f"<p>{esc(src)} · 已存 {total} 条记录 · {len(rows)} 组可核对线索</p>",
        '<p>占比分母为同类可分析记录。只描述已观察的行为，可能存在反例、代购或过期情况。未自动写入记忆。</p><input type=search placeholder="查找主题或行为" aria-label="查找">',
    ]
    for r in rows:
        out.append(
            f'<article><b>{esc(r["signal"])} · {r["count"]} / {r["of"]} · {r["count"]/r["of"]:.1%}</b><h2>{esc(r["topic"])}</h2><details><summary>查看本地依据</summary>'
        )
        for ref in r["evidence"]:
            when,item=details[evidence[ref]]
            out.append(f"<small>{ref} · {esc(when)} · {esc(item)} · {evidence[ref][:16]}</small><br>")
        out.append("</details></article>")
    if not rows:
        out.append("<p>没有足够的本人证据。请核对本人标识、来源字段和授权范围。</p>")
    out.append(
        """<script>document.querySelector('input').oninput=e=>document.querySelectorAll('article').forEach(a=>a.hidden=!a.textContent.toLowerCase().includes(e.target.value.trim().toLowerCase()))</script></html>"""
    )
    save(folder / "review.html", "".join(out))
    return dict(
        observed=total,
        candidates=len(rows),
        confirmed=False,
        review=str(folder / "review.html"),
    )
