import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from memoswitch import language
from memoswitch.recover import Desk, example


ROOT = Path(__file__).resolve().parents[1]


class Languages(unittest.TestCase):
    def test_choice_is_per_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "a"
            b = Path(tmp) / "b"
            a.mkdir()
            self.assertEqual(language.preference(a), "en")
            language.preference(a, "zh")
            self.assertEqual(language.preference(a), "zh")
            self.assertEqual(language.preference(b), "en")
            with self.assertRaises(ValueError):
                language.preference(a, "invalid")
            self.assertEqual(language.preference(a), "zh")
            self.assertEqual(language.preference(a, "en"), "en")

    def test_skill_and_prompts(self):
        for prefix in ("", "locales/en"):
            skill = (ROOT / prefix / "skills/memoswitch/SKILL.md").read_text("utf-8")
            self.assertIn("Which language would you like to use?", skill)
            self.assertIn("你希望使用哪种语言", skill)
            self.assertIn("--lang zh", skill)
            self.assertIn("--lang en", skill)
        page = (ROOT / "memoswitch/recover.html").read_text("utf-8")
        english = language.template(page, "en")
        self.assertIn("Keep your memory.", english)
        self.assertNotRegex(english.replace("简体中文", ""), "[一-龥]")
        self.assertEqual(language.template(page, "zh"), page)
        prompts = json.loads(next(line for line in english.splitlines()
                                  if line.startswith("const prompts=")).split("=", 1)[1])
        self.assertEqual([p.strip() for p in prompts], [
            (ROOT / f"docs/personal-{kind}.en.md").read_text("utf-8").strip()
            for kind in ("context", "profile")])

    def test_view_preserves_originals(self):
        with tempfile.TemporaryDirectory() as tmp:
            desk = Desk(Path(tmp) / "vault")
            example(desk, "zh")
            before = desk.snapshot()
            view = language.display(desk.snapshot(), "en")
            self.assertEqual(before, desk.snapshot())
            self.assertEqual(before[0]["messages"][0]["text"], view[0]["messages"][0]["text"])
            self.assertEqual(view[0]["messages"][0]["items"][0]["name"], "封面参考.png")
            self.assertIn("先看结论", view[0]["messages"][0]["text"])
            self.assertNotEqual(before[0]["messages"][0]["items"][0]["state"],
                                view[0]["messages"][0]["items"][0]["state"])

    def test_english_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            desk = Desk(Path(tmp) / "vault")
            example(desk, "en")
            with zipfile.ZipFile(io.BytesIO(desk.bundle(None, True, "en"))) as z:
                self.assertIn("Wiki/index.md", z.namelist())
                self.assertTrue(any("snippet-" in n for n in z.namelist()))
                self.assertIn(b"monthly report", z.read("0001/conversation.txt"))
                self.assertNotRegex(z.read("Wiki/index.md").decode(), "[一-龥]")
