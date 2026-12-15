"""Plan a collection interval and commit only verified source coverage."""
import json
import sqlite3
import tempfile
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from .core import archive


def moment(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Supply a timezone offset for each time boundary")
    return parsed.astimezone(timezone.utc)


def connect(config):
    path = Path(config).resolve()
    cfg = json.loads(path.read_text("utf-8-sig"))
    folder = (path.parent / cfg["output"]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(folder / "collection.sqlite3", timeout=10)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS cursor(platform TEXT PRIMARY KEY, until TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS seen(platform TEXT, session TEXT, digest TEXT NOT NULL,
            PRIMARY KEY(platform,session));
    """)
    if "latest" not in {row[1] for row in conn.execute("PRAGMA table_info(seen)")} :
        conn.execute("ALTER TABLE seen ADD COLUMN latest TEXT")
    return conn


def interval(conn, platform, start, end):
    row = conn.execute("SELECT until FROM cursor WHERE platform=?", (platform,)).fetchone()
    previous = moment(row[0]) if row else None
    lower = moment(start) if start else previous
    upper = moment(end) if end else datetime.now(timezone.utc)
    if upper > datetime.now(timezone.utc):
        raise ValueError("Cannot confirm a future collection window")
    if lower and lower > upper:
        raise ValueError("Window starts after its end")
    if previous and lower and lower > previous:
        raise ValueError("Cannot advance past an uncovered interval")
    return previous, lower, upper


def collect(config, platform, start=None, end=None, source=None, complete=False):
    """The source supplies full public snapshots of touched sessions, not message deltas."""
    conn = connect(config)
    try:
        conn.execute("BEGIN IMMEDIATE")
        previous, lower, upper = interval(conn, platform, start, end)
        result = dict(platform=platform, start=lower.isoformat() if lower else None,
                      end=upper.isoformat(), previous_cursor=previous.isoformat() if previous else None)
        if source is None:
            return result
        if not end:
            raise ValueError("Pass the end returned by window before collecting data")
        payload = json.loads(Path(source).read_text("utf-8-sig"))
        threads = payload if isinstance(payload, list) else payload["threads"]
        if not isinstance(threads, list):
            raise ValueError("Expected a list of complete conversation snapshots")
        selected, changes, ids = [], [], set()
        unknown = 0
        archived = 0
        for session in threads:
            sid = session["id"]
            if session.get("source") != platform or not isinstance(sid,str) or not sid or sid in ids:
                raise ValueError("Mixed platform, missing or duplicate session ID")
            ids.add(sid)
            messages = session["messages"]
            if not isinstance(messages, list): raise ValueError("Expected messages list")
            stamps = [v for v in (session.get("updated_at"),session.get("created_at"),
                       *(m.get("time") for m in messages)) if v is not None and v != ""]
            latest = max(map(moment,stamps), default=None)
            if latest and latest > upper:
                # A snapshot containing later turns cannot prove what this session contained at end.
                if complete: raise ValueError("A snapshot extends beyond end; collect a fresh bounded snapshot")
                continue
            unknown += int(latest is None)
            digest = sha256(json.dumps(session,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            old = conn.execute("SELECT digest,latest FROM seen WHERE platform=? AND session=?", (platform,sid)).fetchone()
            if latest and lower and latest < lower and old is None:
                continue
            if old and old[1] and latest and latest < moment(old[1]):
                continue
            # Downloads may arrive after the text. Recheck asset bytes when a path was supplied.
            has_files = any(ref.get("local_path") for m in messages for ref in m.get("assets", []))
            if old and old[0] == digest and not has_files:
                continue
            selected.append(session)
            changes.append((platform,sid,digest,latest.isoformat() if latest else None))
        if selected:
            with tempfile.TemporaryDirectory() as temp:
                staged = Path(temp)/"window.json"
                staged.write_text(json.dumps(selected,ensure_ascii=False),"utf8")
                receipt = archive.ingest(config,staged)
            if not receipt["complete"]: raise ValueError("Archive receipt incomplete")
            archived = receipt["changed"]
        conn.executemany("INSERT OR REPLACE INTO seen(platform,session,digest,latest) VALUES(?,?,?,?)",changes)
        new_cursor=previous
        if complete and (not previous or upper>previous):
            new_cursor=upper
            conn.execute("INSERT OR REPLACE INTO cursor VALUES(?,?)",(platform,upper.isoformat()))
        conn.commit()
        return dict(result, supplied=len(threads), archived=archived, unknown_time=unknown,
                    enumeration_confirmed=complete,cursor=new_cursor.isoformat() if new_cursor else None)
    finally:
        conn.close()

