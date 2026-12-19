"""R144: the verified auto-update waits when the repository drive is nearly
full, so a fetch/checkout/restart is never left half-installed. Nothing is
changed or deleted; the check simply tries again later."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import retake_auto_update as auto
from tools import retake_doctor as doctor
from tests.test_auto_update import FakeRepo, github

MB = 1024 * 1024


class UpdateLowDiskTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / "state.json"

    def check_disk(self, free_mb, remote=None):
        repo = FakeRepo(self.root, **({"remote": remote} if remote else {}))
        updates = []
        result = auto.check_once(self.root, git=auto.Git(self.root, repo.run), fetch=github(),
                                 update=lambda *args: updates.append(args) or 0, sleep=lambda _s: None,
                                 clock=lambda: 1000.0, state_file=self.state,
                                 disk_usage=lambda path: SimpleNamespace(free=free_mb * MB))
        return result, updates

    def test_low_disk_waits_without_running_the_update_script(self):
        result, updates = self.check_disk(300)
        self.assertEqual(result["result"], "low-disk")
        self.assertEqual(result["free_mb"], 300)
        self.assertEqual(updates, [])
        state = json.loads(self.state.read_text())
        self.assertEqual(state["last_result"], "low-disk")
        self.assertNotIn("bad", state)  # never blamed on the commit

    def test_enough_disk_and_up_to_date_are_unchanged(self):
        result, _ = self.check_disk(300, remote="a" * 40)
        self.assertEqual(result["result"], "up-to-date")
        result, updates = self.check_disk(50_000)
        self.assertNotEqual(result["result"], "low-disk")

    def test_unreadable_disk_does_not_block(self):
        def broken(path):
            raise OSError("no drive")
        self.assertIsNone(auto.disk_free_mb(Path("."), broken))

    def test_every_layer_has_a_label_for_the_decision(self):
        self.assertIn("low-disk", auto.DECISIONS)
        self.assertIn("low-disk", doctor.AUTO_UPDATE_TEXT)
        self.assertEqual(set(auto.DECISIONS) - set(doctor.AUTO_UPDATE_TEXT), set())
        status = Path(auto.__file__).parents[1] / "src" / "engine-status.js"
        self.assertIn('"low-disk": "diskte yer az, güncelleme bekletildi"', status.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
