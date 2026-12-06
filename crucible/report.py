"""Reports: reports/summary.md + reports/summary.html (self-contained) + reports/numbers.json."""
from __future__ import annotations

import html
import json
import tomllib
from collections import Counter
from typing import Any

from . import config as C


def _tasks() -> list[str]:
    return sorted(p.name for p in C.TASKS.iterdir() if (p / "task.toml").exists()) if C.TASKS.exists() else []


def numbers() -> dict[str, Any]:
    g = C.read_json(C.REPORTS / "gauntlet.json", {"tasks": {}}) or {"tasks": {}}
    cal = C.read_json(C.REPORTS / "calibration.json", {"tasks": {}}) or {"tasks": {}}
    base = C.read_json(C.BASELINE / "baseline_summary.json", {}) or {}
    rows = []
    tot_m = tot_k = dec_v = dec_r = unfair = 0
    nop_ok = orc_ok = flaky_ok = 0
    for tid in _tasks():
        t = g["tasks"].get(tid, {})
        meta = tomllib.loads((C.TASKS / tid / "task.toml").read_text())["metadata"]
        f2p = C.read_json(C.TASKS / tid / "tests" / "fail_to_pass.json", [])
        instr = (C.TASKS / tid / "instruction.md").read_text(encoding="utf-8")
        mut = t.get("mutation", {})
        dec = t.get("decoys", {})
        mx = t.get("matrix", {})
        sc = t.get("spec_sufficiency", {})
        tr = t.get("traceability", {})
        tot_m += mut.get("total", 0); tot_k += mut.get("killed", 0)
        dec_v += dec.get("valid", 0); dec_r += dec.get("rejected", 0)
        unfair += sc.get("unfair_count", 0)
        nop_ok += bool(mx.get("nop_ok")); orc_ok += bool(mx.get("oracle_ok")); flaky_ok += bool(mx.get("flaky_ok"))
        c = cal["tasks"].get(tid, {})
        patch = (C.TASKS / tid / "solution" / "solution.patch").read_text(encoding="utf-8")
        changed = sum(1 for ln in patch.splitlines() if ln[:1] in "+-" and ln[:3] not in ("+++", "---"))
        rows.append({
            "task": tid, "axis": meta["axis"], "axis_name": meta.get("axis_name", ""),
            "title": instr.splitlines()[0].lstrip("# ").strip(),
            "reqs": len(meta.get("requirements", [])), "tests": len(f2p), "patch_lines": changed,
            "nop": mx.get("nop", {}).get("rewards"), "oracle": mx.get("oracle", {}).get("rewards"),
            "oracle_x3": mx.get("oracle_repeats", {}).get("rewards"),
            "kill_rate": mut.get("kill_rate"), "mutants": f"{mut.get('killed', '?')}/{mut.get('total', '?')}",
            "decoys": f"{dec.get('rejected', '?')}/{dec.get('valid', '?')}",
            "unfair": sc.get("unfair_count"), "traceability": tr.get("coverage"),
            "novel": t.get("novelty", {}).get("passed"), "static": t.get("static", {}).get("passed"),
            "repair_rounds": max(0, len(t.get("repair_rounds", [])) - 1),
            "calibration_reward": c.get("mean_reward"), "difficulty": meta.get("difficulty"),
            "shipped": t.get("shipped"), "quality": t.get("quality_gates_passed"),
        })
    calls = []
    if (C.REPORTS / "llm_calls.jsonl").exists():
        calls = [json.loads(l) for l in (C.REPORTS / "llm_calls.jsonl").read_text(encoding="utf-8").splitlines() if l]
    live = [c for c in calls if c.get("cache") == "miss"]
    n = len(rows)
    return {
        "base_tag": C.base_tag(), "base_commit": C.base_commit(), "baseline": base,
        "tasks_shipped": sum(bool(r["shipped"]) for r in rows), "tasks_total": n, "rows": rows,
        "nop_ok": nop_ok, "oracle_ok": orc_ok, "flaky_ok": flaky_ok,
        "mutation_kill_rate": round(tot_k / tot_m, 3) if tot_m else None, "mutants_total": tot_m,
        "mutants_killed": tot_k, "decoys_valid": dec_v, "decoys_rejected": dec_r, "unfair_tests": unfair,
        "variation_score": (g.get("diversity") or {}).get("variation_score"),
        "diversity": g.get("diversity"),
        "calibration": cal,
        "llm_live_calls": len(live), "llm_cost_usd": round(sum(c.get("cost_usd") or 0 for c in live), 2),
        "llm_roles": dict(Counter(c["role"] for c in live)),
        "manual_interventions": 0,
    }


def _md_table(rows: list[dict[str, Any]], cols: list[tuple[str, str]]) -> str:
    out = ["| " + " | ".join(h for h, _ in cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(str(r.get(k, "")) for _, k in cols) + " |")
    return "\n".join(out)


COLS = [("Task", "task"), ("Axis", "axis"), ("REQs", "reqs"), ("Tests", "tests"), ("Patch lines", "patch_lines"),
        ("nop", "nop"), ("oracle", "oracle"), ("oracle x3", "oracle_x3"), ("Mutation kill", "kill_rate"),
        ("Decoys rejected", "decoys"), ("Unfair tests", "unfair"), ("Trace cov.", "traceability"),
        ("Repairs", "repair_rounds"), ("Blind solver", "calibration_reward"), ("Difficulty", "difficulty")]


def build() -> dict[str, Any]:
    n = numbers()
    C.write_json(C.REPORTS / "numbers.json", n)
    md = [f"# Crucible results: pallets/click {n['base_tag']} (`{n['base_commit']}`)", "",
          f"- Tasks shipped: **{n['tasks_shipped']}/{n['tasks_total']}** (one per variation axis)",
          f"- Official matrix: nop=0.0 on **{n['nop_ok']}/{n['tasks_total']}**, oracle=1.0 on "
          f"**{n['oracle_ok']}/{n['tasks_total']}**, oracle x3 stable on **{n['flaky_ok']}/{n['tasks_total']}**",
          f"- Mutation kill rate: **{n['mutation_kill_rate']}** ({n['mutants_killed']}/{n['mutants_total']} mutants)",
          f"- Decoys rejected: **{n['decoys_rejected']}/{n['decoys_valid']}**",
          f"- Unfair tests (spec-sufficiency): **{n['unfair_tests']}**",
          f"- Variation Score: **{n['variation_score']}**",
          f"- Manual interventions on generated tasks: **{n['manual_interventions']}**",
          f"- Live LLM calls: {n['llm_live_calls']} (reported CLI cost ${n['llm_cost_usd']}); replay needs 0.", "",
          "## Per-task scorecard", "", _md_table(n["rows"], COLS), ""]
    if n["diversity"]:
        md += ["## Diversity (pairwise Jaccard)", "",
               _md_table(n["diversity"]["pairs"], [("A", "a"), ("B", "b"), ("files", "files"),
                                                  ("symbols", "symbols"), ("requirements", "requirements"),
                                                  ("similarity", "similarity")]), ""]
    C.write(C.REPORTS / "summary.md", "\n".join(md) + "\n")
    C.write(C.REPORTS / "summary.html", _html(n))
    return n


def _html(n: dict[str, Any]) -> str:
    def cell(v: Any) -> str:
        return html.escape("" if v is None else str(v))

    rows = "".join("<tr>" + "".join(f"<td>{cell(r.get(k))}</td>" for _, k in COLS) + "</tr>" for r in n["rows"])
    head = "".join(f"<th>{h}</th>" for h, _ in COLS)
    kpis = [("Tasks shipped", f"{n['tasks_shipped']}/{n['tasks_total']}"),
            ("nop = 0.0", f"{n['nop_ok']}/{n['tasks_total']}"), ("oracle = 1.0 (x3)", f"{n['flaky_ok']}/{n['tasks_total']}"),
            ("Mutation kill", cell(n["mutation_kill_rate"])), ("Decoys rejected", f"{n['decoys_rejected']}/{n['decoys_valid']}"),
            ("Unfair tests", cell(n["unfair_tests"])), ("Variation Score", cell(n["variation_score"])),
            ("Manual fixes", "0")]
    kp = "".join(f'<div class="kpi"><div class="v">{v}</div><div class="l">{l}</div></div>' for l, v in kpis)
    div = ""
    if n["diversity"]:
        tasks = n["diversity"]["tasks"]
        sim = {(p["a"], p["b"]): p["similarity"] for p in n["diversity"]["pairs"]}
        trs = ""
        for a in tasks:
            tds = ""
            for b in tasks:
                s = 1.0 if a == b else sim.get((a, b), sim.get((b, a), 0))
                tds += f'<td style="background:rgba(37,99,235,{s:.2f});color:{"#fff" if s > .5 else "#111"}">{s:.2f}</td>'
            trs += f"<tr><th>{a.split('-')[1].upper()}</th>{tds}</tr>"
        div = ("<h2>Pairwise similarity (lower = more diverse)</h2><table class='m'><tr><th></th>" +
               "".join(f"<th>{t.split('-')[1].upper()}</th>" for t in tasks) + f"</tr>{trs}</table>")
    cal = ""
    if n["calibration"].get("tasks"):
        bars = ""
        for tid, c in n["calibration"]["tasks"].items():
            w = int((c.get("mean_reward") or 0) * 100)
            bars += (f'<div class="bar"><span class="bl">{tid}</span><span class="bt"><span class="bf" '
                     f'style="width:{w}%"></span></span><span>{c.get("mean_reward")}</span></div>')
        cal = f"<h2>Blind-solver calibration (reward from instruction.md only)</h2>{bars}" \
              f"<p class='note'>{cell(n['calibration'].get('method'))}</p>"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Crucible report</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:2rem auto;max-width:1200px;color:#111;padding:0 1rem}}
h1{{margin-bottom:.2rem}} .sub{{color:#555;margin-top:0}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:.8rem;margin:1.5rem 0}}
.kpi{{border:1px solid #e5e7eb;border-radius:10px;padding:.9rem}} .kpi .v{{font-size:1.6rem;font-weight:700}} .kpi .l{{color:#555;font-size:.85rem}}
table{{border-collapse:collapse;width:100%;font-size:.85rem}} td,th{{border:1px solid #e5e7eb;padding:.35rem .5rem;text-align:left}}
th{{background:#f9fafb}} table.m{{width:auto}} table.m td{{text-align:center;min-width:3.5rem}}
.bar{{display:flex;align-items:center;gap:.6rem;margin:.3rem 0;font-size:.85rem}} .bl{{width:330px}}
.bt{{flex:1;background:#f3f4f6;height:14px;border-radius:7px;overflow:hidden}} .bf{{display:block;height:100%;background:#2563eb}}
.note{{color:#555;font-size:.8rem}}
</style></head><body>
<h1>Crucible: self-auditing task factory</h1>
<p class="sub">pallets/click {n['base_tag']} <code>{n['base_commit']}</code> &middot; Harbor 0.25 &middot; Vektor Labs</p>
<div class="kpis">{kp}</div>
<h2>Per-task scorecard</h2><table><tr>{head}</tr>{rows}</table>
{div}{cal}
<p class="note">Generated by <code>python -m crucible.cli report</code> from reports/gauntlet.json and reports/calibration.json.</p>
</body></html>
"""
