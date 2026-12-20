"""Repair loop (section 8).

Quality-gate failures become a structured summary keyed by REQ. A blame step (LLM, sees instruction.md
and the summary only) picks the generator step to repair: tests, solution or spec. Only that step is
re-run with the feedback, then the task is re-verified, re-packaged and the gauntlet runs again.
Feedback never contains solution code, so the examiner's isolation holds across repairs."""

from __future__ import annotations

import json
import shutil

from . import generator, pipeline, repo_map
from .gauntlet import common


def summarize(results: dict) -> dict[str, list[str]]:
    """{REQ or 'general': [problem, ...]} from the quality gates of one gauntlet round."""
    out: dict[str, list[str]] = {}

    def add(req, text):
        out.setdefault(req or "general", []).append(text)

    tr = results.get("traceability", {})
    for r in tr.get("uncovered_reqs", []):
        add(r, "has no test at all")
    for t in tr.get("unmapped_tests", []):
        add(None, f"test {t} does not map to any REQ")
    for item in results.get("technique_coverage", {}).get("missing", []):
        r, t = item.split(" / ", 1)
        add(r, f"is labelled with technique '{t}' but no test uses it")
    for u in results.get("sufficiency", {}).get("unfair_tests", []):
        add(u["req"], f"test {u['test']} was judged {u['verdict']}: {u['reason']}")
    for d in results.get("decoys", {}).get("decoys", []):
        if not d.get("valid"):
            add(None, f"no valid '{d['kind']}' decoy could be produced (decoy writer problem)")
        elif d["status"] == "accepted":
            add(d["breaks"], f"a wrong implementation passed every test (reward 1.0). Its flaw: {d['description']}")
        elif d["status"] == "rejected_wrong_reason":
            add(d["breaks"], f"a wrong implementation whose flaw is: {d['description']} was caught only by "
                             f"tests of {', '.join(d['failed_reqs'])}, never by a test of {d['breaks']}")
    mu = results.get("mutation", {})
    for s in mu.get("survivors", []):
        if s.get("category") == "real gap":
            add(s.get("req"), f"a behaviour change went undetected; a test must check: "
                              f"{s.get('behaviour') or s.get('reason')}")
    if mu and mu.get("kill_rate", 1) < mu.get("threshold", 0):
        add(None, f"mutation kill rate {mu['kill_rate']} is below {mu['threshold']}")
    return out


def verify_details(vr) -> list[str]:
    """Name the tests that broke the docker verify, so the next generator round knows what to fix."""
    details = [f"test {t} already passes without the feature (it must fail at the base commit)"
               for t in vr.feature_passing_at_base]
    details += [f"test {t} fails with the reference solution: {msg[:300]}"
                for t, msg in list(vr.feature_failing_after.items())[:10]]
    return details or vr.problems()


def blame(ctx: common.TaskCtx, llm, summary: dict[str, list[str]]) -> dict:
    return blame_text(llm, ctx.instruction, summary)


def blame_text(llm, instruction: str, summary: dict[str, list[str]]) -> dict:
    text = "\n".join(f"- {req}: " + "; ".join(items) for req, items in sorted(summary.items()))
    prompt = generator._prompt("repair_blame", instruction=instruction, summary=text)
    res = llm.call("repair_blame", prompt, max_tokens=4000)
    try:
        data = json.loads(generator._block(res.text, "blame_json"))
    except (json.JSONDecodeError, generator.GenerationError):
        data = {}
    if data.get("target") not in ("tests", "solution", "spec"):
        data = {"target": "tests", "reason": "blame output unusable; defaulting to the tests", "feedback": text}
    data["summary"] = text
    return data


def apply(ctx: common.TaskCtx, llm, decision: dict) -> dict:
    """Re-run the blamed generator step with feedback, re-verify and re-package. Updates ctx."""
    cfg, work, axis = ctx.cfg, ctx.work, ctx.axis
    index = repo_map.load_or_build(cfg)
    spec = generator.Spec(ctx.instruction, ctx.spec)
    # Feedback accumulates across rounds, so a later repair cannot undo what an earlier one fixed.
    history = ctx.extra.setdefault("feedback_history", [])
    fb = decision["feedback"] if not history else (
        "Earlier review rounds (all of this still applies):\n" + "\n".join(history)
        + "\n\nThis round:\n" + decision["feedback"])
    history.append(decision["feedback"])
    patch = ctx.patch
    if decision["target"] == "spec":
        spec = pipeline.step_spec(cfg, llm, axis | {"seed": axis["seed"] + "\n\nReviewer feedback on the "
                                                    "previous requirement document:\n" + fb}, index, work)
        patch = pipeline.step_solution(cfg, llm, axis, spec.instruction, index, work)
        files = pipeline.step_tests(cfg, llm, ctx.task_id, spec, index, work)
    elif decision["target"] == "solution":
        patch = pipeline.step_solution(cfg, llm, axis, spec.instruction, index, work, feedback=fb)
        files = ctx.feature_sources()
    else:
        files = pipeline.step_tests(cfg, llm, ctx.task_id, spec, index, work, feedback=fb)
    summary: dict = {}
    vr, dest = pipeline.verify_and_package(cfg, axis, spec, patch, files, work, summary)
    if not vr.ok:
        return {"ok": False, "verify": summary["verify"], "details": verify_details(vr)}
    ctx.instruction, ctx.spec, ctx.patch = spec.instruction, spec.spec, patch
    ctx.f2p, ctx.p2p = vr.fail_to_pass, vr.pass_to_pass
    return {"ok": True, "verify": summary["verify"]}


def reject(ctx: common.TaskCtx, reason: dict) -> None:
    dest = ctx.cfg.output_dir / "rejected" / ctx.task_id
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if ctx.task_dir.exists():
        shutil.move(str(ctx.task_dir), str(dest / "task"))
    common.dump(dest / "reason.json", reason)
