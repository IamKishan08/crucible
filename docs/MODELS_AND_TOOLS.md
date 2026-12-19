# Models and tools (G27)

## Models inside the pipeline

All model IDs are set per role in `crucible.yaml`. Calls go through the Anthropic Python SDK
(`backend: sdk` in every row of `output/runs/llm_calls.jsonl`). The key is read only from the environment
(`ANTHROPIC_API_KEY`, kept in an untracked `.env`).

| Role | Model | Live calls | Input tokens | Output tokens | Writes |
|---|---|---|---|---|---|
| spec_writer | claude-opus-5-5 | 8 | 493,851 | 62,230 | `instruction.md`, hidden `spec.json` |
| engineer | claude-opus-5-5 | 11 | 699,836 | 40,995 | reference solution patch |
| examiner | claude-opus-5-5 | 22 | 214,227 | 366,499 | feature tests |
| decoy_writer | claude-sonnet-5-5 | 6 | 259,593 | 33,915 | 3 wrong-on-purpose patches per task |
| repair_blame | claude-sonnet-5-5 | 14 | 50,863 | 12,601 | which step to repair, and the feedback |
| sufficiency_judge | claude-sonnet-5-5 | 10 | 157,307 | 66,325 | fair or unfair verdict per test |
| survivor_judge | claude-sonnet-5-5 | 8 | 35,454 | 17,416 | category of each surviving mutant |
| **Total** | | **79** | **1,911,131** | **599,981** | |

Source: `python -m crucible usage`, which reads `output/runs/llm_calls.jsonl`. Calls served from the
cache are logged but not counted. A replay (`REPLAY=1`) makes 0 live calls.

## Models used as blind solvers (calibration)

| Role | Model | Agent | Limits |
|---|---|---|---|
| solver_1 | claude-sonnet-5-5 | Harbor built-in `claude-code` agent (Claude Code 2.1.352, installed by Harbor in the task container) | $1.50 cap, 60 turns, web search off |
| solver_2 | claude-haiku-5-5 | same | $0.75 cap, 60 turns, web search off |

The solvers see only `instruction.md` and the repo. They are graded by the task's own verifier. Results,
cost and tokens: `reports/calibration.json`.

## Development assistant

**Claude Code** (VS Code extension) running **Claude Opus 5.5** helped write the Crucible pipeline code,
prompts, website and documentation. It did not write any task content: every file in `output/tasks/` came
from the pipeline's own model calls listed above.

## Tools

| Tool | Version | Used for |
|---|---|---|
| Python | 3.12.16 | the pipeline (pipeline image) |
| Harbor | 0.25.0 | task format, `harbor run`, `nop`/`oracle`/`claude-code` agents |
| Docker Engine | 29.10.2 (Docker Desktop) | every task environment, test run and verifier |
| Docker CLI | from `docker:29-cli` | inside the pipeline image, through the mounted socket |
| Git | 2.39.5 | clone click, check out 8.5.1, make patches |
| anthropic (Python SDK) | 2.22.0 | model calls |
| pytest | 9.2.0 | Crucible's unit tests |
| PyYAML | 6.0.5 | config and taxonomy |
| Pipeline base image | `python:3.12-slim-bookworm@sha256:44cf1793…` | pipeline image and every task image |
| click | 8.5.1 (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) | the target repo; its own pytest suite is the regression set |

All Python dependencies, with their transitive dependencies, are pinned in `requirements.lock`.
Inside a task image, the test dependencies are pinned: pytest 9.0.2, pluggy 1.6.0, iniconfig 2.3.0,
packaging 26.0, pygments 2.20.0 and flit_core 3.12.0. click is then installed with
`pip install --no-deps -e .`, and the build asserts the working tree is still clean.

## Website

Static HTML, CSS and JavaScript with no framework, no CDN and no web fonts (system fonts only). `make serve`
uses only the Python standard library (`http.server`). Screenshots were checked with Microsoft Edge headless.
