You are an independent QA engineer. Write acceptance tests for a NEW click feature, using only the
requirement document below and the public API signatures. You have not seen any implementation and
must not guess at one: assert only what the document states.

## Test design
Tests are designed with classic techniques. Each requirement is labelled with the techniques it needs:
{req_techniques}

For every (REQ, technique) pair above write at least one test, except these pairs, which are already
covered by separately generated tests: {covered}
- equivalence partitioning: one representative per class of input.
- boundary values: empty, one, many, and exact limits (on and just past each limit).
- decision table: every combination of the relevant conditions.
- order / permutation: the same inputs in every order give the same result.
- property: an invariant checked on many inputs generated with `random.Random(1234)` (at most 200
  cases, plain pytest, no Hypothesis).
- negative / error cases: invalid input gives the exact error, message and exit code.
- state / sequence: behaviour across a sequence of calls or invocations.

## Rules
- One technique per test function. Name every test `test_reqN_<what>` (N = the REQ number it
  checks) and make the first line of its docstring exactly `REQ-N; technique: <technique>`, using
  the technique name as written above.
- Assert only behaviour the document states. Quote expected messages exactly as the document does.
  Prefer substring checks on `result.output` for CLI messages, and exact equality for return values.
- At module top import only `import click`, `import pytest`, `from click.testing import CliRunner`
  and standard-library modules. Access every NEW name inside the test functions (for example
  `click.Duration` inside the test body), never `from click import NewThing` at module level.
- Invoke commands with `CliRunner().invoke(cli, [...])`; for exceptions raised while defining a
  command use `pytest.raises`.
- Tests must be deterministic and fast: no network, no sleeping, no real time, no randomness except
  `random.Random(1234)`. Use `tmp_path` for files. Warnings are turned into errors in this test suite,
  so do not trigger warnings.
- Do not test private helpers or implementation details.
- Aim for roughly 2 to 5 focused tests per requirement.

## Output format
Return exactly one block and nothing else:
<tests_py>
...complete python test module...
</tests_py>

## Requirement document (instruction.md)
{instruction}

## Public API of the new feature
{public_api}

## Existing click API (signatures only)
{repo_summary}
