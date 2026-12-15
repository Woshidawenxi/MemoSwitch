import json
import tempfile
import unittest
from pathlib import Path
from memoswitch.bootstrap import initialize


class BootstrapTests(unittest.TestCase):
    def test_workspace_supports_offline_ingestion_without_touching_source(self):
        from memoswitch.core import archive
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'private'
            result = initialize(root)
            source = root / 'normalized' / 'sample.json'
            content = json.dumps([{'id': 'fixture', 'source': 'example', 'title': 'Synthetic',
                                   'messages': [{'id': 'u', 'role': 'user', 'text': 'Keep original.'}]}])
            source.write_text(content, encoding='utf-8')
            archive.ingest(result['config'], source)
            self.assertEqual(archive.report(root / 'archive')['sessions'], 1)
            self.assertEqual(source.read_text(encoding='utf-8'), content)
            self.assertEqual(result['model_calls'], 0)
            self.assertFalse(result['memory_activated'])

    def test_existing_workspace_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            marker = root / 'config.json'
            marker.write_text('user settings', encoding='utf-8')
            with self.assertRaises(FileExistsError):
                initialize(root)
            self.assertEqual(marker.read_text(encoding='utf-8'), 'user settings')
