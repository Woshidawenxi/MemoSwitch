import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from memoswitch import context as c, connect as a


class ConnectTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name) / "vault"
        self.sample = self.root.parent / "batch.json"

    def ingest(self, src, rows, account="alias", me=""):
        c.save(self.sample, rows)
        return c.collect(self.root, src, account, [self.sample], me)

    def report(self, src, account="alias"):
        r = a.preferences(self.root, src, account)
        return json.loads(Path(r["review"]).with_suffix(".json").read_text("utf8"))

    def test_office_ownership(self):
        msgs = [
            dict(msgid=str(i), roomid="scope", text=dict(content=t), **{"from": u})
            for i, (u, t) in enumerate(
                [
                    ("mine", "我喜欢短段落"),
                    ("other", "我喜欢胶片相机"),
                    ("mine", "我喜欢复杂的花纹吗？"),
                    ("mine", "我希望电话是1234567890"),
                    ("mine", "我不喜欢这种方案"),
                ]
            )
        ]
        self.ingest("wecom", {"chatdata": msgs}, me="mine")
        self.assertEqual(
            {g["topic"] for g in self.report("wecom")["groups"]}, {"短段落", "这种方案"}
        )
        self.ingest("wecom", msgs, "unknown")
        self.assertFalse(self.report("wecom", "unknown")["groups"])
        with self.assertRaises(ValueError):
            self.ingest("wecom", {"encrypt_chat_msg": "fiction"})

    def test_file_schemas(self):
        for src in ("meituan", "jd", "taobao"):
            data = {
                "orders": [
                    {
                        "orderId": "a",
                        "status": "已完成",
                        "products": [{"name": "样例", "category": "分类"}],
                    },
                    {
                        "orderId": "b",
                        "status": "退款",
                        "foods": [{"foodName": "样例", "category": "分类"}],
                    },
                ]
            }
            self.assertEqual(self.ingest(src, data)["added"], 2)
            self.assertEqual(self.ingest(src, data)["added"], 0)
            self.assertEqual(len(self.report(src)["groups"]), 2)
        self.ingest(
            "rednote",
            {
                "收藏记录": [
                    {"noteId": "1", "noteCard": {"title": "甲", "tags": ["甲类"]}},
                    {"noteId": "2", "title": "乙 #甲类"},
                ]
            },
        )
        self.assertEqual(self.report("rednote")["groups"][0]["count"], 2)
        self.ingest("bilibili", dict(view_at=4, title="test"))
        self.assertIn("曝光", self.report("bilibili")["groups"][0]["signal"])

    def test_feishu_scope_and_interruption(self):
        with patch.object(
            c,
            "feishu",
            return_value=iter(
                [
                    [
                        dict(
                            sender={"id": "self"},
                            message_id="1",
                            body={"content": '{"text":"我喜欢蓝色"}'},
                        )
                    ]
                ]
            ),
        ):
            a1 = c.collect(self.root, "feishu", "alias", [], me="self", chat="one")
        with patch.object(c, "feishu", side_effect=ValueError("auth")):
            with self.assertRaises(ValueError):
                c.collect(self.root, "feishu", "alias", [], me="self", chat="one")
        self.assertEqual(
            c.context_window(self.root, "feishu", "alias", "one")[
                "previous_observation"
            ],
            a1["observed_until"],
        )
        self.assertIsNone(
            c.context_window(self.root, "feishu", "alias", "two")[
                "previous_observation"
            ]
        )
        self.assertEqual(self.report("feishu")["groups"][0]["topic"], "蓝色")

    def test_dingtalk(self):
        msg = dict(
            messageId="x",
            senderUserId="self",
            createTime=1700000000000,
            text={"content": "我希望先打样"},
        )
        with patch.object(
            a,
            "ding_page",
            side_effect=[
                {"data": {"hasMore": True, "messages": [msg]}},
                {"hasMore": False, "list": [msg]},
            ],
        ):
            r = c.collect(
                self.root,
                "dingtalk",
                "alias",
                [],
                me="self",
                chat="group-id",
                kind="group",
            )
        self.assertEqual(r["added"], 1)
        self.assertEqual(self.report("dingtalk")["groups"][0]["topic"], "先打样")
        with patch.object(
            a, "ding_page", return_value={"hasMore": True, "messages": [msg]}
        ):
            with self.assertRaises(ValueError):
                list(a.ding("id", "user", 0, 1700000001))

    def test_stars(self):
        with patch.object(
            a,
            "request",
            return_value=[
                {
                    "repo": {
                        "id": i,
                        "full_name": "test/" + str(i),
                        "private": i == 1,
                        "language": "Demo",
                    }
                }
                for i in (0, 1)
            ],
        ):
            self.assertEqual(
                c.collect(self.root, "github", "alias", [], live=True)["added"], 1
            )
            self.assertEqual(
                c.collect(self.root, "github", "alias", [], live=True)["added"], 0
            )
        self.assertEqual(self.report("github")["groups"][0]["topic"], "Demo")
        self.assertNotIn(
            "test/1", next((self.root / "originals").iterdir()).read_text("utf8")
        )

    def test_youtube(self):
        x = {"id": "x", "snippet": {"title": "<script>", "channelTitle": "test"}}
        with patch.object(
            a,
            "request",
            side_effect=[{"items": [x], "nextPageToken": "cursor"}, {"items": [x]}],
        ):
            r = c.collect(self.root, "youtube", "alias", [], live=True)
        self.assertEqual(r["added"], 1)
        self.assertEqual(self.report("youtube")["groups"][0]["topic"], "test")
        self.assertIsNone(
            c.context_window(self.root, "youtube", "alias")["previous_observation"]
        )
        with patch.object(
            a, "request", return_value={"items": [], "nextPageToken": "repeat"}
        ):
            with self.assertRaises(ValueError):
                list(a.snapshots("youtube"))

    def test_no_accidental_live(self):
        for source in ["jd", "meituan", "wecom", "rednote", "feishu", "dingtalk"]:
            with self.assertRaises(ValueError):
                c.collect(self.root, source, "alias", [], live=True)

    def test_short_local_lock(self):
        from unittest.mock import Mock
        path = Mock()
        path.read_bytes.side_effect = [PermissionError(), b"sample"]
        with patch.object(c.os, "name", "nt"):
            c.verify_original(path, c.digest(b"sample"))
        self.assertEqual(path.read_bytes.call_count, 2)
