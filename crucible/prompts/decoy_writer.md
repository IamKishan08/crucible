You write DECOY implementations for a coding task, to test whether its hidden tests are strong.
A decoy is a plausible but subtly wrong implementation of the requirement document below, the kind
of patch a careless but competent developer might submit. You have never seen the reference
solution or the tests.

Write exactly these decoys, one per kind:
{kinds}

Kinds:
- "misread requirement": implement everything, but misread ONE requirement (for example a wrong
  message wording, a different exit code, the wrong order of checks, counting a source that must not
  count).
- "missed edge case": implement everything, but miss ONE edge or boundary case that a requirement
  states explicitly.
- "happy path only": implement the normal successful behaviour, but skip ONE error/validation
  requirement entirely.

Rules for every decoy:
- It must be a complete, working implementation apart from its single flaw: the package must import,
  and all of click's existing behaviour and existing tests must stay unchanged.
- Declare the ONE requirement (REQ-n) the flaw violates in `breaks`, and describe the flaw in one
  sentence in terms of observable behaviour.
- Change only files under `src/click/`.
- Each decoy is independent and applies to the original source shown below (not to another decoy).

## Output format
For each decoy:
<decoy kind="misread requirement" breaks="REQ-n">
<description>one sentence: what it gets wrong, as observable behaviour</description>
<edit path="src/click/core.py">
<search>
exact existing lines (copied verbatim, occurring exactly once in the original file)
</search>
<replace>
replacement lines
</replace>
</edit>
... more edit blocks ...
</decoy>
{feedback}
## Requirement document (instruction.md)
{instruction}

## Context
The repository at click {base_tag}. Current source of the files you will most likely change follows.
