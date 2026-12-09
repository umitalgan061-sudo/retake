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
        # R37: like glob v10, "**/.*" excludes the .git entry, NOT its contents.
        self.assertTrue(manifest.ignored(".git", patterns))
        self.assertFalse(manifest.ignored(".git/config", patterns))
        self.assertFalse(manifest.folder_fully_ignored(".git", patterns))
        self.assertTrue(manifest.folder_fully_ignored("tools", patterns))
        with_dirs = patterns + [manifest.glob_regex("**/.*/**")]
        self.assertTrue(manifest.ignored(".git/objects/ab/cdef", with_dirs))
        self.assertTrue(manifest.ignored("src/.cache/x.js", with_dirs))
        self.assertTrue(manifest.folder_fully_ignored(".git", with_dirs))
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
            "firebase.json", "**/.*", "**/.*/**", "tools/**", "private-assets/**"]}}))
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

    def test_r37_git_folder_published_by_a_dotfile_only_rule_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.repo(directory)
            config = json.loads((root / "firebase.json").read_text())
            config["hosting"]["ignore"] = ["firebase.json", "**/.*", "tools/**", "private-assets/**"]
            (root / "firebase.json").write_text(json.dumps(config))
            subprocess.run(["git", "add", "firebase.json"], cwd=root, check=True)
            extra = manifest.untracked_publishable(root)
            self.assertTrue(extra and all(path.startswith(".git/") for path in extra))
            self.assertIn(".git/HEAD", extra)
            self.assertEqual(manifest.main(["--root", str(root)]), 1)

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
        for pattern in ("**/.*/**", ".git/**", "private-assets/**", "**/*.npy", "**/*.npz", "**/__pycache__/**", "**/*.onnx", "**/*.safetensors"):
            self.assertIn(pattern, ignore)
        self.assertNotIn("reference-faces/*.jpeg", ignore, "approved tracked reference photos stay public")


if __name__ == "__main__":
    unittest.main()
