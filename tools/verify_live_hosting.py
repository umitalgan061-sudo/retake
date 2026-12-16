"""Verify published Retake bytes against the checked-out release; never deploy."""
from __future__ import annotations
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
import sys

ROOT=Path(__file__).resolve().parents[1]
ORIGIN="https://retake06-ua.web.app/"
MAX_BYTES=25*1024*1024
SHELL=("index.html","app.js","styles.css","sw.js","head-studio.html","head-studio.css",
       "src/head-bank.js","src/dense-head-bank.js","src/head-studio.js","src/depth-scan.js",
       "src/depth-studio.js","src/depth-scan-worker.js","src/diagnostics.js","src/quality.js","src/job-delivery.js")

def read_local(root,name):
    path=root/name
    if path.is_symlink() or not path.is_file() or not 1<=path.stat().st_size<=MAX_BYTES:
        raise ValueError("missing or invalid local asset")
    return path.read_bytes()

def release_assets(root):
    root=Path(root)
    paths=list(SHELL)
    for folder,field in (("reference-faces","images"),("head-references","entries"),("head-references/dense","entries")):
        manifest=folder+"/manifest.json"
        rows=json.loads(read_local(root,manifest))[field]
        if not isinstance(rows,list) or not 1<=len(rows)<=128:
            raise ValueError("invalid reference manifest")
        paths.append(manifest)
        for row in rows:
            name=row if field=="images" else row["file"]
            if not isinstance(name,str) or Path(name).name!=name or "/" in name or "\\" in name or Path(name).suffix.lower() not in {".jpg",".jpeg",".png",".webp"}:
                raise ValueError("invalid reference asset path")
            paths.append(folder+"/"+name)
    if len(set(paths))!=len(paths): raise ValueError("duplicate reference paths")
    return {name:hashlib.sha256(read_local(root,name)).hexdigest() for name in paths}

# R51.1: the files above are a sample. A change elsewhere in the publish set
# (firebase.json ignore list, a removed photo, a new src file outside SHELL)
# left them identical, so "Check existing release" skipped the deploy while
# CI was green: R51 removed GPS-tagged photos from the release, yet the old
# release kept serving them. The deploy job now publishes a fingerprint of
# the whole publish set (every path and its SHA-256); a release matches only
# when the live fingerprint equals the checkout's.
RELEASE_MARKER="retake-release.json"

def publish_fingerprint(root=ROOT):
    """{"version","files","publishSet"} of everything Firebase would upload, or None."""
    root=Path(root)
    config=root/"firebase.json"
    if not config.is_file():return None
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    try:
        from hosting_manifest import deploy_set
    finally:
        sys.path.pop(0)
    hosting=json.loads(config.read_text(encoding="utf-8")).get("hosting") or {}
    names=sorted(name for name in deploy_set(root,list(hosting.get("ignore") or [])) if name!=RELEASE_MARKER)
    digest=hashlib.sha256()
    for name in names:
        path=root/name
        if path.is_symlink() or not path.is_file():raise ValueError("unpublishable path in release")
        digest.update(name.encode("utf-8")+b"\0"+hashlib.sha256(path.read_bytes()).hexdigest().encode()+b"\n")
    return {"version":1,"files":len(names),"publishSet":digest.hexdigest()}

def write_marker(root=ROOT):
    marker=publish_fingerprint(root)
    if marker is None:raise ValueError("firebase.json missing")
    (Path(root)/RELEASE_MARKER).write_text(json.dumps(marker,sort_keys=True)+"\n",encoding="utf-8")
    return marker

def fetch_asset(name):
    url=ORIGIN+quote(name,safe="/")+"?verify="+str(time.time_ns())
    with urlopen(Request(url,headers={"Cache-Control":"no-cache","Accept-Encoding":"identity"}),timeout=20) as response:
        final=urlsplit(response.geturl())
        if final.scheme!="https" or final.netloc!="retake06-ua.web.app" or final.path!=urlsplit(url).path:
            raise ValueError("unexpected hosting redirect")
        data=response.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES: raise ValueError("response too large")
        return data

# R38: right after a release the CDN can still serve the previous bytes of
# just-changed files for a few seconds (r38: 2 of 157 files, correct when
# fetched a minute later). Re-check only the mismatches, with backoff.
SETTLE_DELAYS=(5,15,30,60)

def verify(root=ROOT,fetch=fetch_asset,attempts=2,settle_delays=SETTLE_DELAYS,sleep=time.sleep):
    expected=release_assets(root)
    marker=publish_fingerprint(root)
    if marker is not None:
        expected[RELEASE_MARKER]=hashlib.sha256((json.dumps(marker,sort_keys=True)+"\n").encode("utf-8")).hexdigest()
    def check(item):
        name,digest=item
        for _ in range(attempts):
            try:
                if hashlib.sha256(fetch(name)).hexdigest()==digest:return None
            except (OSError,ValueError):pass
        return name
    with ThreadPoolExecutor(max_workers=4) as pool:
        failed=[name for name in pool.map(check,expected.items()) if name is not None]
    for delay in settle_delays:
        if not failed:break
        sleep(delay)
        with ThreadPoolExecutor(max_workers=4) as pool:
            failed=[name for name in pool.map(check,[(name,expected[name]) for name in failed]) if name is not None]
    return {"verified":not failed,"expectedFiles":len(expected),"matchedFiles":len(expected)-len(failed),
            "mismatchCount":len(failed),"failedCategories":sorted({name.split("/")[0] for name in failed}),
            "publishSetChecked":marker is not None,"publishSetFiles":None if marker is None else marker["files"]}

if __name__=="__main__":
    if "--write-marker" in sys.argv[1:]:
        print(json.dumps(write_marker(),indent=2))
        raise SystemExit(0)
    result=verify()
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["verified"] else 1)
