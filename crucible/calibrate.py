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


def solver_models() -> list[str]:
    return C.cfg().get("calibration_models") or [llm.model_for("solver")]


def solve(task_dir: Path, attempt: int = 1, model: str | None = None) -> dict[str, Any]:
    instr = (task_dir / "instruction.md").read_text(encoding="utf-8")
    model = model or solver_models()[0]
    suffix = "" if model == solver_models()[0] else "-" + model.split("-")[1]
    try:
        patch = llm.agent_edit("solver", PROMPT.format(instruction=instr),
                               tag=f"{task_dir.name}:solver{suffix}:a{attempt}", model=model,
                               name=f"{task_dir.name}-solver{suffix}-{attempt}", diff_paths=["src"])
    except llm.ReplayMiss:
        raise
    except Exception as exc:
        return {"attempt": attempt, "error": repr(exc)[:300], "reward": 0.0}
    feature = next((task_dir / "tests" / "feature").glob("test_*.py"))
    f2p = C.read_json(task_dir / "tests" / "fail_to_pass.json")
    det = D.evaluate(patch, {feature.name: feature.read_text(encoding="utf-8")}, f2p)
    failed = [k.split("::")[-1] for k, v in (det.get("fail_to_pass") or {}).items() if v != "passed"]
    return {"model": model, "attempt": attempt, "reward": det.get("reward"), "applied": det.get("applied"),
            "p2p_broken": len(det.get("pass_to_pass_failed") or {}), "failed_tests": failed,
            "patch_lines": sum(1 for ln in patch.splitlines() if ln[:1] in "+-" and ln[:3] not in ("+++", "---"))}


def difficulty(solved_by: dict[str, bool]) -> str:
    """easy: every solver model fully solves it; medium: only some; hard: none."""
    n = sum(solved_by.values())
    return "easy" if n == len(solved_by) else ("hard" if n == 0 else "medium")


def run(parallel: int = 2, attempts: int = 1) -> dict[str, Any]:
    tasks = sorted(p for p in C.TASKS.iterdir() if (p / "task.toml").exists())
    jobs = [(t, a, m) for m in solver_models() for t in tasks for a in range(1, attempts + 1)]
    with ThreadPoolExecutor(max_workers=parallel) as ex:
        results = list(ex.map(lambda j: (j[0].name, solve(*j)), jobs))
    by_task: dict[str, list] = {}
    for tid, r in results:
        by_task.setdefault(tid, []).append(r)
    out = {"method": "blind solver: Claude Code headless (models " + ", ".join(solver_models()) +
                     "), instruction.md only, 1 attempt each, graded by the task's own verifier in Docker",
           "models": solver_models(), "tasks": {}}
    for tid, rs in by_task.items():
        rewards = [r.get("reward") or 0.0 for r in rs]
        mean = sum(rewards) / len(rewards)
        per_model = {m: [r.get("reward") or 0.0 for r in rs if r.get("model") == m] for m in solver_models()}
        solved_by = {m: any(x == 1.0 for x in v) for m, v in per_model.items()}
        diff = difficulty(solved_by)
        out["tasks"][tid] = {"attempts": rs, "mean_reward": round(mean, 3),
                             "reward_by_model": {m: (v[0] if v else None) for m, v in per_model.items()},
                             "pass_rate": round(sum(x == 1.0 for x in rewards) / len(rewards), 3),
                             "difficulty": diff}
        packager.set_difficulty(C.TASKS / tid, diff)
        console.print(f"{tid}: rewards={rewards} difficulty={diff}")
    C.write_json(C.REPORTS / "calibration.json", out)
    return out
