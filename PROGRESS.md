# Progress (Sun 6 Dec 2026, IST)

## W0 setup (done 12:05)
- [x] venv, Harbor 0.25.0, Docker 29.7, `claude -p` headless works
- [x] Base tag 8.5.1 = `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`; upstream main cloned
- [x] Baseline suite green in image: 2434 passed / 24 skipped / 1 xfailed
- [x] Private GitHub repo created and pushed

## W1 P0 walking skeleton (done 12:11)
- [x] Hand-built skeleton task: real `harbor run -a nop` = 0.0, `-a oracle` = 1.0 (`output/runs/skeleton/`)
- [x] Templates frozen: Dockerfile, run_tests.py (official reward formula), crucible_outcomes.py, test.sh, solve.sh, task.toml.j2

## W2 P1 factory (done 12:33)
- [x] llm.py: Claude Code CLI backend + SDK backend + content-hash cache + REPLAY + tag fallback
- [x] repo_map, planner (taxonomy + novelty pre-check), generator (spec, agent solution, tests from spec, Docker verify, repair), packager
- [x] 5 tasks generated, one per axis (A–E)

## W3 P4/P5 gauntlet
- [x] static, novelty, traceability, spec-sufficiency, mutation, decoys, repair loop, diversity, Harbor matrix + oracle x3
- [x] all 5 tasks through the full gauntlet with Harbor → `reports/gauntlet.json` (13:35; tag `v1`)
- [x] results: matrix 5/5, oracle x3 5/5, mutation 0.959 (70/73), decoys 15/15, unfair 0, Variation Score 0.842
- [x] automatic repairs: C solution (token_normalize_func), E tests (hanging test, mutation survivors, 2 rounds)

## W4 P3 docs and report
- [x] DECISIONS, MODELS_AND_TOOLS
- [x] TECHNICAL, VALIDATION (auto-generated), README with real numbers, report.py output (md + html)
- [x] calibration: blind solvers Sonnet + Haiku (4/5 solved by both; C REQ-3 missed by both)

## W5 P2 clean room
- [x] fresh clone → `REPLAY=1` pipeline with no Claude login → `validate`: tasks byte-identical, 0 live LLM calls, 0 drift, matrix 5/5 (44 min)

## Stretch: hard-mode v2 (branch `hard-mode`, worktree ../crucible-hard)
- [x] regenerated 5 tasks with a harder profile: matrix 5/5, but 2 unfair tests and weaker mutation/decoys → NOT shipped; documented (TECHNICAL §9); branch pushed

## W6 human assets
- [x] DEMO_SCRIPT.md, DECK_OUTLINE.md, SUBMISSION_FORM.md auto-filled from reports/numbers.json

## W7 submit (human)
- [x] repo public (human OK, 18:39)
- [x] narrated demo video v2 (2:54, Sarvam en-IN voice, real terminal footage) on Google Drive, anyone with link
- [x] deck PDF on official template (15 slides, 0.9 MB) in submission/
- [x] Hack2skill form submitted (20.36 IST, Sun 6 Dec 2026)

## Shortlist round (8 Dec)
- [x] Shortlisted; deployed prototype Crucible Live at https://13-207-138-23.sslip.io (EC2 t3.large ap-south-1, Caddy TLS, live harbor runner); verified nop 0.0, oracle 1.0, decoy 0.857, mutant 0.75, survivor 1.0, unit tests pass
- [x] deploy link submitted in the form (8 Dec)

## Finale prep (17 Dec, for the 20 Dec live pitch)
- [x] Story view at `/` for non-technical judges (exam analogy, spot-the-bluffer game with live marking, factory replay, presenter mode, glossary, FAQ, judging criteria); Engineer view moved to `/engineer`
- [x] `crucible/timeline.py` + `crucible/plain.py` → `reports/timeline.json`, `reports/plain.json` (read-only over frozen artifacts; unit-tested)
- [x] Offline fallbacks: `data.snapshot.js`, recorded real runs from the live server (`recorded.js`), auto-fallback on error/busy
- [x] Finale kit: `docs/finale/` (pitch script, Q&A prep, backup plan), generated deck `submission/Crucible_Finale_Deck.pdf`, `scripts/check_numbers.py`
- [x] Deployed to EC2 (18 Dec); live-verified from the Story page: decoy A 75%, oracle A 100%, nop C 0% (~33 s each)
- [ ] Optional: third blind solver (Opus), budget ≤ $5
- [ ] Sat 19 Dec: two timed rehearsals + non-tech comprehension test; tag `finale`
