import json
import tempfile
import unittest
from pathlib import Path

from memoswitch.adapters import codex_rollout


class CodexHistoryTests(unittest.TestCase):
    def test_unphased_public_output_and_private_channels(self):
        text = "original code\n" * 4000
        events = [{"type": "turn_context", "payload": {"turn_id": "t1"}}]
        for channel in ("analysis", "final"):
            events.append({
                "type": "response_item", "timestamp": "2026-01-01T00:00:00Z",
                "payload": {"type": "message", "role": "assistant", "channel": channel,
                            "content": [{"type": "output_text", "text": text}]},
            })
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "demo.jsonl"
            source.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
            messages = codex_rollout(source)[0]["messages"]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["text"], text)
        self.assertEqual(messages[0]["turn_id"], "t1")
