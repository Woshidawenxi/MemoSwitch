"""Scan release text without printing matched values; optional private denylist stays external."""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import re
import sys
import zipfile

EXCLUDED = {'.git', '__pycache__', 'build', 'dist', 'data'}
# Reviewed public demo captures and static pages. Re-review any byte change.
APPROVED = {
    "site/assets/check-en.png": "f5fbb311e600a67a7d4947f4e07bc7f1816bcb9da667c86bc06da90102cc8d50",
    "site/assets/check.png": "ff926f29cb2547cf334731983133408bea27be837138a7edfe66ea64998b94b5",
    "site/assets/context-en.png": "ebff31174dbaa1d61598cff453a45b4055ec8dd63c811c49e74210c440037353",
    "site/assets/context.png": "3dc6b451cb11c23b62b9205d6b0de071918c8457fa366d440a291a03edf7de5c",
    "site/assets/export-en.png": "4bf0a788d08eb281347a297e33a224eedae1de040588882ee1795f7e98f02622",
    "site/assets/export.png": "32f4a53eca5f5749752f5e0b7e095a5b2e28790df0a3ae32cb5964295a601da2",
    "site/assets/flow-en.png": "a758044cad226f663590da592ab279317a97b73a02e26db59e3f0d917aa98512",
    "site/assets/flow.png": "d3bba6ff4efaea556ac08e4ad77d53ed2d9b618920bc7b1b478dc9233ff18c93",
    "site/assets/start-en.png": "a48af14ffdfd040b26513720f2d11c9e2ee4b07fcc89868f368b306951b0b657",
    "site/assets/start.png": "97231c92766a5728f2b982d0348826c97aa6ef14d3744acc4af02bfeecb43462",
    "site/assets/verify-en.png": "a898aab75f22fc53b0d86bdf2b908c086fe36ba6c24a377cbae7cd55ad5019fb",
    "site/assets/verify.png": "ac0e3fa375f85d740a08494de04a9e92676fd7dc5b78fe995d7d8b51ccd3b118",
    "site/index.html": "13cd91997928b05bc7ea45a384e12dd2138aa74b290e3956487720293e7f7adb",
    "site/tour.html": "f57208fca8bd34814f2727cc2940d56cb47bee09e263bd9fe21094479c2fcd01"
}
RULES = {
    'personal_windows_path': r'(?i)\b[a-z]:[/\\]+Users[/\\]+(?!Public\b|Default\b)[^/\\\s"<>]+',
    'personal_unix_path': r'/(?:home|Users)/[^/\s"<>]+/',
    'email_address': r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}',
    'provider_key': r'\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[A-Za-z0-9_-]{30,})',
    'embedded_photo': r'(?i)data:image/(?:png|jpeg|webp|gif);base64,[A-Za-z0-9+/]{64}',
    'cloud_key': r'\b(?:AKIA|ASIA|LTAI)[A-Z0-9a-z]{16,}',
    'private_key': r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
    'credential_literal': r'''(?i)(?:api[_-]?key|authorization|bearer|access[_-]?token|secret)\s*[=:]\s*["']?[A-Za-z0-9_./+\-]{10,}''',
    'personal_chat_url': r'https://chatgpt[.]com/c/[0-9a-f]{8}-',
}


def scan_text(name, content, denylist):
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError:
        return [], False
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        for rule, pattern in RULES.items():
            if re.search(pattern, line):
                findings.append(dict(file=name, line=number, rule=rule))
        if any(term.casefold() in line.casefold() for term in denylist):
            findings.append(dict(file=name, line=number, rule='private_denylist'))
    return findings, True


def check(target, denylist):
    findings, binaries, scanned = [], [], 0
    if target.is_file() and target.suffix.lower() in {'.zip','.whl'}:
        with zipfile.ZipFile(target) as archive:
            if archive.testzip():
                raise ValueError('ZIP integrity check failed')
            files = [(i.filename, archive.read(i)) for i in archive.infolist() if not i.is_dir()]
    elif target.is_dir():
        files = [(p.relative_to(target).as_posix(), p.read_bytes()) for p in sorted(target.rglob('*'))
                 if p.is_file() and not any(x in EXCLUDED or x.endswith('.egg-info')
                                           for x in p.relative_to(target).parts)
                 and p.suffix not in {'.pyc', '.zip', '.whl'}]
    else:
        files = [(target.name, target.read_bytes())]
    approved_assets = []
    for name, content in files:
        parts = PurePosixPath(name.replace('\\', '/')).parts
        if '..' in parts or PurePosixPath(name).is_absolute() or re.match(r'^[A-Za-z]:', name):
            findings.append(dict(file=name, line=None, rule='unsafe_archive_path'))
        path = '/'.join(parts[1:] if parts[:1] == ('MemoSwitch',) else parts)
        approved = path in APPROVED and hashlib.sha256(content).hexdigest() == APPROVED[path]
        if approved and path.endswith('.png'):
            approved_assets.append(path)
            continue
        if any(x.lower() in {'.git', '.env', 'config.local.json', 'context.db',
                'archive','originals','receipts','private-activity','signals.json','inventory.json'}
                for x in parts) or name.lower().endswith(('.sqlite3','.db','.jsonl','.zst','.jpg','.png','.webp','.gif','.jpeg')):
            findings.append(dict(file=name, line=None, rule='private_data_in_release'))
        if name.lower().endswith(('.html','.htm')) and not approved and '/'.join(parts[-2:])!='memoswitch/recover.html':
            findings.append(dict(file=name, line=None, rule='private_file_in_release'))
        found, is_text = scan_text(name, content, denylist)
        findings.extend(found)
        if is_text:
            scanned += 1
        else:
            binaries.append(name)
    return dict(target=target.name, text_files_scanned=scanned, findings=findings,
                unscanned_binary_files=binaries, reviewed_images=approved_assets, limitation='Pattern scan only; manual review still required.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('targets', nargs='+', type=Path)
    parser.add_argument('--denylist', type=Path, help='External JSON string array; never copy into release')
    args = parser.parse_args()
    denylist = json.loads(args.denylist.read_text(encoding='utf-8')) if args.denylist else []
    if not isinstance(denylist, list) or any(not isinstance(x, str) or not x for x in denylist):
        raise ValueError('Denylist must be an array of nonempty strings')
    reports = [check(p, denylist) for p in args.targets]
    print(json.dumps(reports, ensure_ascii=False, indent=2))
    return int(any(r['findings'] or r['unscanned_binary_files'] for r in reports))


if __name__ == '__main__':
    sys.exit(main())
