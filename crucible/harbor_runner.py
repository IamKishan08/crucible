"""Wrapper around the real `harbor run` CLI (the judges' validation matrix)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import config as C


def harbor_exe() -> str:
    exe = Path(sys.executable).parent / ("harbor.exe" if os.name == "nt" else "harbor")
    return str(exe) if exe.exists() else (shutil.which("harbor") or "harbor")


def run(task_dir: Path, agent: str, out_dir: Path, k: int = 1, extra: list[str] | None = None,
        timeout: int = 3600) -> dict[str, Any]:
    """Run `harbor run -p <task> -a <agent> -k <k> -o <out> --no-delete -y`; return parsed rewards."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    cmd = [harbor_exe(), "run", "-p", str(task_dir), "-a", agent, "-k", str(k), "-o", str(out_dir),
           "--no-delete", "-y", *(extra or [])]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=timeout)
    C.write(out_dir / "harbor_stdout.log", proc.stdout + "\n--- stderr ---\n" + proc.stderr)
    trials = []
    for res in sorted(out_dir.glob("*/*/result.json")):
        r = json.loads(res.read_text(encoding="utf-8"))
        vr = r.get("verifier_result") or {}
        reward = (vr.get("rewards") or {}).get("reward")
        details = C.read_json(res.parent / "verifier" / "details.json", {})
        trials.append({"trial": res.parent.name, "reward": reward,
                       "exception": (r.get("exception_info") or {}).get("exception_type")
                       if r.get("exception_info") else None,
                       "f2p": details.get("fail_to_pass"), "p2p_failed": details.get("pass_to_pass_failed"),
                       "p2p_passed": details.get("pass_to_pass_passed")})
    return {"command": " ".join(["harbor", *cmd[1:]]), "exit_code": proc.returncode,
            "duration_s": round(time.time() - t0, 1), "rewards": [t["reward"] for t in trials],
            "trials": trials}
