import unittest, tempfile, json, zipfile, sqlite3
from pathlib import Path
from unittest.mock import patch
from memoswitch import context as c


class Context(unittest.TestCase):
    def test_public_only(self):
        self.add(
            [dict(role="system", text="private-test"), dict(role="user", text="公开原文")],
            "pi",
        )
        original = next((self.root / "originals").iterdir()).read_text("utf8")
        self.assertNotIn("private-test", original)
        self.assertIn("公开原文", original)

    def test_error_receipt(self):
        with self.assertRaises(ValueError):
            self.add("invalid")
        r = json.loads(next((self.root / "receipts").iterdir()).read_text("utf8"))
        self.assertFalse(r["complete_input"])


    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name) / "in.json"
        self.root = self.p.parent / "vault"

    def add(self, x, src="chatbot", account="a", me=""):
        c.save(self.p, x)
        return c.collect(self.root, src, account, [self.p], me)


    def test_original(self):
        self.add([dict(role="user", text="原文\n保留")])
        self.assertEqual(
            next((self.root / "originals").iterdir()).read_bytes(), self.p.read_bytes()
        )

    def test_accounts(self):
        rows = [dict(role="user", text="原文")]
        self.assertEqual([self.add(rows, account=a)["added"] for a in "aab"], [1, 0, 1])

    def test_agent(self):
        for src in ["pi", "openclaw", "claude-code"]:
            self.assertEqual(
                self.add(
                    [
                        dict(
                            type="message",
                            message=dict(
                                role="user", content=[dict(type="text", text="hello")]
                            ),
                        )
                    ],
                    src,
                )["added"],
                1,
            )

    def test_exclude(self):
        self.assertEqual(
            self.add(
                [
                    dict(role="system", text="a"),
                    dict(role="assistant", channel="analysis", text="b"),
                ]
            )["added"],
            0,
        )

    def test_chatgpt(self):
        self.add(
            [
                {
                    "id": "c",
                    "mapping": {
                        "n": {
                            "message": {
                                "author": {"role": "user"},
                                "content": {"parts": ["Hello"]},
                            }
                        }
                    },
                }
            ],
            "chatgpt",
        )
        self.assertEqual(next(c.jobs(self.root))["records"][0]["text"], "Hello")

    def test_chat_zip(self):
        self.p = self.p.with_suffix(".zip")
        with zipfile.ZipFile(self.p, "w") as z:
            z.writestr(
                "conversations.json",
                c.dump(
                    [{"uuid": "a", "chat_messages": [dict(sender="human", text="hi")]}]
                ),
            )
        self.assertEqual(c.collect(self.root, "claude", "a", [self.p])["added"], 1)

    def test_office(self):
        for src in ("wecom", "feishu", "dingtalk"):
            self.add(
                [
                    {"sender": {"id": u}, "body": {"content": '{"text":"a"}'}}
                    for u in ("me", "peer")
                ],
                src,
                me="me",
            )
        for j in c.jobs(self.root):
            self.assertEqual([r["role"] for r in j["records"]], ["user", "other"])

    def test_social(self):
        self.p = self.p.with_suffix(".csv")
        for src in c.GROUPS["行为"].split():
            self.assertEqual(self.add("时间,动作,对象\n2026,不感兴趣,足球", src)["added"], 1)
        self.assertTrue(
            all(j["records"][0]["role"] == "event" for j in c.jobs(self.root))
        )

    def test_partial(self):
        self.assertIn("gap", self.add([dict(unknown="?")])["files"][0])

    def test_split(self):
        self.add([dict(role="user", text="甲" * 513)])
        self.assertEqual(
            [len(j["records"][0]["text"]) for j in c.jobs(self.root, 256)],
            [256, 256, 1],
        )






    def test_feishu_paging(self):
        with patch.dict("os.environ", MEMOSWITCH_FEISHU_TOKEN="test"), patch(
            "urllib.request.build_opener"
        ) as op:
            import io

            op.return_value.open.side_effect = [
                io.BytesIO(
                    c.dump(
                        dict(code=0, data=dict(items=[], has_more=b, page_token="abc"))
                    ).encode()
                )
                for b in (True, False)
            ]
            self.assertEqual(len(list(c.feishu("test"))), 2)


    def test_inventory(self):
        self.p.with_suffix(".jsonl").write_text("{}")
        self.p.write_text("{}")
        self.assertEqual(len(c.discover("pi", [self.p.parent])), 1)

    def test_modified(self):
        self.add([dict(role="user", text="你好")])
        next((self.root / "originals").iterdir()).write_bytes(b"bad")
        self.assertRaises(ValueError, c.inspect_store, self.root)

    def test_events(self):
        self.add({"观看记录": [{"作品名称": "木工"}], "不感兴趣": [{"作品名称": "木工"}]}, "douyin")
        c.inspect_store(self.root)
        a = json.loads((self.root / "signals.json").read_text("utf8"))
        self.assertEqual(len(a), 1)
        self.assertFalse(a[0]["confirmed"])
        self.assertEqual(len(a[0]["actions"]), 2)

    def test_orders(self):
        self.assertEqual(
            self.add(
                [{"products": [dict(name="a"), dict(name="b")], "status": "退款"}], "jd"
            )["added"],
            2,
        )

    def test_bili(self):
        self.assertEqual(
            self.add({"data": {"list": [dict(view_at=1, title="a")]}}, "bilibili")[
                "added"
            ],
            1,
        )

    def test_deepseek(self):
        self.add(
            [
                dict(
                    mapping={
                        "1": dict(
                            message=dict(
                                author="user",
                                fragments=[
                                    dict(type="REQUEST", content="问题"),
                                    dict(type="THINK", content="hidden"),
                                ],
                            )
                        )
                    }
                )
            ],
            "deepseek",
        )
        self.assertEqual(next(c.jobs(self.root))["records"][0]["text"], "问题")



