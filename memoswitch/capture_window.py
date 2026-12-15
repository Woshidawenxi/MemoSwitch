"""Bound Codex history reads before fetching bodies. Use one private workspace per account."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from . import window
from .capture import queue
from .recover import Desk, LIMIT


def stamp(value):
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if isinstance(value, (int, float)) and value >= 10**11:
        value /= 1000
    return window.moment(value)


def begin(workspace, end=None):
    desk = Desk(workspace)
    result = window.collect(desk.cfg, "chatgpt", end=end)
    result["workspace_id"] = sha256(str(desk.base).encode()).hexdigest()
    return result


def candidates(interval, pages):
    low = stamp(interval["start"]) if interval["start"] else None
    high = stamp(interval["end"])
    selected, unknown, deferred = [], set(), set()
    times = {}
    for page in pages:
        if isinstance(page, dict):
            info = page.get("page") or {}
            if any(layer.get(k) for layer in (page,info) for k in
                   ("hasMore", "nextCursor", "has_more", "next_cursor", "truncated")):
                raise ValueError("Finish listing all history pages before planning")
        for item in page if isinstance(page, list) else page.get("threads", [page]):
            key = item["id"]
            if not isinstance(key, str) or not key or item.get("kind", "chatgpt") != "chatgpt":
                raise ValueError("Expected ChatGPT history IDs")
            v = item.get("updatedAt") or item.get("updated_at")
            if v is None or v == "":
                # Creation date cannot exclude subsequent replies to an old thread.
                unknown.add(key)
            else:
                updated = stamp(v)
                if updated > high:
                    deferred.add(key)
                    continue
                if low and updated < low:
                    continue
                times[key] = max(updated, times.get(key, updated))
            selected.append(item)
    return dict(window=interval, threads=queue([r for r in selected if r["id"] not in deferred]),
                unknown_time=sorted(unknown-deferred), deferred=len(deferred),
                updated={k:v.isoformat() for k,v in times.items() if k not in deferred})


def sync(workspace, plan, inputs, complete=False):
    desk = Desk(workspace)
    period = plan["window"]
    if period != begin(workspace, period["end"]):
        raise ValueError("Plan is stale or belongs to another workspace")
    expected = {r["id"] for r in plan["threads"]}
    received = set()
    high = stamp(period["end"])
    changed = 0

    def validate(rows):
        for t in rows:
            key = t["id"]
            if key not in expected or key in received or t.get("source") != "chatgpt":
                raise ValueError("Unexpected or repeated thread")
            if t.get("coverage") != "visible messages only":
                raise ValueError("Incomplete pages or truncated text. Keep the previous cutoff.")
            times = [t.get("created_at"), t.get("updated_at")]
            times.extend(m.get(k) for m in t["messages"] for k in ("time","turn_start","turn_end"))
            if any(stamp(v) > high for v in times if v is not None and v != ""):
                raise ValueError("Thread changed after cutoff. Replan before confirming.")
            if key in plan["updated"] and t.get("updated_at") and stamp(t["updated_at"]) < stamp(plan["updated"][key]):
                raise ValueError("Snapshot predates listed revision")
            received.add(key)

    with closing(window.connect(desk.cfg)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        previous, _, _ = window.interval(db, "chatgpt", None, period["end"])
        if (previous.isoformat() if previous else None) != period["previous_cursor"]:
            raise ValueError("The cursor changed. Plan again.")
        for path in inputs:
            path = Path(path)
            if not path.is_file() or path.stat().st_size > LIMIT:
                raise ValueError("Invalid or oversized batch")
            receipt = desk.ingest(path.read_bytes(), path.name, "read-thread", validate=validate)
            if not receipt["complete"]:
                raise ValueError("Archive receipt incomplete")
            changed += receipt["changed"]
        missing = expected - received
        if complete and missing:
            raise ValueError(f"Missing {len(missing)} threads. Keep the previous cutoff.")
        result = dict(period, expected=len(expected), received=len(received), missing=sorted(missing),
                      changed=changed, enumeration_confirmed=complete,
                      cursor=period["end"] if complete else period["previous_cursor"])
        if complete:
            db.execute("INSERT OR REPLACE INTO cursor VALUES(?,?)", ("chatgpt",period["end"]))
        db.execute("CREATE TABLE IF NOT EXISTS capture_runs(at TEXT, receipt TEXT)")
        db.execute("INSERT INTO capture_runs VALUES(?,?)",
                   (datetime.now(timezone.utc).isoformat(), json.dumps(result)))
        return result
