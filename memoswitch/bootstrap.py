"""Create an isolated local workspace. No downloads, credentials, or model calls."""
import json
from pathlib import Path


def initialize(workspace):
    root = Path(workspace).expanduser().resolve()
    # Refuse existing paths, including empty directories: never replace user files.
    root.mkdir(parents=True, exist_ok=False)
    for name in ('incoming', 'normalized', 'archive'):
        (root / name).mkdir()
    config = {'output': 'archive', 'allowed_roots': ['incoming']}
    (root / 'config.json').write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    (root / '.gitignore').write_text('*\n!.gitignore\n', encoding='utf-8')
    (root / 'START.md').write_text(
        '# MemoSwitch private workspace\n\n'
        'Keep this workspace outside the code repository. No account has been connected.\n'
        'Put downloaded originals in incoming/; normalize acquired public conversations into normalized/.\n'
        'Then run ingest with config.json, inspect report, and create wiki-plan jobs.\n'
        'A host agent must obtain online messages and author/review Wiki drafts.\n'
        'Initialization does not download chats, invoke a model, or activate personal memory.\n',
        encoding='utf-8',
    )
    return {'workspace': str(root), 'config': str(root / 'config.json'),
            'network_calls': 0, 'model_calls': 0, 'memory_activated': False}
