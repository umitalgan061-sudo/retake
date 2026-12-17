import unittest
import tempfile
import subprocess
from pathlib import Path
import json
from tools import serve_retake_local as web

class LocalWebTest(unittest.TestCase):
    def test_routes_and_rebinding(self):
        self.assertEqual(web.route("/"),"index.html")
        self.assertEqual(web.route("/src/core.js?v=1"),"src/core.js")
        for path in ("/.git/config","/%2e%2e/secret","/src%5csecret","//evil/a","/src//a"):
            self.assertIsNone(web.route(path))
        self.assertTrue(web.request_allowed({"Host":"127.0.0.1:4173"}))
        for h in ({"Host":"evil.example"},{"Host":"127.0.0.1:4173","Origin":"https://evil.example"},
                  {"Host":"127.0.0.1:4173","Sec-Fetch-Site":"cross-site"}):
            self.assertFalse(web.request_allowed(h))
    def test_snapshot_never_serves_worktree_or_unlisted_assets(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def write(name,data):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data,encoding="utf-8")
            def git(*args): return subprocess.run(["git",*args],cwd=root,capture_output=True,check=True).stdout
            git("init");git("config","user.name","Fixture");git("config","user.email","fixture@example.invalid")
            write("tools/publish_policy.json",json.dumps({"hosting_allow":["index.html","app.js","sw.js","src/*.js","reference-faces/*.jpeg","reference-faces/manifest.json"],
                "image_manifests":[{"folder":"reference-faces","manifest":"reference-faces/manifest.json","field":"images"}]}))
            write("firebase.json",json.dumps({"hosting":{"public":".","ignore":["**/.*"]}}))
            for name in ("index.html","app.js","sw.js","src/diagnostics.js","reference-faces/listed.jpeg","reference-faces/unlisted.jpeg","secret.txt"): write(name,"committed fixture")
            write("reference-faces/manifest.json",json.dumps({"images":["listed.jpeg"]}))
            git("add",".");git("commit","-m","fixture")
            write("index.html","private worktree edit");write("src/untracked.js","secret")
            commit,files=web.snapshot(root)
            self.assertIn("reference-faces/listed.jpeg",files)
            for name in ("reference-faces/unlisted.jpeg","secret.txt","src/untracked.js","tools/publish_policy.json"):
                self.assertNotIn(name,files)
            self.assertEqual(web.git(root,"cat-file","blob",files["index.html"]),b"committed fixture")
