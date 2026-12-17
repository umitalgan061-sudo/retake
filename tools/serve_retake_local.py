"""Serve only the committed Retake web snapshot on loopback, without Firebase.

No repository directory listing, local working files, private vault, API proxy,
uploads or model downloads. Git objects are pinned at startup.
"""
from __future__ import annotations
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import unquote, urlsplit

try:
    from .hosting_manifest import glob_regex, FIREBASE_DEFAULT_IGNORES
except ImportError:
    from hosting_manifest import glob_regex, FIREBASE_DEFAULT_IGNORES

ROOT=Path(__file__).resolve().parents[1]
PORT=4173
MAX_ASSET=32*1024*1024

def git(root,*args):
    return subprocess.run(["git",*args],cwd=root,capture_output=True,check=True,timeout=30).stdout

def snapshot(root):
    commit=git(root,"rev-parse","HEAD").decode().strip()
    if not re.fullmatch(r"[a-f0-9]{40}",commit): raise ValueError("invalid commit")
    def read(name):
        return git(root,"show",commit+":"+name)
    policy=json.loads(read("tools/publish_policy.json"))
    cfg=json.loads(read("firebase.json"))["hosting"]
    if cfg["public"]!=".": raise ValueError("unexpected hosting root")
    allow=[glob_regex(x) for x in policy["hosting_allow"]]
    ignore=[glob_regex(x) for x in (*FIREBASE_DEFAULT_IGNORES,*cfg["ignore"])]
    listed=set()
    for item in policy["image_manifests"]:
        for row in json.loads(read(item["manifest"])).get(item["field"],[]):
            name=row if isinstance(row,str) else row.get("file")
            if isinstance(name,str) and PurePosixPath(name).name==name and "\\" not in name:
                listed.add(item["folder"]+"/"+name)
    files={}
    for row in git(root,"ls-tree","-r","-z",commit).split(b"\0"):
        if not row: continue
        info,path=row.decode("utf-8").split("\t",1)
        mode,kind,oid=info.split()
        if kind!="blob" or mode not in ("100644","100755"): continue
        if not any(p.fullmatch(path) for p in allow) or any(p.fullmatch(path) for p in ignore): continue
        if path.startswith(("reference-faces/","head-references/")) and PurePosixPath(path).suffix.lower() in (".jpg",".jpeg",".png",".webp") and path not in listed: continue
        files[path]=oid
    if not all(k in files for k in ("index.html","app.js","sw.js","src/diagnostics.js")):
        raise ValueError("incomplete snapshot")
    return commit,files

def route(path):
    parsed=urlsplit(path)
    if parsed.scheme or parsed.netloc or parsed.fragment: return None
    value=unquote(parsed.path,errors="strict")
    if value=="/": return "index.html"
    if not value.startswith("/") or "\\" in value or "\0" in value: return None
    parts=value[1:].split("/")
    if any(not x or x in (".","..") or x.startswith(".") for x in parts): return None
    return "/".join(parts)

def request_allowed(headers):
    host=headers.get("Host","").lower()
    if host not in (f"127.0.0.1:{PORT}",f"localhost:{PORT}"): return False
    origin=headers.get("Origin")
    if origin and origin!=f"http://{host}": return False
    return headers.get("Sec-Fetch-Site","") not in ("cross-site","same-site")

class Handler(BaseHTTPRequestHandler):
    server_version="RetakeLocalWeb/1"
    def log_message(self,*args): pass
    def do_GET(self): self.serve(False)
    def do_HEAD(self): self.serve(True)
    def serve(self,head):
        if not request_allowed(self.headers):
            self.send_error(403);return
        try: path=route(self.path)
        except (ValueError,UnicodeError):
            self.send_error(400);return
        oid=self.server.files.get(path)
        if not oid:
            self.send_error(404);return
        try:
            size=int(git(self.server.root,"cat-file","-s",oid))
            if not 0<size<=MAX_ASSET: raise ValueError("asset exceeds limit")
            data=git(self.server.root,"cat-file","blob",oid)
            if len(data)!=size: raise ValueError("asset size mismatch")
        except (ValueError,OSError,subprocess.SubprocessError):
            self.send_error(503);return
        mime="text/javascript" if path.endswith(".js") else "application/manifest+json" if path.endswith(".webmanifest") else mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(size))
        self.send_header("Cache-Control","no-cache")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=()")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("X-Retake-Local-Commit",self.server.commit)
        self.end_headers()
        if not head: self.wfile.write(data)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args(argv)
    commit,files=snapshot(ROOT)
    print(f"Local web snapshot {commit[:12]}: {len(files)} allowlisted committed assets. Firebase not used.",flush=True)
    if args.check: return 0
    with ThreadingHTTPServer(("127.0.0.1",PORT),Handler) as server:
        server.root,server.commit,server.files=ROOT,commit,files
        print("http://127.0.0.1:4173/ (Ctrl+C to stop; engine is separate)",flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
    return 0

if __name__=="__main__":
    raise SystemExit(main())
