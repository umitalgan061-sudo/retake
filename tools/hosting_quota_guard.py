"""Read-only Hosting deploy budget report and repeated quota failure guard.
No Firebase mutations, no credentials or historical log contents are emitted.
A previous confirmed storage quota failure blocks automatic retries until an
explicit workflow_dispatch or a successful deployment clears the history.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

MARKER = "RETAKE_HOSTING_STORAGE_QUOTA_BLOCKED"
WORKFLOW = "retake-verified-hosting.yml"

def quota_failure(log):
    text = str(log).lower()
    return MARKER.lower() in text or (
        "429" in text and "exceeded the hosting storage quota" in text)

def history_status(runs, current, get_jobs, get_log):
    """Newest actual deployment first; skip stale/skipped/unrelated runs."""
    for run in runs:
        rid = run.get("id")
        if rid == current or run.get("status") != "completed" or run.get("conclusion") not in ("failure", "success"):
            continue
        for job in get_jobs(rid):
            if job.get("name") != "publish":
                continue
            steps = {s.get("name"):s.get("conclusion") for s in job.get("steps",[])}
            deploy = steps.get("Deploy only Retake Hosting")
            guard = steps.get("Check previous Hosting storage quota block")
            if deploy == "success":
                return "clear", rid
            if deploy == "failure" or guard == "failure":
                if quota_failure(get_log(rid)):
                    return "blocked", rid
    return "unknown", None

def publish_budget(root):
    from hosting_manifest import deploy_set
    cfg=json.loads((root/"firebase.json").read_text(encoding="utf-8"))
    hosting=cfg["hosting"]
    if hosting["public"]!=".": raise ValueError("unexpected public directory")
    names=deploy_set(root,hosting.get("ignore",[]))
    totals={}
    for name in names:
        file=root/name
        if file.is_symlink() or not file.is_file(): raise ValueError("unexpected publish asset")
        group=name.split("/",1)[0] if "/" in name else "web-root"
        totals[group]=totals.get(group,0)+file.stat().st_size
    return {"files":len(names),"raw_bytes":sum(totals.values()),"groups":totals}

def gh_json(*args):
    result=subprocess.run(["gh","api",*map(str,args)],capture_output=True,text=True,timeout=30,check=True)
    return json.loads(result.stdout)

def main():
    root=Path(__file__).resolve().parent.parent
    print("Publish-set raw bytes (not Firebase project usage): "+json.dumps(publish_budget(root),sort_keys=True))
    if os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch":
        print("Explicit manual retry; existing green-main checks remain in force.")
        return 0
    try:
        repo=os.environ["GITHUB_REPOSITORY"]
        current=int(os.environ["GITHUB_RUN_ID"])
        runs=gh_json(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?branch=main&per_page=20")["workflow_runs"]
        def jobs(rid):
            return gh_json(f"repos/{repo}/actions/runs/{rid}/jobs?per_page=100")["jobs"]
        def log(rid):
            result=subprocess.run(["gh","run","view",str(rid),"--repo",repo,"--log-failed"],
                                  capture_output=True,text=True,timeout=45,check=True)
            return result.stdout
        status,rid=history_status(runs,current,jobs,log)
    except (OSError,ValueError,KeyError,subprocess.SubprocessError):
        print("::warning::Hosting quota history could not be read; automatic deployment refused. Use verified manual dispatch after inspection.")
        return 1
    if status=="blocked":
        print(f"::error::{MARKER}: prior run {rid}; inspect storage and authorize a verified manual dispatch. No automatic retry or deletion.")
        return 1
    print("No confirmed outstanding quota block in recent history; actual project storage is not measured.")
    return 0

if __name__=="__main__":
    sys.exit(main())
