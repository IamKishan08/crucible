"""Run the whole factory: for each axis build the chosen seed and put it through the gauntlet.
If the build fails or the gauntlet rejects the task, switch the axis to its backup seed (section 8):
the backup is novelty-checked, recorded in reports/plan.json with the reason, and built the same way."""

from __future__ import annotations

import json
import time
import traceback

from . import gauntlet, planner, repo_map
from .config import Config
from .pipeline import StepFailed, build_task


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _plan(cfg: Config) -> dict:
    return json.loads((cfg.reports_dir / "plan.json").read_text(encoding="utf-8"))


def _save_plan(cfg: Config, plan: dict) -> None:
    (cfg.reports_dir / "plan.json").write_text(json.dumps(plan, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def attempt(cfg: Config, task_id: str) -> tuple[bool, str]:
    try:
        build_task(cfg, task_id, matrix=False)
    except StepFailed as e:
        return False, f"build failed at {e.step}: {'; '.join(e.problems)[:800]}"
    cert = gauntlet.run(cfg, task_id)
    if cert["shipped"]:
        return True, "shipped"
    return False, "gauntlet rejected: " + ", ".join(g for g, ok in cert["gates"].items() if not ok)


def switch_to_backup(cfg: Config, axis_letter: str, reason: str) -> str | None:
    tax = next(a for a in cfg.taxonomy["axes"] if a["axis"] == axis_letter)
    seed = tax["backup"]
    base_idx = repo_map.load_or_build(cfg)
    up = planner.fetch_upstream(cfg)
    r = cfg.repo
    up_idx = repo_map.index_from_sources(up["sources"], up["sha"], r["source_dir"], r["package"])
    check = planner.check_seed(seed, base_idx, up_idx, up["sources"])
    plan = _plan(cfg)
    entry = next(a for a in plan["axes"] if a["axis"] == axis_letter)
    entry["novelty"]["backup"] = check
    entry["fallback"] = {"from": entry["task_id"], "reason": reason}
    if not check["novel"]:
        entry["chosen"] = None
        _save_plan(cfg, plan)
        return None
    entry.update({"chosen": "backup", "task_id": seed["id"], "title": seed["title"], "seed": seed["seed"],
                  "target_files": seed.get("target_files", [])})
    _save_plan(cfg, plan)
    return seed["id"]


def run_all(cfg: Config, axes: list[str] | None = None) -> dict:
    results = {}
    for a in _plan(cfg)["axes"]:
        if axes and a["axis"] not in axes:
            continue
        task_id = a["task_id"]
        log(f"=== axis {a['axis']}: {task_id}")
        try:
            ok, why = attempt(cfg, task_id)
        except Exception as e:  # noqa: BLE001 - record and fall back
            ok, why = False, f"error: {e!r}\n{traceback.format_exc()[-1500:]}"
        results[a["axis"]] = [{"task_id": task_id, "shipped": ok, "detail": why}]
        log(f"=== axis {a['axis']}: {task_id}: {why[:300]}")
        if not ok and a["chosen"] == "primary":
            backup = switch_to_backup(cfg, a["axis"], why[:500])
            if backup:
                log(f"=== axis {a['axis']}: trying backup seed {backup}")
                try:
                    ok, why = attempt(cfg, backup)
                except Exception as e:  # noqa: BLE001
                    ok, why = False, f"error: {e!r}"
                results[a["axis"]].append({"task_id": backup, "shipped": ok, "detail": why})
                log(f"=== axis {a['axis']}: {backup}: {why[:300]}")
    (cfg.reports_dir / "factory_run.json").write_text(json.dumps(results, indent=1, sort_keys=True) + "\n",
                                                      encoding="utf-8")
    return results
