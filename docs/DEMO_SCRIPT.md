# Demo video script (3–4 min, screen recording + voice)

**Setup before recording:** a terminal in the repo root with the venv active (`source .venv/bin/activate`, or `.venv\Scripts\activate` on Windows). Use a large font and a dark theme. Open `reports/summary.html` in a browser tab. The pipeline replay takes longer than the video, so start `make all REPLAY=1` (or `python -m crucible.cli all` with `REPLAY=1` set) about 10 minutes before recording and speed up that part of the footage.

| Time | Show | Say |
|---|---|---|
| 0:00–0:30 | README top (title and badges) | "Evaluating AI coders needs realistic, trustworthy tasks. Hand-made tasks don't scale, and LLM-made tasks are often silently broken: tests that pass without the feature, or that demand things the spec never said. Crucible is a task factory that audits itself." |
| 0:30–1:00 | README Mermaid diagram | "It reads pallets/click at release 8.5.1, plans one feature per variation axis, writes a numbered spec, has a Claude Code agent implement it, writes hidden tests from the spec alone, and verifies everything in Docker. Every task then goes through a nine-check gauntlet, and failures are repaired automatically." |
| 1:00–2:00 | Terminal: `REPLAY=1 python -m crucible.cli all` (sped up), then `git status output/tasks` | "This is the full pipeline replaying from our LLM cache, with no API key and no login. Generation, gauntlet, calibration, report. The regenerated task packages are byte-identical to the committed ones." |
| 2:00–2:30 | `output/tasks/click-a-duration-paramtype/`: `instruction.md` (REQ list), `solution/solution.patch`, `tests/feature/test_*.py` (test_req names), `task.toml` (base_commit) | "Each task is a standard Harbor package: the instruction is the only thing the agent sees, plus a reference patch, tests tagged with requirement ids, and the exact 40-character base commit." |
| 2:30–3:00 | Terminal: `harbor run -p output/tasks/click-a-duration-paramtype -a nop -k 1 -o jobs/nop --no-delete -y`, then the same with `-a oracle` | "The official matrix: the nop agent gets zero, the oracle gets 1.0. All 5 tasks pass, and the oracle is stable over three repeats." |
| 3:00–3:30 | `reports/summary.html` scorecard and diversity matrix | "On top of the matrix: 92 percent of mutants of the reference solution are killed, 12/12 plausible-but-wrong decoy implementations are rejected, there are 2 unfair tests, every requirement traces to a test, and the Variation Score is 0.86." |
| 3:30–3:50 | Calibration bars | "Blind solvers that see only instruction.md fully solve 3/5 (claude-sonnet-5-5), 3/5 (claude-haiku-5-5) tasks. Every solver misses the same requirement on click-b-option-requires-excludes, click-d-command-examples-section (test_req2_constructor_validation_messages_and_order): the interaction edge cases our gauntlet targets." |
| 3:50–4:00 | README judging-criteria table | "Crucible: trustworthy, reproducible, diverse coding tasks, built by a pipeline with zero hand edits. Thank you." |

## Exact commands to show

```bash
REPLAY=1 python -m crucible.cli all          # or: make all REPLAY=1
git status --porcelain output/tasks          # empty = reproduced exactly
cat output/tasks/click-a-duration-paramtype/instruction.md | head -30
harbor run -p output/tasks/click-a-duration-paramtype -a nop    -k 1 -o jobs/nop    --no-delete -y
harbor run -p output/tasks/click-a-duration-paramtype -a oracle -k 1 -o jobs/oracle --no-delete -y
```

On Windows, set `PYTHONUTF8=1` before running `harbor`. Upload the video as YouTube **unlisted** (or Google Drive "anyone with the link"), and test the link in a private window.
