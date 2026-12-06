"""Official validation matrix via real `harbor run`: nop must be 0.0, oracle must be 1.0 (and stable x3)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from rich.console import Console

from .. import config as C
from .. import harbor_runner as H

console = Console()


def run_matrix(task_dir: Path, flaky_repeats: int | None = None) -> dict[str, Any]:
    tid = task_dir.name
    base = C.RUNS / tid / "harbor"
    reps = flaky_repeats if flaky_repeats is not None else C.cfg()["thresholds"]["flakiness_repeats"]
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_nop = ex.submit(H.run, task_dir, "nop", base / "nop", 1)
        f_orc = ex.submit(H.run, task_dir, "oracle", base / "oracle", 1)
        nop, orc = f_nop.result(), f_orc.result()
    flaky = H.run(task_dir, "oracle", base / "oracle_x3", reps) if reps else {"rewards": []}
    res = {
        "check": "matrix",
        "nop": {"command": nop["command"], "rewards": nop["rewards"], "duration_s": nop["duration_s"]},
        "oracle": {"command": orc["command"], "rewards": orc["rewards"], "duration_s": orc["duration_s"]},
        "oracle_repeats": {"command": flaky.get("command"), "rewards": flaky["rewards"],
                           "duration_s": flaky.get("duration_s")},
    }
    res["nop_ok"] = nop["rewards"] == [0.0]
    res["oracle_ok"] = orc["rewards"] == [1.0]
    res["flaky_ok"] = len(flaky["rewards"]) == reps and all(r == 1.0 for r in flaky["rewards"])
    res["passed"] = res["nop_ok"] and res["oracle_ok"] and res["flaky_ok"]
    console.print(f"[bold]{tid}[/] nop={nop['rewards']} oracle={orc['rewards']} oracle_x{reps}={flaky['rewards']}")
    return res


def validate_all(task: str | None = None) -> bool:
    tasks = [C.TASKS / task] if task else sorted(p for p in C.TASKS.iterdir() if (p / "task.toml").exists())
    ok = True
    rows = []
    for t in tasks:
        r = run_matrix(t, flaky_repeats=0)
        rows.append({"task": t.name, "nop": r["nop"]["rewards"], "oracle": r["oracle"]["rewards"],
                     "ok": r["nop_ok"] and r["oracle_ok"]})
        ok &= r["nop_ok"] and r["oracle_ok"]
    C.write_json(C.RUNS / "validate_summary.json", rows)
    for row in rows:
        console.print(row)
    return ok
