"""Offline, append-only conversation ingestion. No network or model calls."""
import argparse, hashlib, json, os, re, tempfile
import time
from pathlib import Path

VERSION = '2.0.0'

def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')

def sha(data):
    return hashlib.sha256(data).hexdigest()

def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        for attempt in range(6):
            try:
                os.replace(tmp, path)
                break
            except PermissionError as error:
                if getattr(error, 'winerror', None) not in (32, 33) or attempt == 5:
                    raise
                time.sleep(0.02 * 2 ** attempt)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def immutable(path, data):
    if path.exists():
        if path.read_bytes() != data: raise ValueError('Immutable object mismatch: ' + str(path))
    else:
        atomic(path, data)

def clean(text):
    text = re.sub(r'(?i)\bBearer\s+[A-Za-z0-9_.-]+', 'Bearer [REDACTED]', str(text))
    text = re.sub(r'\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_]{20,}|[0-9a-fA-F]{32}\.[A-Za-z0-9_-]{8,})\b', '[REDACTED]', text)
    return text

def allowed_file(name, roots, base):
    p = Path(name)
    if not p.is_absolute(): p = base / p
    p = p.resolve()
    if not any(p.is_relative_to(root) for root in roots):
        raise ValueError('Asset outside configured allowed_roots')
    return p

def asset(ref, roots, base, out):
    if not isinstance(ref, dict): raise ValueError('Asset reference must be an object')
    row = {k: ref[k] for k in ('id', 'name', 'kind', 'url') if k in ref}
    row.update(status='missing', reason='No local original; use an authorized connector or manual handoff')
    if not ref.get('local_path'): return row
    p = allowed_file(ref['local_path'], roots, base)
    if not p.is_file(): return {**row, 'reason': 'Local original absent'}
    data = p.read_bytes()
    if not data: return {**row, 'status': 'needs_review', 'reason': 'Empty file'}
    ext = p.suffix.lower()
    head = data.lstrip()[:256].lower()
    if ext not in ('.html', '.htm') and (head.startswith(b'<!doctype html') or head.startswith(b'<html')):
        return {**row, 'status': 'needs_review', 'reason': 'HTML response instead of expected original'}
    signatures = {'.png': b'\x89PNG\r\n\x1a\n', '.jpg': b'\xff\xd8\xff', '.jpeg': b'\xff\xd8\xff', '.pdf': b'%PDF-', '.docx': b'PK\x03\x04', '.xlsx': b'PK\x03\x04', '.pptx': b'PK\x03\x04'}
    if ext in signatures and not data.startswith(signatures[ext]):
        return {**row, 'status': 'needs_review', 'reason': 'Signature does not match expected extension'}
    h = sha(data)
    if ref.get('sha256') and h != ref['sha256']:
        return {**row, 'status': 'needs_review', 'reason': 'Expected checksum mismatch'}
    # Untrusted names never determine directories. Bytes are separate content-addressed originals.
    safe_ext = ext if re.fullmatch(r'\.[a-z0-9]{1,8}', ext) else '.bin'
    relative = 'assets/' + h + safe_ext
    immutable(out / relative, data)
    return {**row, 'status': 'saved', 'identity_status': 'unverified', 'validation': 'bytes_and_available_signature_only', 'reason': 'Local bytes copied; source identity, full decode and visual reading not implied', 'sha256': h, 'bytes': len(data), 'path': relative}

def load_manifest(out):
    p = out / 'manifest.json'
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'version': VERSION, 'sessions': {}, 'account_total': None, 'account_enumeration_proven': False}

def ingest(config, source, stop_after=0):
    config = Path(config).resolve(); cfg = json.loads(config.read_text(encoding='utf-8'))
    base = config.parent
    out = (base / cfg['output']).resolve()
    roots = [(base / p).resolve() for p in cfg.get('allowed_roots', [])]
    out.mkdir(parents=True, exist_ok=True)
    # Atomic exclusive lock; stale locks require an operator to confirm no writer is alive.
    lock = out / '.writer.lock'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.write(fd, str(os.getpid()).encode()); os.close(fd)
    try:
        payload = json.loads(Path(source).read_text(encoding='utf-8-sig'))
        threads = payload if isinstance(payload, list) else payload['threads']
        if not isinstance(threads, list): raise ValueError('Expected a threads list')
        manifest = load_manifest(out); processed = changed = 0
        for thread in threads:
            if not isinstance(thread.get('id'), str) or not thread['id']: raise ValueError('Missing session id')
            if not isinstance(thread.get('messages'), list): raise ValueError('Missing public messages list')
            platform = thread.get('source', 'unknown')
            key = sha(encoded([platform, thread['id']]))[:24]
            refs = []
            for pos, message in enumerate(thread['messages']):
                if not isinstance(message, dict) or not isinstance(message.get('text', ''), str): raise ValueError('Invalid public message')
                if message.get('role') not in ('user','assistant','other','event','document','profile','unbound'): raise ValueError('Invalid visible record role')
                if message.get('visibility', 'public') != 'public': raise ValueError('Only public messages may be ingested')
                for index, ref in enumerate(message.get('assets', [])):
                    refs.append({**asset(ref, roots, base, out), 'message_id': message.get('id'), 'message_position': pos + 1, 'reference_position': index + 1, 'role': message['role']})
            raw = encoded(thread); raw_hash = sha(raw)
            h = sha(encoded({'raw_sha256': raw_hash, 'assets': refs}))
            relative = 'sessions/' + key + '/' + h
            folder = out / relative
            immutable(folder / 'source.json', raw)
            record = {'id': thread['id'], 'source': platform, 'title': thread.get('title', thread['id']), 'raw_sha256': raw_hash, 'messages': len(thread['messages']), 'text_coverage': thread.get('coverage', 'unknown'), 'wiki_status': 'pending_semantic_compilation', 'assets': refs}
            immutable(folder / 'record.json', encoded(record))
            lines = ['# ' + clean(record['title']), '', '> Available public snapshot; text coverage: ' + str(record['text_coverage']), '> Credentials masked in Markdown; private source.json is unchanged. Not a Wiki summary.', '']
            for pos, m in enumerate(thread['messages'], 1):
                body = clean(m.get('text', ''))
                fence = '`' * max(3, max([len(x) + 1 for x in re.findall(r'`+', body)] or [3]))
                lines += ['## Message ' + str(pos) + ' · ' + m['role'], '', 'ID: ' + clean(m.get('id', 'unknown')), '', fence + 'text', body, fence, '']
                for ref in (x for x in refs if x['message_position'] == pos):
                    lines += ['- Asset ' + str(ref['reference_position']) + ': ' + clean(ref.get('name', ref.get('id', 'unnamed'))) + ' — ' + ref['status']]
                    if ref['status'] == 'saved': lines += ['  [Local original](../../../' + ref['path'] + ')']
            immutable(folder / 'conversation.md', '\n'.join(lines).encode('utf-8'))
            old = manifest['sessions'].get(key, {})
            versions = old.get('versions', [])
            if h not in versions: versions.append(h); changed += 1
            manifest['sessions'][key] = {'id': thread['id'], 'source': platform, 'current': relative, 'versions': versions}
            atomic(out / 'manifest.json', encoded(manifest))
            processed += 1
            atomic(out / 'checkpoint.json', encoded({'source_sha256': sha(Path(source).read_bytes()), 'processed': processed, 'complete': False, 'resume': 'Replay the same source; committed snapshots are idempotent'}))
            if stop_after and processed >= stop_after: break
        complete = processed == len(threads)
        atomic(out / 'checkpoint.json', encoded({'source_sha256': sha(Path(source).read_bytes()), 'processed': processed, 'complete': complete}))
        return {'processed': processed, 'changed': changed, 'complete': complete, 'sessions': len(manifest['sessions'])}
    finally:
        lock.unlink()

def save_page(out, source, channel, cursor_in, cursor_out, file):
    """Keep adapter receipts, not claims of complete account enumeration."""
    if channel not in ('active', 'archived', 'messages'): raise ValueError('Unknown pagination channel')
    if cursor_out and cursor_in == cursor_out: raise ValueError('Cursor did not advance')
    body = Path(file).read_bytes(); key = sha(encoded([source, channel, cursor_in]))
    row = {'source': source, 'channel': channel, 'cursor_in': cursor_in, 'cursor_out': cursor_out, 'payload_sha256': sha(body), 'account_enumeration_proven': False}
    folder = Path(out) / 'pagination' / key
    immutable(folder / 'payload.json', body)
    immutable(folder / 'receipt.json', encoded(row))
    return row

def report(out):
    out = Path(out); manifest = load_manifest(out)
    records = [json.loads((out / x['current'] / 'record.json').read_text(encoding='utf-8')) for x in manifest['sessions'].values()]
    refs = [a for r in records for a in r['assets']]
    saved = [a for a in refs if a['status'] == 'saved']
    return {'account_total': None, 'account_percentage': None, 'sessions': len(records), 'public_messages': sum(r['messages'] for r in records), 'asset_references': len(refs), 'saved_references': len(saved), 'unique_saved_asset_hashes': len({a['sha256'] for a in saved}), 'missing_references': sum(a['status'] == 'missing' for a in refs), 'needs_review_references': sum(a['status'] == 'needs_review' for a in refs), 'reference_recovery_percent': round(100 * len(saved) / len(refs), 2) if refs else None, 'wiki_compiled': 0, 'visual_captioned': 0, 'manual_handoff': [{'session': r['id'], **a} for r in records for a in r['assets'] if a['status'] != 'saved']}

def main():
    p = argparse.ArgumentParser(description=__doc__); s = p.add_subparsers(dest='command', required=True)
    i = s.add_parser('import'); i.add_argument('--config', required=True); i.add_argument('--source', required=True); i.add_argument('--stop-after', type=int, default=0)
    r = s.add_parser('report'); r.add_argument('--output', required=True)
    t = s.add_parser('save-page')
    for name in ('output', 'source', 'channel', 'file'): t.add_argument('--' + name, required=True)
    t.add_argument('--cursor-in', default=''); t.add_argument('--cursor-out', default='')
    a = p.parse_args()
    if a.command == 'import': result = ingest(a.config, a.source, a.stop_after)
    elif a.command == 'report': result = report(a.output)
    else: result = save_page(a.output, a.source, a.channel, a.cursor_in, a.cursor_out, a.file)
    print(json.dumps(result, ensure_ascii=True, indent=2))

if __name__ == '__main__': main()
