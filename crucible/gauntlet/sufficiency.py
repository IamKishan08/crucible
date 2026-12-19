"""Check 8: spec sufficiency. An LLM judge (sees instruction.md + the hidden tests, never the solution)
confirms every test function asserts only what instruction.md specifies. Gate: 0 unfair tests."""

from __future__ import annotations

import json

from .. import generator
from . import common


def run(ctx: common.TaskCtx, llm) -> dict:
    srcs = ctx.feature_sources()
    fns = [fn | {"module": m} for m, s in srcs.items() for fn in common.test_functions(s)]
    index = "\n".join(f"- {f['name']} ({f['req']}; {f['technique']})" for f in fns)
    tests = "\n\n".join(f"### {m}\n```python\n{s}```" for m, s in srcs.items())
    prompt = generator._prompt("sufficiency_judge", instruction=ctx.instruction, index=index, tests=tests)
    verdicts, problems = {}, []
    for attempt in range(2):
        p = prompt if not problems else prompt + "\n\n## Problems with your previous answer\n" + "\n".join(problems)
        res = llm.call("sufficiency_judge", p, max_tokens=16000)
        try:
            data = json.loads(generator._block(res.text, "verdicts_json"))
            verdicts = {v["test"]: v for v in data if isinstance(v, dict) and v.get("test")}
        except (json.JSONDecodeError, generator.GenerationError) as e:
            problems = [f"- output was not valid: {e}"]
            continue
        missing = [f["name"] for f in fns if f["name"] not in verdicts]
        problems = [f"- you did not judge: {', '.join(missing)}"] if missing else []
        if not problems:
            break
    rows = []
    for f in fns:
        v = verdicts.get(f["name"], {})
        rows.append({"test": f["name"], "req": f["req"], "verdict": v.get("verdict", "unjudged"),
                     "source": v.get("source", ""), "reason": v.get("reason", "")})
    unfair = [r for r in rows if r["verdict"] != "fair"]
    result = {"judged": len(rows), "fair": len(rows) - len(unfair), "unfair": len(unfair),
              "unfair_tests": unfair, "verdicts": rows, "passed": not unfair and bool(rows)}
    common.dump(ctx.gdir / "sufficiency.json", result)
    return result
