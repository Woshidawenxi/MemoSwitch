import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from memoswitch._vendor import archive_incremental
from memoswitch.cli import handoff


class CloudTrialTests(unittest.TestCase):
    def test_recovery_page_language(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / "recovery.html"
            for language, title in (("en", "Conversation recovery"), ("zh-CN", "对话补回")):
                handoff(root, output, language)
                page = output.read_text(encoding="utf8")
                self.assertIn(f'lang="{language}"', page)
                self.assertIn(title, page)

    def test_transient_windows_sharing_violation_keeps_the_original_bytes(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "snapshot"
            real_replace = os.replace
            error = PermissionError("temporary sharing violation")
            error.winerror = 32
            attempts = []

            def replace(tmp, target):
                attempts.append(tmp)
                if len(attempts) == 1:
                    raise error
                return real_replace(tmp, target)

            with patch.object(archive_incremental.os, "replace", side_effect=replace):
                archive_incremental.atomic(path, b"original input")
            self.assertEqual(attempts[0], attempts[1])
            self.assertEqual(path.read_bytes(), b"original input")

