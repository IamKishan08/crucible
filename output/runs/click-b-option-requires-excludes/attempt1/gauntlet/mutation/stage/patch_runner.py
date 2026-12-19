"""Evaluate many candidate source trees inside ONE task-environment container (network off).

/work/manifest.json:
  {"mode": "fast" | "full" | "probe",
   "candidates": [{"id": "m001", "patch": "solution.patch", "files": {"src/click/core.py": "m001/core.py"}}]}

For each candidate: reset /app to the base commit, apply `patch` (optional), copy `files` over
(optional), add the feature tests, then
  fast : run the feature tests; only if all of them pass, run the whole suite
  full : run the whole suite
  probe: run /work/probe.py (differential harness) and save its stdout
Results land in /work/out/<id>.*.json. Outcomes are recorded by the crucible_report pytest plugin."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

W = Path("/work")
APP = Path("/app")
OUT = W / "out"
OUT.mkdir(exist_ok=True)
manifest = json.loads((W / "manifest.json").read_text())
mode = manifest["mode"]
FEATURES = sorted((W / "feature").glob("test_*.py")) if (W / "feature").exists() else []


def git(*args):
    return subprocess.run(["git", *args], cwd=APP, capture_output=True, text=True)


def pytest(label, paths, timeout):
    env = dict(os.environ, CRUCIBLE_OUTCOMES=str(OUT / f"{label}.json"),
               CRUCIBLE_DETAILS=str(OUT / f"{label}.details.json"), PYTHONPATH="/work")
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", "-p", "crucible_report", "-p", "no:cacheprovider",
                            "--continue-on-collection-errors", "-q", *paths], cwd=APP, env=env, capture_output=True, text=True, timeout=timeout)
        (OUT / f"{label}.log").write_text(p.stdout[-20000:] + p.stderr[-5000:])
        return p.returncode
    except subprocess.TimeoutExpired:
        return "timeout"


def outcomes(label):
    p = OUT / f"{label}.json"
    return json.loads(p.read_text()) if p.exists() else {}


for cand in manifest["candidates"]:
    cid = cand["id"]
    rec = {"id": cid}
    git("checkout", "-q", "--", ".")
    git("clean", "-fdq")
    if cand.get("patch"):
        p = git("apply", "--whitespace=nowarn", str(W / cand["patch"]))
        if p.returncode != 0:
            rec["apply_error"] = p.stderr[-2000:]
            (OUT / f"{cid}.result.json").write_text(json.dumps(rec))
            print(cid, "apply failed", flush=True)
            continue
    for rel, src in cand.get("files", {}).items():
        shutil.copy(W / src, APP / rel)
    for f in FEATURES:
        shutil.copy(f, APP / "tests" / f.name)
    feats = [f"tests/{f.name}" for f in FEATURES]

    if mode == "probe":
        try:
            p = subprocess.run([sys.executable, str(W / "probe.py")], cwd="/tmp", capture_output=True,
                               text=True, timeout=600)
            (OUT / f"{cid}.probe.json").write_text(p.stdout)
            rec["probe_exit"] = p.returncode
            rec["probe_stderr"] = p.stderr[-2000:]
        except subprocess.TimeoutExpired:
            rec["probe_exit"] = "timeout"
    elif mode == "fast":
        rec["feature_exit"] = pytest(f"{cid}.feature", feats, manifest.get("feature_timeout", 240))
        feat = outcomes(f"{cid}.feature")
        rec["feature_all_passed"] = bool(feat) and all(v == "passed" for v in feat.values())
        if rec["feature_all_passed"] and rec["feature_exit"] != "timeout":
            rec["full_exit"] = pytest(f"{cid}.full", ["tests"], manifest.get("full_timeout", 1200))
    else:
        rec["full_exit"] = pytest(f"{cid}.full", ["tests"], manifest.get("full_timeout", 1200))
    (OUT / f"{cid}.result.json").write_text(json.dumps(rec))
    print(cid, {k: v for k, v in rec.items() if k != "probe_stderr"}, flush=True)
