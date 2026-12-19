# Technical explanation

## The problem

A coding task for evaluating AI agents is only useful if three things hold:

- the requirement is complete enough to solve;
- the tests check that requirement and nothing else;
- the tests are strong enough that a wrong solution cannot pass.

An LLM can write all three parts in minutes, and get any of them subtly wrong. Crucible treats generation
as the cheap part. Most of its code tries to prove each task wrong before it ships.

## Design decisions

**1. Generate from a one-line seed. The factory writes everything else.**
`taxonomy.yaml` holds one seed per axis, such as *"Add Option(requires=[...], excludes=[...])"*, plus a
backup seed. Everything else is written by separate model roles: the requirement document, hidden spec
model, reference solution and tests. The fail-to-pass and pass-to-pass lists, package and certificate are
computed. A human picks the kind of feature; the factory decides what it means precisely and proves it.

**2. Information isolation between roles.**

| Role | Model | Sees | Never sees |
|---|---|---|---|
| Spec writer | Opus 5.5 | repo map, relevant click source, the seed | — |
| Engineer | Opus 5.5 | `instruction.md`, the repo | tests |
| Examiner | Opus 5.5 | `instruction.md`, public API signatures | solution |
| Decoy writer | Sonnet 5.5 | `instruction.md`, original click source | solution, tests |
| Sufficiency judge | Sonnet 5.5 | `instruction.md`, tests | solution |
| Repair blame | Sonnet 5.5 | `instruction.md`, failure summary | solution code |
| Survivor judge | Sonnet 5.5 | `instruction.md`, one mutant diff, differential result | tests |

Engineer and examiner work only from `instruction.md`, as a solver would. If the requirement is
ambiguous they disagree, and the Docker verify step catches it. The static check audits the cached
prompts of the examiner and the decoy writer and fails if any solution line appears in them.

**3. Ground truth is computed, never written by a model.**
Docker runs decide which tests fail before the patch and pass after it. The full existing click suite
(2,434 tests that pass at the base commit) is the regression set. Expected results for decision tables
and permutations come from plain Python in `techniques.py`. The reward rule in `templates/grade.py`
implements G17 literally: any regression failure gives 0.0, all feature tests passing gives 1.0, and
otherwise the reward is the share of feature tests that pass.

**4. A 10-check gauntlet, with hard gates and quality gates.**
The hard gates (static, official matrix, flakiness, novelty) can only pass or fail. The quality gates
(mutation, decoys, traceability, sufficiency, technique coverage) produce a failure summary keyed by REQ.
The repair loop uses that summary. Thresholds are in `crucible.yaml`: kill rate ≥ 0.85, 3 decoys, 3 oracle
runs, 3 repair rounds.

**5. Repair by blame, with cumulative feedback.**
A cheaper model reads the failure summary and blames one step: tests, solution or spec. Only that step
reruns, with the feedback from *every* earlier round attached. Fix-1 introduced this after round 3 of Task
B undid round 1. The Docker build check has the same loop (fix-4). After 3 failed rounds the candidate
goes to `output/rejected/<id>/reason.json` and the axis switches to its backup seed.

**6. Everything is replayable.**
Every LLM call is cached under sha256(role, model, system, prompt, input files, params). With `REPLAY=1`
the pipeline only reads the cache, and a miss fails loudly with the key. Temp paths are normalised before
they enter a prompt (fix-3), so cache keys are stable. The upstream `main` snapshot used for novelty is
stored too, so the whole run replays offline. The packager is a pure function of its inputs, with no
timestamps.

**7. Tasks are standard Harbor packages.**
- `environment_mode = "separate"`: the verifier runs in a fresh container with no network. It receives
  only the agent's diff, collected as a binary-safe patch against the base commit.
- The environment Dockerfile pins the base image by digest, fetches the base commit and asserts
  `git rev-parse HEAD`. It installs click with its own test dependencies.
- Calibration uses Harbor's built-in `claude-code` agent, so the solvers run exactly the way a judge
  would run any agent.

## Variation strategy (G5)

Each axis is a different *kind* of change. This keeps the five tasks from being five versions of one
idea:

| Axis | Kind | Shipped task | What makes it different |
|---|---|---|---|
| A | New value type | `click.Duration` | parsing, bounds, exact error messages (`types.py`) |
| B | Cross-option constraint | `Option(requires=, excludes=)` | rules over supplied sources, cycle detection, decision table (`core.py`) |
| C | Flag-gated behaviour change | `Group(command_aliases=)` | resolution and help rendering, conflict errors (`core.py`) |
| D | Help rendering | `Command(see_also=)` | formatter output, sibling lookup (`core.py`) |
| E | Stateful testing utility | `Result.launches` | interception and ordered recording (`testing.py`, `termui.py`) |

Diversity is measured, not assumed. The score is Jaccard similarity over files touched, new public symbols
and REQ wording. The highest pair, C and D, scores 0.40, mostly because both edit `core.py` (as B
does). Their new symbols overlap only 0.1. Full table: [VALIDATION.md](VALIDATION.md#diversity-g5).

## Technique-driven testing

The spec writer labels every REQ with the testing techniques it needs:
- equivalence partitioning
- boundary values
- decision table
- order/permutation
- property
- negative/error cases
- state/sequence

Each test function's docstring says `REQ-N; technique: <name>`. Check 10 builds the REQ × technique
matrix and fails on any labelled pair without a test.

For rule-shaped REQs, the spec also declares a small model in `spec.json`, such as the options involved
and rules like "error if `a` is supplied without `b`". `techniques.py` then generates:
- every combination of supplied inputs (the full decision table);
- the same inputs in every order;
- seeded random cases (`random.Random(1234)`, plain pytest, no Hypothesis).

Plain Python computes the expected outcome of each case. Task B applies this in full.

## Mutation testing and decoys

Mutation testing and decoys attack the tests from two directions.

- **Mutants** are small, mechanical bugs. The factory makes AST edits, but only on lines the reference
  patch changed: flip a comparison, delete a statement, return None, change a string. A mutant is
  *killed* when the task's own grader gives it less than 1.0. Two mutants per task are re-run through
  real `harbor run` to prove the fast local loop agrees with Harbor. Survivors are classified
  automatically. *equivalent* means a differential run on generated inputs shows no difference.
  *unspecified* means no REQ covers the behaviour. *real gap* survivors go to repair.
- **Decoys** are plausible human-shaped mistakes: misreading a requirement, missing an edge case,
  covering only the happy path. Each decoy declares the REQ it breaks. It passes only if it scores below
  1.0 *and* the failing tests belong to that REQ. A decoy caught for the wrong reason counts as a failure,
  because the tests did not catch the actual mistake.

## Assumptions

- Tag 8.5.1 builds and its suite passes in `python:3.12-slim-bookworm`. Docker verify checks this on
  every build: 2,459 existing tests are collected, and the 2,434 that pass at base form the regression set.
- A feature absent from both the base commit and upstream `main` is novel (G8). The check is mechanical:
  symbols, parameters and attributes. Keyword hits are reported for review.
- `instruction.md` is the only file a solver sees. The judge confirms every assertion traces back to it.

## Reused components

- **Harbor 0.25.0**: the task format, the `nop`/`oracle` agents, the `claude-code` agent and job output.
- **click's own test suite**: the regression set.
- **pytest**: results are read from a JSON report plugin shipped inside each task (`crucible_report.py`).
- **Python `ast`**: the repo map and the mutation operators.
- **Anthropic Python SDK**: all generation calls.

## Model choices

- **Opus 5.5** writes the three artifacts that must be right: spec, solution and tests.
- **Sonnet 5.5** does the judging and auxiliary writing: blame, sufficiency, survivor classification and
  decoys. These need good reading more than deep generation.
- **Haiku 5.5** is the second, weaker blind solver, which gives a difficulty spread.

Every role's model is set in `crucible.yaml`. The whole factory run used 79 live calls: 1.91M input and
0.60M output tokens. The per-role breakdown is in [MODELS_AND_TOOLS.md](MODELS_AND_TOOLS.md).

## Limitations

- Calibration is one attempt per solver model. It is indicative, not statistical.
- The decoy writer sees the original click source (so patches apply). It never sees the solution or the
  tests.
- Task images install apt packages unpinned, though the base image is pinned by digest. They fetch the
  base commit at build time, then assert its SHA.
- The sufficiency judge and survivor judge are LLMs. Their verdicts are recorded per test and per mutant,
  so a reviewer can audit them.
- `dev.sh` hard-codes the Docker Desktop host-path prefix for this machine. The plain `docker run` line in
  the README works on Linux and macOS.

## Repeatability (G23)

- `make setup` clones click into `vendor/click` and checks out the exact base SHA. It fails if the tag
  resolves to anything else.
- Every model answer is stored in `cache/llm/`, keyed by the hash of the role, model, prompt and input
  files. With `REPLAY=1`, a call missing from the cache is an error, never a live call.
- `.gitattributes` turns off line-ending conversion, so a clone on any OS reproduces the cache keys exactly.
- `make cleanroom` clones the repository into `.work/cleanroom/`, deletes `output/` and `reports/` there,
  removes every `*_API_KEY` variable and regenerates all 5 tasks with `REPLAY=1`. It then compares each
  package file by file (sha256) with `output/tasks/`, counts live model calls and reruns the Harbor matrix.
  The result is in `output/runs/cleanroom/cleanroom.json`.

## The website

`make site` writes `site/`. The content comes from the pipeline's own reports and logs: no number is typed
in by hand. The map replays the recorded logs step by step, and every step has a "Details" section. The
colours are a light green theme rather than the teal, ivory and magenta palette first planned; we changed
them after early reviews found the first palette hard to read.
