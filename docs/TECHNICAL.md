# Crucible: technical explanation

Crucible is an automated factory that turns a real repository commit into **Harbor 0.25 feature-development tasks**. It ships a task only after the task survives a gauntlet of validity checks. This document covers the design, the assumptions, the reused components, the model choices, the variation strategy and the limitations.

## 1. Pipeline

```mermaid
flowchart LR
    A[pallets/click 8.5.1<br/>pinned SHA] --> B[baseline<br/>Docker image, 2434 p2p tests]
    A --> M[repo map<br/>AST index]
    T[taxonomy.yaml<br/>5 axes x seeds] --> P[planner<br/>novelty pre-check vs upstream main]
    M --> P
    P --> S[spec<br/>REQ-1..n, examples]
    S --> I[instruction.md]
    I --> SOL[reference solution<br/>Claude Code agent, fresh checkout]
    I --> TST[hidden tests<br/>written from the spec only]
    SOL --> V{Docker verify<br/>fail on base, pass with solution,<br/>existing suite green}
    TST --> V
    V -- problem --> R[repair<br/>fix tests or fix solution]
    R --> V
    V --> PKG[Harbor task package]
    PKG --> G[gauntlet]
    G -- quality gate fails --> R2[test repair<br/>max 2 rounds]
    R2 --> PKG
    G --> OUT[output/tasks + reports]
```

| Stage | Module | Output |
|---|---|---|
| Baseline | `crucible/baseline.py` | `output/baseline/`: image, pytest log, `pass_to_pass.json` (2434 ids) |
| Repo map | `crucible/repo_map.py` | `output/repo_map.json`: public classes and functions, signatures, extension points |
| Plan | `crucible/planner.py` + `taxonomy.yaml` | one novel seed per axis (`output/plan.json`) |
| Generate | `crucible/generator.py` | spec → `instruction.md` → solution patch → feature tests → Docker verification |
| Package | `crucible/packager.py` | `output/tasks/<id>/` (Harbor layout) |
| Gauntlet | `crucible/gauntlet/*` | `output/runs/<id>/gauntlet/*.json`, `reports/gauntlet.json` |
| Calibrate | `crucible/calibrate.py` | `reports/calibration.json`, `difficulty` written into each `task.toml` |
| Report | `crucible/report.py` | `reports/summary.md`, `reports/summary.html`, `reports/numbers.json` |

## 2. Task package

```
click-a-duration-paramtype/
├── instruction.md            # the ONLY thing the evaluated agent sees
├── task.toml                 # schema 1.4; [metadata] base_commit (40 hex), base_tag, repo, license, axis, REQs
├── environment/Dockerfile    # python:3.12-slim + Click fetched at the exact SHA; build fails if suite is red
├── solution/solve.sh         # git apply /solution/solution.patch
├── solution/solution.patch   # reference implementation (src/click only)
└── tests/
    ├── test.sh               # Harbor entry point -> run_tests.py
    ├── run_tests.py          # official reward formula; restores tests/ from base commit (anti-tamper)
    ├── crucible_outcomes.py  # pytest plugin: exact node id -> outcome
    ├── base_commit.txt
    ├── fail_to_pass.json     # feature test node ids (SWE-bench style)
    ├── pass_to_pass.json     # all 2434 baseline-passing node ids
    └── feature/test_crucible_<slug>.py   # tests named test_reqN_..., new symbols imported inside each test
```

**Reward.** If any `pass_to_pass` test fails, the reward is 0.0. Otherwise it is the share of `fail_to_pass` tests passing, and a missing test counts as failed. pytest runs once over the whole suite. The verifier always writes `reward.txt` (0.0 on internal error), so a crash can never produce a `null` reward.

## 3. Variation strategy (Meaningful Variation)

There are five orthogonal **axes**, each requiring a different *kind* of engineering change. Exactly one task ships per axis:

| Axis | Kind of change | Shipped task | Click components |
|---|---|---|---|
| A | New value type (parsing grammar + validation) | `click-a-duration-paramtype`: `click.Duration` → `timedelta` | `click.types` |
| B | Cross-parameter constraint | `click-b-option-requires-excludes`: `Option(requires=, excludes=)` | `core.Option`, `Command.parse_args` |
| C | Existing behaviour changed behind an opt-in flag | `click-c-group-prefix-matching`: `Group(prefix_matching=True)` | `Group.resolve_command` |
| D | Help/usage rendering | `click-d-command-examples-section`: `Command(examples=[...])` | `Command.format_help`, `HelpFormatter` |
| E | Runtime/testing utility (stateful interaction) | `click-e-result-prompts-log`: `Result.prompts` | `testing.CliRunner`, `termui` |

The tasks differ in behaviour, rules and interactions, not in wording. A is a pure parser. B validates relationships between parameter *sources*. C changes command dispatch. D is text layout. E records runtime state across `prompt`/`confirm` calls. `gauntlet/diversity.py` measures this: pairwise Jaccard over touched files, touched symbols and requirement vocabulary, combined into a **Variation Score** in [0, 1]. Each axis keeps backup seeds in `taxonomy.yaml`, and the planner skips seeds that exist upstream or were rejected.

## 4. Generation details

1. **Spec** (`claude-opus-5-5`): structured JSON (pydantic-validated) with 5–8 atomic REQs. Each REQ gives exact names, signatures, defaults and exact error-message text, so tests can check messages fairly. The rendered `instruction.md` also has examples, non-goals and constraints.
2. **Solution**: a Claude Code agent edits a *fresh git worktree at the base SHA, outside our repo*. Its tools are restricted to Read/Edit/Write/Glob/Grep plus `python`/`pytest`. The artifact is `git diff -- src`. Docker (network off) is the source of truth: the patch must apply and keep all 2434 existing tests green, or the agent amends its own patch with the failure list.
3. **Tests** are written from `instruction.md` **only**, never from the solution, to avoid overfitting to one implementation. Each test is verified in Docker: it must **fail on the base commit** and **pass with the solution**. On a mismatch, a test maintainer decides `fix_tests` or `solution_wrong`, and the matching artifact is regenerated. Task C exercised this automatically: a test exposed a `token_normalize_func` interaction bug in the first reference solution, and the solution was repaired without human input.
4. Every step is cached under a stable tag, so `REPLAY=1` re-executes the exact same path.

## 5. The gauntlet (Accuracy & Validation)

| # | Check | Gate | Method |
|---|---|---|---|
| 1 | Static | hard | files present, SHA is 40 hex and matches Dockerfile, verifier and config, shared verifier, f2p/p2p non-empty and disjoint, ids exist, no test leakage in the instruction, patch touches only `src/`, no network imports, no bug-fix wording, LF endings |
| 2 | Official matrix | hard | real `harbor run -a nop` = 0.0, `harbor run -a oracle` = 1.0 |
| 3 | Flakiness | hard | `harbor run -a oracle -k 3`: all 1.0 |
| 4 | Mutation | quality (≥ 0.85) | AST mutants **only on lines the solution adds** (comparison negation, boundary, and/or swap, not removal, if negation, constant +1, string swap, bool flip, return None, raise removal, statement deletion, arithmetic swap). Up to 15 per task, seeded and operator-diverse, run in the task image. Killed iff reward < 1.0. 2 killed mutants per task are cross-checked via real `harbor run` on a temp task copy |
| 5 | Decoys | quality (all rejected) | `claude-sonnet-5-5` reads only `instruction.md` and writes 3 near-miss implementations (misread requirement, missed edge case, happy path only). A decoy is valid only if the existing suite stays green; every valid decoy must score < 1.0 |
| 6 | Upstream novelty | hard | grep of the new public names in upstream `main` (src + CHANGES.md), with an LLM verdict on any hits; the main SHA is recorded |
| 7 | Traceability | quality (100%) | every REQ has ≥ 1 test and every test names a REQ (`test_reqN_...`) |
| 8 | Spec sufficiency | quality (0 unfair) | a blind reader lists the behaviours implied by `instruction.md`; a judge maps every assertion to a behaviour/REQ |
| 9 | Diversity | report | distinct axes, symbol Jaccard ≤ 0.3, Variation Score |

When a quality gate fails, `gauntlet/runner.py` builds a structured repair brief (uncovered REQs, unfair assertions, surviving mutants, passing decoy diffs) and regenerates the tests. The new tests are re-verified (fail on base, pass with solution) and repackaged, and all quality checks run again, for at most 2 rounds. Every round is logged in `output/runs/<id>/gauntlet/repair_history.json`.

## 6. Reproducibility (Working Implementation)

- **Pinned:** base SHA (asserted in the Dockerfile), Python base image tag, pytest and plugin versions from Click's `uv.lock`, mutation seed `20261206`.
- **Replay cache:** `cache/llm/` holds every model output (text entries plus agent patches with metadata). `make all REPLAY=1` runs the entire pipeline (generation, gauntlet, calibration, report) with **no API key and no Claude login**. A cache miss fails loudly (`ReplayMiss`).
- **One command:** `make all` (or `python -m crucible.cli all`). `make validate` runs only the official matrix.
- **Unit tests:** `make test` covers the reward formula (including the "missing p2p test → 0.0" rule), mutation operators, traceability, rendering and replay-miss behaviour.

## 7. Reused components

- **Harbor 0.25** for the task format and runner, unmodified. Our template starts from `harbor init` output.
- **pytest** for test execution, plus a 30-line plugin for exact node-id outcomes.
- **Click's own test suite** as the regression set.
- **Claude Code CLI** as the agentic code-editing runtime; we did not write our own edit loop.
- **git worktrees** for isolated, cheap, fresh checkouts at the base SHA.

## 8. Assumptions

- Judges have Docker and network access at *build* time (for `git fetch` of Click and `pip install`). Tests need no network.
- The `oracle` agent copies `solution/` to `/solution` and runs `solve.sh`. The verifier runs in the agent's container (`environment_mode = "shared"`).
- "Feature not upstream" is checked against Click `main` at clone time (SHA recorded).

## 9. Experiment: a "hard" difficulty profile (branch `hard-mode`, not shipped)

The blind solvers fully solve 4/5 shipped tasks, so we re-ran the whole factory with a harder spec profile. This profile required 7–10 REQs, at least 3 interactions with existing Click machinery, and changes to at least two functions. Results (evidence on the `hard-mode` branch, `reports/summary.md` there):

| | Shipped profile (main) | Hard profile |
|---|---|---|
| Official matrix / oracle ×3 | 5/5 / 5/5 | 5/5 / 5/5 |
| Mutation kill | **0.959** | 0.92 |
| Decoys rejected | **15/15** | 12/12 (3 decoys invalid: they broke existing tests) |
| Unfair tests after repair | **0** | 2 (task A) |
| Tasks fully solved by Sonnet / Haiku | 4/5 / 4/5 | 3/5 / 3/5 |

The most interesting finding: on the hard B and D tasks, **both** solvers implemented most of the feature but broke 4–6 *existing* Click tests. The official formula therefore gives them reward 0.0. Harder specs mostly made agents regress existing behaviour, which is exactly what the full-suite `pass_to_pass` set is there to catch. We shipped the standard profile because it is cleaner on every validation metric (0 unfair tests is a hard requirement for us). The hard profile shows the factory can dial difficulty up.

## 10. Limitations and next steps

- The Variation Score is lexical (Jaccard). An embedding-based semantic distance would be stronger.
- Calibration uses one blind solver (Claude Code headless, Sonnet) with 1 attempt per task, not a panel of Harbor agents with k = 3. That needs API keys inside containers.
- Mutation testing covers the solution's added lines only. Equivalent mutants (for example in `__repr__`, which no requirement specifies) are reported as survivors, not filtered.
- `docker_utils` uses bind mounts. Running the pipeline itself *inside* a container (docker-in-docker) would need `docker cp` instead.
- Next steps: a planner that proposes new seeds from the repo map and coverage, multi-repo support (zod, jsoncpp adapters) and harder multi-module tasks.
