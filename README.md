# Crucible

A self-auditing factory for coding tasks. It reads **pallets/click** at tag **8.5.1**
(`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) and turns five one-line feature ideas into five
[Harbor](https://github.com/laude-institute/harbor) task packages. Before it ships a task, it tries to
break that task's tests in four ways: planted bugs, deliberately wrong solutions, an unfairness judge and
the official nop/oracle matrix.

No task was written by hand. Every file in `output/tasks/` came from `make all`. When a candidate failed,
the factory repaired it or rejected it and tried a backup idea. All of that is recorded in
[docs/VALIDATION.md](docs/VALIDATION.md).

## Results

<!-- results:start -->
| Axis | Task | REQs | Feature tests | nop | oracle x3 | Mutants killed | Decoys caught | Blind solvers |
|---|---|---|---|---|---|---|---|---|
| A | `click-a-duration-paramtype` | 9 | 90 | 0.0 | 1.0/1.0/1.0 | 98/98 | 3/3 | sonnet-5-5 1.00, haiku-5-5 1.00 |
| B | `click-b-option-requires-excludes` | 9 | 101 | 0.0 | 1.0/1.0/1.0 | 84/84 | 3/3 | sonnet-5-5 1.00, haiku-5-5 1.00 |
| C | `click-c-group-command-aliases` (backup seed) | 9 | 60 | 0.0 | 1.0/1.0/1.0 | 35/35 | 3/3 | sonnet-5-5 1.00, haiku-5-5 1.00 |
| D | `click-d-command-see-also-section` (backup seed) | 7 | 31 | 0.0 | 1.0/1.0/1.0 | 37/37 | 3/3 | sonnet-5-5 1.00, haiku-5-5 1.00 |
| E | `click-e-result-launch-log` (backup seed) | 8 | 24 | 0.0 | 1.0/1.0/1.0 | 15/15 | 3/3 | sonnet-5-5 1.00, haiku-5-5 1.00 |
<!-- results:end -->

nop = repo left untouched, so the new tests must fail (reward 0.0). oracle = reference solution applied
(reward 1.0, run 3 times). Mutants are small bugs planted on the lines the solution changed. Decoys are
plausible-but-wrong solutions, and each must be caught by the tests of the requirement it breaks.

Totals and every other number: [docs/VALIDATION.md](docs/VALIDATION.md).

## Quick start

You need Docker (24+) running, and network access so the task images can be built.
Inspecting, validating and replaying need no API key.

1. Get the code and build the pipeline image (Python 3.12, git, Docker CLI, Harbor 0.25.0, all pinned):
   ```
   git clone <this repository> crucible && cd crucible
   docker build -t crucible-dev .
   ```
2. Start a shell in the image. Harbor starts the task containers on your own Docker daemon, so mount the
   socket and mount the project at the **same absolute path** inside as outside:
   ```
   docker run --rm -it -p 8765:8765 -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -w "$PWD" crucible-dev bash
   ```
   Every command below runs in this shell. On Windows, run step 2 from Git Bash or WSL.
3. Check the toolchain and clone click 8.5.1 into `vendor/click`. It checks out the exact SHA and fails if
   it does not match:
   ```
   make setup
   ```
4. Run the official Harbor matrix on all 5 tasks: nop must score 0.0 and oracle 1.0 (about 10 minutes):
   ```
   make validate
   ```
5. Prove that it repeats (about 1 to 2 hours). This makes a fresh clone, removes every API key, sets
   `REPLAY=1` and regenerates all 5 tasks from the recorded model answers. It then checks that each
   package is byte-identical to `output/tasks/` and reruns the matrix. Evidence goes to
   `output/runs/cleanroom/cleanroom.json`.
   ```
   make cleanroom
   ```
6. See the website. Either open `site/index.html` (works offline), or run `make serve` and open
   <http://localhost:8765>. On the website:
   - **Next →** (or the → key) steps through the real build logs on the pipeline map, one step at a time.
     **Back** (or ←) goes back one step, and **Auto** plays it.
   - **A** to **E** show one task. **⚠ Failure demo** follows task E: its code failed, then its tests
     failed, and the factory fixed both on its own.
   - Every step stays in the list, and **Details** shows what really happened: the requirements, the
     patch, the tests, and each of the 10 checks with its real result and log line.
   - Hover any **?** for a plain explanation.
   - **Live** (only with `make serve`) reruns the chosen task now, with `REPLAY=1`, into a sandbox under
     `output/live/`. Next → follows its log as it is written.

To regenerate in place from the recorded answers, run `REPLAY=1 make all`. To generate fresh, put
`ANTHROPIC_API_KEY=...` in the untracked `.env` file, or in the environment, and run `make all`. That
makes live model calls and costs money.

| Target | What it does |
|---|---|
| `make setup` | Checks git, docker, harbor and python, and clones click at the base commit into `vendor/click` |
| `make all` | The factory: spec, solution, tests, Docker verify, package, 10-check gauntlet, repair, fallback |
| `make validate` | Official `harbor run` matrix on every shipped task (`make validate D` runs one) |
| `make cleanroom` | Fresh clone, no key, `REPLAY=1`: regenerates, byte-compares and reruns the matrix |
| `make demo` | The walkthrough in [DEMO_SCRIPT.md](DEMO_SCRIPT.md): the plan, one matrix run, then the website |
| `make demo-capture` | Runs each task's demo commands before and after the patch, in Docker |
| `make calibrate` | Two blind AI solvers try each task once, through Harbor's built-in `claude-code` agent (needs a key) |
| `make report` | `output/tasks/INDEX.json`, `reports/summary.json`, `docs/VALIDATION.md`, checklist, the results table |
| `make site` | The static website in `site/` |
| `make serve` | Serves `site/` on port 8765, with Live mode |
| `make unit` | Crucible's own unit tests |

## How it works

```
taxonomy.yaml (5 axes, a one-line seed and a backup seed each)
   │
   ├─ Map       AST index of click at the base commit
   ├─ Plan      novelty pre-check against click's upstream main
   ├─ Spec      Opus writes instruction.md (REQ-1..n) + hidden spec.json      sees: repo map, source, seed
   ├─ Solution  Opus writes the reference patch (source files only)           sees: instruction.md, repo
   ├─ Tests     Opus writes feature tests; techniques.py adds generated cases  sees: instruction.md, public API
   ├─ Verify    Docker: tests fail before, pass after; full suite stays green  (repair loop, 3 rounds)
   ├─ Package   Harbor task: Dockerfile pins image digest and asserts the SHA
   ├─ Gauntlet  10 checks (below)                                              (repair loop, 3 rounds)
   └─ Ship, or reject with reason.json and try the backup seed
```

The 10 checks: static, official matrix, flakiness (oracle ×3), mutation testing, decoys, novelty,
traceability, spec sufficiency, diversity and technique coverage. A cheaper model reads each failure,
blames the tests, the solution or the spec, and only that step reruns, with all earlier feedback attached.

The writers never see each other's work. The engineer never sees the tests. The examiner never sees the
solution. The static check audits the cached prompts to prove it.

## Layout

```
crucible.yaml          repo, base tag and SHA, model per role, thresholds, budgets
vendor/click/          the click clone made by `make setup` (not committed)
taxonomy.yaml          the 5 variation axes with primary and backup seeds
crucible/              the pipeline (Python package); gauntlet/ holds one module per check
crucible/prompts/      one prompt per role
output/tasks/          the 5 shipped Harbor packages + INDEX.json
output/rejected/       rejected candidates with reason.json
output/runs/           every log: builds, gauntlets, harbor jobs, demos, calibration, llm_calls.jsonl
reports/               certificates, plan, calibration, summary, guideline evidence
cache/                 LLM replay cache (content-hashed), upstream snapshot, repo map
site/                  generated website
docs/                  the documents below
```

## Documents

- [docs/TECHNICAL.md](docs/TECHNICAL.md): design decisions, assumptions, model choices, variation strategy,
  technique-driven testing, limitations
- [docs/VALIDATION.md](docs/VALIDATION.md): matrix, flakiness, mutation survivors, decoys, repairs,
  rejected tasks, manual interventions (generated)
- [docs/MODELS_AND_TOOLS.md](docs/MODELS_AND_TOOLS.md): every model and tool, with versions
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md): the 3 to 4 minute walkthrough that `make demo` follows
- [docs/GUIDELINE_CHECKLIST.md](docs/GUIDELINE_CHECKLIST.md): G1 to G27 with evidence paths (generated)
