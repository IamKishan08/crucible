#!/usr/bin/env python3
"""Crucible verifier: implements the official Track 1 reward formula.

1. Restore Click's existing tests from the base commit (agents must not edit them).
2. Copy the hidden feature tests into the repo's test tree.
3. Run pytest ONCE over the whole suite, recording every node id's outcome.
4. reward = 0.0 if any pass_to_pass test did not pass,
   else passed(fail_to_pass) / len(fail_to_pass). Missing tests count as failed.
5. Write /logs/verifier/reward.txt (+ details.json for reports).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = Path(os.environ.get("CRUCIBLE_APP", "/app"))
LOGS = Path(os.environ.get("CRUCIBLE_LOGS", "/logs/verifier"))
BASE_COMMIT = (HERE / "base_commit.txt").read_text().strip()


def main() -> float:
    LOGS.mkdir(parents=True, exist_ok=True)
    f2p = json.loads((HERE / "fail_to_pass.json").read_text())
    p2p = json.loads((HERE / "pass_to_pass.json").read_text())

    # 1. existing tests are restored to the pristine base-commit version
    subprocess.run(["git", "-C", str(APP), "checkout", BASE_COMMIT, "--", "tests"],
                   check=False, capture_output=True)
    # 2. hidden feature tests
    for src in sorted((HERE / "feature").glob("test_*.py")):
        shutil.copy(src, APP / "tests" / src.name)

    # 3. one pytest run; outcomes collected by a tiny plugin
    outcomes_path = LOGS / "outcomes.json"
    env = dict(os.environ, PYTHONPATH=str(HERE) + os.pathsep + os.environ.get("PYTHONPATH", ""),
               CRUCIBLE_OUTCOMES=str(outcomes_path), PYTHONDONTWRITEBYTECODE="1")
    cmd = [sys.executable, "-m", "pytest", "tests", "-p", "no:cacheprovider",
           "-p", "crucible_outcomes", "-q", "-rfE", "--tb=short",
           "--junitxml", str(LOGS / "junit.xml")]
    proc = subprocess.run(cmd, cwd=APP, env=env, capture_output=True, text=True)
    (LOGS / "pytest_output.txt").write_text(proc.stdout + "\n" + proc.stderr)

    outcomes: dict[str, str] = {}
    if outcomes_path.exists():
        outcomes = json.loads(outcomes_path.read_text())

    # 4. official reward formula
    p2p_failed = [t for t in p2p if outcomes.get(t) != "passed"]
    f2p_passed = [t for t in f2p if outcomes.get(t) == "passed"]
    if p2p_failed:
        reward = 0.0
    elif not f2p:
        reward = 0.0
    else:
        reward = len(f2p_passed) / len(f2p)

    details = {
        "reward": reward,
        "pytest_exit_code": proc.returncode,
        "fail_to_pass": {t: outcomes.get(t, "missing") for t in f2p},
        "pass_to_pass_failed": {t: outcomes.get(t, "missing") for t in p2p_failed},
        "pass_to_pass_total": len(p2p),
        "pass_to_pass_passed": len(p2p) - len(p2p_failed),
    }
    (LOGS / "details.json").write_text(json.dumps(details, indent=2))
    return reward


if __name__ == "__main__":
    try:
        r = main()
    except Exception as exc:  # never leave the verifier without a reward
        print(f"crucible verifier error: {exc!r}", file=sys.stderr)
        r = 0.0
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "reward.txt").write_text(f"{r}\n")
    print(f"reward={r}")
