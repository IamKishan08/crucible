# Hack2skill submission form: final field values

Character counts are checked by `python -m crucible.fill_docs`, and each field must be ≤ 1024.

## 1. Challenge
Coding Task Factory

## 2. Prototype Brief (860 / 1024 characters)

Crucible is a self-auditing task factory for pallets/click. It maps the repo (AST), plans features across a 5-axis variation taxonomy (new ParamType, cross-option constraints, flag-gated behaviour change, help rendering, testing utility), and generates REQ-tagged instructions, reference patches and spec-derived tests as Harbor 0.25 packages pinned to Click 8.5.1. A task ships only if it survives a gauntlet: real harbor nop=0.0 and oracle=1.0 x3 (5/5), mutation testing on the solution diff (96% killed), rejection of LLM-written decoy implementations (15/15), REQ-test traceability, a spec-sufficiency audit (0 unfair tests) and an upstream-novelty check. Failures loop back for automatic repair, with zero hand edits. Every LLM call is cached, so judges replay the whole pipeline with no API key. Blind-solver calibration shows where AI coders still fail.

## 3. Technology Stack (743 / 1024 characters)

Python 3.12 pipeline (typer, pydantic, jinja2, unidiff, ast, rich); Harbor 0.25 task format and harbor run validation; Docker (python:3.12-slim, Click 8.5.1 pinned by SHA, pytest 9.0.2 pinned from Click's uv.lock); custom pytest outcome plugin and verifier implementing the official reward formula; custom AST mutation engine; Claude via the Claude Code CLI in headless mode (claude-opus-5-5 for spec/solution/tests, claude-sonnet-5-5 for decoys, judging and blind solving, claude-haiku-5-5 as a second blind solver), with an optional Anthropic SDK backend; content-hash LLM replay cache for keyless reproduction; git worktrees for isolated agent checkouts; Markdown + static HTML reports. Claude Code was also used as a development assistant.

## 4. GitHub repository
https://github.com/IamKishan08/crucible  (public)

## 5. Demo video
https://drive.google.com/file/d/1rr6EQeg1r9e5jbSTa4pjBWrEnPzg0hcf/view?usp=drivesdk (Google Drive, anyone with the link; 2:54, narrated)

## 6. Solution deck
`submission/Crucible_VektorLabs_Deck.pdf` (15 slides on the official template, 0.9 MB). Upload this file to the form.

## 7. Deploy link (shortlist round, 8 Dec)
https://13-207-138-23.sslip.io  
Crucible Live: task explorer plus a live runner that executes the official `harbor run` nop/oracle commands, decoys and mutants on demand (AWS EC2, Docker, Harbor 0.25). Details: `deploy/README.md`.
