You are a senior maintainer of the Python library **click** writing the requirement document for a
NEW feature, to be implemented on top of click at commit {base_commit} (tag {base_tag}).
An engineer will implement it from your document alone, and an independent examiner will write
acceptance tests from your document alone. Neither will ever talk to you. Everything they need must
be in the document, stated precisely enough that two independent people produce compatible work.

## Feature seed
Axis: {axis} ({kind})
Seed: {seed}

## What to write

### Part 1: `instruction.md` (shown to the implementer)
- Title, then a short plain-language summary (2 to 4 sentences) of what the feature is for.
- A "Requirements" section with numbered requirements `REQ-1` ... `REQ-n` (aim for 6 to 10). Each
  requirement is one testable statement of observable behaviour. Be exact about:
  - public names, where they live (module, and whether exported from the top-level `click`
    package), constructor/parameter names, types and default values;
  - return values and types;
  - exact error message texts (quote them verbatim), exception classes, and CLI exit codes
    (click's usage errors exit with code 2 and print `Error: <message>` to the output);
  - precedence and ordering rules whenever more than one outcome could apply (for example which
    error is reported first when several rules are violated);
  - what happens at boundaries (empty, one, many, limits) and with invalid input.
- An "Examples" section with short, runnable code snippets and their exact expected output.
- Existing behaviour must not change when the feature is not used. Say so explicitly.
- Plain language. Do NOT mention tests, test files, grading, a reference solution, or words such
  as "bug", "fix", "regression", "broken". This is new feature work, not a bug fix.
- Nothing may require network access, credentials, new third-party dependencies, or platform-specific
  behaviour. Standard library only.
- Keep it implementable as one focused change to click's source (roughly 50 to 250 lines).

### Part 2: `spec.json` (hidden metadata, never shown to the implementer)
A JSON object:
```
{{
  "reqs": [{{"id": "REQ-1", "title": "short title",
            "techniques": ["equivalence partitioning", ...]}}, ...],
  "public_api": ["signature or attribute of every new or changed public API, with module path"],
  "technique_models": [ ... ],
  "demo": {{"files": {{"demo.py": "<python source of a tiny click program using the feature>"}},
           "commands": [{{"title": "short caption", "argv": ["python", "demo.py", "..."]}}, ...]}}
}}
```
- `techniques`: label every REQ with each technique it genuinely needs, chosen ONLY from:
  "equivalence partitioning", "boundary values", "decision table", "order / permutation",
  "property", "negative / error cases", "state / sequence".
- `technique_models`: use these when a REQ is about rules over WHICH command-line inputs the user
  supplied (for example option dependencies or conflicts). Then the decision table and permutation
  cases are generated and their expected outcomes computed by a program from your model, so the
  model must agree exactly with instruction.md. Schema of one model:
  ```
  {{"kind": "supplied_rules",
   "name": "python_identifier",
   "decision_table_req": "REQ-k",            // REQ labelled "decision table"
   "permutation_req": "REQ-m",               // REQ labelled "order / permutation" (optional)
   "command_source": "python source that defines a click command named `cli` using the feature; on success it must print the success_output line",
   "inputs": {{"name": ["--opt", "value"], ...}},   // 2 to 5 inputs; argv tokens that supply each input
   "rules": [{{"type": "requires", "if": "a", "then": "b", "message": "exact error text"}},
             {{"type": "excludes", "if": "a", "then": "c", "message": "exact error text"}}],
   "success_output": "ok",
   "error_exit_code": 2,
   "permutation_cases": [["a", "b"], ["a", "b", "c"]]}}
  ```
  Rule semantics: `requires` is violated when input `if` is supplied and `then` is not; `excludes`
  is violated when both are supplied. Each `message` must be the exact text instruction.md says is
  printed for that violation. If instruction.md defines which violation is reported first, the
  generated check only asserts that at least one violated rule's message appears and that messages of
  non-violated rules do not appear. Use `technique_models` only where these semantics fit exactly;
  otherwise use an empty list.
- `demo`: 2 to 3 commands that show the feature working (run from the directory containing the demo
  files, with only click installed). Before the feature exists they will fail; after, they show it.

## Output format
Return exactly two blocks and nothing else:
<instruction_md>
...markdown...
</instruction_md>
<spec_json>
...json...
</spec_json>

## Context: click at {base_tag}
Outline of the package (signatures only):
{repo_summary}

Full source of the files most relevant to this feature follows.
