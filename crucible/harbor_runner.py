"""Run the official Harbor validation matrix (G15, G16) and read rewards from Harbor's own output."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


def run(task_dir: Path, agent: str, out_dir: Path, job_name: str, k: int = 1,
        timeout: int = 3600, model: str | None = None, agent_kwargs: dict | None = None,
        extra_args: list[str] | None = None) -> dict:
    """`harbor run -p <task_dir> -a <agent> -k <k> -o <out_dir> --no-delete -y` (plus `-m` and `--ak`
    for model agents). Returns {"rewards": [float|None per trial], "exceptions": [...], "job_dir": str,
    "exit_code": int}."""
    job_dir = out_dir / job_name
    if job_dir.exists():
        shutil.rmtree(job_dir)
    cmd = ["harbor", "run", "-p", str(task_dir), "-a", agent, "-k", str(k), "-o", str(out_dir),
           "--job-name", job_name, "--no-delete", "-y", "-q"]
    if model:
        cmd += ["-m", model]
    for key, value in (agent_kwargs or {}).items():
        cmd += ["--ak", f"{key}={value}"]
    cmd += extra_args or []
    out_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout)
    (out_dir / f"{job_name}.console.txt").write_text(
        " ".join(cmd) + "\n\n" + proc.stdout + proc.stderr, encoding="utf-8")
    rewards, exceptions, trials = [], [], []
    for res in sorted(job_dir.glob("*/result.json")):
        data = json.loads(res.read_text(encoding="utf-8"))
        vr = data.get("verifier_result") or {}
        reward = (vr.get("rewards") or {}).get("reward")
        exc = data.get("exception_info")
        rewards.append(reward)
        if exc:
            exceptions.append({"trial": res.parent.name, "exception": str(exc)[:500]})
        grading = res.parent / "verifier" / "grading.json"
        trials.append({"trial": res.parent.name, "reward": reward,
                       "grading": json.loads(grading.read_text()) if grading.exists() else None,
                       "agent_result": data.get("agent_result")})
    return {"agent": agent, "rewards": rewards, "exceptions": exceptions, "trials": trials,
            "job_dir": str(job_dir), "exit_code": proc.returncode, "command": " ".join(cmd)}
