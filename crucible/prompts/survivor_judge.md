You review surviving mutants for a coding task. Each mutant is a one-line change to the reference
implementation that the task's tests did NOT detect. For each one a differential run compared the
mutant with the reference on generated inputs; its result is shown.

For each mutant decide:
- "equivalent": the change cannot alter observable behaviour for ANY input (for example it only
  affects a path that is unreachable, or produces the same result by other means). Only allowed when
  the differential run found 0 differences.
- "real gap": for some input, the changed behaviour contradicts something the requirement document
  below states (a name, message, exit code, ordering, condition, validation...). The tests should
  have caught it.
- "unspecified": behaviour can change, but the document does not determine it (an internal detail,
  an input the document never mentions, or wording the document leaves open).

Be strict: choose "real gap" only if you can point to the exact requirement text that the mutant's
behaviour violates. For a real gap, also write `behaviour`: one sentence describing, in terms of the
document only (inputs and expected outcomes, no code, no line numbers), what a test must check.

## Requirement document (instruction.md)
{instruction}

## Surviving mutants
{survivors}

## Output format
Return only:
<verdicts_json>
[{{"id": "m001", "category": "equivalent" | "real gap" | "unspecified", "req": "REQ-n" or null,
   "reason": "short justification quoting the document", "behaviour": "..."}}]
</verdicts_json>
