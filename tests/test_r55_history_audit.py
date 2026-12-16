import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_publish_guard import jpeg
from tools import history_location_audit as audit
from tools import publish_guard as guard


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   cwd=root, check=True, capture_output=True)


class HistoryAuditTest(unittest.TestCase):
    def test_finds_location_left_in_history_without_changing_the_repo(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            git(root, "init", "-q")
            located = jpeg(gps=True)
            (root / "faces").mkdir()
            (root / "faces" / "a.jpeg").write_bytes(located)
            (root / "faces" / "b.jpeg").write_bytes(jpeg(gps=False, size=(20, 12)))
            git(root, "add", "-A")
            git(root, "commit", "-q", "-m", "with location")
            # Same cleanup as R51: the current file no longer carries GPS.
            (root / "faces" / "a.jpeg").write_bytes(guard.strip_jpeg_location(located))
            git(root, "commit", "-q", "-am", "strip location")
            head_before = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                                         text=True, check=True).stdout
            result = audit.audit(root)
            self.assertEqual(result["image_blobs"], 3)
            self.assertEqual(result["located_blobs"], 1)
            self.assertEqual(result["located_in_head"], 0)
            item = result["items"][0]
            self.assertEqual(item["paths"], ["faces/a.jpeg"])
            self.assertFalse(item["in_head"])
            self.assertTrue(item["path_in_head"])
            head_after = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                                        text=True, check=True).stdout
            self.assertEqual(head_before, head_after)
            status = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True,
                                    text=True, check=True).stdout
            self.assertEqual(status, "")

    def test_plan_is_text_only(self):
        self.assertIn("YALNIZ METİN", audit.PLAN)
        source = Path(audit.__file__).read_text(encoding="utf-8")
        for command in ("filter-repo\"", "\"push\"", "\"commit\"", "\"reset\"", "\"rm\""):
            self.assertNotIn(command, source)


if __name__ == "__main__":
    unittest.main()
