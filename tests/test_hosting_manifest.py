"""R35: a Hosting deploy may publish only git-tracked files."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import hosting_manifest as manifest

ROOT = Path(__file__).resolve().parent.parent


class GlobTest(unittest.TestCase):
    def test_firebase_style_globs(self):
        patterns = [manifest.glob_regex(item) for item in ("**/.*", "tools/**", "*.md", "private-assets/**", "**/*.npy")]
        self.assertTrue(manifest.ignored(".git/config", patterns))
        self.assertTrue(manifest.ignored("src/.cache/x.js", patterns))
        self.assertTrue(manifest.ignored("tools/a/b.py", patterns))
        self.assertTrue(manifest.ignored("README.md", patterns))
        self.assertTrue(manifest.ignored("private-assets/me.jpg", patterns))
        self.assertTrue(manifest.ignored("reference-faces/emb.npy", patterns))
        self.assertFalse(manifest.ignored("docs-extra/README.txt", patterns))
        self.assertFalse(manifest.ignored("src/app.js", patterns))
        # "*.md" is a root-level glob; a nested file needs "**/*.md".
        self.assertFalse(manifest.ignored("head-references/README.md", [manifest.glob_regex("*.md")]))


class ManifestTest(unittest.TestCase):
    def repo(self, directory):
        root = Path(directory)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        (root / "firebase.json").write_text(json.dumps({"hosting": {"public": ".", "ignore": [
            "firebase.json", "**/.*", "tools/**", "private-assets/**"]}}))
        (root / "index.html").write_text("<!doctype html>")
        (root / "reference-faces").mkdir()
        (root / "reference-faces" / "approved.jpeg").write_bytes(b"approved")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        return root

    def test_clean_checkout_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.repo(directory)
            (root / "tools").mkdir()
            (root / "tools" / "local.py").write_text("x")
            (root / "private-assets").mkdir()
            (root / "private-assets" / "face.jpg").write_bytes(b"private")
            self.assertEqual(manifest.untracked_publishable(root), [])
            self.assertEqual(manifest.main(["--root", str(root)]), 0)

    def test_untracked_local_photo_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.repo(directory)
            (root / "reference-faces" / "local-private.jpg").write_bytes(b"private")
            (root / "output").mkdir()
            (root / "output" / "result.png").write_bytes(b"result")
            self.assertEqual(manifest.untracked_publishable(root),
                             ["output/result.png", "reference-faces/local-private.jpg"])
            self.assertEqual(manifest.main(["--root", str(root)]), 1)

    def test_repository_hosting_config_publishes_only_tracked_files_and_ignores_private_folders(self):
        config = json.loads((ROOT / "firebase.json").read_text(encoding="utf-8"))
        ignore = config["hosting"]["ignore"]
        for pattern in ("private-assets/**", "**/*.npy", "**/*.npz", "**/__pycache__/**", "**/*.onnx", "**/*.safetensors"):
            self.assertIn(pattern, ignore)
        self.assertNotIn("reference-faces/*.jpeg", ignore, "approved tracked reference photos stay public")


if __name__ == "__main__":
    unittest.main()
