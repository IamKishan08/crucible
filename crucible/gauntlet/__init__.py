"""The 10-check gauntlet (section 7) with the repair loop (section 8) and certificate.json.

Order per round: cheap mechanical checks -> spec-sufficiency judge -> decoys -> mutation.
Quality-gate failures go to the repair loop (max 3 rounds). When the quality gates pass (or rounds run
out), the official Harbor runs happen once on the final package: nop, oracle x3 (matrix + flakiness)
and 2 mutants cross-checked through Harbor."""

from __future__ import annotations

import json
import time

from .. import harbor_runner, repair
from ..config import Config
from ..llm import LLM
from . import checks, common, decoys, mutation, sufficiency

GATES = ("static", "matrix", "flakiness", "mutation", "decoys", "novelty", "traceability",
         "sufficiency", "diversity", "technique_coverage")
HARD = ("static", "matrix", "flakiness", "novelty")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def quality_round(ctx: common.TaskCtx, llm: LLM) -> dict:
    r: dict = {}
    r["static"] = checks.static(ctx)
    log(f"  static: {'PASS' if r['static']['passed'] else 'FAIL'} "
        f"{[i['check'] for i in r['static']['items'] if not i['ok']]}")
    r["novelty"] = checks.novelty(ctx)
    log(f"  novelty: {'PASS' if r['novelty']['passed'] else 'FAIL'} introduced={r['novelty']['introduced_by_solution']}")
    r["traceability"] = checks.traceability(ctx)
    log(f"  traceability: {r['traceability']['reqs_with_tests']}/{r['traceability']['reqs']} REQs, "
        f"{r['traceability']['test_functions_mapped']}/{r['traceability']['test_functions']} tests mapped")
    r["technique_coverage"] = checks.technique_coverage(ctx)
    log(f"  technique coverage: {r['technique_coverage']['covered_pairs']}/{r['technique_coverage']['labelled_pairs']}"
        f" missing={r['technique_coverage']['missing']}")
    r["sufficiency"] = sufficiency.run(ctx, llm)
    log(f"  sufficiency: {r['sufficiency']['fair']}/{r['sufficiency']['judged']} fair")
    r["decoys"] = decoys.run(ctx, llm)
    log("  decoys: " + ", ".join(f"{d['kind']}->{d['status']}" for d in r["decoys"]["decoys"]))
    r["mutation"] = mutation.run(ctx, llm)
    m = r["mutation"]
    log(f"  mutation: {m['killed']}/{m['evaluated']} killed, {m['equivalent']} equivalent, "
        f"kill rate {m['kill_rate']} (threshold {m['threshold']}), survivors "
        f"{[(s['id'], s['category']) for s in m['survivors']]}")
    return r


def run(cfg: Config, task_id: str, *, harbor: bool = True) -> dict:
    llm = LLM(cfg)
    ctx = common.load_ctx(cfg, task_id)
    max_rounds = int(cfg.thresholds.get("repair_max_rounds", 3))
    rounds, results = [], {}
    pending_verify_problem = None
    for rnd in range(max_rounds + 1):
        if pending_verify_problem:
            summary = {"general": pending_verify_problem}
            results = {}
        else:
            log(f"{task_id}: gauntlet round {rnd}")
            results = quality_round(ctx, llm)
            summary = repair.summarize(results)
        entry = {"round": rnd, "gates": {k: results[k]["passed"] for k in results}, "failures": summary}
        rounds.append(entry)
        hard_fail = [g for g in ("static", "novelty") if results and not results[g]["passed"]]
        if (not summary and not hard_fail) or rnd == max_rounds or hard_fail:
            break
        log(f"{task_id}: repair round {rnd + 1}: {json.dumps(summary)[:600]}")
        decision = repair.blame(ctx, llm, summary)
        log(f"  blame -> {decision['target']}: {decision.get('reason', '')[:200]}")
        outcome = repair.apply(ctx, llm, decision)
        entry["repair"] = {"target": decision["target"], "reason": decision.get("reason"),
                           "feedback": decision.get("feedback"), "outcome": outcome}
        pending_verify_problem = None if outcome["ok"] else outcome["details"]

    quality_ok = bool(results) and all(results[g]["passed"] for g in
                                       ("traceability", "technique_coverage", "sufficiency", "decoys", "mutation"))
    if harbor and results and results["static"]["passed"]:
        results.update(harbor_gates(ctx))
        xc = results.get("mutation_crosscheck") or []
        if results.get("mutation"):
            results["mutation"]["crosscheck_agrees"] = all(x["agree"] for x in xc)
            results["mutation"]["passed"] = results["mutation"]["passed"] and results["mutation"]["crosscheck_agrees"]
    results["diversity"] = checks.diversity(cfg, sorted(p.name for p in (cfg.output_dir / "tasks").iterdir()
                                                       if p.is_dir()))
    results["diversity"]["passed"] = results["diversity"]["distinct_axes"]

    gates = {g: bool(results.get(g, {}).get("passed")) for g in GATES}
    shipped = all(gates.values())
    cert = certificate(ctx, results, rounds, gates, shipped, llm)
    common.dump(ctx.work / "certificate.json", cert)
    common.dump(cfg.reports_dir / "certificates" / f"{task_id}.json", cert)
    common.dump(ctx.gdir / "results.json", results)
    if not shipped:
        failed = [g for g, ok in gates.items() if not ok]
        repair.reject(ctx, {"task_id": task_id, "failed_gates": failed, "rounds": rounds,
                            "backup_seed": _backup(cfg, task_id)})
        log(f"{task_id}: REJECTED (failed gates: {failed}); moved to output/rejected/{task_id}")
    else:
        log(f"{task_id}: SHIPPED - all 10 gates passed")
    return cert


def _backup(cfg: Config, task_id: str) -> str | None:
    for a in cfg.taxonomy["axes"]:
        if a["primary"]["id"] == task_id:
            return a["backup"]["id"]
    return None


def harbor_gates(ctx: common.TaskCtx) -> dict:
    hdir = ctx.gdir / "harbor"
    n = int(ctx.cfg.thresholds.get("flakiness_runs", 3))
    log(f"{ctx.task_id}: harbor nop")
    nop = harbor_runner.run(ctx.task_dir, "nop", hdir, "nop")
    log(f"  nop rewards={nop['rewards']}")
    log(f"{ctx.task_id}: harbor oracle x{n}")
    orc = harbor_runner.run(ctx.task_dir, "oracle", hdir, f"oracle-x{n}", k=n)
    log(f"  oracle rewards={orc['rewards']}")
    xc = []
    if ctx.extra.get("mutants"):
        k = int(ctx.cfg.thresholds.get("mutation_harbor_crosscheck", 2))
        log(f"{ctx.task_id}: harbor cross-check of {k} mutants")
        xc = mutation.crosscheck(ctx, k)
        log(f"  cross-check: {[(x['id'], x['harbor_reward'], x['agree']) for x in xc]}")
    slim = lambda r: {k: r[k] for k in ("agent", "rewards", "exceptions", "command", "job_dir")} | \
        {"grading": [t["grading"] for t in r["trials"]]}  # noqa: E731
    matrix = {"nop": slim(nop), "oracle": slim(orc) | {"rewards": orc["rewards"][:1]},
              "passed": nop["rewards"] == [0.0] and orc["rewards"][:1] == [1.0]}
    flaky = {"oracle_runs": n, "rewards": orc["rewards"],
             "passed": len(orc["rewards"]) == n and all(r == 1.0 for r in orc["rewards"])}
    out = {"matrix": matrix, "flakiness": flaky}
    return out | {"mutation_crosscheck": xc}


def certificate(ctx, results, rounds, gates, shipped, llm) -> dict:
    m = results.get("mutation", {})
    d = results.get("decoys", {})
    tr = results.get("traceability", {})
    tc = results.get("technique_coverage", {})
    su = results.get("sufficiency", {})
    xc = results.get("mutation_crosscheck", [])
    return {
        "task_id": ctx.task_id,
        "axis": ctx.axis["axis"],
        "repo": ctx.cfg.repo["name"],
        "base_tag": ctx.cfg.base_tag,
        "base_commit": ctx.cfg.base_commit,
        "shipped": shipped,
        "gates": gates,
        "hard_gates": list(HARD),
        "static": results.get("static"),
        "matrix": results.get("matrix"),
        "flakiness": results.get("flakiness"),
        "mutation": {k: m.get(k) for k in ("seed", "generated", "evaluated", "sampled", "killed", "survived",
                                           "equivalent", "kill_rate", "kill_rate_formula", "threshold",
                                           "by_operator", "survivors")} | {"harbor_crosscheck": xc} if m else None,
        "decoys": {"all_rejected_right_reason": d.get("all_rejected_right_reason"),
                   "decoys": [{k: x.get(k) for k in ("kind", "breaks", "description", "status", "reward",
                                                      "feature_failed", "failed_reqs")} for x in d.get("decoys", [])]}
        if d else None,
        "novelty": results.get("novelty"),
        "traceability": {k: tr.get(k) for k in ("reqs", "reqs_with_tests", "test_functions",
                                                "test_functions_mapped", "test_cases", "req_coverage",
                                                "test_mapping", "cases_per_req")} if tr else None,
        "sufficiency": {k: su.get(k) for k in ("judged", "fair", "unfair", "unfair_tests")} if su else None,
        "diversity": results.get("diversity"),
        "technique_coverage": {k: tc.get(k) for k in ("coverage", "labelled_pairs", "covered_pairs", "missing",
                                                      "techniques_used", "matrix")} if tc else None,
        "verify": {"fail_to_pass": len(ctx.f2p), "pass_to_pass": len(ctx.p2p)},
        "repair_rounds": [{k: r.get(k) for k in ("round", "gates", "failures", "repair")} for r in rounds],
        "repairs_applied": sum(1 for r in rounds if r.get("repair")),
        "llm_this_run": llm.stats(),
    }
