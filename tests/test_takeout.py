import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from memoswitch.cli import main


class TakeoutTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.prefix = "Takeout/My Activity/Gemini Apps/"

    def part(self, filename, members):
        path = self.root / filename
        with ZipFile(path, "w") as archive:
            for name, value in members.items():
                archive.writestr(name, value)
        return str(path)

    def command(self, *args):
        stdout = io.StringIO()
        with patch.object(sys, "argv", ["memoswitch", *map(str, args)]), contextlib.redirect_stdout(stdout):
            main()
        return json.loads(stdout.getvalue())

    def test_offline_multipart_to_archive(self):
        event = {"title": "Prompted Find the notes", "time": "2025-10-09T12:00:00Z",
                 "details": [{"url": "https://gemini.google.com/app/abc"}],
                 "safeHtmlItem": [{"html": "<p>The notes</p><img src='files/notes.png'>"}]}
        orphan = {"title": "Prompted Separate question", "time": "2025-10-09T12:00:01Z"}
        source = self.part("one.zip", {self.prefix + "MyActivity.json": json.dumps([event, orphan]),
                                       "Takeout/My Activity/Search/MyActivity.json": "private search",
                                       "Takeout/Gemini/Gems/gem.json": "private gem"})
        media = self.part("two.zip", {self.prefix + "files/notes.png": b"image contents"})
        out = self.root / "takeout"
        result = self.command("import-takeout", "--source", source, media, "--output", out)
        self.assertEqual((result["activity_records"], result["ungrouped_records"], result["normalized_threads"]), (2, 1, 1))
        records = json.loads((out / "activities.json").read_text("utf8"))
        ref = records[0]["local_references"][0]["matching_files"][0]
        self.assertEqual((out / ref).read_bytes(), b"image contents")
        self.assertEqual(result["scoped_file_paths"], 2)
        self.assertIsNone(result["account_total"])
        self.assertFalse(result["cursor_advanced"])
        work = self.root / "workspace"
        self.command("init", "--workspace", work)
        def ingest():
            return self.command("ingest", "--source", out / "threads.json", "--config", work / "config.json")
        self.assertEqual((ingest()["changed"], ingest()["changed"]), (1, 0))
        threads = json.loads((out / "threads.json").read_text("utf8"))["threads"]
        messages = threads[0]["messages"]
        self.assertEqual([m["text"] for m in messages], ["Find the notes", "The notes"])
        self.assertEqual(len({m["id"] for m in messages}), 2)
        self.assertIsNone(messages[1]["time"])
        self.assertIn("Separate question", (out / "activity.md").read_text("utf8"))
        with self.assertRaises(ValueError):
            self.command("import-takeout", "--source", source, "--output", out)

    def test_html_unattributed_and_unrecognized_records_have_evidence(self):
        source = self.part("html.zip", {
            "Takeout/我的活动/Gemini 应用/我的活动.html":
                "<div class='outer-cell'><div>问题<br>回答 &amp; 更多</div></div>",
            self.prefix + "MyActivity.json": json.dumps({"newLayout": []})})
        out = self.root / "html"
        result = self.command("import-takeout", "--source", source, "--output", out)
        self.assertEqual(result["activity_records"], 1)
        self.assertEqual(result["normalized_threads"], 0)
        self.assertEqual(len(result["gaps"]), 1)
        self.assertIn("问题\n回答 & 更多", (out / "activity.md").read_text("utf8"))
        self.assertEqual(len(list((out / "originals").iterdir())), 2)

    def test_wrong_product_and_invalid_zip_leave_no_partial_output(self):
        gems = self.part("gems.zip", {"Takeout/Gemini/Gems/config.json": "{}"})
        out = self.root / "result"
        with self.assertRaisesRegex(ValueError, "My Activity"):
            self.command("import-takeout", "--source", gems, "--output", out)
        self.assertFalse(out.exists())

