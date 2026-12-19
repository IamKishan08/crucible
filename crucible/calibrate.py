"""Calibration (section 9): blind solvers attempt each shipped task once through Harbor's built-in
claude-code agent and the task's own verifier, in Docker.

A solver sees exactly what an evaluated agent sees: instruction.md and the repo at the base commit
(Harbor keeps tests/ and solution/ out of the agent container). Web search is disabled and each attempt
has a hard USD cap. One attempt per solver is indicative, not statistical.

Results go to output/runs/<task>/calibration/ and reports/calibration.json. A task already calibrated is
skipped (so REPLAY and reruns cost nothing); pass force=True to redo it."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from . import harbor_runner
from .config import Config


def _label(results: dict) -> str | None:
    """easy: some blind solver fully solved it; hard: none did; None: no solver produced a reward (crashes)."""
    if all(r.get("reward") is None for r in results.values()):
        return None
    return "easy" if any(r.get("reward") == 1.0 for r in results.values()) else "hard"


def _summary(res: dict) -> dict:
    t = (res.get("trials") or [{}])[0]
    ar = t.get("agent_result") or {}
    g = t.get("grading") or {}
    return {
        "reward": (res.get("rewards") or [None])[0],
        "feature_passed": g.get("feature_passed"), "feature_total": g.get("feature_total"),
        "regression_failed": len(g["regression_failed"]) if isinstance(g.get("regression_failed"), list) else None,
        "cost_usd": ar.get("cost_usd"), "input_tokens": ar.get("n_input_tokens"),
        "output_tokens": ar.get("n_output_tokens"), "cache_tokens": ar.get("n_cache_tokens"),
        "exceptions": res.get("exceptions"), "job_dir": res.get("job_dir"), "command": res.get("command"),
    }


def run(cfg: Config, task_ids: list[str] | None = None, force: bool = False) -> dict:
    c = cfg.raw["calibration"]
    report_path = cfg.reports_dir / "calibration.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {"tasks": {}}
    tasks = task_ids or sorted(p.name for p in (cfg.output_dir / "tasks").iterdir() if p.is_dir())
    jobs = []
    for tid in tasks:
        done = report["tasks"].get(tid, {}).get("solvers", {})
        for role in c["solvers"]:
            # a null reward means the environment crashed (G17): that is not a result, so retry it
            if force or role not in done or done[role].get("reward") is None:
                jobs.append((tid, role))

    def one(job):
        tid, role = job
        model = cfg.raw["models"][role]
        kwargs = {"max_budget_usd": c["max_budget_usd"][role], "max_turns": c["max_turns"]}
        if c.get("disable_web_search"):
            kwargs["disable_web_search"] = "true"
        res = harbor_runner.run(cfg.output_dir / "tasks" / tid, c["agent"], cfg.runs_dir / tid / "calibration",
                                f"{role}-{model}", model=f"anthropic/{model}", agent_kwargs=kwargs, timeout=5400,
                                extra_args=["--agent-setup-timeout-multiplier",
                                            str(c.get("agent_setup_timeout_multiplier", 1))])
        return tid, role, model, res

    with ThreadPoolExecutor(max_workers=int(c.get("concurrency", 3))) as pool:
        for tid, role, model, res in pool.map(one, jobs):
            entry = report["tasks"].setdefault(tid, {"solvers": {}})
            prev = entry["solvers"].get(role)
            entry["solvers"][role] = {"model": model, **_summary(res)}
            if prev and prev.get("reward") is None:  # keep the crashed attempt on record
                entry["solvers"][role]["earlier_crashes"] = prev.get("earlier_crashes", 0) + 1
            print(f"  {tid} {role} ({model}): reward={entry['solvers'][role]['reward']}", flush=True)
            entry["difficulty"] = _label(entry["solvers"])
            report_path.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    report["note"] = ("One attempt per solver through Harbor's claude-code agent, graded by the task's own "
                      "verifier. Indicative, not statistical. easy = at least one blind solver scored 1.0.")
    report["settings"] = {k: c[k] for k in ("agent", "solvers", "max_budget_usd", "max_turns", "disable_web_search")}
    report["settings"]["models"] = {r: cfg.raw["models"][r] for r in c["solvers"]}
    report_path.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return report
