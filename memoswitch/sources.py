"""Bring selected evidence into the same local archive as recovered chats."""
from collections import defaultdict
from contextlib import closing
import json
import sqlite3
from . import context
from .core import archive as A


def grouped(records, src, acct, label, origin):
    buckets = defaultdict(list)
    for num, record in enumerate(records, 1):
        session = str(record.get('session') or label)
        msg = {k: record[k] for k in ('role','text','time','sender','action','item','topic','assets','turn_id','branch') if k in record}
        msg['original_id'] = record.get('id')
        msg['id'] = A.sha(A.encoded([origin, num, msg['original_id']]))
        msg['text'] = str(msg.get('text') or msg.get('action') or msg.get('item') or '')
        buckets[session].append(msg)
    for session, msgs in buckets.items():
        key = A.sha(A.encoded([src, acct, origin, session]))
        yield dict(id=key, source=src, account=acct, original_session=session,
                   original_sha256=origin, title=f'{src} · {session}', messages=msgs,
                   coverage='selected records', capture='context',
                   created_at=next((m['time'] for m in msgs if m.get('time')),None))


def import_records(path, src):
    if src not in context.SOURCES + ['profile','document']:
        raise ValueError('请选择支持的来源。')
    raw = path.read_bytes()
    if src in ('profile','document'):
        records = [dict(role=src, text=raw.decode('utf-8-sig'))]
    else:
        records = context.parse(path, src, '', raw, 'generic')
    return list(grouped(records, src, '', path.name, A.sha(raw)))


def bridge(root, desk):
    context.inspect_store(root)
    groups = defaultdict(list)
    with closing(sqlite3.connect(root/'context.db')) as db:
        for src, acct, blob, payload in db.execute(
                'select platform,account,blob,payload from evidence order by rowid'):
            groups[src,acct,blob].append(json.loads(payload))
    threads = [t for (src,acct,blob), records in groups.items()
               for t in grouped(records,src,acct,blob[:12],blob)]
    if not threads:
        raise ValueError('没有已选记录。')
    return desk.ingest(A.encoded(threads),'records.json','normalized')
