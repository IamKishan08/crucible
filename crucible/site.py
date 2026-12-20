"""`make site`: build site/ (index.html, assets/, data.js) from the pipeline's own outputs.

Every number on the page comes from data.js, and data.js only from files the pipeline wrote:
reports/plan.json, output/runs/<task>/{certificate,spec,summary,demo}.json, output/rejected/*/reason.json,
output/runs/llm_calls.jsonl, reports/pipeline_changes.json and (when present) calibration/guidelines.
The page is static and offline: no fetch, no server, no CDN; it opens with a double-click."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .config import Config
from .gauntlet import checks

SRC = Path(__file__).parent / "site_src"
ROLES = [  # information isolation (section 4); the static check audits the cached prompts against this
    {"role": "spec_writer", "name": "Spec writer", "writes": "instruction.md and the hidden spec", "sees": "repo map, relevant source, the one-line seed"},
    {"role": "engineer", "name": "Engineer", "writes": "the reference solution", "sees": "instruction.md and the repo"},
    {"role": "examiner", "name": "Test writer", "writes": "the hidden tests", "sees": "instruction.md and public API signatures"},
    {"role": "decoy_writer", "name": "Decoy writer", "writes": "3 plausible wrong solutions", "sees": "instruction.md and the original source"},
    {"role": "sufficiency_judge", "name": "Fairness judge", "writes": "a verdict per test", "sees": "instruction.md and the tests"},
    {"role": "survivor_judge", "name": "Survivor judge", "writes": "a category per surviving bug", "sees": "instruction.md, the bug diff, probe results"},
    {"role": "repair_blame", "name": "Repair blame", "writes": "which step to redo, and why", "sees": "instruction.md and the failure summary"},
    {"role": "solver_1", "name": "Blind solver 1", "writes": "an attempt at the task", "sees": "exactly what an evaluated agent sees"},
    {"role": "solver_2", "name": "Blind solver 2", "writes": "an attempt at the task", "sees": "exactly what an evaluated agent sees"},
]
GATE_ORDER = ["static", "matrix", "flakiness", "novelty", "mutation", "decoys", "traceability", "sufficiency",
              "diversity", "technique_coverage"]


def _j(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _t(p: Path, limit: int = 200_000) -> str | None:
    return p.read_text(encoding="utf-8")[:limit] if p.exists() else None


def _rel(cfg: Config, p: Path) -> str:
    return p.relative_to(cfg.root).as_posix()


def _plain(problem: str) -> str:
    """One plain-language line for a technical problem string."""
    p = problem.lower()
    if "already pass without the feature" in p or "already passes without the feature" in p:
        return "Some tests passed on plain click, so they proved nothing about the feature."
    if "fail with the solution" in p or "fails with the reference solution" in p:
        return "A test disagreed with the reference solution."
    if "behaviour change went undetected" in p:
        return "A small planted bug slipped past the tests."
    if "wrong implementation passed every test" in p:
        return "A deliberately wrong solution passed every test."
    if "kill rate" in p:
        return "Too many planted bugs survived the tests."
    if "judged" in p:
        return "A test was judged unfair to the requirements."
    return problem[:160]


def _rounds(rounds: list[dict]) -> list[dict]:
    out = []
    for r in rounds or []:
        rep = r.get("repair") or {}
        out.append({
            "round": r.get("round"),
            "gates": r.get("gates", {}),
            "problems": [{"req": req, "text": t, "plain": _plain(t)} for req, items in sorted(r.get("failures", {}).items())
                         for t in items],
            "target": rep.get("target"), "reason": rep.get("reason"), "feedback": rep.get("feedback"),
            "outcome": rep.get("outcome"),
        })
    return out


def _task_files(cfg: Config, task_id: str) -> dict:
    work, pkg = cfg.runs_dir / task_id, cfg.output_dir / "tasks" / task_id
    tests = {}
    for d in (pkg / "tests", work / "feature"):
        if d.exists():
            for f in sorted(d.glob("test_crucible_*.py")):
                tests.setdefault(f.name, _t(f))
    return {"instruction": _t(pkg / "instruction.md") or _t(work / "instruction.md"),
            "patch": _t(work / "solution.patch"), "tests": tests}


def _attempt(cfg: Config, task_id: str, title: str, seed: str, role: str) -> dict:
    work = cfg.runs_dir / task_id
    cert, summary = _j(work / "certificate.json"), _j(work / "summary.json")
    rejected = _j(cfg.output_dir / "rejected" / task_id / "reason.json")
    a = {"task_id": task_id, "title": title, "seed": seed, "role": role, "verify_repairs": [], "rounds": [],
         "evidence": []}
    if summary:
        a["verify_repairs"] = [{"round": v["round"], "target": v["target"], "reason": v.get("reason", ""),
                                "plain": sorted({_plain(p) for p in v["problems"]})}
                               for v in summary.get("verify_repairs", [])]
        a["verify"] = summary.get("verify")
        a["evidence"].append(_rel(cfg, work / "summary.json"))
    if cert and cert.get("shipped") and (cfg.output_dir / "tasks" / task_id).exists():
        a["outcome"], a["rounds"] = "shipped", _rounds(cert.get("repair_rounds"))
        a["headline"] = "Shipped: all 10 checks passed"
        a["evidence"].append(_rel(cfg, work / "certificate.json"))
    elif rejected:
        a["outcome"], a["rounds"] = "rejected", _rounds(rejected.get("rounds"))
        a["headline"] = f"Rejected after {max(len(a['rounds']) - 1, 0)} repair rounds"
        last = a["rounds"][-1]["problems"] if a["rounds"] else []
        a["why"] = sorted({p["plain"] for p in last}) or ["The last repair did not pass the build check."]
        a["evidence"].append(_rel(cfg, cfg.output_dir / "rejected" / task_id / "reason.json"))
    elif summary and summary.get("verify") and not summary["verify"].get("ok"):
        a["outcome"] = "build_failed"
        a["headline"] = "Failed the Docker build check"
        a["why"] = sorted({_plain(p) for p in summary["verify"].get("problems", [])})
        a["detail"] = summary["verify"].get("problems", [])
    elif work.exists():
        a["outcome"], a["headline"] = "in_progress", "Being built right now"
    else:
        a["outcome"], a["headline"] = "not_run", "Not attempted"
    return a


def _task_detail(cfg: Config, task_id: str) -> dict:
    work = cfg.runs_dir / task_id
    cert, spec = _j(work / "certificate.json"), _j(work / "spec.json")
    mu, dec, tc, tr = cert["mutation"], cert["decoys"], cert["technique_coverage"], cert["traceability"]
    reqs = [{"id": r["id"], "title": r["title"], "techniques": r.get("techniques", []),
             "cases": tr["cases_per_req"].get(r["id"], 0)} for r in spec["reqs"]]
    return {
        "task_id": task_id, "axis": cert["axis"],
        "verify": cert["verify"],
        "matrix": {"nop": cert["matrix"]["nop"]["rewards"], "oracle": cert["flakiness"]["rewards"]},
        "gates": [{"name": g, "ok": cert["gates"][g], "hard": g in cert.get("hard_gates", [])} for g in GATE_ORDER],
        "reqs": reqs, "public_api": spec.get("public_api", []),
        "technique": {"techniques": tc["techniques_used"], "matrix": tc["matrix"], "coverage": tc["coverage"]},
        "traceability": {k: tr[k] for k in ("reqs", "reqs_with_tests", "test_functions", "test_cases",
                                            "req_coverage", "test_mapping")},
        "sufficiency": {k: cert["sufficiency"][k] for k in ("judged", "fair", "unfair")},
        "mutation": {
            "generated": mu["generated"], "killed": mu["killed"], "equivalent": mu["equivalent"],
            "kill_rate": mu["kill_rate"], "threshold": mu["threshold"], "by_operator": mu["by_operator"],
            "survivors": [{"id": s["id"], "operator": s["operator"], "category": s.get("category"),
                           "path": s.get("path"), "line": s.get("line"), "reason": s.get("reason", ""),
                           "diff": s.get("diff", ""), "differences": (s.get("differential") or {}).get("differences"),
                           "inputs": (s.get("differential") or {}).get("inputs")} for s in mu["survivors"]],
            "crosscheck": [{"id": c["id"], "operator": c["operator"], "harbor_reward": c["harbor_reward"],
                            "agree": c["agree"]} for c in mu.get("harbor_crosscheck", [])],
        },
        "decoys": [{"kind": d["kind"], "breaks": d.get("breaks"), "description": d.get("description", ""),
                    "status": d["status"], "reward": d.get("reward"), "caught_by": d.get("failed_reqs", [])}
                   for d in dec["decoys"]],
        "novelty": {"upstream_sha": cert["novelty"]["upstream_sha"],
                    "new_symbols": cert["novelty"]["new_public_symbols"],
                    "on_upstream": cert["novelty"]["new_public_symbols_on_upstream"]},
        "static": [{"check": i["check"], "ok": i["ok"]} for i in cert["static"]["items"]],
        "demo": _j(work / "demo.json"),
        "files": _task_files(cfg, task_id),
        "evidence": {"certificate": _rel(cfg, work / "certificate.json"),
                     "package": _rel(cfg, cfg.output_dir / "tasks" / task_id)},
    }


def _llm_usage(cfg: Config) -> dict:
    p = cfg.runs_dir / "llm_calls.jsonl"
    roles: dict[str, dict] = {}
    live = cached = tin = tout = 0
    for line in (p.read_text(encoding="utf-8").splitlines() if p.exists() else []):
        r = json.loads(line)
        if not r.get("live"):
            cached += 1
            continue
        u = r.get("usage") or {}
        live += 1
        tin += u.get("input_tokens", 0)
        tout += u.get("output_tokens", 0)
        e = roles.setdefault(r["role"], {"role": r["role"], "model": r["model"], "calls": 0})
        e["calls"] += 1
    return {"live_calls": live, "cached_calls": cached, "input_tokens": tin, "output_tokens": tout,
            "by_role": sorted(roles.values(), key=lambda e: -e["calls"])}


REPLAY_SEGMENTS = [  # (log file relative to runs_dir, label): the real run, in the order it happened
    ("click-b-option-requires-excludes/build.log", "Task B: first build"),
    ("click-b-option-requires-excludes/attempt1/gauntlet.log", "Task B: audit, attempt 1"),
    ("click-b-option-requires-excludes/gauntlet.log", "Task B: rebuilt after factory fixes 1 to 3"),
    ("phase4_part1.log", "Factory run: axes A and C"),
    ("phase4_part2.log", "Factory run: axes C, D and E"),
    ("phase4_part3.log", "Factory run after fix 4: axes C and E"),
]
_LINE = re.compile(r"^\[(\d\d):(\d\d):(\d\d)\] (.*)$")
_TASK = re.compile(r"\b(click-([a-e])-[a-z0-9-]+?)(?=:|\s|$)")
_KINDS = [  # first match wins; order matters
    (r"trying backup seed", "fallback"), (r"SHIPPED", "shipped"), (r"REJECTED|: build failed|gauntlet rejected", "rejected"),
    (r"^=== axis", "axis"), (r": spec$", "spec"), (r"requirements, \d+ technique", "spec_done"),
    (r"solution attempt \d+ rejected", "retry"), (r": solution \(", "solution"), (r"patch: \d+ lines", "solution_done"),
    (r": tests \(", "tests"), (r"feature test modules", "tests_done"), (r": docker verify", "verify"),
    (r"verify ok=True", "verify_ok"), (r"verify ok=False", "verify_fail"), (r"verify repair round|repair round \d", "repair"),
    (r"blame ->", "blame"), (r"gauntlet round", "gauntlet"),
    (r"^\s+(static|novelty|traceability|technique coverage|sufficiency|decoys|mutation):", "check"),
    (r": harbor", "harbor"), (r"(nop|oracle) rewards=|cross-check:", "harbor_result"), (r": package$", "package"),
]


def _replay(cfg: Config) -> dict:
    segs = []
    for rel, label in REPLAY_SEGMENTS:
        p = cfg.runs_dir / rel
        if not p.exists():
            continue
        lines, prev, task, total = [], None, None, 0
        for raw in p.read_text(encoding="utf-8").splitlines():
            m = _LINE.match(raw)
            if not m:
                continue
            secs = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
            dt = 0 if prev is None else (secs - prev) % 86400
            prev, total = secs, total + dt
            text = m[4]
            if text.startswith("{") or text.startswith('"'):
                continue
            tm = _TASK.search(text)
            kind = next((k for rx, k in _KINDS if re.search(rx, text)), "info")
            if kind == "fallback":
                task = re.search(r"backup seed (\S+)", text)[1]
            elif tm:
                task = tm[1]
            lines.append({"dt": dt, "ts": f"{m[1]}:{m[2]}:{m[3]}", "text": text[:600], "kind": kind, "task": task,
                          "axis": task.split("-")[1].upper() if task else None})
        segs.append({"label": label, "file": _rel(cfg, p), "seconds": total, "lines": lines})
    return {"segments": segs, "seconds": sum(s["seconds"] for s in segs),
            "lines": sum(len(s["lines"]) for s in segs)}


def collect(cfg: Config) -> dict:
    plan = _j(cfg.reports_dir / "plan.json")
    tax = {a["axis"]: a for a in cfg.taxonomy["axes"]}
    axes, details = [], {}
    for entry in plan["axes"]:
        t = tax[entry["axis"]]
        attempts = []
        b_old = cfg.runs_dir / t["primary"]["id"] / "attempt1" / "rejected_reason.json"
        if b_old.exists():  # an earlier, archived attempt of the same task id (before a pipeline fix)
            r = _j(b_old)
            rounds = _rounds(r.get("rounds"))
            attempts.append({"task_id": t["primary"]["id"], "title": t["primary"]["title"],
                             "seed": t["primary"]["seed"], "role": "primary (attempt 1)", "outcome": "rejected",
                             "headline": f"Rejected after {max(len(rounds) - 1, 0)} repair rounds",
                             "why": sorted({p["plain"] for p in (rounds[-1]["problems"] if rounds else [])}),
                             "rounds": rounds, "verify_repairs": [],
                             "evidence": [_rel(cfg, b_old)], "fixed_by": ["fix-1", "fix-2"]})
        attempts.append(_attempt(cfg, t["primary"]["id"], t["primary"]["title"], t["primary"]["seed"], "primary"))
        if entry.get("chosen") == "backup":
            attempts[-1]["fallback_reason"] = (entry.get("fallback") or {}).get("reason")
            attempts.append(_attempt(cfg, t["backup"]["id"], t["backup"]["title"], t["backup"]["seed"], "backup"))
        shipped = next((a for a in attempts if a["outcome"] == "shipped"), None)
        status = "shipped" if shipped else ("in_progress" if attempts[-1]["outcome"] == "in_progress" else "failed")
        axes.append({"axis": entry["axis"], "kind": entry["kind"], "status": status,
                     "task_id": shipped["task_id"] if shipped else attempts[-1]["task_id"],
                     "title": shipped["title"] if shipped else attempts[-1]["title"],
                     "via_backup": bool(shipped and shipped["role"] == "backup"),
                     "attempts": attempts, "rerun": f"python -m crucible all {entry['axis']}"})
        if shipped:
            details[shipped["task_id"]] = _task_detail(cfg, shipped["task_id"])

    shipped_ids = sorted(details)
    div = checks.diversity(cfg, shipped_ids)
    mk = sum(d["mutation"]["killed"] for d in details.values())
    me = sum(d["mutation"]["generated"] - d["mutation"]["equivalent"] for d in details.values())
    decs = [x for d in details.values() for x in d["decoys"]]
    nop_ok = sum(all(r == 0.0 for r in d["matrix"]["nop"]) for d in details.values())
    ora_ok = sum(all(r == 1.0 for r in d["matrix"]["oracle"]) for d in details.values())
    calib = _j(cfg.reports_dir / "calibration.json")
    return {
        "repo": {"name": plan["repo"], "tag": plan["base_tag"], "sha": plan["base_commit"],
                 "upstream_sha": (plan.get("upstream") or {}).get("sha")},
        "stats": {"axes": len(axes), "shipped": len(shipped_ids),
                  "nop_ok": nop_ok, "oracle_ok": ora_ok,
                  "kill_rate": round(mk / me, 4) if me else None, "killed": mk, "mutants": me,
                  "decoys_right": sum(d["status"] == "rejected_right_reason" for d in decs), "decoys": len(decs),
                  "feature_tests": sum(d["verify"]["fail_to_pass"] for d in details.values()),
                  "regression_tests": max((d["verify"]["pass_to_pass"] for d in details.values()), default=0),
                  "attempts": sum(len(a["attempts"]) for a in axes),
                  "rejected": sum(a["outcome"] in ("rejected", "build_failed") for x in axes for a in x["attempts"])},
        "axes": axes, "tasks": details, "diversity": div,
        "pipeline_changes": _j(cfg.reports_dir / "pipeline_changes.json") or [],
        "llm": _llm_usage(cfg),
        "models": cfg.raw.get("models", {}),
        "thresholds": cfg.thresholds,
        "calibration": calib,
        "guidelines": _j(cfg.reports_dir / "guidelines.json"),
        "replay": _replay(cfg),
        "roles": ROLES,
    }


def build(cfg: Config) -> str:
    site = cfg.root / "site"
    if site.exists():
        shutil.rmtree(site)
    shutil.copytree(SRC, site)
    data = collect(cfg)
    js = "window.CRUCIBLE_DATA = " + json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + ";\n"
    (site / "data.js").write_text(js.replace("</", "<\\/"), encoding="utf-8")
    return f"site built: {_rel(cfg, site / 'index.html')} ({data['stats']['shipped']}/{data['stats']['axes']} shipped)"
