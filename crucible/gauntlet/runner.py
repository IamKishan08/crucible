"""Gauntlet orchestration with automatic repair.

Hard gates (task is rejected if they fail): static checks, upstream novelty, official nop/oracle matrix,
oracle x3 flakiness.
Quality gates (trigger automatic repair of the tests, up to ``max_repair_rounds``): traceability,
spec sufficiency, mutation kill rate, decoy rejection. If a quality gate still fails after repair, the
task ships with the failure reported honestly in the scorecard.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from rich.console import Console

from .. import config as C
from .. import generator as G
from .. import packager
from . import decoys, diversity, matrix, mutation, novelty, spec_check, static_checks, traceability

console = Console()


def _save(tid: str, name: str, data: dict[str, Any]) -> dict[str, Any]:
    C.write_json(C.RUNS / tid / "gauntlet" / f"{name}.json", data)
    return data


def quality_checks(task_dir: Path, d: G.Draft, rnd: int) -> dict[str, dict[str, Any]]:
    tid = task_dir.name
    reqs = [r["id"] for r in d.spec["requirements"]]
    res = {
        "traceability": traceability.run(task_dir, reqs),
        "spec_sufficiency": spec_check.run(task_dir),
        "mutation": mutation.run(task_dir),
        "decoys": decoys.run(task_dir),
    }
    for k, v in res.items():
        v["round"] = rnd
        _save(tid, k, v)
    return res


def repair_feedback(res: dict[str, dict[str, Any]]) -> str:
    parts = []
    t = res["traceability"]
    if not t["passed"]:
        parts.append(f"Requirements with no test: {t['uncovered_requirements']}. Tests not named after a "
                     f"requirement: {t['orphan_tests']}.")
    s = res["spec_sufficiency"]
    if not s["passed"]:
        parts.append("An auditor flagged these assertions as NOT justified by the instruction; remove them or "
                     "rewrite them to check only stated behaviour:\n" +
                     "\n".join(f"- {u['test']}: {u['assertion']}" for u in s["unfair"][:10]))
    m = res["mutation"]
    if not m["passed"]:
        parts.append("Mutation testing: these modified implementations still pass all tests. Add assertions on "
                     "the behaviour the instruction specifies that would detect such mistakes (describe "
                     "behaviour, do not reference implementation details):\n" +
                     "\n".join(f"- [{x['op']}] `{(x.get('old') or '')[:80]}` -> `{x['new'][:80]}`"
                               for x in m["survivors"][:8]))
    dc = res["decoys"]
    passing = [x for x in dc["decoys"] if x.get("valid") and not x["rejected"]]
    if passing:
        parts.append("These plausible-but-wrong implementations scored 1.0 (they must fail at least one test). "
                     "Their diffs:\n" + "\n".join(f"### {x['variant']}\n```diff\n{x['patch'][:3000]}\n```"
                                                  for x in passing))
    return "\n\n".join(parts)


def run_task(task_dir: Path, skip_harbor: bool = False) -> dict[str, Any]:
    tid = task_dir.name
    t0 = time.time()
    d = G.load_state(tid)
    out: dict[str, Any] = {"task": tid, "axis": d.axis if d else "?"}
    st = _save(tid, "static", static_checks.run(task_dir))
    nv = _save(tid, "novelty", novelty.check(tid, d.spec))
    out["static"], out["novelty"] = st, nv

    rounds = []
    max_rounds = C.cfg()["thresholds"]["max_repair_rounds"]
    res = quality_checks(task_dir, d, 0)
    rounds.append(_round_summary(0, res))
    for rnd in range(1, max_rounds + 1):
        if all(v["passed"] for v in res.values()):
            break
        fb = repair_feedback(res)
        console.print(f"[yellow]{tid} repair round {rnd}[/]")
        prev = (d.feature_test, d.f2p, d.test_v)
        G.write_tests(d, fb)
        ok = False
        for _ in range(3):
            ok, problem = G.check_tests(d)
            if ok:
                break
            if G.repair_tests(d, problem) == "solution_wrong":
                break
        if not ok:
            d.feature_test, d.f2p, d.test_v = prev  # keep the last verified test version
            d.log("repair", round=rnd, ok=False, reason="repaired tests did not verify; reverted")
            rounds.append({"round": rnd, "applied": False})
            G.save_state(d)
            break
        d.log("repair", round=rnd, ok=True)
        G.save_state(d)
        packager.package(d)
        res = quality_checks(task_dir, d, rnd)
        rounds.append(_round_summary(rnd, res))
    out.update(res)
    out["repair_rounds"] = rounds
    _save(tid, "repair_history", {"rounds": rounds, "history": d.history})

    if not skip_harbor:
        mx = _save(tid, "matrix", matrix.run_matrix(task_dir))
        out["matrix"] = mx
        out["mutation_harbor_crosscheck"] = _save(tid, "mutation_harbor_crosscheck",
                                                  harbor_crosscheck(task_dir, res["mutation"]))
    hard = st["passed"] and nv["passed"] and (skip_harbor or out["matrix"]["passed"])
    out["hard_gates_passed"] = hard
    out["quality_gates_passed"] = all(v["passed"] for v in res.values())
    out["shipped"] = hard
    out["duration_s"] = round(time.time() - t0, 1)
    _save(tid, "summary", {k: v for k, v in out.items() if k in (
        "task", "axis", "hard_gates_passed", "quality_gates_passed", "shipped", "duration_s")})
    return out


def harbor_crosscheck(task_dir: Path, mut: dict[str, Any], n: int = 2) -> dict[str, Any]:
    """Confirm direct-docker mutant verdicts through Harbor itself: a temp task copy whose solution is
    solution+mutant must score < 1.0 under the official oracle run."""
    import shutil

    from .. import harbor_runner as H

    killed = [m for m in mut.get("mutants", []) if m["status"] == "killed"][:n]
    rows = []
    for m in killed:
        tmp = C.RUNS / task_dir.name / "mutant_tasks" / m["id"] / task_dir.name
        if tmp.parent.exists():
            shutil.rmtree(tmp.parent)
        shutil.copytree(task_dir, tmp)
        try:
            C.write(tmp / "solution" / "solution.patch", mutation.mutant_patch(task_dir, m))
            r = H.run(tmp, "oracle", C.RUNS / task_dir.name / "harbor" / f"mutant_{m['id']}", 1)
            rows.append({"mutant": m["id"], "op": m["op"], "harbor_rewards": r["rewards"],
                         "agrees": bool(r["rewards"]) and all((x or 0) < 1.0 for x in r["rewards"])})
        except Exception as exc:
            rows.append({"mutant": m["id"], "error": repr(exc)[:300], "agrees": False})
        finally:
            shutil.rmtree(tmp.parent, ignore_errors=True)
    return {"check": "mutation_harbor_crosscheck", "rows": rows, "passed": all(r["agrees"] for r in rows)}


def _round_summary(rnd: int, res: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {"round": rnd, "traceability": res["traceability"]["passed"],
            "unfair": res["spec_sufficiency"]["unfair_count"], "kill_rate": res["mutation"]["kill_rate"],
            "decoys_rejected": f"{res['decoys']['rejected']}/{res['decoys']['valid']}",
            "all_passed": all(v["passed"] for v in res.values())}


def run_all(task: str | None = None, skip_harbor: bool = False, parallel: int = 2) -> dict[str, Any]:
    tasks = [C.TASKS / task] if task else sorted(p for p in C.TASKS.iterdir() if (p / "task.toml").exists())
    with ThreadPoolExecutor(max_workers=parallel) as ex:
        results = list(ex.map(lambda t: run_task(t, skip_harbor), tasks))
    all_tasks = sorted(p for p in C.TASKS.iterdir() if (p / "task.toml").exists())
    div = diversity.run(all_tasks)
    C.write_json(C.RUNS / "diversity.json", div)
    gj = C.read_json(C.REPORTS / "gauntlet.json", {"tasks": {}}) or {"tasks": {}}
    for r in results:
        gj["tasks"][r["task"]] = r
    gj["diversity"] = div
    gj["base_commit"] = C.base_commit()
    gj["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    C.write_json(C.REPORTS / "gauntlet.json", gj)
    for r in results:
        console.print(f"[bold]{r['task']}[/] shipped={r['shipped']} quality={r['quality_gates_passed']}")
    return gj


def aggregate() -> dict[str, Any]:
    """Rebuild reports/gauntlet.json from output/runs/<task>/gauntlet/*.json without re-running checks."""
    all_tasks = sorted(p for p in C.TASKS.iterdir() if (p / "task.toml").exists())
    gj: dict[str, Any] = {"tasks": {}}
    for t in all_tasks:
        gdir = C.RUNS / t.name / "gauntlet"
        r: dict[str, Any] = {"task": t.name}
        for f in gdir.glob("*.json"):
            r[f.stem] = C.read_json(f)
        summ = r.pop("summary", {}) or {}
        r.update({k: summ.get(k) for k in ("axis", "hard_gates_passed", "quality_gates_passed", "shipped",
                                           "duration_s")})
        r["repair_rounds"] = (r.pop("repair_history", {}) or {}).get("rounds", [])
        gj["tasks"][t.name] = r
    div = diversity.run(all_tasks)
    C.write_json(C.RUNS / "diversity.json", div)
    gj["diversity"] = div
    gj["base_commit"] = C.base_commit()
    gj["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    C.write_json(C.REPORTS / "gauntlet.json", gj)
    return gj
