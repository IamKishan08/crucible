"""Factory timeline: the real build history of every shipped task, as a story.

Read-only over frozen artifacts (no LLM, no Docker):
  output/runs/<id>/gauntlet/repair_history.json   authoritative step order + repair verdicts
  output/runs/<id>/gauntlet/{matrix,mutation,decoys,spec_sufficiency}.json
  reports/llm_calls.jsonl                          per-task model time and cost (first, live run)

Writes reports/timeline.json. Every event carries a plain-language title (for the
Story view) and a technical detail (for engineers).

Ordering rule (matches how generator.py / repair.py append history):
  generation steps run until the first `tests` entry with ok=True; then gauntlet
  round 0; then each block of steps ending in a {"step": "repair"} marker is followed
  by the next gauntlet round.
"""
from __future__ import annotations

import json
from typing import Any

from . import config as C

THRESH_KILL = 0.85


def _pct(x: float | None) -> str:
    v = round((x or 0) * 100, 1)
    return f"{v:g}%"


def _ev(stage: str, status: str, plain: str, tech: str, **extra: Any) -> dict[str, Any]:
    return {"stage": stage, "status": status, "plain": plain, "tech": tech, **extra}


def _files(h: dict[str, Any]) -> str:
    return ", ".join(h.get("files") or []) or "src/click"


def _history_event(h: dict[str, Any], seen_solution: list[int], n_p2p: int) -> dict[str, Any] | None:
    step = h.get("step")
    if step == "spec":
        return _ev("write", "ok", f"Wrote the question paper: {h.get('reqs', '?')} numbered requirements",
                   f"spec v{h.get('version', 1)}: {h.get('title', '')}")
    if step == "solution":
        seen_solution.append(1)
        again = len(seen_solution) > 1
        verb = "Rewrote the answer key" if again else "Wrote the answer key"
        ok = h.get("ok", True) and not h.get("p2p_failed")
        return _ev("repair" if again else "write", "ok" if ok else "fail",
                   f"{verb}: {h.get('changed', h.get('added', '?'))} lines of code, all {n_p2p:,} existing Click tests still pass"
                   if ok else f"{verb}, but it broke existing Click behaviour",
                   f"solution v{h.get('version')}: {_files(h)} (+{h.get('added', 0)}/-{h.get('removed', 0)}); "
                   f"p2p failed: {len(h.get('p2p_failed') or [])}")
    if step == "tests":
        n, fb, ps = h.get("n", 0), h.get("failing_on_base", 0), h.get("passing_with_solution", 0)
        tech = f"tests v{h.get('version')}: {n} tests, fail on base {fb}, pass with solution {ps}"
        if h.get("ok"):
            return _ev("write", "ok", f"Wrote the marking scheme: {n} checks. All fail on a blank answer sheet "
                                      f"and all pass with the answer key", tech)
        if n == 0:
            return _ev("check", "fail", "The marking scheme froze (one check hung forever). "
                                        "The timeout caught it", tech)
        return _ev("check", "fail", f"Marking scheme and answer key disagree: only {ps} of {n} checks pass "
                                    f"with the answer key", tech)
    if step == "tests-repair":
        verdict = h.get("verdict", "")
        if verdict == "solution_wrong":
            plain = "Diagnosis: the answer key is wrong, not the marking scheme. Sending the answer key back"
        else:
            plain = "Diagnosis: the marking scheme is wrong. Rewriting those checks"
        return _ev("repair", "info", plain, f"{verdict}: {h.get('reason', '')}", verdict=verdict)
    return None


def _round_event(r: dict[str, Any]) -> dict[str, Any]:
    kill = r.get("kill_rate")
    problems = []
    if kill is not None and kill < THRESH_KILL:
        problems.append(f"only {_pct(kill)} of planted mistakes were caught (needs 85%)")
    if r.get("unfair"):
        problems.append(f"{r['unfair']} unfair check found (it marks something the question never asked)")
    if not r.get("traceability", True):
        problems.append("a check does not map to any requirement")
    ok = bool(r.get("all_passed"))
    if ok:
        plain = (f"Inspection round {r.get('round', 0) + 1} passed: {_pct(kill)} of planted mistakes "
                 f"caught, {r.get('decoys_rejected', '?')} bluffing answers caught, 0 unfair checks")
    else:
        plain = f"Inspection round {r.get('round', 0) + 1} failed: " + "; ".join(problems or ["quality gate"]) \
                + ". Sent back to the workshop"
    tech = (f"gauntlet round {r.get('round')}: kill {kill}, unfair {r.get('unfair')}, "
            f"decoys {r.get('decoys_rejected')}, traceability {r.get('traceability')}")
    return _ev("check", "ok" if ok else "fail", plain, tech, round=r.get("round"))


def _calls(tid: str) -> list[dict[str, Any]]:
    p = C.REPORTS / "llm_calls.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        if d.get("cache") == "miss" and str(d.get("tag", "")).startswith(tid + ":"):
            out.append(d)
    return out


def task_timeline(tid: str) -> dict[str, Any]:
    g = C.RUNS / tid / "gauntlet"
    rh = C.read_json(g / "repair_history.json", {}) or {}
    history: list[dict[str, Any]] = rh.get("history") or []
    rounds: list[dict[str, Any]] = sorted(rh.get("rounds") or [], key=lambda r: r.get("round", 0))
    events: list[dict[str, Any]] = []
    seen_solution: list[int] = []
    n_p2p = len(C.read_json(C.TASKS / tid / "tests" / "pass_to_pass.json", []) or [])
    ri = 0
    generation_done = False
    for h in history:
        if h.get("step") == "repair":
            # end of a repair block: the next gauntlet round follows
            if ri < len(rounds):
                events.append(_round_event(rounds[ri])); ri += 1
            continue
        e = _history_event(h, seen_solution, n_p2p)
        if e:
            events.append(e)
        if not generation_done and h.get("step") == "tests" and h.get("ok"):
            generation_done = True
            if ri < len(rounds):
                events.append(_round_event(rounds[ri])); ri += 1
    while ri < len(rounds):
        events.append(_round_event(rounds[ri])); ri += 1

    mx = C.read_json(g / "matrix.json", {}) or {}
    mut = C.read_json(g / "mutation.json", {}) or {}
    dec = C.read_json(g / "decoys.json", {}) or {}
    nop = (mx.get("nop") or {}).get("rewards")
    orc = (mx.get("oracle") or {}).get("rewards")
    x3 = (mx.get("oracle_repeats") or {}).get("rewards")
    events.append(_ev("check", "ok" if mx.get("passed") else "fail",
                      "Official exam check: a blank answer sheet scores 0, the answer key scores 100% "
                      "(three times in a row)",
                      f"harbor run: nop {nop}, oracle {orc}, oracle x3 {x3}"))
    n_dec = len([d for d in dec.get("decoys", []) if d.get("valid")])
    events.append(_ev("ship", "ok" if mx.get("passed") else "fail", "Shipped: the exam is ready for AI programmers",
                      f"kill {mut.get('killed')}/{mut.get('total')}, decoys rejected "
                      f"{sum(1 for d in dec.get('decoys', []) if d.get('rejected'))}/{n_dec}"))
    for i, e in enumerate(events):
        e["i"] = i

    calls = _calls(tid)
    ts = sorted(c["ts"] for c in calls if c.get("ts"))
    repairs = sum(1 for e in events if e["stage"] == "repair")
    return {
        "task": tid,
        "events": events,
        "inspection_rounds": len(rounds),
        "repairs": repairs,
        "model_calls": len(calls),
        "model_seconds": round(sum(c.get("duration_s") or 0 for c in calls), 1),
        "model_cost_usd": round(sum(c.get("cost_usd") or 0 for c in calls), 2),
        "first_call": ts[0] if ts else None,
        "last_call": ts[-1] if ts else None,
    }


def build() -> dict[str, Any]:
    tids = sorted(p.name for p in C.TASKS.iterdir() if (p / "task.toml").exists()) if C.TASKS.exists() else []
    out = {"tasks": {tid: task_timeline(tid) for tid in tids}}
    C.write_json(C.REPORTS / "timeline.json", out)
    return out
