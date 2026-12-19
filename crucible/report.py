"""Reports and generated docs, built only from the pipeline's own outputs (no LLM, no hand-typed numbers).

Writes:
  output/tasks/INDEX.json         task id, axis, base tag, SHA (G19)
  reports/summary.json            headline numbers + per-axis outcomes
  reports/guidelines.json         G1..G27 with evidence paths, ticked only if every path exists
  docs/VALIDATION.md              matrix, flakiness, mutation + survivors, decoys, repairs, rejections, fixes
  docs/GUIDELINE_CHECKLIST.md     the same checklist as Markdown
  README.md                       only the block between the results markers is rewritten
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import site
from .config import Config

GATES = ["static", "matrix", "flakiness", "mutation", "decoys", "novelty", "traceability", "sufficiency",
         "diversity", "technique_coverage"]

# (id, short text, evidence paths relative to the project root; a trailing * is a glob)
GUIDELINES = [
    ("G1", "Automated factory, not handcrafted tasks", ["crucible/factory.py", "crucible/pipeline.py",
                                                         "output/runs/phase4_part1.log"]),
    ("G2", "New features or behaviour changes, no bug fixes", ["taxonomy.yaml", "reports/certificates/*"]),
    ("G3", "Starts from the real, unmodified commit; existing tests pass", ["crucible/templates/Dockerfile",
                                                                          "output/runs/*/verify"]),
    ("G4", "Input is a local clone at the chosen commit", ["crucible.yaml", "crucible/gitutil.py"]),
    ("G5", "5 distinct, substantively different tasks", ["reports/summary.json", "taxonomy.yaml"]),
    ("G6", "Repo pallets/click, Python + pytest", ["crucible.yaml"]),
    ("G7", "Tag 8.5.1, full SHA in every task.toml", ["output/tasks/INDEX.json", "output/tasks/*/task.toml"]),
    ("G8", "Features absent upstream", ["reports/plan.json", "reports/certificates/*"]),
    ("G9", "Pipeline in Python; tasks use click's own deps and pytest", ["pyproject.toml",
                                                                         "output/tasks/*/tests/test.sh"]),
    ("G10", "Harbor 0.25.x", ["requirements.lock"]),
    ("G11", "Docker builds every env and runs every test", ["Dockerfile", "output/tasks/*/environment/Dockerfile"]),
    ("G12", "Git clones the repo and makes the patches", ["crucible/gitutil.py", "output/runs/*/solution.patch"]),
    ("G13", "API keys only in env vars; spend capped", ["crucible/llm.py", ".gitignore",
                                                        "output/runs/llm_calls.jsonl"]),
    ("G14", "instruction.md is the full, only solver-visible spec", ["output/tasks/*/instruction.md"]),
    ("G15", "nop run gives 0.0", ["output/runs/*/gauntlet/harbor/nop"]),
    ("G16", "oracle run gives 1.0", ["output/runs/*/gauntlet/harbor/oracle-x3"]),
    ("G17", "Reward rule exactly as specified", ["crucible/templates/grade.py"]),
    ("G18", "Runnable source with setup instructions", ["README.md", "Makefile", "Dockerfile"]),
    ("G19", "Sample outputs tagged to their commit", ["output/tasks/INDEX.json"]),
    ("G20", "Validation evidence incl. mutation testing", ["docs/VALIDATION.md", "reports/certificates/*"]),
    ("G21", "Technical explanation", ["docs/TECHNICAL.md"]),
    ("G22", "Demo script and make demo", ["DEMO_SCRIPT.md", "Makefile"]),
    ("G23", "Runs in a standard Docker environment, replayable", ["Dockerfile", "output/runs/cleanroom"]),
    ("G24", "Strict validation matrix and suite integrity", ["reports/certificates/*",
                                                             "output/tasks/*/tests/pass_to_pass.json"]),
    ("G25", "Realistic, clear, varied tasks", ["reports/calibration.json", "docs/VALIDATION.md"]),
    ("G26", "No vulnerabilities, network or real credentials in tests", ["reports/certificates/*"]),
    ("G27", "Every tool and model declared", ["docs/MODELS_AND_TOOLS.md"]),
]

MARK_START, MARK_END = "<!-- results:start -->", "<!-- results:end -->"


def _j(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _exists(root: Path, rel: str) -> bool:
    return any(root.glob(rel)) if "*" in rel else (root / rel).exists()


def _pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.0f}%"


def index(cfg: Config, data: dict) -> dict:
    tasks = []
    for a in data["axes"]:
        if a["status"] != "shipped":
            continue
        toml = (cfg.output_dir / "tasks" / a["task_id"] / "task.toml").read_text(encoding="utf-8")
        sha = re.search(r'base_commit = "([0-9a-f]{40})"', toml).group(1)
        tasks.append({"task_id": a["task_id"], "axis": a["axis"], "kind": a["kind"], "title": a["title"],
                      "base_tag": data["repo"]["tag"], "base_commit": sha, "via_backup": a["via_backup"],
                      "path": f"output/tasks/{a['task_id']}"})
    return {"repo": data["repo"]["name"], "base_tag": data["repo"]["tag"], "base_commit": data["repo"]["sha"],
            "tasks": tasks}


def guidelines(cfg: Config) -> list[dict]:
    out = []
    for gid, text, ev in GUIDELINES:
        missing = [p for p in ev if not _exists(cfg.root, p)]
        row = {"id": gid, "text": text, "evidence": ev, "missing": missing, "ok": not missing}
        if gid == "G23" and not missing:
            # the folder alone proves nothing: tick only when the clean-room run itself passed
            cr = cfg.root / "output" / "runs" / "cleanroom" / "cleanroom.json"
            res = json.loads(cr.read_text(encoding="utf-8")) if cr.exists() else {}
            if not res.get("passed"):
                row["ok"] = False
                row["note"] = (f"clean room partial: byte-identical {res.get('byte_identical', '?')}, "
                               f"matrix {res.get('matrix', '?')}, live LLM calls {(res.get('llm') or {}).get('live_calls', '?')}"
                               " (see output/runs/cleanroom/cleanroom.json)")
        out.append(row)
    return out


# ---------------------------------------------------------------- VALIDATION.md

def _validation(data: dict, cal: dict | None) -> str:
    T, st = data["tasks"], data["stats"]
    order = [a["task_id"] for a in data["axes"] if a["status"] == "shipped"]
    axis = {a["task_id"]: a["axis"] for a in data["axes"]}
    L = ["# Validation evidence", "",
         "Generated by `python -m crucible report` from `reports/certificates/*.json`, the rejected-task records "
         "and the run logs. Do not edit by hand: rerun the command.", "",
         "## Summary", "",
         f"- Tasks shipped: **{st['shipped']} / {st['axes']}** from {data['repo']['name']} "
         f"{data['repo']['tag']} (`{data['repo']['sha']}`).",
         f"- Validation matrix: nop 0.0 on {st['nop_ok']}/{st['shipped']}, oracle 1.0 on "
         f"{st['oracle_ok']}/{st['shipped']} (3 oracle runs each).",
         f"- Mutation testing: {st['killed']}/{st['mutants']} non-equivalent mutants killed "
         f"({_pct(st['kill_rate'])}).",
         f"- Decoys rejected for the right reason: {st['decoys_right']}/{st['decoys']}.",
         f"- Feature tests (fail-to-pass): {st['feature_tests']}. Regression tests (pass-to-pass): "
         f"{st['regression_tests']} per task (the full click suite).",
         f"- Attempts: {st['attempts']}, of which {st['rejected']} were rejected and replaced. See "
         "[Failure cases and rejected tasks](#failure-cases-and-rejected-tasks).", "",
         "## Validation matrix (G15, G16) and flakiness", "",
         "Every run is a real `harbor run`. Logs: `output/runs/<task>/gauntlet/harbor/{nop,oracle-x3}/` "
         "(the `.console.txt` files beside them hold the console output).", "",
         "| Axis | Task | nop | oracle x3 | Fail-to-pass | Pass-to-pass | Flaky |",
         "|---|---|---|---|---|---|---|"]
    for t in order:
        d = T[t]
        L.append(f"| {axis[t]} | `{t}` | {', '.join(f'{r:.1f}' for r in d['matrix']['nop'])} | "
                 f"{', '.join(f'{r:.1f}' for r in d['matrix']['oracle'])} | {d['verify']['fail_to_pass']} | "
                 f"{d['verify']['pass_to_pass']} | {'no' if len(set(d['matrix']['oracle'])) == 1 else 'YES'} |")
    L += ["", "Fail-to-pass and pass-to-pass lists were computed by running the tests before and after the "
          "reference patch in Docker; no LLM wrote them.", "",
          "## Gates per task", "", "| Task | " + " | ".join(GATES) + " |", "|---|" + "---|" * len(GATES)]
    for t in order:
        g = {x["name"]: x["ok"] for x in T[t]["gates"]}
        L.append(f"| `{t}` | " + " | ".join("✓" if g.get(x) else "✗" for x in GATES) + " |")
    L += ["", "Hard gates: static, matrix, flakiness, novelty. The others feed the repair loop.", "",
          "## Mutation testing (G20)", "",
          "AST mutants only on the lines the reference patch changed, seed 1234. A mutant is killed when the "
          "task's own verifier gives it a reward below 1.0. Kill rate = killed / (evaluated - equivalent); "
          f"the gate is {data['thresholds'].get('mutation_kill_rate')}.", "",
          "| Task | Generated | Killed | Equivalent | Kill rate | Harbor cross-check |", "|---|---|---|---|---|---|"]
    for t in order:
        m = T[t]["mutation"]
        cc = ", ".join(f"{c['id']} {c['operator']} → {c['harbor_reward']:.2f} ({'agrees' if c['agree'] else 'DISAGREES'})"
                       for c in m["crosscheck"])
        L.append(f"| `{t}` | {m['generated']} | {m['killed']} | {m['equivalent']} | {_pct(m['kill_rate'])} | {cc} |")
    ops: dict = {}
    for t in order:
        for op, v in T[t]["mutation"]["by_operator"].items():
            o = ops.setdefault(op, [0, 0])
            o[0] += v["killed"]
            o[1] += v["total"]
    L += ["", "By operator, all tasks:", "", "| Operator | Killed / total |", "|---|---|"]
    L += [f"| {op} | {k}/{n} |" for op, (k, n) in sorted(ops.items())]
    L += ["", "### Surviving mutants", "",
          "Each survivor is classified automatically: *equivalent* (a differential run on generated inputs "
          "shows no difference, so it is discarded), *unspecified* (the behaviour is not covered by any REQ) or "
          "*real gap* (sent to repair).", ""]
    surv = [(t, s) for t in order for s in T[t]["mutation"]["survivors"]]
    if not surv:
        L.append("None.")
    for t, s in surv:
        L += [f"**{t} / {s['id']}**: {s['operator']} at `{s['path']}:{s['line']}`. Category: "
              f"**{s['category']}**" + (f" (differential run: {s['differences']} differences over "
                                        f"{s['inputs']} inputs)" if s.get("inputs") is not None else "") + ".", "",
              f"> {s['reason']}" if s.get("reason") else "", "", "```diff", s["diff"].rstrip(), "```", ""]
    L += ["## Decoys (G20)", "",
          "Three plausible-but-wrong patches per task, written from `instruction.md` and the original click "
          "source. Each keeps the existing suite green and declares the REQ it breaks. *Right reason* means the "
          "tests that failed belong to that declared REQ.", "",
          "| Task | Kind | Declares | Caught by | Reward | Result |", "|---|---|---|---|---|---|"]
    for t in order:
        for d in T[t]["decoys"]:
            L.append(f"| `{t}` | {d['kind']} | {d['breaks']} | {', '.join(d['caught_by'])} | "
                     f"{d['reward']:.3f} | {'✓ rejected, right reason' if d['status'] == 'rejected_right_reason' else '✗ ' + d['status']} |")
    L += ["", "## Traceability, spec sufficiency, technique coverage", "",
          "| Task | REQs | Test functions | Test cases | REQ coverage | Tests mapped | Judged fair | Technique coverage |",
          "|---|---|---|---|---|---|---|---|"]
    for t in order:
        d = T[t]
        tr, sf = d["traceability"], d["sufficiency"]
        L.append(f"| `{t}` | {tr['reqs']} | {tr['test_functions']} | {tr['test_cases']} | {_pct(tr['req_coverage'])} "
                 f"| {_pct(tr['test_mapping'])} | {sf['fair']}/{sf['judged']} | {_pct(d['technique']['coverage'])} |")
    L += ["", "## Novelty (G8)", "", "New public symbols were checked against click's upstream `main` "
          f"(`{data['repo'].get('upstream_sha')}`, fetched at plan time and stored for offline replay).", "",
          "| Task | New public symbols | Found upstream |", "|---|---|---|"]
    for t in order:
        n = T[t]["novelty"]
        L.append(f"| `{t}` | {len(n['new_symbols'])} | {len(n['on_upstream'])} |")
    div = data.get("diversity") or {}
    if div.get("pairs"):
        L += ["", "## Diversity (G5)", "", div.get("note", ""), "",
              f"Mean pairwise similarity {div.get('mean_overall_similarity')}, max "
              f"{div.get('max_overall_similarity')}; every task is on a distinct axis: {div.get('distinct_axes')}.",
              "", "| Pair | Similarity |", "|---|---|"]
        for p in div["pairs"]:
            L.append(f"| `{p['a']}` / `{p['b']}` | "
                     f"{p['overall']} (files {p['files']}, symbols {p['symbols']}, REQ words {p['reqs']}) |")
    L += ["", "## Repairs", "",
          "The build check (Docker verify) and the quality gates each get up to 3 repair rounds. A cheaper model "
          "blames the tests, the solution or the spec, and only that step reruns, with every earlier round's "
          "feedback attached.", ""]
    for a in data["axes"]:
        for at in a["attempts"]:
            vr, rr = at.get("verify_repairs") or [], [r for r in at.get("rounds") or [] if r.get("target")]
            if not (vr or rr):
                continue
            L.append(f"**{at['task_id']}** ({at['role']}, outcome: {at['outcome']})")
            L.append("")
            for v in vr:
                L.append(f"- Build-check round {v['round']}: blamed **{v['target']}**. {' '.join(v['plain'])}")
            for r in rr:
                L.append(f"- Gauntlet round {r['round']}: blamed **{r['target']}**. "
                         f"{' '.join(sorted({p['plain'] for p in r['problems']}))}")
            L.append("")
    L += ["## Failure cases and rejected tasks", "",
          "Nothing was hand-fixed. A failing candidate is rejected and the axis falls back to its backup seed.", "",
          "| Axis | Task | Role | Outcome | Why | Evidence |", "|---|---|---|---|---|---|"]
    for a in data["axes"]:
        for at in a["attempts"]:
            if at["outcome"] in ("rejected", "build_failed"):
                why = " ".join(at.get("why") or []) or "-"
                if at.get("detail"):
                    why += " (" + "; ".join(at["detail"]) + ")"
                ev = ", ".join(f"`{e}`" for e in at.get("evidence") or []) or f"`output/runs/{at['task_id']}/`"
                L.append(f"| {a['axis']} | `{at['task_id']}` | {at['role']} | {at['outcome'].replace('_', ' ')} | "
                         f"{why} | {ev} |")
    L += ["", "## Pipeline fixes made during the run", "",
          "When a failure pointed at the factory rather than the task, the factory code was fixed and the axis "
          "rerun from the cache. These are code changes to Crucible, not edits to any task.", ""]
    for f in data.get("pipeline_changes") or []:
        L.append(f"- **{f.get('id')}: {f.get('title')}.** {f.get('problem', '')} {f.get('fix', '')} "
                 f"{f.get('effect', '')}".rstrip())
    L += ["", "## Calibration (indicative, one attempt each)", ""]
    if cal and cal.get("tasks"):
        L += [cal.get("note", ""), "", "| Task | Solver | Model | Reward | Feature tests | Regressions | Cost (USD) | Label |",
              "|---|---|---|---|---|---|---|---|"]
        for t, v in cal["tasks"].items():
            label = v.get("difficulty") if any(x.get("reward") is not None for x in v["solvers"].values()) else "-"
            for role, s in v["solvers"].items():
                rw = "crashed (null)" if s.get("reward") is None else f"{s['reward']:.2f}"
                ft = f"{s.get('feature_passed')}/{s.get('feature_total')}" if s.get("feature_total") else "-"
                cost = "-" if s.get("cost_usd") is None else f"{s['cost_usd']:.4f}"
                L.append(f"| `{t}` | {role} | {s['model']} | {rw} | {ft} | {s.get('regression_failed', '-')} | "
                         f"{cost} | {label} |")
    else:
        L.append("Not run yet.")
    L += ["", "## Manual interventions", "",
          "None. No file in `output/tasks/` was written or edited by hand. Every package was produced by "
          "`python -m crucible all`, and every failure was handled by the repair loop, the backup seed or a code "
          "fix to the factory (listed above).", "",
          "One housekeeping step was done by hand, on run evidence only: before Task B was rebuilt after fix-1, "
          "its first run folder was moved to `output/runs/click-b-option-requires-excludes/attempt1/` so the "
          "rejected attempt stays inspectable next to the shipped one. No task content was touched.", "",
          "## Known limitations", "",
          "- One blind-solver attempt per model is indicative, not statistical.",
          "- The decoy writer sees `instruction.md` plus the original (unpatched) click source, so its patches "
          "apply cleanly. It never sees the reference solution or the tests.",
          "- Task images install apt packages unpinned (the base image is pinned by digest) and fetch the base "
          "commit at build time; the Dockerfile then asserts `git rev-parse HEAD` equals the SHA.",
          "- Diversity is a report-only score (Jaccard over files, symbols and REQ words).", ""]
    return "\n".join(L)


def _checklist(gl: list[dict]) -> str:
    L = ["# Guideline checklist", "", "Generated by `python -m crucible report`. A guideline is ticked only when "
         "every evidence path exists.", "", "| | Guideline | Evidence |", "|---|---|---|"]
    for g in gl:
        ev = ", ".join(f"`{p}`" for p in g["evidence"])
        if g["missing"]:
            ev += " (missing: " + ", ".join(f"`{p}`" for p in g["missing"]) + ")"
        if g.get("note"):
            ev += " (" + g["note"] + ")"
        L.append(f"| {'✓' if g['ok'] else '☐'} | **{g['id']}** {g['text']} | {ev} |")
    done = sum(g["ok"] for g in gl)
    return "\n".join(L + ["", f"{done} / {len(gl)} ticked.", ""])


def _results_block(data: dict, cal: dict | None) -> str:
    L = [MARK_START, "| Axis | Task | REQs | Feature tests | nop | oracle x3 | Mutants killed | Decoys caught | "
         "Blind solvers |", "|---|---|---|---|---|---|---|---|---|"]
    for a in data["axes"]:
        if a["status"] != "shipped":
            continue
        d = data["tasks"][a["task_id"]]
        m = d["mutation"]
        caught = sum(x["status"] == "rejected_right_reason" for x in d["decoys"])
        sol = "-"
        if cal and a["task_id"] in cal.get("tasks", {}):
            sv = cal["tasks"][a["task_id"]]["solvers"]
            sol = ", ".join(f"{s['model'].replace('claude-', '')} {'-' if s.get('reward') is None else f'{s['reward']:.2f}'}"
                            for s in sv.values())
        L.append(f"| {a['axis']} | `{a['task_id']}`{' (backup seed)' if a['via_backup'] else ''} | "
                 f"{d['traceability']['reqs']} | {d['verify']['fail_to_pass']} | "
                 f"{'/'.join(f'{r:.1f}' for r in d['matrix']['nop'])} | "
                 f"{'/'.join(f'{r:.1f}' for r in d['matrix']['oracle'])} | "
                 f"{m['killed']}/{m['generated'] - m['equivalent']} | {caught}/{len(d['decoys'])} | {sol} |")
    return "\n".join(L + [MARK_END])


def build(cfg: Config) -> dict:
    data = site.collect(cfg)
    cal = data.get("calibration")
    idx = index(cfg, data)
    (cfg.output_dir / "tasks" / "INDEX.json").write_text(json.dumps(idx, indent=1) + "\n", encoding="utf-8")
    summary = {"repo": data["repo"], "stats": data["stats"], "diversity": data["diversity"],
               "llm": {k: v for k, v in data["llm"].items() if k != "by_role"},
               "axes": [{"axis": a["axis"], "status": a["status"], "task_id": a["task_id"],
                         "via_backup": a["via_backup"],
                         "attempts": [{"task_id": x["task_id"], "role": x["role"], "outcome": x["outcome"]}
                                      for x in a["attempts"]]} for a in data["axes"]]}
    (cfg.reports_dir / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    docs = cfg.root / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "VALIDATION.md").write_text(_validation(data, cal), encoding="utf-8")
    readme = cfg.root / "README.md"
    if readme.exists():
        txt = readme.read_text(encoding="utf-8")
        if MARK_START in txt and MARK_END in txt:
            pre, rest = txt.split(MARK_START, 1)
            txt = pre + _results_block(data, cal) + rest.split(MARK_END, 1)[1]
            readme.write_text(txt, encoding="utf-8")
    gl = guidelines(cfg)  # last: it checks that the files written above exist
    (cfg.reports_dir / "guidelines.json").write_text(json.dumps(gl, indent=1) + "\n", encoding="utf-8")
    (docs / "GUIDELINE_CHECKLIST.md").write_text(_checklist(gl), encoding="utf-8")
    return {"index": len(idx["tasks"]), "guidelines_ok": sum(g["ok"] for g in gl), "guidelines": len(gl),
            "missing": {g["id"]: g["missing"] for g in gl if g["missing"]}}
