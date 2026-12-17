# Decisions log

Every non-obvious choice, what we verified, and any place where we deviated from the original build plan.
Where the plan and the official Harbor docs/CLI disagreed, the official source won.

## Track and repository

| Decision | Choice | Why |
|---|---|---|
| Track | **Track 1: Coding Task Factory** | All official resources (repos, Harbor, the nop/oracle matrix) target Track 1, so validity can be proven mechanically. That favours the two 25% criteria. |
| Repository | **pallets/click** | Installs with `pip install -e .`, so builds are fast and reliable. pytest gives stable node ids for `fail_to_pass`/`pass_to_pass`. The full suite (2434 tests) runs in about 13 s, so the **entire** existing suite can be the regression set. zod (pnpm monorepo) builds slowly and needs a lot of network. jsoncpp's ctest granularity is coarse. |
| Base commit | **8.5.1** = `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | This is the latest stable release tag (no rc/a/b), and its suite is green in our image: 2434 passed, 24 skipped, 1 xfailed. Evidence: `output/baseline/`. |
| Novelty reference | upstream `main` @ `08b803cf32ceb2ae6a772c62d5da42757a897d44` | The Click main branch at clone time, recorded in each `novelty.json`. |

## Harbor facts we verified (harbor 0.25.0)

- `harbor init <org/name> --task --verifier-mode shared --include-standard-metadata` generates `task.toml` schema **1.4**. Our template starts from that output.
- `[verifier] environment_mode = "shared"`: the verifier runs in the agent's container. With the default `separate` mode it gets a fresh environment and the agent's edits are lost. The `--verifier-mode` CLI option documents both modes.
- In-container paths, from `harbor/models/trial/paths.py`: solution at `/solution` (copied only for the oracle), tests at `/tests` (copied after the agent runs), reward at `/logs/verifier/reward.txt` (or `reward.json`).
- `TaskConfig.metadata` is a free-form `dict[str, Any]`, so `base_commit`, `base_tag`, `repo`, `license`, `axis` and `requirements` live under `[metadata]`. We also set the top-level `source = "https://github.com/pallets/click@<sha>"`.
- Rewards are parsed from `<jobs>/<job>/<trial>/result.json` → `verifier_result.rewards.reward`. Our verifier also writes `details.json` next to it.
- Agents available in 0.25: `nop`, `oracle`, `claude-code`, `codex`, `aider`, `openhands`, `terminus-2` and others (`harbor run --help`).
- On Windows, Harbor's rich output needs `PYTHONUTF8=1`. Our runner sets it.

## Task environment

- **Source fetch:** the Dockerfile runs `git fetch --depth 1 origin <BASE_SHA>` and asserts `HEAD == BASE_SHA`. We did not vendor a tarball. It is reproducible: there is no branch drift and it is checked at build time. It keeps `.git`, so agents can `git diff`. It also keeps the task packages small. Risk: building needs GitHub access, but the official environment already needs network for `pip install`.
- **Base image:** `python:3.12-slim-bookworm`. Test dependencies are pinned to the versions in Click's own `uv.lock` at the base commit: pytest 9.0.2, pluggy 1.6.0, iniconfig 2.3.0, packaging 26.0, pygments 2.20.0.
- **`less` is installed** because `tests/test_utils/test_echo_via_pager.py::test_echo_via_pager[*-less]` needs a pager binary. Without it, the base suite is red. This is an environment dependency only; Click itself is unmodified.
- **The build fails if the baseline suite is red** (`RUN python -m pytest ...`). A broken environment can never ship.
- **Tests run with the network disabled** in our own Docker evaluations (`docker run --network none`). Harbor tasks keep `network_mode = "public"` so that installed agents can reach their model APIs. The tests themselves never use the network (static check).

## Verifier (`tests/run_tests.py`)

- It implements the official formula exactly. If any `pass_to_pass` test is not `passed`, reward = 0.0. Otherwise reward = `passed(f2p) / len(f2p)`. Missing tests count as failed.
- **`pass_to_pass` = all 2434 baseline-passing tests.** This is the strongest regression protection, and it costs about 13 s.
- Node ids and outcomes come from a 30-line pytest plugin (`crucible_outcomes.py`), not from junit class names. JUnit cannot round-trip node ids for nested test directories. The plugin's baseline count matches the junit run exactly (2434).
- **Anti-tamper:** before running, the verifier restores `tests/` from the base commit (`git checkout <sha> -- tests`). An agent therefore cannot pass by editing existing tests.
- Feature tests import new symbols *inside* each test function. On the nop run every feature test then fails on its own, and the existing suite still runs, so the reward is 0.0 and not a crash.
- The verifier always writes a reward, even on internal errors (it writes 0.0), so we never get a `null` reward.

## LLM layer

- **Backend:** the Claude Code CLI in headless mode (`claude -p --output-format json`). The prompt goes in on stdin. It uses the existing Claude Code login, so no API key is needed. Flags we use: `--model`, `--tools ""` (text calls), `--tools Read,Edit,Write,Glob,Grep,Bash` with `--allowedTools ...,Bash(python -m pytest:*),Bash(python:*)` (agent edits), `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`. We never use `--dangerously-skip-permissions`.
- On Windows we call the native `claude.exe` behind npm's `claude.cmd` shim. This avoids cmd.exe quoting problems.
- Agent edits run in a **git worktree outside our repo** (`%TEMP%/crucible-wt/...`), so the agent never inherits our CLAUDE.md or sees hidden tests. The artifact is `git diff -- src`.
- **Cache key deviation from the plan:** the key is sha256(model, role, prompt, schema [+ base SHA, setup files]). The plan also included the *backend*. We left the backend out of the key and record it in the entry metadata instead. Otherwise an entry made with `cli` could never be replayed under `CRUCIBLE_LLM_BACKEND=none`.
- **Replay robustness:** every call also has a stable tag (`<task>:<step>:v<n>`). Repair prompts embed tool output. If a prompt ever drifts by a byte in replay mode (for example from a different pytest version string), the entry recorded for that tag is used and the drift is logged in `reports/llm_calls.jsonl`. A key that is missing *and* has no tag is a hard `ReplayMiss`.
- **Models:** `claude-opus-5-5` for spec, solution and tests (the strongest model writes the ground truth). `claude-sonnet-5-5` for the adversarial and judging roles: decoys, spec-sufficiency, novelty judge and the blind solver. A different model from the generator reduces correlated blind spots.

## Gauntlet

- **Hard gates** (the task is rejected if one fails): static checks, upstream novelty, official nop = 0.0, oracle = 1.0, oracle ×3 = 1.0.
- **Quality gates** (a failure triggers automatic test repair, up to 2 rounds): traceability 100%, 0 unfair tests, mutation kill ≥ 0.85, every valid decoy rejected. If a quality gate still fails after repair, the task ships and the failure is reported honestly in its scorecard. Rejecting it would trade a validated task for nothing.
- **Mutation fast path:** if a mutant makes any feature test fail, the reward is necessarily < 1.0 (killed). Otherwise the *full* official verifier runs. This is equivalent to "killed iff reward < 1.0" and much faster. Mutants run inside the task image, and 2 killed mutants per task are cross-checked through real `harbor run -a oracle` on a temp task copy.
- **Decoys** are written from `instruction.md` only, by a different model, in a fresh checkout. A decoy only counts if it applies and keeps the existing suite green, so it is a real near-miss and not a crash. The pipeline retries once otherwise.
- **Spec sufficiency** uses two calls. A blind reader lists the behaviours implied by `instruction.md`, then a judge maps every assertion in the hidden tests to those behaviours or to REQ ids.
- **Diversity threshold:** three of the five axes legitimately change `src/click/core.py` (Option, Command and Group all live there), so file-level Jaccard is high by construction. We apply the ≤ 0.3 threshold to **touched symbols** (functions/classes) and report file overlap alongside. The Variation Score averages file, symbol and requirement-text Jaccard. It is lexical and deterministic and needs no embeddings.

## Calibration

- Harbor's `claude-code` agent needs an `ANTHROPIC_API_KEY` inside the container, and the build plan does not assume one. So calibration uses the plan's substitute: a **blind solver**. Claude Code runs headless (`claude-sonnet-5-5`) in a fresh checkout with only `instruction.md`, and its patch is graded by the task's own verifier in Docker. It is labelled "first-attempt solve rate (Claude Code headless)" everywhere, never "Harbor agent pass rate".

## Platform notes

- The pipeline was developed on Windows 11 with Docker Desktop and Git Bash. Every file the pipeline writes uses LF, and `.gitattributes` forces LF so `test.sh`/`solve.sh` work in Linux containers from any clone.
- `make` is provided for Linux/macOS judges. Each target is a thin wrapper around `python -m crucible.cli <cmd>`, which also works on Windows.

## Shipped profile vs hard profile

- We generated a second full task set with a harder spec profile (branch `hard-mode`). It passed the official matrix 5/5, but it left 2 unfair tests on task A after the maximum repair rounds, and mutation and decoy validity were weaker. **Validation quality wins over difficulty**, so `main` ships the standard profile. See TECHNICAL.md §9.

## Finale (17–19 Dec 2026)

- **Frozen outputs.** The 5 shipped tasks, the replay cache and every gauntlet result are untouched for the finale. All new work reads existing artifacts: `crucible/timeline.py` (real build history per task from `repair_history.json` + gauntlet JSONs) and `crucible/plain.py` (plain-language layer). Both are built by `make report` / `python -m crucible.cli timeline` with no LLM, so `REPLAY=1` reproduces them.
- **Story-first site.** The finale panel includes non-engineers, so `/` became a plain-language Story view built on one running analogy (exam / question paper / answer key / marking scheme / bluffer). The original page moved unchanged to `/engineer`. Every number on the Story view is read from `reports/numbers.json` / `plain.json`, never typed in, and `scripts/check_numbers.py` guards the pitch material.
- **Timeline ordering.** `repair_history.json` (not LLM-call timestamps) is the source of step order, because retried calls share tags. Gauntlet rounds are placed after the first passing `tests` step and after each `repair` marker, matching how `generator.py`/`repair.py` append history.
- **Bluffer descriptions are factual.** The game describes each decoy only through the hidden checks it actually failed (`decoys.json` → per-check results). Decoy patch sizes are not shown because whole-file line-ending rewrites inflate them.
- **Venue resilience.** Live marking calls the existing `/api/run`. On an error, a null reward or a busy queue, the page plays a **recorded real run** captured from the deployed server (`scripts/snapshot_data.py --record`) and labels it "recorded". The page also works offline from disk via `data.snapshot.js`.
- **Deck as HTML → PDF.** `scripts/build_deck.py` renders the finale deck from the same JSON files and prints it with headless Edge. No PowerPoint toolchain was available, and generating it keeps the numbers in sync.
