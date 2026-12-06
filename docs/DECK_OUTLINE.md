# Deck outline (build it on the official template, export a PDF under 5 MB)

Template: https://docs.google.com/presentation/d/1fXZJ86GvJ-UnR4C7CkeWoTnzNqC7-gznV7efty8Su50

1. **Crucible: a self-auditing coding-task factory.** Vektor Labs · Track 1 · pallets/click 8.5.1 · GitHub link.
2. **The problem.** Generated benchmark tasks are often invalid: tests pass without the feature, tests assert things the spec never states, or a wrong solution still gets 1.0. A nop = 0 / oracle = 1 check alone does not catch these.
3. **Our approach** (pipeline diagram from the README). Map → plan (5 axes) → spec → agent solution → tests from the spec only → Docker verify → gauntlet → automatic repair → calibrate → report.
4. **Variation taxonomy:** the table of 5 axes and 5 tasks (type / cross-option constraint / flag-gated behaviour change / help rendering / stateful testing utility). Variation Score **0.842**.
5. **The gauntlet:** 9 checks with thresholds (hard gates: static, novelty, nop/oracle, ×3; quality gates: mutation ≥ 0.85, all decoys rejected, 100% traceability, 0 unfair tests).
6. **Validation evidence:** nop 0.0 on 5/5, oracle 1.0 on 5/5, oracle ×3 stable on 5/5, all via real `harbor run`. Include the per-task table from `reports/summary.md`.
7. **Mutation and decoys:** 70/73 mutants killed (96%); decoys rejected 15/15; surviving mutants shown honestly (e.g. a `__repr__` change that no requirement specifies).
8. **Self-repair, no hand edits:** C's first reference solution mishandled `token_normalize_func` and was blamed and fixed automatically. E's tests were strengthened after mutation testing found a state leak, and a hanging test was detected by a timeout and rewritten. Manual interventions: **0**.
9. **Repeatability:** pinned SHA (asserted in the Dockerfile), pinned image and test dependencies, full existing suite as regression (2434 tests), replay cache (`make all REPLAY=1`, no key), and a clean-room run from a fresh clone with byte-identical tasks.
10. **Calibration (impact):** Blind solvers that see only instruction.md fully solve 4/5 (claude-sonnet-5-5), 4/5 (claude-haiku-5-5) tasks. Every solver misses the same requirement on click-c-group-prefix-matching (test_req3_candidate_selection_rules): the interaction edge cases our gauntlet targets. Dialling the factory to a *hard* profile (branch `hard-mode`) dropped both solvers to 0.0 on 2 of 5 tasks: they implemented the feature but broke 4–6 existing Click tests, which the full-suite regression gate catches.
11. **How we meet each judging criterion:** the 5-row table from the README.
12. **Models and tools:** Claude Opus 5.5 (spec, solution, tests), Sonnet 5.5 (decoys, judging, blind solver), Haiku 5.5 (second blind solver), via the Claude Code CLI headless; Harbor 0.25, Docker, pytest. Claude Code was used as a development assistant. Limitations: lexical diversity score, one attempt per solver, Click only.
13. **Team and links:** Vektor Labs (Kishan J) · GitHub repo · demo video.
