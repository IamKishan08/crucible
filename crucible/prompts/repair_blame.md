A generated coding task failed quality checks. Decide which generator step must be repaired:
- "tests": the requirement document and the reference solution are fine, but the hidden tests are
  too weak (a wrong implementation passes) or unfair (they assert something the document does not
  specify).
- "solution": the reference solution does not implement the document correctly.
- "spec": the requirement document itself is ambiguous or self-contradictory, so neither tests nor
  solution can be fixed alone.

Prefer the most local fix. Then write `feedback` for the step you chose: concrete, keyed by REQ,
describing behaviour only (inputs and expected outcomes). Never include implementation code.

## Requirement document (instruction.md)
{instruction}

## Failure summary (keyed by REQ)
{summary}

## Output format
Return only:
<blame_json>
{{"target": "tests" | "solution" | "spec", "reason": "...", "feedback": "- REQ-n: ...\n- REQ-m: ..."}}
</blame_json>
