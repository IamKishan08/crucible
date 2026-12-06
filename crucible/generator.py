"""Generator: seed idea -> spec (REQs) -> reference solution (agent) -> feature tests (from spec) -> verified draft.

Every LLM step is cached under a stable tag ``<task_id>:<step>:v<n>`` so replays follow the
exact same path. Docker (the task's own verifier, network off) is the source of truth.
"""
from __future__ import annotations

import re
import textwrap
from dataclasses import asdict, dataclass, field
from typing import Any

from rich.console import Console

from . import config as C
from . import docker_utils as D
from . import llm, repo_map
from .models import Spec, TestFile, TestRepair

console = Console()

MAX_SOLUTION_ATTEMPTS = 3
MAX_TEST_ATTEMPTS = 4


@dataclass
class Draft:
    task_id: str
    axis: str
    axis_name: str
    seed: dict[str, Any]
    spec: dict[str, Any] = field(default_factory=dict)
    instruction: str = ""
    solution_patch: str = ""
    feature_name: str = ""
    feature_test: str = ""
    f2p: list[str] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    ok: bool = False
    failure: str = ""
    sol_v: int = 0
    test_v: int = 0

    def log(self, step: str, **kw: Any) -> None:
        self.history.append({"step": step, **kw})
        console.print(f"[cyan]{self.task_id}[/] {step} {kw if len(str(kw)) < 300 else str(kw)[:300]}")


# --------------------------------------------------------------------------- prompts
SPEC_PROMPT = """You are the specification writer of an automated coding-task factory.
Target repository: pallets/click at release {tag} (commit {sha}). Python, tested with pytest.

Write the specification of ONE new feature for Click (not a bug fix) that a strong engineer could
implement in 30-90 minutes. The specification will become `instruction.md`, the ONLY thing the
evaluated AI coder sees, and hidden tests will be written from it. So it must be complete and precise.

Variation axis {axis}: {axis_name} -- {axis_kind}
Seed idea:
{idea}

Difficulty target: HARD for a strong AI coding agent, achieved through DEPTH, never through vagueness.
- At least 3 requirements must pin down how the feature interacts with existing Click machinery that a
  naive implementation would miss, for example: parameter sources (command line vs envvar vs default_map
  vs default), `Context.token_normalize_func`, nested/chained groups and parent contexts,
  `resilient_parsing` / shell completion, `standalone_mode=False`, `to_info_dict()`, help formatter width
  and indentation, `show_default`, `multiple=True` / `nargs`, deprecation warnings, or `CliRunner` isolation.
- Include precisely specified tricky edge cases (ordering, de-duplication, inclusive vs exclusive bounds,
  empty inputs, repeated invocations, interaction of two new options with each other).
- A correct implementation must change at least two existing functions or classes.
- Every behaviour must still be stated explicitly and unambiguously; hidden tests may only check what you write.

Rules:
- 7 to 10 requirements, numbered REQ-1..REQ-n, each atomic and testable.
- State exact public names, import locations, signatures and defaults.
- Whenever behaviour includes an error, state the exception type and the exact message text (or the
  exact substring that must appear) so tests can check it fairly.
- Include interaction with existing Click behaviour (e.g. defaults, envvars, help output) where relevant.
- Include 2-4 concrete examples with exact expected output.
- Existing behaviour must not change unless the feature explicitly opts in.
- No network, no credentials, nothing security related.
- Keep the scope implementable in 40-250 changed lines of src/click.

Relevant part of Click's public API (AST outline of the base commit):
{outline}
"""

SOLUTION_PROMPT = """You are implementing a new feature in the Click repository in the current directory
(pallets/click at release {tag}). Implement EXACTLY the specification below.

{instruction}

Hard rules:
- Modify only files under src/click/. Do not modify or add anything under tests/ or docs/.
- Keep the change focused and idiomatic (match Click's style, type hints and docstrings).
- The package is importable via PYTHONPATH (already set). Verify with:
  python -m pytest tests -q -x -p no:cacheprovider
  A handful of existing tests can fail on this Windows host for environmental reasons (pager/terminal);
  only make sure your change does not introduce new failures.
- You may write a scratch script to try the feature, but delete it afterwards.
- When finished, reply with a 3-line summary of what you changed.
{feedback}"""

TESTS_PROMPT = """You write hidden acceptance tests for an AI-coding benchmark task on pallets/click {tag}.
You see ONLY the task instruction (the same text the evaluated AI sees), not any implementation.

=== instruction.md ===
{instruction}
=== end ===

Write ONE pytest module that verifies the requirements. Rules:
- 7 to 12 test functions; every interaction requirement gets its own dedicated test. Each test name starts with `test_reqN_` naming the requirement it verifies
  (e.g. `test_req2_rejects_unknown_unit`); a test covering two requirements may use `test_req2_req3_...`.
- Every requirement must be covered by at least one test.
- IMPORTANT: import every NEW symbol inside the test functions (not at module top), so on the unmodified
  repository each test fails individually instead of breaking collection. Top-level `import click`,
  `from click.testing import CliRunner`, `import pytest`, `import datetime` are fine.
- Only assert behaviour that the instruction states explicitly (REQs or examples). For error messages,
  only assert substrings that appear verbatim in the instruction. Do not test unspecified details.
- Make tests discriminating: cover happy paths, boundaries and error cases so that a plausible but wrong
  implementation (misread requirement, missed edge case, happy-path-only) fails at least one test.
- Deterministic, no network, no sleeps, no files outside tmp_path. Use click.testing.CliRunner for CLI
  behaviour. Click's pytest config turns warnings into errors, so do not trigger warnings.
- Do not define fixtures named `runner` (one exists in conftest); you may use it or create CliRunner().
{feedback}"""

TEST_REPAIR_PROMPT = """You maintain hidden acceptance tests for an AI-coding benchmark task on pallets/click {tag}.

=== instruction.md (the specification, the source of truth) ===
{instruction}
=== end ===

Current test module:
```python
{tests}
```

Problem observed when running it in Docker:
{problem}

Decide:
- "fix_tests" if a test is wrong, flaky, unfair (asserts something the instruction does not state),
  or incorrectly written. Return the COMPLETE corrected module in `content`, keeping the same rules
  (test_reqN_ names, new symbols imported inside functions, only instruction-stated behaviour).
- "solution_wrong" ONLY if the failure output proves the reference implementation violates an explicit
  requirement while the test is correct and fair. Leave `content` empty in that case.
"""


# --------------------------------------------------------------------------- rendering
def render_instruction(spec: Spec | dict[str, Any]) -> str:
    s = spec if isinstance(spec, Spec) else Spec.model_validate(spec)
    out = [f"# {s.title}", "", s.context.strip(), "", "## Requirements", ""]
    for r in s.requirements:
        out.append(f"- **{r.id}**: {r.text.strip()}")
    out += ["", "## Public API", ""]
    out += [f"- `{a}`" for a in s.public_api]
    out += ["", "## Examples", ""]
    for e in s.examples:
        lang = "python" if ("import " in e.code or "def " in e.code or "@click" in e.code) else "bash"
        out += [f"### {e.title}", "", f"```{lang}", e.code.strip("\n"), "```", "",
                "Expected:", "", "```text", e.output.strip("\n"), "```", ""]
    if s.non_goals:
        out += ["## Out of scope", ""] + [f"- {n}" for n in s.non_goals] + [""]
    out += ["## Constraints", "",
            "- Do not break existing behaviour: the existing Click test suite must keep passing.",
            "- Implement the feature in Click's source under `src/click/`; keep the public API exactly as specified.",
            "- Do not modify existing tests.", ""]
    return "\n".join(out)


def _strip_fences(code: str) -> str:
    m = re.search(r"```(?:python)?\s*\n(.*?)```", code, re.S)
    return (m.group(1) if m else code).strip() + "\n"


def patch_stats(patch: str) -> dict[str, Any]:
    files, added, removed = [], 0, 0
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            files.append(line[6:])
        elif line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return {"files": files, "added": added, "removed": removed, "changed": added + removed}


# --------------------------------------------------------------------------- steps
def write_spec(d: Draft, version: int = 1, extra: str = "") -> None:
    rm = repo_map.ensure()
    comps = {"A": ["types.py", "__init__.py"], "B": ["core.py"], "C": ["core.py"],
             "D": ["formatting.py", "core.py", "decorators.py"], "E": ["testing.py", "termui.py"]}[d.axis]
    axis = next(a for a in C.axes() if a.id == d.axis)
    prompt = SPEC_PROMPT.format(tag=C.base_tag(), sha=C.base_commit(), axis=d.axis, axis_name=axis.name,
                                axis_kind=axis.kind, idea=textwrap.fill(d.seed["idea"], 100),
                                outline=repo_map.outline_text(rm, comps)[:60000]) + extra
    spec = llm.call("spec", prompt, Spec, tag=f"{d.task_id}:spec:v{version}")
    d.spec = spec.model_dump()
    d.instruction = render_instruction(spec)
    d.log("spec", version=version, reqs=len(spec.requirements), title=spec.title)


def write_solution(d: Draft, feedback: str = "") -> bool:
    d.sol_v += 1
    fb = f"\nFeedback from the previous attempt (fix this):\n{feedback}\n" if feedback else ""
    setup = {"prev.patch": d.solution_patch} if (feedback and d.solution_patch) else None
    if setup:
        fb += "\nThe previous attempt's changes are already applied in the working tree; amend them.\n"
    patch = llm.agent_edit("solution", SOLUTION_PROMPT.format(tag=C.base_tag(), instruction=d.instruction,
                                                              feedback=fb),
                           tag=f"{d.task_id}:solution:v{d.sol_v}", name=f"{d.task_id}-sol{d.sol_v}",
                           diff_paths=["src"], setup=setup)
    if setup:
        patch = _combine(d.solution_patch, patch)
    stats = patch_stats(patch)
    if not patch.strip():
        d.log("solution", version=d.sol_v, ok=False, reason="empty patch")
        return False
    det = D.evaluate(patch, {})
    ok = det["applied"] and not det.get("pass_to_pass_failed")
    d.log("solution", version=d.sol_v, ok=ok, **stats,
          p2p_failed=list(det.get("pass_to_pass_failed", {}))[:10])
    if ok:
        d.solution_patch = patch
    else:
        d.solution_patch = patch  # keep for amendment
        d.failure = "solution breaks existing tests: " + ", ".join(list(det.get("pass_to_pass_failed", {}))[:10])
    return ok


def _combine(prev: str, delta: str) -> str:
    """Apply ``delta`` on top of ``prev`` in a scratch worktree and return the combined diff vs base."""
    import subprocess

    wt = llm.make_worktree("combine-" + D.new_id())
    try:
        for p in (prev, delta):
            if p.strip():
                pf = wt / ".x.patch"
                C.write(pf, p)
                subprocess.run(["git", "-C", str(wt), "apply", "--whitespace=nowarn", str(pf)], check=True)
                pf.unlink()
        return llm.git_diff(wt, ["src"])
    finally:
        llm.remove_worktree(wt)


def write_tests(d: Draft, feedback: str = "") -> None:
    d.test_v += 1
    fb = f"\nAdditional guidance for this revision:\n{feedback}\n" if feedback else ""
    tf = llm.call("tests", TESTS_PROMPT.format(tag=C.base_tag(), instruction=d.instruction, feedback=fb),
                  TestFile, tag=f"{d.task_id}:tests:v{d.test_v}")
    d.feature_test = _strip_fences(tf.content)
    d.feature_name = D.feature_file_name(d.seed["slug"])


def check_tests(d: Draft) -> tuple[bool, str]:
    """Tests must all fail on the base commit and all pass with the solution (p2p green)."""
    name = d.feature_name
    base = D.evaluate("", {name: d.feature_test})
    base_feat = D.feature_outcomes(base, name)
    sol = D.evaluate(d.solution_patch, {name: d.feature_test})
    sol_feat = D.feature_outcomes(sol, name)
    collect_err = [k for k in sol["outcomes"] if k.startswith("__collect_error__") and name in k]
    problems = []
    if base.get("timeout") or sol.get("timeout"):
        where = "on the unmodified repository" if base.get("timeout") else "with the reference implementation"
        problems.append(f"The test run HUNG {where} and was killed after {D.EVAL_TIMEOUT}s. Some test loops "
                        "forever (e.g. click.confirm/click.prompt re-asking on invalid input, or reading input "
                        "that never arrives). Make every test terminate: always provide valid, finite input.")
    elif collect_err or not sol_feat:
        problems.append("The test module failed to import/collect.")
    passing_on_base = [k for k, v in base_feat.items() if v == "passed"]
    if passing_on_base:
        problems.append("These tests PASS on the unmodified repository, so they do not test the new feature "
                        f"(they must fail before the feature exists): {passing_on_base}")
    failing_with_sol = [k for k, v in sol_feat.items() if v != "passed"]
    if failing_with_sol:
        problems.append(f"These tests FAIL with the reference implementation applied: {failing_with_sol}")
    if sol.get("pass_to_pass_failed"):
        problems.append(f"Existing tests broke: {list(sol['pass_to_pass_failed'])[:10]}")
    n = len(sol_feat)
    if n and n < C.cfg()["thresholds"]["min_feature_tests"]:
        problems.append(f"Only {n} tests; write at least {C.cfg()['thresholds']['min_feature_tests']}.")
    d.log("tests", version=d.test_v, n=n, failing_on_base=len(base_feat) - len(passing_on_base),
          passing_with_solution=n - len(failing_with_sol), ok=not problems)
    if problems:
        return False, "\n".join(problems) + "\n\nPytest output with the reference implementation:\n" + \
            D.short_failures(sol, 4000)
    d.f2p = sorted(sol_feat)
    return True, ""


def repair_tests(d: Draft, problem: str) -> str:
    """Ask the test maintainer to fix tests or blame the solution. Returns the verdict."""
    rep = llm.call("tests", TEST_REPAIR_PROMPT.format(tag=C.base_tag(), instruction=d.instruction,
                                                      tests=d.feature_test, problem=problem[:7000]),
                   TestRepair, tag=f"{d.task_id}:tests-repair:v{d.test_v}")
    d.log("tests-repair", version=d.test_v, verdict=rep.verdict, reason=rep.reason[:200])
    if rep.verdict == "fix_tests" and rep.content.strip():
        d.test_v += 1
        d.feature_test = _strip_fences(rep.content)
    return rep.verdict


def generate(axis_id: str, seed: dict[str, Any]) -> Draft:
    axis = next(a for a in C.axes() if a.id == axis_id)
    tid = f"click-{axis_id.lower()}-{seed['slug']}"
    d = Draft(task_id=tid, axis=axis_id, axis_name=axis.name, seed=seed)
    write_spec(d)

    # reference solution
    feedback = ""
    for _ in range(MAX_SOLUTION_ATTEMPTS):
        if write_solution(d, feedback):
            break
        feedback = d.failure
    else:
        d.failure = "could not produce a solution that keeps the existing suite green"
        return d
    st = patch_stats(d.solution_patch)
    th = C.cfg()["thresholds"]
    if not (th["min_patch_lines"] <= st["changed"] <= th["max_patch_lines"] * 1.6):
        d.log("size-check", ok=False, **st)

    # feature tests from the spec
    write_tests(d)
    for attempt in range(MAX_TEST_ATTEMPTS):
        ok, problem = check_tests(d)
        if ok:
            d.ok = True
            break
        verdict = repair_tests(d, problem)
        if verdict == "solution_wrong":
            if not write_solution(d, "Hidden acceptance tests (derived from the spec) fail against your "
                                     "implementation:\n" + problem[:6000]):
                d.failure = "solution repair failed"
                return d
    else:
        d.failure = "tests never satisfied fail-on-base / pass-with-solution"
    save_state(d)
    return d


def save_state(d: Draft) -> None:
    gdir = C.GEN / d.task_id
    C.write_json(gdir / "draft.json", asdict(d))


def load_state(task_id: str) -> Draft | None:
    data = C.read_json(C.GEN / task_id / "draft.json")
    return Draft(**data) if data else None
