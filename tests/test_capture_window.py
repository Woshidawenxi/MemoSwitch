import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
from memoswitch.capture_window import begin, candidates, sync
from memoswitch.capture import pages_to_threads
from memoswitch.recover import Desk

A, B, C = ("2025-03-0%dT00:00:00+00:00" % i for i in (1, 2, 3))


class CodexIntervals(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "private"

    def batch(self, key, date, partial=False):
        page = dict(thread=dict(kind="chatgpt", id=key, createdAt=A, updatedAt=date),
                    turns=[dict(id="turn", items=[dict(id="question", type="userMessage",
                        timestamp=A, text="sample"), dict(id="reply", type="agentMessage",
                        timestamp=date, text="sample reply", truncated=partial)])])
        path = self.root / (key + ".zip")
        with ZipFile(path, "w") as z:
            z.writestr("threads.json", json.dumps(pages_to_threads([page])))
        return path

    def test_next_interval_includes_old_thread_new_reply(self):
        plan = candidates(begin(self.root, B), [[dict(id="one", updatedAt=A)]])
        self.assertIsNone(plan["window"]["start"])
        self.assertEqual(sync(self.root, plan, [self.batch("one", A)], True)["cursor"], B)
        interval = begin(self.root, C)
        self.assertEqual(interval["start"], B)
        plan = candidates(interval, [[dict(id="one", createdAt=A, updatedAt=C),
            dict(id="old", updatedAt=A),dict(id="unknown", createdAt=A),
            dict(id="future",updatedAt="2025-03-04T00:00:00Z")],
            dict(threads=[dict(id="one",updatedAt=C),dict(id="edge",updatedAt=B)])])
        self.assertEqual({r["id"] for r in plan["threads"]},{"one","unknown","edge"})
        self.assertEqual(plan["unknown_time"], ["unknown"])
        self.assertEqual(plan["deferred"],1)
        files=[self.batch("one",C),self.batch("unknown",A),self.batch("edge",B)]
        self.assertEqual(sync(self.root,plan,files[:1])["cursor"],B)
        with self.assertRaises(ValueError):
            sync(self.root,plan,files[:1],True)
        self.assertEqual(begin(self.root)["start"],B)
        self.assertEqual(sync(self.root,plan,files,True)["cursor"],C)
        self.assertEqual(len(Desk(self.root).snapshot()),3)
        with self.assertRaises(ValueError):
            sync(self.root,plan,files,True)

    def test_reject_incomplete_or_wrong_workspace(self):
        plan = candidates(begin(self.root, B), [[dict(id="one",updatedAt=B)]])
        for key, date, partial in [("other",B,False),("one",C,False),("one",B,True),("one",A,False)]:
            with self.assertRaises(ValueError):
                sync(self.root,plan,[self.batch(key,date,partial)],True)
        with self.assertRaises(ValueError):
            sync(self.root.parent/"another",plan,[self.batch("one",B)],True)
        self.assertIsNone(begin(self.root)["start"])

    def test_empty_needs_confirmation(self):
        plan=candidates(begin(self.root,B),[[]])
        self.assertIsNone(sync(self.root,plan,[])["cursor"])
        self.assertEqual(sync(self.root,plan,[],True)["cursor"],B)
        self.assertEqual(begin(self.root)["start"],B)

    def test_incomplete_listing(self):
        with self.assertRaises(ValueError):
            candidates(begin(self.root,B),[dict(threads=[],page=dict(hasMore=True))])
        self.assertIsNone(begin(self.root)["start"])

    def test_cli_package_after_options(self):
        import contextlib
        import io
        from unittest.mock import patch
        from memoswitch.capture import main
        plan=candidates(begin(self.root,B),[[dict(id="one",updatedAt=B)]])
        batch=self.batch("one",B)
        target=self.root/"order.json"
        target.write_text(json.dumps(plan))
        args=["capture","sync","--workspace",str(self.root),"--plan",str(target),str(batch),"--complete-window"]
        with patch("sys.argv",args), contextlib.redirect_stdout(io.StringIO()):
            main()
        self.assertEqual(begin(self.root)["start"],B)
