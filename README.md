# Crucible: a self-auditing coding-task factory for `pallets/click`

**Innodata AI Hackathon 2026 · Track 1: Coding Task Factory · Team Vektor Labs**

Crucible reads a real repository commit and **automatically** produces Harbor 0.25 feature-development tasks. Each task is a spec, a reference patch, hidden tests and a pinned Docker environment. A task ships only if it survives a **9-check gauntlet**: the official nop/oracle matrix, flakiness ×3, mutation testing, LLM-written decoy implementations, requirement↔test traceability, a spec-sufficiency audit, upstream novelty and diversity. Failures loop back for automatic repair, with **no hand edits**. Every LLM call is cached, so judges can **replay the whole pipeline with no API key**.

<!-- RESULTS:START -->
_Results are filled in by `python -m crucible.cli report`._
<!-- RESULTS:END -->

## Quick start for judges

Prerequisites: Docker running, git, Python 3.11+ (3.12 recommended), network for the image build.

```bash
git clone https://github.com/IamKishan08/crucible && cd crucible
make setup                 # venv + harbor==0.25.* + clones of pallets/click (8.5.1) and upstream main
make all REPLAY=1          # whole pipeline from the replay cache: no API key, no Claude login
make validate              # the official matrix on output/tasks/*: nop -> 0.0, oracle -> 1.0
```

The official commands work directly on the shipped packages:

```bash
harbor run -p output/tasks/click-a-duration-paramtype -a nop    -k 1 -o jobs/nop    --no-delete -y   # 0.0
harbor run -p output/tasks/click-a-duration-paramtype -a oracle -k 1 -o jobs/oracle --no-delete -y   # 1.0
```

No `make`? (Windows) Every target is `python -m crucible.cli <target>`: `baseline`, `map`, `plan`, `generate`, `gauntlet`, `validate`, `calibrate`, `report`, `all`. Set `REPLAY=1` in the environment for keyless replay. `make test` runs the pipeline's own unit tests.

To generate **new** tasks live, set `REPLAY=0` and keep the Claude Code CLI logged in (default backend: `claude -p`), or set `CRUCIBLE_LLM_BACKEND=sdk` with `ANTHROPIC_API_KEY`. See `.env.example`.

## Architecture

```mermaid
flowchart LR
    R[pallets/click 8.5.1<br/>pinned SHA] --> B[Baseline<br/>Docker, 2434 p2p tests]
    R --> M[Repo map<br/>AST]
    X[5-axis taxonomy] --> P[Planner<br/>novelty pre-check]
    M --> P --> S[Spec<br/>REQ-1..n]
    S --> SOL[Reference solution<br/>Claude Code agent]
    S --> T[Hidden tests<br/>from spec only]
    SOL & T --> V{Docker verify}
    V -- fail --> FIX[Auto-repair]
    FIX --> V
    V --> K[Harbor package]
    K --> G[Gauntlet: matrix, x3, mutation,<br/>decoys, traceability, spec check,<br/>novelty, diversity]
    G -- quality fail --> FIX
    G --> O[output/tasks + reports]
    O --> C[Blind-solver calibration]
```

## The five tasks (one per variation axis)

| Axis | Kind of change | Task | What the agent must build |
|---|---|---|---|
| A | New value type | `click-a-duration-paramtype` | `click.Duration`: parses `1h30m`, `2d`, `1w2d3h4m5s` into `timedelta`, with bounds and exact errors |
| B | Cross-parameter constraint | `click-b-option-requires-excludes` | `Option(requires=..., excludes=...)`, checked against *parameter sources* (CLI/envvar vs default) |
| C | Behaviour change behind an opt-in flag | `click-c-group-prefix-matching` | `Group(prefix_matching=True)`: unambiguous subcommand prefixes, ambiguity errors listing candidates |
| D | Help rendering | `click-d-command-examples-section` | `Command(examples=[...])`: an "Examples:" help section with indentation and wrapping rules |
| E | Runtime/testing utility | `click-e-result-prompts-log` | `Result.prompts`: every `prompt`/`confirm` text shown during `CliRunner.invoke`, in order |

Each package lives in `output/tasks/<id>/` with `instruction.md`, `task.toml` (`base_commit` = `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), `environment/Dockerfile`, `solution/` (patch + `solve.sh`) and `tests/` (`fail_to_pass.json`, `pass_to_pass.json`, verifier, feature tests).

## How Crucible meets each judging criterion

| Criterion (weight) | Evidence |
|---|---|
| **Working Implementation (25%)** | One command (`make all REPLAY=1`), Dockerised and Harbor-native; keyless replay via `cache/llm/`; clean-room run from a fresh clone in `output/runs/cleanroom/`; unit tests (`make test`) |
| **Accuracy & Validation (25%)** | Real `harbor run` nop/oracle on every task, oracle ×3, mutation testing on the solution diff, decoys, traceability, spec-sufficiency; all logged in `reports/gauntlet.json` and [docs/VALIDATION.md](docs/VALIDATION.md) |
| **Meaningful Variation (20%)** | A 5-axis taxonomy (type / constraint / flag-gated behaviour / rendering / stateful utility), with a measured Variation Score and pairwise matrix ([reports/summary.md](reports/summary.md)) |
| **Originality & Engineering (15%)** | The gauntlet itself: decoy rejection, spec-sufficiency audit, mutation restricted to patch lines with a Harbor cross-check, an automatic repair loop that can blame tests *or* solution, and a replay cache with drift-tolerant tags |
| **Practical Impact & Clarity (15%)** | Blind-solver calibration showing which REQs an AI coder misses; a self-contained HTML report ([reports/summary.html](reports/summary.html)); docs below |

## Documentation

- [docs/TECHNICAL.md](docs/TECHNICAL.md): design, assumptions, reused components, model choices, variation strategy, limitations
- [docs/VALIDATION.md](docs/VALIDATION.md): matrix logs, flakiness, mutation (with survivors), decoys, spec check, repairs, manual interventions (none); auto-generated
- [docs/DECISIONS.md](docs/DECISIONS.md): every choice and what we verified in Harbor
- [docs/MODELS_AND_TOOLS.md](docs/MODELS_AND_TOOLS.md): every model, coding tool (including Claude Code) and library
- [reports/summary.html](reports/summary.html): one-page scorecard

## Repository layout

```
crucible/            pipeline package (cli, llm, generator, packager, gauntlet/*, calibrate, report)
templates/task/      Harbor task templates (Dockerfile, verifier, solve.sh, task.toml.j2)
taxonomy.yaml        5 variation axes with seed + backup ideas
crucible.yaml        repo, base SHA, models, thresholds, seed
cache/llm/           committed replay cache (every LLM output)
output/tasks/        the 5 shipped Harbor task packages
output/runs/         gauntlet evidence per task, Harbor logs, clean-room logs
reports/             gauntlet.json, calibration.json, summary.md/html, llm_calls.jsonl
```

License: MIT for Crucible. Generated tasks target pallets/click (BSD-3-Clause).
