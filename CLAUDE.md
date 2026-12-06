# CLAUDE.md — Crucible: Innodata AI Hackathon (Track 1) build plan

You are Claude Code, working in an **empty folder**. Your job is to build, validate and package a complete hackathon submission from scratch, following this file. Read it fully before writing any code. This file is the single source of truth: if something here conflicts with your defaults, this file wins. If something here conflicts with the **official Harbor docs or the hackathon guide**, the official source wins: note the conflict in `docs/DECISIONS.md` and continue.

Team: **Vektor Labs** (lead: Kishan J, GitHub `IamKishan08`).
Hard deadline: **Sun 6 Dec 2026, 11:55 PM IST**. Internal deadline: **submit by 10:30 PM IST** (buffer for upload issues).

> ## ⚡ SPRINT MODE: it is Sunday ~12:00 PM IST and we have ~12 hours. Read this box first.
> 1. **First action:** check the folder's current state. If `PROGRESS.md` or code exists, **continue from there**; never restart work that's already done. Print a 5-line status, then follow §10 (Sunday sprint schedule).
> 2. **No API key is required.** The pipeline's LLM backend is the **Claude Code CLI in headless mode** (`claude -p`), which uses the human's existing Claude Code login. See §6.2. `ANTHROPIC_API_KEY` is optional (`CRUCIBLE_LLM_BACKEND=sdk`).
> 3. **Priority order. Never sacrifice a higher item for a lower one:**
>    - P0: one task passing real `harbor run` nop=0.0 / oracle=1.0
>    - P1: 5 tasks (one per axis) all passing the matrix
>    - P2: replay cache + one-command `make all REPLAY=1` + clean-room test
>    - P3: README + VALIDATION + TECHNICAL + MODELS_AND_TOOLS
>    - P4: flakiness ×3 + mutation testing
>    - P5: decoys + traceability + novelty
>    - P6: spec_check, diversity score, calibration, HTML report
> 4. **Time-box everything.** If a step blows its window by 30 min, take the simplest version that works, log the shortcut in `docs/DECISIONS.md`, and move on.
> 5. **Work fast:** batch shell commands, reuse the first working task as the template, run Docker builds in parallel where safe, and don't gold-plate.
> 6. The human needs ~1 hour at the end for the **demo video and deck PDF**. Have their scripts and content ready by **8:30 PM**.

---

## 0. TL;DR (what wins)

We are entering **Track 1 — Coding Task Factory** with repo **`pallets/click`**.

We build **Crucible**, a *self-auditing* task factory. It generates 5 genuinely different feature-development tasks as **Harbor 0.25.x** packages, and ships a task only if it survives an automated **gauntlet**:

1. nop run = **0.0** and oracle run = **1.0**, the oracle repeated **3×** (to catch flaky tests)
2. **Mutation testing**: tests must kill ≥ 85% of mutants of the reference solution
3. **Decoy rejection**: LLM-written *plausible-but-wrong* implementations must all score < 1.0
4. **Requirement ↔ test traceability**: every test maps to a numbered requirement and every requirement has a test
5. **Spec-sufficiency check**: no hidden test asserts behaviour that `instruction.md` doesn't state
6. **Upstream novelty check**: the feature does not already exist in Click's newer upstream code
7. **Diversity check**: the 5 tasks differ in axis, touched modules and behaviour

Failures go back to the generator for automatic repair, with **no hand edits**. Every LLM call is **cached and replayable**, so judges can reproduce the whole pipeline **without API keys**. We finish with a **difficulty calibration** (real coding agents run on our tasks) and an auto-generated **validation report**.

---

## 1. The hackathon (facts, from the official pages; do not change them)

- **Event:** Innodata AI Hackathon 2026 (Hack2skill). Prize pool ₹10L (₹5L / ₹3L / ₹2L). Finale: live pitch in New Delhi, 20 Dec 2026.
- **Timeline:**
  - Submission closes 6 Dec, 11:55 PM IST
  - Evaluation 7–14 Dec
  - Shortlist announced 14 Dec
  - Mentor connect 15 Dec
  - Finale 20 Dec
- **Team size:** 1–4.

### 1.1 Judging weights (public event page)

| Criterion | Weight | How Crucible scores it |
|---|---|---|
| Working Implementation | 25% | One-command run (`make all`), Dockerised, replay mode with no keys needed, Harbor-native |
| Accuracy & Validation | 25% | nop/oracle matrix + flakiness ×3 + mutation + decoys + traceability, all logged |
| Meaningful Variation | 20% | 5-axis taxonomy + measured diversity score |
| Originality & Engineering | 15% | Gauntlet, decoys, spec-sufficiency check, replay cache, calibration |
| Practical Impact & Clarity | 15% | Agent calibration results (where AI coders fail), a clean report, clear docs |

The participant guide also says judges **execute submissions in a standardized Docker environment**, and that **automated pipeline reliability takes precedence over manual output corrections**. The submission form shows an **"AI Evaluation Score"**, so an automated reviewer probably screens entries first. Every doc we write must name each criterion explicitly and point to evidence.

### 1.2 Track 1 rules (participant guide; obey them strictly)

- Build an **automated factory pipeline**, not hand-crafted tasks. It reads the repo and produces feature-development task packages.
- Tasks must be **new features or changes to existing behaviour**. **Bug-fix tasks are out of scope.**
- Every task starts from a **real, unmodified commit** where **all existing tests pass**. A release tag is ideal.
- The full **40-character commit hash** goes in `task.toml` under **`base_commit`**.
- **Generated features must not exist upstream.**
- Produce **5 distinct, substantively different tasks** from the one repo. Differences must be in behaviour, rules or interactions. Rewording or renaming does not count.
- The pipeline can be written in any language (we use Python). **Tasks must run with Click's own language, dependencies and test runner** (Python + pytest).
- Allowed repos: only `pallets/click`, `colinhacks/zod` or `open-source-parsers/jsoncpp`. We use **click**.
- Harbor version: **`pip install "harbor==0.25.*"`**. Docker must be running. Model API keys come from environment variables only.
- **Package layout:** each task is one folder containing:
  - `instruction.md`: the **only** file the evaluated AI sees
  - `solution/`: the reference implementation as a **code patch**
  - `tests/`: new feature tests, the list of existing regression tests, test runners, plus **`tests/fail_to_pass.json`** and **`tests/pass_to_pass.json`** (SWE-bench style)
  - `environment/`: a **Dockerfile** that builds the repo at the recorded commit
  - `task.toml`: metadata including repo, `base_commit` and licensing
- **Validation matrix** (the judges will run exactly these):
  - `harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y` → expected reward **0.0**
  - `harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y` → expected reward **1.0**
- **Reward formula:**
  - If **any regression test fails**, reward = 0.0.
  - Else if all feature tests pass, reward = 1.0.
  - Otherwise reward = the share of feature tests passing.
  - A `null` reward means an environment crash, which counts as a failure for us.
- **Required deliverables:**
  1. Runnable source code: a clean repo with full setup and run instructions
  2. Sample outputs: inspectable task packages tagged to their starting commits
  3. Validation evidence: test logs, execution metrics, failure cases, and documented manual fixes. **Mutation testing is strongly recommended.**
  4. Technical explanation: design decisions, assumptions, reused components, **model choices**, and the variation strategy
  5. Walkthrough demo: a video showing the pipeline running end to end
- **Security scope:**
  - No tasks that create or exploit vulnerabilities, and no malicious code.
  - **No tests that need network access or real credentials.**
- **Declare every model and coding tool used** (including Claude Code) in the technical docs.

### 1.3 Submission form fields (Hack2skill)

1. Challenge: **Coding Task Factory**
2. Prototype Brief: **max 1024 characters** (draft in `docs/SUBMISSION_FORM.md`)
3. Technology Stack: max 1024 characters
4. GitHub public repo link (https)
5. Demo video link (YouTube unlisted or Google Drive, publicly viewable)
6. Solution deck: **PDF, max 5 MB**, made on the official template: https://docs.google.com/presentation/d/1fXZJ86GvJ-UnR4C7CkeWoTnzNqC7-gznV7efty8Su50

Official references:
- Participant guide: https://docs.google.com/document/d/1dk_C057AJFQsL5UzmNZ1YoQB7AWSml7go0NUrX-UrCM
- Harbor docs: https://docs.harborframework.com (machine-readable: https://docs.harborframework.com/llms.txt)
- Click repo: https://github.com/pallets/click

---

## 2. Why Click and Track 1 (record this in `docs/DECISIONS.md`)

- **Track 1 over Track 2:** all the official resources (repos, Harbor, the validation matrix) target Track 1, so validity can be proven mechanically. That makes the 25% + 25% criteria the most winnable.
- **Click over zod/jsoncpp:**
  - It installs with `pip install -e .`, so Docker builds are fast and reliable. That matters because judges re-run everything.
  - pytest gives stable per-test node IDs for clean `fail_to_pass`/`pass_to_pass` lists.
  - The whole test suite runs in seconds, so we can use the **full existing suite** as the regression set: maximum protection at no real cost.
  - zod's pnpm monorepo builds slowly and is network-heavy. jsoncpp's ctest has coarse test granularity.

---

## 3. Operating rules for you (Claude Code)

1. **Ship the walking skeleton first.** Before any automation, get ONE hand-checked task passing nop = 0.0 and oracle = 1.0 under real `harbor run`. That task becomes the template. Never let the pipeline get ahead of a working Harbor round-trip.
2. **Verify, don't assume.** For any Harbor detail (the `task.toml` schema, agent names, flags, output layout), check `harbor --help`, `harbor task init`, and the docs at `docs.harborframework.com/llms.txt`. Record what you found in `docs/DECISIONS.md`.
3. **Use shared verification.** Set `[verifier] environment_mode = "shared"` in `task.toml`. Harbor's *separate* verifier starts a fresh copy of the environment and **does not inherit the agent's file changes**, which would break grading of code edits. Confirm this against the docs.
4. **Keep it deterministic.**
   - Pin the base commit, the Python base image (by tag, ideally by digest), and test dependency versions.
   - Make no network calls at test time; install everything at image build time.
   - Seed every random choice.
5. **Cache every LLM call** (see §6.2) and commit the cache, so `make all REPLAY=1` reproduces the outputs exactly without keys.
6. **Never commit secrets.** Ship `.env.example` only, and add `.env` to `.gitignore`.
7. **No hand edits to generated tasks.** If you must intervene, log it in `docs/VALIDATION.md` → "Manual interventions" (the guide asks for this). Target: zero.
8. **Work in small commits** with clear messages. Push to GitHub early (private until final, then public).
9. **Track progress** in `PROGRESS.md` with checkboxes (§10). Update it after each milestone so the team can see status.
10. Stop and ask the human only for decisions that can't be undone: making the repo public, final submission, or spending a lot of API credits (> ~$30).

---

## 4. Environment setup (first 30 minutes)

```bash
# prerequisites: Docker running, git, Python 3.11+ (3.12 preferred)
python -m venv .venv && source .venv/bin/activate
pip install "harbor==0.25.*" pyyaml jinja2 rich typer pytest unidiff pydantic
harbor --version          # must be 0.25.x
docker info >/dev/null && echo docker-ok
claude --version && claude -p "reply with OK" --output-format json   # headless CLI works with the existing login
```

- Create `.env.example` with:
  - `CRUCIBLE_LLM_BACKEND=cli` (the default; uses `claude -p`)
  - `CRUCIBLE_MODEL=` (optional; passed as `--model` when set)
  - `ANTHROPIC_API_KEY=` (only needed for `CRUCIBLE_LLM_BACKEND=sdk`)
- The LLM provider sits behind `crucible/llm.py`. Keep it swappable and log the backend and model on every call.
- Check the exact CLI flags with `claude --help` (e.g. `-p`, `--output-format json`, `--model`, `--allowedTools`, `--max-turns`, `--append-system-prompt`). Record them in DECISIONS.md.

### 4.1 Pick and verify the base commit

```bash
git clone https://github.com/pallets/click work/click
cd work/click && git tag --sort=-creatordate | head -20
```

- Choose the **latest stable release tag** (no `rc`, `a` or `b`) whose suite passes in our Docker image.
- Record the tag and full 40-character SHA (`git rev-parse <tag>^{commit}`) in `crucible.yaml`.
- Prove it: build the environment image, run `pytest -q` inside it, and save the log to `output/baseline/pytest_baseline.log` plus a count of passing tests.
- **Also clone upstream `main`** into `work/click-main`. The novelty check (§7.6) uses it.

---

## 5. Repository layout to create

```
crucible/                      # repo root
├── CLAUDE.md                  # this file
├── README.md                  # judge-facing: what, why, one-command run, results table
├── PROGRESS.md
├── Makefile                   # make setup | baseline | generate | gauntlet | calibrate | report | all
├── pyproject.toml
├── crucible.yaml              # repo url, base tag + SHA, model ids, thresholds, seeds, budgets
├── taxonomy.yaml              # the 5 variation axes + seed ideas (§6.3)
├── .env.example  .gitignore  LICENSE (MIT)
├── crucible/                  # the pipeline (Python package)
│   ├── cli.py                 # typer CLI: baseline, map, plan, generate, gauntlet, repair, calibrate, report, all
│   ├── config.py
│   ├── llm.py                 # Anthropic client + content-hash cache + REPLAY mode
│   ├── docker_utils.py        # build image, run cmd in container, apply patch, run pytest, parse junit
│   ├── harbor_runner.py       # wraps `harbor run` (nop/oracle/agents), parses reward from output dir
│   ├── repo_map.py            # AST index of public API + extension points; per-test coverage map
│   ├── planner.py             # picks 5 features across the 5 axes; diversity pre-check
│   ├── generator.py           # spec (REQs) → solution patch → feature tests, inside the container
│   ├── packager.py            # writes Harbor task dir from templates
│   ├── repair.py              # feeds gauntlet failures back to generator (max N rounds)
│   ├── gauntlet/
│   │   ├── matrix.py          # nop/oracle + oracle×3 flakiness, via real `harbor run`
│   │   ├── mutation.py        # AST mutants on solution's changed lines, kill rate
│   │   ├── decoys.py          # LLM wrong implementations, must score < 1.0
│   │   ├── traceability.py    # REQ ↔ test mapping
│   │   ├── spec_check.py      # blind model predicts behaviours from instruction.md only
│   │   ├── novelty.py         # feature absent in upstream main + CHANGES
│   │   ├── diversity.py       # pairwise task distance
│   │   └── static_checks.py   # schema, file presence, sha length, no network, no bugfix wording
│   ├── calibrate.py           # run real coding agents via Harbor, collect pass rates
│   └── report.py              # per-task scorecards + summary (Markdown + a single static HTML)
├── templates/task/            # Jinja templates (§6.1)
├── cache/llm/                 # committed replay cache (*.json)
├── output/
│   ├── baseline/
│   ├── tasks/<task-id>/       # FINAL 5 task packages (committed)
│   ├── rejected/              # tasks that failed the gauntlet + reasons (committed, it's evidence)
│   └── runs/                  # harbor/gauntlet logs (commit summaries; large raw logs may be zipped)
├── reports/
│   ├── summary.md  summary.html  gauntlet.json  calibration.json
├── docs/
│   ├── TECHNICAL.md  VALIDATION.md  DECISIONS.md  MODELS_AND_TOOLS.md
│   ├── DEMO_SCRIPT.md  DECK_OUTLINE.md  SUBMISSION_FORM.md
└── tests/                     # unit tests for the pipeline itself (pytest)
```

Task id format: `click-<axis-letter>-<slug>`, e.g. `click-a-duration-paramtype`.

---

## 6. Pipeline design

### 6.1 Harbor task package (template)

Generate this from `harbor task init` first, then adapt it. Keep the fields Harbor requires; add ours.

```
click-a-duration-paramtype/
├── instruction.md
├── task.toml
├── environment/Dockerfile
├── solution/solve.sh
├── solution/solution.patch
└── tests/
    ├── test.sh
    ├── run_tests.py
    ├── fail_to_pass.json
    ├── pass_to_pass.json
    └── feature/test_<slug>.py
```

**environment/Dockerfile** (sketch; pin versions):

```dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git clone https://github.com/pallets/click.git . && git checkout <BASE_SHA>
RUN pip install --no-cache-dir -e . && pip install --no-cache-dir pytest==<pinned>
# sanity: fail the build if the baseline suite is red
RUN pytest -q -p no:cacheprovider
```

The network is used at build time only. If judges' builds could hit GitHub rate limits, consider vendoring a source tarball of the exact commit into `environment/` (Click is MIT-licensed). Decide and record the choice in DECISIONS.md.

**solution/solve.sh:**

```bash
#!/bin/bash
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch   # verify the mount path Harbor uses for solution/
```

**tests/test.sh:** calls `run_tests.py`, which implements the official reward formula exactly:

1. Copy `/tests/feature/*.py` into `/app/tests/` (or run them by absolute path with `--rootdir=/app`).
2. Run `pytest /app/tests -p no:cacheprovider -q --junitxml=/logs/verifier/junit.xml` **once**.
3. Load `fail_to_pass.json` (feature test node IDs) and `pass_to_pass.json` (all baseline-passing existing test node IDs).
4. Compute the reward:
   - If any p2p test failed or errored → 0.0.
   - Else reward = passed_f2p / len(f2p).
   - A missing test counts as failed.
5. Write `/logs/verifier/reward.txt`. Also write `/logs/verifier/details.json` with per-test results, for our reports.

Notes:
- Confirm the `/tests` and `/logs/verifier` paths against the docs.
- **Feature tests must import new symbols *inside* the test functions**, not at module top. Then on the nop run each test fails on its own, and the existing suite still runs.
- Each feature test name contains its requirement id: `test_req2_rejects_negative_duration`.
- Aim for **4–8 feature tests per task**: happy path, edge cases, error messages and interaction with existing features.

**tests/pass_to_pass.json:** node IDs of all existing tests that pass at baseline, taken from the baseline junit run. Using the full suite gives the strongest regression protection and Click's suite is fast. Keep the per-test coverage map (§6.4) for the report.

**task.toml:** Harbor's required fields from `harbor task init`, plus:

```toml
[metadata]           # adapt to Harbor's schema; put custom keys where Harbor allows
repo = "https://github.com/pallets/click"
base_tag = "<tag>"
base_commit = "<40-char sha>"
license = "BSD-3-Clause"   # Click's license, verify in LICENSE.txt; our pipeline is MIT
task_type = "feature"
axis = "A"
requirements = ["REQ-1", "REQ-2", "..."]
generator_model = "<model id>"
difficulty = "<filled after calibration>"

[verifier]
environment_mode = "shared"
```

**instruction.md** format (this is the only thing the evaluated AI sees):
- Title, then a context paragraph (which Click component, and why a user would want this)
- **Requirements**: numbered `REQ-1 … REQ-n`, each atomic and testable. Include exact public names and signatures, exact error-message text if tests check it, and defaults.
- **Examples**: 2–4 concrete usage snippets with expected output.
- **Constraints**:
  - "Do not break existing behaviour"
  - "Public API: …"
  - "Do not modify existing tests"
- Never mention hidden test names or file paths. Never include the solution.

### 6.2 LLM layer with replay (key for repeatability); no API key needed

**Backend `cli` (default): the Claude Code CLI in headless mode.** It uses the human's logged-in Claude Code, so no API key is needed.

- **Text/JSON calls** (`llm.call(role, prompt, schema=None)`):
  - Run `subprocess.run(["claude", "-p", prompt, "--output-format", "json", *model_args], capture_output=True, timeout=600)` and parse the `result` field.
  - When a schema is given, append "Respond with ONLY valid JSON matching this schema: …" and validate with pydantic. On a parse failure, retry up to 2× with the error appended.
  - Pass long prompts through stdin rather than argv to avoid argument-length limits; check how `claude -p` reads stdin.
- **Agentic code edits** (`llm.agent_edit(role, prompt, workdir, allowed_tools)`), used for writing solutions and tests:
  - Run `claude -p` with `cwd=workdir`, a host checkout of Click at the base SHA in an isolated temp dir with a venv where Click is installed editable.
  - Restrict tools with `--allowedTools` (e.g. `Read,Edit,Write,Bash(pytest:*),Bash(python:*)`). **Never** use `--dangerously-skip-permissions`.
  - Set `--max-turns`, e.g. 25.
  - The artifact is `git diff` of the workdir. **Cache the resulting patch/test files**, not the transcript.
  - This replaces the hand-written edit loop in §6.5 and is much faster to build.
- **Backend `sdk` (optional):** the Anthropic Python SDK, used when `CRUCIBLE_LLM_BACKEND=sdk` and `ANTHROPIC_API_KEY` is set. It's the same interface; agent edits fall back to a simple propose-a-patch / apply / test loop.

**Cache and replay (identical for both backends):**
- The cache key is a sha256 of (backend, model, role, prompt, schema, and for agent edits the base SHA plus input files).
- Store each entry in `cache/llm/<key>.json` (text) or `cache/llm/<key>/` (patch + files + meta.json). Each entry records the backend, model and a timestamp.
- `REPLAY=1` → cache only, and fail loudly on a miss. **This is how judges reproduce everything without any login or key.**
- Default mode → use the cache if there's a hit, otherwise call the model and write the cache. Re-runs after a crash cost nothing.
- **Rate limits:** a subscription can throttle. Catch non-zero exits or rate-limit messages, back off (30 s, 60 s, 120 s), and resume. Because results are cached per call, a crash never loses finished work. Run at most 2 LLM jobs in parallel.
- Log every call (role, backend, duration, cache hit/miss) to `reports/llm_calls.jsonl` and summarise it in VALIDATION.md.

### 6.3 Variation taxonomy (`taxonomy.yaml`)

There are five orthogonal axes and exactly **one shipped task per axis**. Each axis needs a different kind of change.

| Axis | Kind of change | Click components | Seed ideas (MUST pass the novelty check; replace if they exist upstream) |
|---|---|---|---|
| A | **New value type** (parsing + validation) | `click.types` | `click.Duration()`: parses `1h30m`, `90s`, `2d` into `datetime.timedelta`; supports min/max; clear errors |
| B | **Cross-parameter constraint** (rules between options) | `core.Option`, `Command.parse_args` | `requires=[...]` / `exclusive_with=[...]` on options; errors name both options; works with envvars/defaults |
| C | **Change to existing behaviour behind an opt-in flag** | `Group`, command resolution | `Group(case_insensitive=True)` or unique-prefix subcommand matching; ambiguity error lists candidates |
| D | **Help/usage rendering** | `formatting`, `Command.format_help` | `@click.command(examples=[...])` renders an "Examples" section with correct wrapping/indent; hidden when empty |
| E | **Runtime/testing utility (stateful interaction)** | `testing.CliRunner`, `termui` | `Result.prompts`: list of prompt texts shown during `invoke` (incl. confirm), in order, with defaults rendered |

Each axis keeps 2–3 backup seeds. The planner may also propose its own idea for an axis from the repo map, but it must name the axis it covers and the Click extension point it changes.

Reject any idea that:
- is a bug fix
- duplicates an existing Click feature (novelty check)
- needs network access or credentials
- relates to security exploits
- is trivial (fewer than 3 requirements, or a solution diff under ~15 changed lines)
- is huge (more than ~250 changed lines)

### 6.4 Repo map (`repo_map.py`)

- Parse `src/click/*.py` with `ast`. List public classes and functions, their signatures and docstrings, and extension points (ParamType subclasses, Option/Argument params, Context attributes, formatter methods, CliRunner/Result).
- Run the baseline suite once with `pytest --cov=click --cov-context=test` inside the container (pytest-cov is used only in this analysis image, not in the task image). Build **module → tests** and **test → lines** maps.
- Output `output/repo_map.json`. It feeds the planner prompt, so keep it summarized and under ~30k tokens.

### 6.5 Generator (`generator.py`), per planned feature

1. **Spec**: the LLM writes structured JSON `{title, context, requirements[REQ-i], examples, public_api, non_goals}`, then renders `instruction.md`.
2. **Solution**: use `llm.agent_edit` (§6.2) in a fresh host checkout at the base SHA:
   - The agent implements the spec and must keep `pytest tests` green.
   - Export with `git diff > solution.patch`. The diff must only touch `src/` (and optionally docs/CHANGES). Never touch existing tests.
   - **Then re-verify inside the Docker image**, which is the source of truth: apply the patch and run the full suite.
3. **Tests**: the LLM writes `tests/feature/test_<slug>.py` from **the spec, not the solution**, which reduces overfitting. Every test is tagged `reqN`. Then run them:
   - on the baseline: all must **fail**
   - with the solution applied: all must **pass**
   - Iterate up to 5 times.
4. Fill in `fail_to_pass.json` and `pass_to_pass.json`, then package the task (§6.1).

### 6.6 Repair loop (`repair.py`)

When a gauntlet check fails, send a structured failure summary to the right generator step:
- Weak mutation score or a decoy passing → add or strengthen tests.
- Unfair test flagged → change the test, or add the missing requirement to the spec.
- Oracle not 1.0 → fix the solution.
- Novelty fails → swap in the backup seed.

Allow at most 3 repair rounds per task. After that, move the task to `output/rejected/<id>/` with `reasons.json` and use the next seed. **Log every round.** This is our "no manual fixes" evidence.

---

## 7. The gauntlet (`crucible/gauntlet/*`): our main differentiator

Every check writes a JSON result to `output/runs/<task-id>/gauntlet/<check>.json`. A task **ships only if all checks pass**. Thresholds live in `crucible.yaml`.

1. **Static checks**:
   - all required files exist
   - `base_commit` is 40 hex characters and matches the Dockerfile
   - JSON lists are non-empty and their IDs exist
   - the instruction has REQs and leaks no test names or paths
   - the patch doesn't touch `tests/`
   - no network calls in tests (grep for `requests`, `urllib`, `socket` and similar)
   - no bug-fix wording ("fix", "bug", "regression" in the title)
2. **Validation matrix (official)**: run the real commands
   - `harbor run -p <task> -a nop -k 1 -o output/runs/<id>/nop --no-delete -y` → must be **0.0**
   - `harbor run -p <task> -a oracle -k 1 -o output/runs/<id>/oracle --no-delete -y` → must be **1.0**
   - Parse the reward from Harbor's output directory (check the layout on the first run).
3. **Flakiness**: repeat the oracle run **3×**. All must be 1.0.
4. **Mutation testing** (`mutation.py`):
   - Apply the solution in a container.
   - Generate AST mutants **only on lines added or changed by the solution patch**. Operators: comparison flips, boundary ±1, boolean negation, return-value swaps (None/True/False/empty), removed `raise`, swapped string constants, deleted statements.
   - Make up to 25 mutants per task with a fixed seed.
   - For each mutant, run the feature tests (and p2p). It is **killed** if the reward computed by `run_tests.py` is < 1.0.
   - **Kill rate ≥ 0.85**, otherwise repair.
   - Use direct `docker run` for speed. For 2 mutants per task, also confirm via Harbor by putting the mutant patch in a temp task copy's `solution/` and running the oracle, which must give < 1.0. Mention this cross-check in VALIDATION.md.
   - Report survivors with diffs, as honest failure-case evidence.
5. **Decoy rejection** (`decoys.py`):
   - A *different prompt role* (ideally a different model) reads **only `instruction.md`** and writes 3 wrong-but-plausible patches, one each for: a misread requirement, a missed edge case, and a happy-path-only implementation.
   - Each must apply cleanly and keep the existing suite green; regenerate if not.
   - **All 3 must score < 1.0.**
6. **Upstream novelty** (`novelty.py`):
   - Grep `work/click-main` (source and `CHANGES.rst`) for the new public names and key phrases.
   - Ask the LLM to judge any matches.
   - Fail if the feature already exists upstream. Record the main-branch SHA we checked against.
7. **Traceability** (`traceability.py`): every `REQ-i` has ≥ 1 test, and every feature test maps to a REQ. Output a matrix for the report.
8. **Spec sufficiency** (`spec_check.py`):
   - A blind model gets only `instruction.md` and lists the observable behaviours it implies.
   - A judge prompt maps each hidden test assertion to that list.
   - Any assertion with no source in the spec → **unfair test** → repair (fix the test or clarify the REQ).
   - Target: **0 unfair tests.**
9. **Diversity** (`diversity.py`), across the 5 shipped tasks:
   - each task covers a distinct axis
   - Jaccard overlap of touched files and of touched symbols is ≤ 0.3 per pair
   - embedding or LLM-judged semantic similarity is low
   - Output a pairwise matrix and one **Variation Score** in [0, 1], reported in README and deck.

---

## 8. Calibration: what AI coders actually do on our tasks (`calibrate.py`)

**Sprint note: this is P6, optional.** Harbor's agents may need an API key, which we don't assume. Do it only if P0–P5 are done by ~6:30 PM, and only if a key or Harbor agent works without extra setup. Otherwise use the cheap substitute: run a "blind solver" with `llm.agent_edit` on a fresh checkout using **only** `instruction.md`, then grade its patch with the task's own `run_tests.py` in Docker. Report that as "first-attempt solve rate by Claude Code (headless)". Label it honestly in the docs.

This is our Impact slide.
- Run 1–2 real coding agents through Harbor on the 5 shipped tasks. Use Harbor's built-in agents (e.g. `claude-code`, and others available); check `harbor run --help` and the Agents docs for exact names and model flags.
- Use `-k 3` if the budget allows, otherwise `-k 1`. Ask the human before spending more than ~$30.
- Record per-task pass rates and mean reward, plus a short failure analysis: which REQs were missed most, and which decoy-style mistakes the agents made.
- Write `difficulty` (easy / medium / hard by pass rate) into each `task.toml` and into `reports/calibration.json`.
- Tasks every agent solves trivially are still valid; report that honestly. If time allows, have the planner aim slightly harder.

---

## 9. Reports and docs (judges and the AI scorer read these first)

- **README.md** (top of repo, ≤ 2 screens before the details):
  1. One-line pitch and badge-style results (5/5 tasks shipped, nop 0.0 ✓, oracle 1.0 ×3 ✓, mutation kill %, decoys rejected 15/15, unfair tests 0, Variation Score)
  2. **Quick start for judges:**
     ```
     git clone … && cd crucible
     make setup
     make all REPLAY=1                 # reproduces everything, no API key needed
     make validate                     # runs the official nop/oracle matrix on output/tasks/*
     ```
  3. A table of the 5 tasks: id, axis, one-line summary, REQ count, test count, mutation kill %, calibration pass rate
  4. An architecture diagram (Mermaid)
  5. A "How this meets each judging criterion" table, mapped 1:1 to the 5 weights
  6. Links to the docs below
- **docs/TECHNICAL.md**: design decisions, assumptions, reused components (Harbor, pytest, Click), **model choices and why**, variation strategy, gauntlet design, the replay cache, limitations.
- **docs/VALIDATION.md**:
  - the matrix results table with links to logs
  - flakiness runs
  - mutation results with surviving mutants
  - decoy results
  - spec-check results
  - rejected tasks and why (failure cases)
  - repair-loop history
  - **Manual interventions: none** (or the exact list)
- **docs/MODELS_AND_TOOLS.md**: every model id, coding agent (including Claude Code used to build this) and library, with versions. This is required by the rules.
- **docs/DECISIONS.md**: the choice of track, repo, commit, shared verifier, vendored source (or not), thresholds.
- **reports/summary.html**: one self-contained static page with per-task scorecards, the diversity matrix and calibration charts. Good for the demo video.

---

## 10. SUNDAY SPRINT SCHEDULE (Sun 6 Dec, IST); keep PROGRESS.md in sync

Each window has a **hard stop**. When a window ends, ship what works, log the shortcut and move on. Commit and push at the end of **every** window. Skip any window whose work already exists.

| Window (IST) | Goal | Must be true at the end (gate) |
|---|---|---|
| **12:00–12:30** W0: setup | Check state; venv; Harbor 0.25; Docker; `claude -p` works; pick the Click release tag + 40-char SHA; clone upstream `main` | Baseline `pytest` green inside our Docker image; SHA in `crucible.yaml`; private GitHub repo created and pushed |
| **12:30–14:00** W1: **P0 walking skeleton** | Hand-build ONE task (axis A, `click.Duration`) with the full Harbor layout from §6.1: `run_tests.py` reward formula, solve.sh + patch, fail/pass JSON, `environment_mode = "shared"` | **Real** `harbor run … -a nop` → 0.0 and `-a oracle` → 1.0. Templates frozen. *Hard stop 14:30: if Harbor still fails, keep debugging ONLY this; nothing else matters.* |
| **14:00–16:30** W2: **P1 factory** | `llm.py` (CLI backend + cache + REPLAY); a short AST API summary (no coverage map); `planner.py` choosing from `taxonomy.yaml` seeds; `generator.py` (spec → agent_edit solution → tests from spec → Docker verify); `packager.py`; `harbor_runner.py` | `make generate` produces 5 tasks (one per axis) and **all 5 pass the official nop/oracle matrix**. Failing tasks retry with the backup seed. |
| **16:30–18:30** W3: **P4 + P5 gauntlet** | Static checks; oracle ×3 flakiness; AST mutation on patch lines (≤ 15 mutants/task, via direct docker run); decoys (2–3 per task); traceability (test-name REQ ids); novelty grep vs upstream main; repair loop (max 2 rounds) | `reports/gauntlet.json` exists; all 5 shipped tasks pass the thresholds (mutation ≥ 0.85 or honestly reported); rejected tasks saved in `output/rejected/` |
| **18:30–19:30** W4: **P3 docs + report** | `report.py` (Markdown summary + numbers table); README (quick start, task table, Mermaid diagram, judging-criteria table); TECHNICAL, VALIDATION, MODELS_AND_TOOLS, DECISIONS; fill real numbers into SUBMISSION_FORM | A judge can understand the whole project from README alone |
| **19:30–20:30** W5: **P2 clean room** | Fresh clone into `/tmp/cleanroom`: `make setup && make all REPLAY=1 && make validate` with **no** login/key (e.g. `CRUCIBLE_LLM_BACKEND=none`); fix breakages; P6 extras only if everything is green (diversity Jaccard score → blind-solver calibration → HTML report) | Clean-room run passes end to end; logs saved to `output/runs/cleanroom/` |
| **20:30–21:30** W6: human assets | Claude: finalise `DEMO_SCRIPT.md` with exact commands to show and `DECK_OUTLINE.md` with final numbers per slide. **Human:** record a 3–4 min video, fill the official deck template, export a PDF < 5 MB | Video uploaded (unlisted, viewable logged-out); deck PDF ready |
| **21:30–22:30** W7: submit | Final DoD (§14); secret scan; **ask the human to make the repo public**; human submits the form (track, brief, stack, repo, video, PDF) | **Submitted by 22:30** |
| 22:30–23:55 | Buffer only | Fix upload issues; no new features |

**Cut order if behind** (cut from the top first; never cut P0–P3):
1. the HTML report
2. calibration and the blind solver
3. the diversity score (keep "distinct axis + distinct files" as a plain table)
4. spec_check
5. decoys reduced to 1 per task
6. mutation reduced to ≤ 8 mutants per task (still report the kill rate: it's "strongly recommended" by the organisers, so keep some)

**Speed tactics:**
- Build the Click Docker base image **once** (`crucible-click-base:<sha>`). Each task's Dockerfile can use the same lines so the layer cache hits, but keep each task's Dockerfile self-contained so judges can build it standalone.
- Run the 5 task generations 2 at a time.
- Run Harbor matrix checks in the background while writing docs.
- Write docs *while* LLM jobs run.

---

## 11. Demo video (`docs/DEMO_SCRIPT.md`, 3–4 min, screen recording + voice)

1. 0:00 Problem: evaluating AI coders needs realistic, *trustworthy* tasks; hand-made tasks don't scale and LLM-made ones are often invalid.
2. 0:30 Architecture diagram: map → plan (5 axes) → generate → gauntlet → repair → calibrate → report.
3. 1:00 Live terminal: `make all REPLAY=1` running end to end (speed up the footage if long).
4. 2:00 Open one task: instruction.md with REQs, the patch, the tests tagged by REQ.
5. 2:30 Run the official `harbor run … -a nop` → 0.0 and `-a oracle` → 1.0 live.
6. 3:00 The gauntlet report: mutation kill %, decoys rejected, 0 unfair tests, diversity matrix.
7. 3:30 Calibration results: where real coding agents failed. Close with the judging-criteria table.

## 12. Deck (`docs/DECK_OUTLINE.md`; build it on the official template, export as a PDF under 5 MB)

1. Title: Crucible by Vektor Labs, Track 1, Click
2. The problem: untrustworthy generated tasks (nop/oracle alone isn't enough)
3. Our approach: a self-auditing factory (diagram)
4. Variation taxonomy: the 5 axes and the 5 shipped tasks
5. The gauntlet: 9 checks with thresholds
6. Validation evidence: the results table
7. Mutation and decoy results (and survivors, honestly)
8. Repeatability: Docker, pinned SHA, replay cache, one command
9. Calibration: how AI coding agents performed, and the failure patterns
10. How we meet each judging criterion (the 5 weights)
11. Models and tools declared; limitations and next steps
12. Team and links (GitHub, video)

---

## 13. Submission form drafts (`docs/SUBMISSION_FORM.md`)

**Prototype Brief (≤ 1024 characters; recount after editing):**

> Crucible is a self-auditing task factory for pallets/click. It maps the repo (AST + per-test coverage), plans features across a 5-axis variation taxonomy (new ParamType, cross-option validation, flag-gated behaviour change, help formatting, testing utility), and generates REQ-tagged instructions, reference patches and tests as Harbor 0.25 packages pinned to a release commit. Every task must survive a gauntlet: nop=0.0, oracle=1.0 ×3 (flakiness), ≥85% mutation kill on the solution diff, rejection of LLM-written decoy implementations, full requirement↔test traceability, a spec-sufficiency check and an upstream-novelty check. Failures loop back for automatic repair, with no hand edits. All LLM calls are cached so judges can replay the full pipeline without API keys. We then run real coding agents on the tasks to calibrate difficulty and report where they fail.

**Technology Stack (≤ 1024 characters):**

> Python 3.12 pipeline (typer, pydantic, jinja2, unidiff, ast); Harbor 0.25.x task format and runner; Docker; target repo pallets/click at a pinned release SHA with pytest; Claude (via the Claude Code CLI in headless mode, with an optional Anthropic SDK backend) for spec, solution, test and decoy generation and judging (model ids in docs/MODELS_AND_TOOLS.md); content-hash LLM replay cache so the pipeline reproduces offline with no key; custom AST mutation engine; Claude Code also used as a development assistant. Reports in Markdown.

Fill in the real numbers (kill %, model ids, tag) before submitting.

---

## 14. Definition of done (check every item before telling the human "ready")

- [ ] `output/tasks/` holds exactly 5 tasks, one per axis, each with all 5 components
- [ ] each `task.toml` has the correct 40-character `base_commit` and license info
- [ ] the official nop → 0.0 and oracle → 1.0 commands pass for all 5 tasks, from a **fresh clone**
- [ ] oracle ×3 = 1.0; mutation ≥ 0.85; decoys 3/3 rejected; traceability 100%; unfair tests = 0; novelty pass; Variation Score reported
- [ ] `make all REPLAY=1` works with no API key and no Claude login, and reproduces the shipped tasks (verified in the clean room)
- [ ] README quick start works verbatim; the judging-criteria table is present
- [ ] TECHNICAL, VALIDATION (including manual interventions), MODELS_AND_TOOLS and DECISIONS are written
- [ ] no secrets in git history (`git log -p | grep -i "sk-"` returns nothing)
- [ ] the repo is public (after the human's OK); the video link opens logged-out; the deck PDF is < 5 MB
- [ ] the form fields are within character limits

Start now: check the folder's state, then follow §10 from the first unfinished window. Update `PROGRESS.md` and push at the end of every window.
