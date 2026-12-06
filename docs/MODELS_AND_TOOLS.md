# Models and tools declaration

The hackathon rules require every model and coding tool to be declared. This file lists everything Crucible uses, both at runtime and during development.

## Models used by the pipeline at runtime

All calls go through `crucible/llm.py`. Each call is logged with its role, backend, model, duration and cache hit/miss in `reports/llm_calls.jsonl`. The model ids are set in `crucible.yaml` → `models`.

| Role | Model id | Interface | What it does |
|---|---|---|---|
| `spec` | `claude-opus-5-5` | Claude Code CLI 2.1.314, headless (`claude -p`), no tools | Writes the structured feature spec (REQ-1..n, examples, public API) from a taxonomy seed and the AST repo map |
| `solution` | `claude-opus-5-5` | Claude Code CLI, headless, agentic (Read/Edit/Write/Glob/Grep, Bash limited to `python`/`python -m pytest`) | Implements the reference solution in a fresh checkout at the base commit. Its output is `git diff -- src` |
| `tests` | `claude-opus-5-5` | Claude Code CLI, headless, no tools | Writes hidden feature tests from `instruction.md` only (never sees the solution), and repairs them from Docker feedback |
| `decoy` | `claude-sonnet-5-5` | Claude Code CLI, headless, agentic | Writes plausible-but-wrong implementations from `instruction.md` only (adversarial) |
| `judge` | `claude-sonnet-5-5` | Claude Code CLI, headless, no tools | Spec-sufficiency (blind behaviour list + assertion judge) and the upstream-novelty verdict |
| `solver` | `claude-sonnet-5-5` | Claude Code CLI, headless, agentic | Blind-solver calibration: solves each task from `instruction.md` only |

- **Optional backend:** with `CRUCIBLE_LLM_BACKEND=sdk` and `ANTHROPIC_API_KEY` set, text calls go through the Anthropic Python SDK (`anthropic` package) using the same model ids. Agentic edits require the CLI backend.
- **Replay:** with `REPLAY=1` (or `CRUCIBLE_LLM_BACKEND=none`), no model is contacted. All results come from the committed cache in `cache/llm/`.
- **Why these models:** the strongest model (Opus) writes the ground truth (spec, reference solution, tests), because errors there invalidate a task. A *different* model (Sonnet) plays the adversary and the judge. This reduces correlated blind spots: a decoy written by the same model that wrote the tests would tend to make mistakes the tests already anticipate.

## Coding assistant used to build Crucible

- **Claude Code** (Anthropic's CLI coding agent, model `claude-opus-5-5`) was used as a development assistant to write the Crucible pipeline, templates, unit tests and documentation, following the build plan in `CLAUDE.md`. All generated *task packages* are produced by the pipeline itself, with no hand edits (see `docs/VALIDATION.md` → Manual interventions).

## Libraries and infrastructure

| Component | Version | Use |
|---|---|---|
| Python | 3.12 (pipeline host), `python:3.12-slim-bookworm` (task image) | Pipeline language; Click's own language |
| Harbor | 0.25.0 (`harbor==0.25.*`) | Task format (schema 1.4) and the official `harbor run` nop/oracle matrix |
| Docker | Engine 29.7 (Docker Desktop) | Task environments, isolated verification, mutation and decoy runs |
| pallets/click | 8.5.1 (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) | Target repository (BSD-3-Clause) |
| pytest | 9.0.2 in the task image (pinned from Click's `uv.lock`) | Click's test runner, used by the verifier |
| pydantic | 2.x | Schemas for structured LLM output |
| typer, rich | latest | CLI and console output |
| jinja2 | 3.1 | `task.toml` template |
| unidiff | 0.7 | Patch parsing for mutation testing |
| PyYAML | 6 | Config and taxonomy |
| git | 2.x | Worktrees, patch application, base-commit checkout |

## Not used

- No embedding models are used. The diversity score is lexical (Jaccard over files, symbols and requirement tokens).
- No third-party agents are run against the tasks. Calibration uses Claude Code headless as a blind solver; see `docs/DECISIONS.md`.
- No network access or credentials are used inside any test.
