import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from memoswitch import douyin as d, context
from scripts.check_release_privacy import check


def page(items, more=False, **args):
    return json.dumps(dict(data=dict(HasMore=more, Items=items, **args))).encode()


class ActivityTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "vault"
        self.a = dict(
            ItemId="sample",
            Desc="Fictional exhibit #demo #demo <script>alert(1)</script>",
            Author=dict(Nickname="sample curator"),
            Statistics=dict(DiggCount=0),
            CoverUrl="https://example.invalid/cover?sig=test",
            CreateTime=1,
        )
        self.t = 1800000000000000

    def run_live(self, *pages, **kwargs):
        seq = iter(pages)
        return d.sync(
            self.root,
            "example",
            live=True,
            fetch=lambda *args: next(seq),
            now=kwargs.pop("now", self.t),
            **kwargs,
        )

    def test_favorites(self):
        first = self.run_live(
            page([self.a, None], True, NextExtra="after"), page([self.a]), total=10
        )
        self.assertEqual(
            [
                first[k]
                for k in (
                    "pages",
                    "scanned",
                    "usable",
                    "missing",
                    "added",
                    "account_gap",
                )
            ],
            [2, 3, 2, 1, 1, 9],
        )
        lib = Path(first["library"])
        self.assertNotIn("sig=test", lib.read_text("utf8"))
        self.assertNotIn("<script>alert", lib.read_text("utf8"))
        r = json.loads(lib.with_name("records.json").read_text("utf8"))[0]
        self.assertIsNone(r["time"])
        self.assertEqual(r["tags"], ["demo"])
        self.assertEqual(r["metrics"], {"likes": 0})
        next_run = self.run_live(
            page([self.a, dict(self.a, ItemId="new")]), now=self.t + 3_000_000
        )
        self.assertEqual(next_run["previous"], first["end"])
        self.assertEqual(next_run["from_us"], self.t - 1000000)
        self.assertEqual(next_run["added"], 1)
        self.assertEqual(next_run["known"], 2)
        context.inspect_store(self.root)
        self.assertIsNone(d.sync(self.root, "other", plan=True)["previous"])

    def test_failure_does_not_advance(self):
        start = self.run_live(page([]))
        for broken in (
            b"{}",
            b'{"err_no":1}',
            page([], True),
            page([], True, NextExtra="stuck"),
        ):
            with self.assertRaises(ValueError):
                self.run_live(
                    page([self.a], True, NextExtra="stuck"), broken, now=self.t + 1
                )
            self.assertEqual(
                d.sync(self.root, "example", plan=True)["previous"], start["end"]
            )
        self.assertEqual(self.run_live(page([self.a]), now=self.t + 2)["added"], 1)

    def test_offline(self):
        self.run_live(page([self.a]))
        path = self.root.parent / "sample.json"
        path.write_bytes(page([self.a]))
        for add in [1, 0]:
            out = d.sync(self.root, "example", "likes", files=[path])
            self.assertEqual(out["added"], add)
            self.assertIsNone(out["cursor"])
        self.assertTrue(d.sync(self.root, "example", "likes", plan=True)["last_import"])
        with self.assertRaises(ValueError):
            d.sync(self.root, "example", "likes", live=True)

    def test_private_and_cover(self):
        (self.root.parent / ".git").mkdir()
        with self.assertRaises(ValueError):
            self.run_live(page([]))
        with self.assertRaises(ValueError):
            d.download("https://example.invalid/untrusted")

    def test_cover_failure_and_retry(self):
        with patch.object(d, "download", side_effect=OSError()):
            self.assertEqual(
                self.run_live(page([self.a]), covers=True)["missing_covers"], 1
            )
        with patch.object(d, "download", return_value=b"synthetic image bytes"):
            self.assertEqual(
                self.run_live(page([self.a]), covers=True, now=self.t + 1)[
                    "missing_covers"
                ],
                0,
            )

    def test_offline_observation(self):
        p = self.root.parent / "input.json"
        p.write_text('[{"action":"view","item":"sample"}]')
        out = context.collect(self.root, "douyin", "example", [p])
        self.assertEqual(
            context.context_window(self.root, "douyin", "example")[
                "previous_observation"
            ],
            out["observed_until"],
        )
        self.assertIsNone(
            context.context_window(self.root, "douyin", "other")["previous_observation"]
        )
        p.write_text("[]")
        context.collect(self.root, "douyin", "example", [p])
        self.assertEqual(
            context.context_window(self.root, "douyin", "example")[
                "previous_observation"
            ],
            out["observed_until"],
        )

    def test_unexpected_files(self):
        self.root.mkdir()
        for x in ("private.html", "context.db", "photo.jpg", "sample.jsonl"):
            (self.root / x).write_text("fake")
        self.assertGreaterEqual(len(check(self.root, [])["findings"]), 4)
