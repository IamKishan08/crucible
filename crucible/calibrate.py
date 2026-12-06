"""Difficulty calibration with a blind solver.

Claude Code (headless) receives ONLY instruction.md in a fresh checkout at the base commit (no tests, no
solution), then its patch is graded by the task's own verifier in Docker (network off). This is a cheap,
key-free stand-in for running Harbor agents; we label it honestly as "first-attempt solve rate".
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from rich.console import Console

from . import config as C
from . import docker_utils as D
from . import llm, packager

console = Console()

PROMPT = """You are a software engineer working in the repository in the current directory (pallets/click).
Implement the following task. Edit files under src/click/ only; do not modify existing tests. You may run
`python -m pytest tests -q -x -p no:cacheprovider` (a few tests can fail on this Windows host for environmental
reasons). Reply with a short summary when done.

{instruction}
"""


def solve(task_dir: Path, attempt: int = 1) -> dict[str, Any]:
    instr = (task_dir / "instruction.md").read_text(encoding="utf-8")
    try:
        patch = llm.agent_edit("solver", PROMPT.format(instruction=instr), tag=f"{task_dir.name}:solver:a{attempt}",
                               name=f"{task_dir.name}-solver-{attempt}", diff_paths=["src"])
    except llm.ReplayMiss:
        raise
    except Exception as exc:
        return {"attempt": attempt, "error": repr(exc)[:300], "reward": 0.0}
    feature = next((task_dir / "tests" / "feature").glob("test_*.py"))
    f2p = C.read_json(task_dir / "tests" / "fail_to_pass.json")
    det = D.evaluate(patch, {feature.name: feature.read_text(encoding="utf-8")}, f2p)
    failed = [k.split("::")[-1] for k, v in (det.get("fail_to_pass") or {}).items() if v != "passed"]
    return {"attempt": attempt, "reward": det.get("reward"), "applied": det.get("applied"),
            "p2p_broken": len(det.get("pass_to_pass_failed") or {}), "failed_tests": failed,
            "patch_lines": sum(1 for ln in patch.splitlines() if ln[:1] in "+-" and ln[:3] not in ("+++", "---"))}


def difficulty(mean_reward: float, solved: bool) -> str:
    if solved:
        return "medium" if mean_reward < 1.0 else "easy"
    return "hard" if mean_reward < 0.5 else "medium"


def run(parallel: int = 2, attempts: int = 1) -> dict[str, Any]:
    tasks = sorted(p for p in C.TASKS.iterdir() if (p / "task.toml").exists())
    jobs = [(t, a) for t in tasks for a in range(1, attempts + 1)]
    with ThreadPoolExecutor(max_workers=parallel) as ex:
        results = list(ex.map(lambda j: (j[0].name, solve(*j)), jobs))
    by_task: dict[str, list] = {}
    for tid, r in results:
        by_task.setdefault(tid, []).append(r)
    out = {"method": "blind solver: Claude Code headless (model " + llm.model_for("solver") +
                     "), instruction.md only, graded by the task verifier in Docker", "tasks": {}}
    for tid, rs in by_task.items():
        rewards = [r.get("reward") or 0.0 for r in rs]
        mean = sum(rewards) / len(rewards)
        solved = any(x == 1.0 for x in rewards)
        diff = difficulty(mean, solved)
        out["tasks"][tid] = {"attempts": rs, "mean_reward": round(mean, 3),
                             "pass_rate": round(sum(x == 1.0 for x in rewards) / len(rewards), 3),
                             "difficulty": diff}
        packager.set_difficulty(C.TASKS / tid, diff)
        console.print(f"{tid}: rewards={rewards} difficulty={diff}")
    C.write_json(C.REPORTS / "calibration.json", out)
    return out
