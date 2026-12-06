"""Render docs/SUBMISSION_FORM.md, DEMO_SCRIPT.md and DECK_OUTLINE.md from reports/numbers.json."""
from __future__ import annotations

from . import config as C

T = C.ROOT / "docs" / "templates"


def values() -> dict:
    n = C.read_json(C.REPORTS / "numbers.json")
    cal = n.get("calibration", {}).get("tasks", {})
    models = n.get("calibration", {}).get("models", [])
    full = {m: sum(1 for c in cal.values() if (c.get("reward_by_model") or {}).get(m) == 1.0) for m in models}
    hard = [t for t, c in cal.items() if c.get("difficulty") in ("hard", "medium")]
    calib_line = ("Blind solvers that see only instruction.md fully solve " +
                  ", ".join(f"{full[m]}/{len(cal)} ({m})" for m in models) + " tasks.")
    if hard:
        fails = sorted({f for t in hard for a in cal[t]["attempts"] for f in a.get("failed_tests", [])})
        calib_line += (f" Every solver misses the same requirement on {', '.join(hard)} "
                       f"({', '.join(fails)}): the interaction edge cases our gauntlet targets.")
    v = {
        "n": n["tasks_total"], "nop_ok": n["nop_ok"], "oracle_ok": n["oracle_ok"], "flaky_ok": n["flaky_ok"],
        "kill_pct": round(100 * (n["mutation_kill_rate"] or 0)), "mut_killed": n["mutants_killed"],
        "mut_total": n["mutants_total"], "decoys": f"{n['decoys_rejected']}/{n['decoys_valid']}",
        "unfair": n["unfair_tests"], "variation": n["variation_score"], "nop_word": "zero", "calib_line": calib_line,
    }
    return v


def build() -> None:
    v = values()
    brief = (T / "brief.txt").read_text(encoding="utf-8").strip().format(**v)
    stack = (T / "stack.txt").read_text(encoding="utf-8").strip().format(**v)
    assert len(brief) <= 1024, f"brief too long: {len(brief)}"
    assert len(stack) <= 1024, f"stack too long: {len(stack)}"
    v.update(brief=brief, stack=stack, brief_len=len(brief), stack_len=len(stack))
    for name in ("SUBMISSION_FORM", "DEMO_SCRIPT", "DECK_OUTLINE"):
        C.write(C.ROOT / "docs" / f"{name}.md", (T / f"{name}.md.tpl").read_text(encoding="utf-8").format(**v))
    print(f"brief={len(brief)} chars, stack={len(stack)} chars")


if __name__ == "__main__":
    build()
