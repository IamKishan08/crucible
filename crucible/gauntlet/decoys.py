"""Check 5: decoys.

The decoy writer (sees instruction.md + the ORIGINAL click source only; never the solution, tests or
spec.json) writes 3 plausible-but-wrong patches, one per kind, each declaring the REQ it breaks.
Each decoy runs against the full suite in the task container. A decoy is
  invalid            : does not apply / import, or breaks click's existing tests -> regenerated
  rejected (right)   : reward < 1.0 and the failing feature tests include the declared REQ
  rejected (wrong)   : reward < 1.0 but no failing test maps to the declared REQ -> repair
  accepted           : reward 1.0 -> the tests miss the flaw -> repair
"""

from __future__ import annotations

import re

from .. import edits, generator
from . import common

KINDS = ("misread requirement", "missed edge case", "happy path only")
DECOY_RE = re.compile(r'<decoy kind="([^"]+)" breaks="(REQ-\d+)">\s*<description>(.*?)</description>(.*?)</decoy>',
                      re.S)
MAX_ROUNDS = 3


def parse(text: str) -> list[dict]:
    return [{"kind": k.strip(), "breaks": b, "description": " ".join(d.split()), "edits": body}
            for k, b, d, body in DECOY_RE.findall(text)]


def write(ctx: common.TaskCtx, llm, kinds: list[str], feedback: str) -> list[dict]:
    from ..pipeline import make_patch
    fb = f"\n## Problems with previous decoys (fix them)\n{feedback}\n" if feedback else ""
    prompt = generator._prompt("decoy_writer", kinds="\n".join(f"- {k}" for k in kinds), feedback=fb,
                               instruction=ctx.instruction, base_tag=ctx.cfg.base_tag)
    files = generator.source_files(ctx.cfg, ctx.axis["target_files"])
    res = llm.call("decoy_writer", prompt, files=files)
    out = []
    for d in parse(res.text):
        if d["kind"] not in kinds or d["breaks"] not in ctx.req_ids:
            continue
        try:
            d["patch"] = make_patch(ctx.cfg, d["edits"])
            d["error"] = None
        except edits.EditError as e:
            d["patch"], d["error"] = None, str(e)[:1500]
        d["llm_key"] = res.key
        out.append(d)
    return out


def run(ctx: common.TaskCtx, llm) -> dict:
    n = int(ctx.cfg.thresholds.get("decoys_per_task", 3))
    wanted = list(KINDS[:n])
    have: dict[str, dict] = {}
    history = []
    feedback = ""
    work = ctx.gdir / "decoys"
    for rnd in range(1, MAX_ROUNDS + 1):
        missing = [k for k in wanted if k not in have]
        if not missing:
            break
        fresh = write(ctx, llm, missing, feedback)
        problems = []
        for k in missing:
            if not any(d["kind"] == k for d in fresh):
                problems.append(f"- {k}: no decoy of this kind was returned in the required format")
        bad = [d for d in fresh if d["error"]]
        for d in bad:
            problems.append(f"- {d['kind']}: {d['error']}")
        good = [d for d in fresh if not d["error"]]
        if good:
            files = {f"decoy{i}.patch": d["patch"] for i, d in enumerate(good)}
            cands = [{"id": f"decoy{i}", "patch": f"decoy{i}.patch"} for i in range(len(good))]
            res = common.evaluate(ctx, cands, "full", work / f"round{rnd}", files)
            for i, d in enumerate(good):
                r = res[f"decoy{i}"]
                g = r["grading"]
                d["reward"] = g["reward"]
                d["regression_failed"] = g["regression_failed"]
                d["failed_reqs"] = sorted({common.req_of_nodeid(t) or "?" for t in g["feature_failed"]})
                d["feature_failed"] = len(g["feature_failed"])
                d["failure_examples"] = r["failure_details"]
                if "apply_error" in r:
                    problems.append(f"- {d['kind']}: patch does not apply: {r['apply_error'][:300]}")
                elif g["regression_failed"]:
                    problems.append(f"- {d['kind']}: it breaks {len(g['regression_failed'])} of click's existing "
                                    f"tests (e.g. {g['regression_failed'][:3]}); a decoy must keep them green")
                else:
                    have[d["kind"]] = d
        history.append({"round": rnd, "requested": missing, "problems": problems})
        feedback = "\n".join(problems)

    decoys = []
    for k in wanted:
        d = have.get(k)
        if d is None:
            decoys.append({"kind": k, "status": "invalid", "valid": False})
            continue
        if d["reward"] is not None and d["reward"] >= 1.0:
            status = "accepted"            # tests missed the flaw
        elif d["breaks"] in d["failed_reqs"]:
            status = "rejected_right_reason"
        else:
            status = "rejected_wrong_reason"
        decoys.append({k2: d.get(k2) for k2 in ("kind", "breaks", "description", "reward", "feature_failed",
                                                 "failed_reqs", "failure_examples", "patch", "llm_key")}
                      | {"status": status, "valid": True})
    result = {
        "decoys": decoys,
        "generation_rounds": history,
        "all_valid": all(d["valid"] for d in decoys),
        "all_rejected_right_reason": all(d["status"] == "rejected_right_reason" for d in decoys),
    }
    result["passed"] = result["all_valid"] and result["all_rejected_right_reason"]
    common.dump(work / "decoys.json", result)
    return result
