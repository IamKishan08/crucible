"""`make cleanroom` (G23): prove the factory is repeatable from a fresh clone, with no API key.

1. `git clone` this repository into .work/cleanroom/crucible (committed files only).
2. Delete everything the factory generates there (output/, reports/); keep the LLM cache.
3. Run `crucible plan` and `crucible all` with REPLAY=1 and every *_API_KEY removed from the environment.
4. Compare every file of each regenerated task package with the committed one (sha256).
5. Count live LLM calls in the clone's llm_calls.jsonl (must be 0).
6. Run the official Harbor matrix (nop 0.0, oracle 1.0) on the regenerated packages.

Evidence: output/runs/cleanroom/{cleanroom.json, plan.log, all.log, matrix/}.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import gitutil, harbor_runner
from .config import Config


def _log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] cleanroom: {msg}", flush=True)


def _hashes(d: Path) -> dict[str, str]:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(d.rglob("*")) if p.is_file()}


def _run(cmd: list[str], cwd: Path, env: dict, log_path: Path) -> int:
    _log(" ".join(cmd) + f"  (log: {log_path.name})")
    with log_path.open("w", encoding="utf-8") as f:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace")
        for line in p.stdout:
            f.write(line)
            sys.stdout.write(line)
        return p.wait()


def run(cfg: Config) -> dict:
    root = cfg.root
    evidence = root / "output" / "runs" / "cleanroom"
    work = root / ".work" / "cleanroom"
    clone = work / "crucible"
    head = gitutil.git(root, "rev-parse", "HEAD").strip()
    dirty = [l for l in gitutil.git(root, "status", "--porcelain").splitlines() if l.strip()]
    if dirty:
        _log(f"note: {len(dirty)} uncommitted change(s) in the working tree; the clean room uses commit {head[:12]}")

    if work.exists():
        shutil.rmtree(work)
    if evidence.exists():
        shutil.rmtree(evidence)
    work.mkdir(parents=True)
    evidence.mkdir(parents=True)
    started = time.time()

    _log(f"fresh clone of {head[:12]} into {clone.relative_to(root).as_posix()}")
    subprocess.run(["git", "clone", "-q", str(root), str(clone)], check=True)
    for gen in ("output", "reports"):
        shutil.rmtree(clone / gen, ignore_errors=True)

    repo = cfg.repo_path
    repo_head = gitutil.head(repo)
    if repo_head != cfg.base_commit:
        raise SystemExit(f"{repo} is at {repo_head}, expected {cfg.base_commit}: run `make setup` first")

    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    env.update(REPLAY="1", PYTHONPATH=str(clone), CRUCIBLE_REPO=str(repo))
    env.pop("CRUCIBLE_SANDBOX", None)
    py = sys.executable
    rc_plan = _run([py, "-m", "crucible", "plan"], clone, env, evidence / "plan.log")
    rc_all = _run([py, "-m", "crucible", "all"], clone, env, evidence / "all.log") if rc_plan == 0 else None

    # byte-for-byte comparison with the committed packages
    idx = json.loads((root / "output" / "tasks" / "INDEX.json").read_text(encoding="utf-8"))
    tasks = {}
    for t in idx["tasks"]:
        tid = t["task_id"]
        mine, theirs = root / "output" / "tasks" / tid, clone / "output" / "tasks" / tid
        a, b = _hashes(mine), (_hashes(theirs) if theirs.exists() else {})
        diffs = sorted(p for p in set(a) | set(b) if a.get(p) != b.get(p))
        tasks[tid] = {"axis": t.get("axis"), "regenerated": theirs.exists(), "files": len(a),
                      "identical": theirs.exists() and not diffs, "differences": diffs[:50]}
        _log(f"{tid}: {'byte-identical' if tasks[tid]['identical'] else f'{len(diffs)} file(s) differ'} ({len(a)} files)")

    calls = [json.loads(l) for l in (clone / "output" / "runs" / "llm_calls.jsonl").read_text(encoding="utf-8").splitlines()
             if l.strip()] if (clone / "output" / "runs" / "llm_calls.jsonl").exists() else []
    live = sum(1 for c in calls if c.get("live"))
    _log(f"LLM calls: {live} live, {len(calls) - live} served from the replay cache")

    # the official matrix on the regenerated packages
    for tid, row in tasks.items():
        if not row["regenerated"]:
            row.update(nop=None, oracle=None, matrix_pass=False)
            continue
        for agent in ("nop", "oracle"):
            res = harbor_runner.run(clone / "output" / "tasks" / tid, agent, evidence / "matrix" / tid, agent)
            row[agent] = (res["rewards"] or [None])[0]
        row["matrix_pass"] = row["nop"] == 0.0 and row["oracle"] == 1.0
        _log(f"{tid}: nop={row['nop']} oracle={row['oracle']} {'PASS' if row['matrix_pass'] else 'FAIL'}")

    n = len(tasks)
    result = {
        "commit": head,
        "uncommitted_changes_ignored": len(dirty),
        "base_commit": cfg.base_commit,
        "replay": True,
        "api_keys_in_env": sorted(k for k in env if k.endswith("_API_KEY")),
        "exit_codes": {"plan": rc_plan, "all": rc_all},
        "llm": {"live_calls": live, "cached_calls": len(calls) - live},
        "tasks": tasks,
        "byte_identical": f"{sum(r['identical'] for r in tasks.values())}/{n}",
        "matrix": f"{sum(r['matrix_pass'] for r in tasks.values())}/{n}",
        "minutes": round((time.time() - started) / 60, 1),
    }
    result["passed"] = (live == 0 and all(r["identical"] and r["matrix_pass"] for r in tasks.values()))
    (evidence / "cleanroom.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    _log(f"byte-identical {result['byte_identical']} · matrix {result['matrix']} · live LLM calls {live} · "
         f"{'PASS' if result['passed'] else 'FAIL'} ({result['minutes']} min) -> output/runs/cleanroom/cleanroom.json")
    return result
