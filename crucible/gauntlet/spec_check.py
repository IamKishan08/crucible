"""Spec sufficiency: no hidden test may assert behaviour that instruction.md does not state.

Step 1 (blind): a model that sees ONLY instruction.md lists the observable behaviours it implies.
Step 2 (judge): each assertion of the hidden tests is mapped to that list; unsupported => unfair test.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import llm
from ..models import BehaviourList, SpecCheck

BLIND = """Read this task specification for a change to the Python library Click. List every observable,
testable behaviour it implies (inputs -> outputs, errors and their messages, defaults, ordering, formatting,
interactions). Be exhaustive but only include what the text states or what follows directly from it.
Number them B1, B2, ...

=== instruction.md ===
{instruction}
=== end ==="""

JUDGE = """You audit hidden tests of a coding benchmark for FAIRNESS. A test is unfair if it asserts something
that a careful reader of the specification could not know.

Specification (the only thing the solver sees):
=== instruction.md ===
{instruction}
=== end ===

Behaviours a blind reader derived from the specification:
{behaviours}

Hidden test module:
```python
{tests}
```

For EVERY assert statement (and every pytest.raises / expected exception) in the module, output one judgement:
which behaviour ids (B..) or requirement ids (REQ-..) support it, and fair=true/false. Exact message checks are
fair only if the instruction states that exact text. Standard Click behaviour that the spec relies on
(e.g. exit code 2 for usage errors, `Error:` prefix) is fair."""


def run(task_dir: Path) -> dict[str, Any]:
    tid = task_dir.name
    instr = (task_dir / "instruction.md").read_text(encoding="utf-8")
    feature = next((task_dir / "tests" / "feature").glob("test_*.py"))
    tests = feature.read_text(encoding="utf-8")
    test_v = __import__("hashlib").sha256(tests.encode()).hexdigest()[:8]
    blist = llm.call("judge", BLIND.format(instruction=instr), BehaviourList, tag=f"{tid}:spec-blind:v1")
    btxt = "\n".join(f"{b.id}: {b.text}" for b in blist.behaviours)
    sc = llm.call("judge", JUDGE.format(instruction=instr, behaviours=btxt, tests=tests), SpecCheck,
                  tag=f"{tid}:spec-judge:{test_v}")
    unfair = [j.model_dump() for j in sc.judgements if not j.fair]
    return {"check": "spec_sufficiency", "behaviours": len(blist.behaviours), "assertions": len(sc.judgements),
            "unfair": unfair, "unfair_count": len(unfair), "passed": not unfair,
            "blind_behaviours": [b.model_dump() for b in blist.behaviours]}
