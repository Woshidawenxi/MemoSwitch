import tempfile
from pathlib import Path
import unittest

from scripts.check_release_privacy import check


class PublicSite(unittest.TestCase):
    def test_reviewed_screenshots_are_byte_specific(self):
        site = Path(__file__).resolve().parents[1] / 'site'
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for rel in ('assets/verify.png', 'index.html'):
                f = root / 'site' / rel
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes((site / rel).read_bytes())
                self.assertFalse(check(root, [])['findings'])
                f.write_bytes(f.read_bytes() + b'extra')
                self.assertTrue(check(root, [])['findings'])
                f.unlink()

    def test_landing_links_match_locale(self):
        root = Path(__file__).resolve().parents[1]
        for name, suffix in [('README.md', ''), ('README.zh-CN.md', '?lang=zh')]:
            text = (root / name).read_text('utf8')
            links = text.split('![')[0]
            self.assertEqual(links.count(']('), 2)
            for page in ('', 'tour.html'):
                self.assertIn('/MemoSwitch/' + page + suffix + ')', links)
            for image in ('flow', 'start', 'context', 'export'):
                self.assertIn('(site/assets/' + image + ('' if suffix else '-en') + '.png)', text)

    def test_migration_overview_precedes_the_example(self):
        root = Path(__file__).resolve().parents[1]
        home = (root / "site/index.html").read_text("utf8")
        self.assertLess(home.index('id="flow"'), home.index('class="demo"'))
        for label in ("Working agents", "Personal agents", "App connectors", "LLM Wiki",
                      "Coverage report", "规划中 · 本版未提供", "Planned · not included"):
            self.assertIn(label, home)
        for asset in ("flow.png", "flow-en.png"):
            self.assertTrue((root / "site/assets" / asset).is_file())
