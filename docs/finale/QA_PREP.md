# Finale Q&A prep

Answer in **two to three sentences**: plain answer first, then one piece of evidence. If a question needs a screen, say "Let me show you" and open the relevant section of the site (Story or `/engineer`). Every number here comes from `reports/numbers.json`.

## A. Non-technical questions

**1. In one sentence, what is Crucible?**
A factory that writes realistic programming exams for AI coding assistants and automatically proves each exam is fair and can't be gamed, before anyone uses it.

**2. Who would pay for this?**
Teams that train or evaluate AI coding models: AI labs, and data companies like Innodata that produce training and evaluation data for them. They need thousands of trustworthy tasks, and today those are hand-written by expensive engineers, or generated without any proof that they work.

**3. Why does a "broken exam" matter so much?**
If a blank answer scores marks, or a bluffer gets 100%, a model gets ranked higher than it deserves and is trained on the wrong signal. Nobody notices, because the score still looks like a real number. Crucible makes those failures impossible to ship.

**4. Did humans write or fix any of the exams?**
No. Manual interventions on shipped exams: zero. When something failed, the factory diagnosed it and repaired it itself. The Factory replay shows exam C's answer key being blamed and rewritten automatically.

**5. If an AI writes the exams, isn't that the fox guarding the henhouse?**
That's exactly why we don't trust the writer. Every claim is checked by *running code*, not by asking an AI's opinion. The bluffers come from a *different* model that sees only the question paper, and we publish everything, including the 3 planted mistakes we missed.

**6. How much does it cost, and how fast is it?**
$8.63 of AI usage for all five exams, about $1.73 each. The first full run took about an hour and a quarter on one laptop. Replaying it from the recording costs nothing and needs no AI account.

**7. What's the business impact in numbers?**
An engineer typically needs hours to write and double-check one such task (our estimate). Crucible produces one in minutes for under $2, with a full inspection report attached, so a team's experts review evidence instead of writing tasks.

**8. What did you learn from the AIs that sat the exams?**
Both Claude Sonnet and Claude Haiku solved 4 of 5 exams, and both missed the *same* precise rule in exam C. When we made the exams harder, they mostly broke existing features while adding the new one, and our "break anything old = 0" rule catches exactly that.

**9. What would you build next with mentoring and time?**
More projects and languages (zod for TypeScript, jsoncpp for C++), a difficulty dial validated on a panel of AI agents, and a planner that proposes new feature ideas from the code itself. The inspections stay the same; that's the reusable part.

## B. Technical questions

**10. How is this different from SWE-bench?**
SWE-bench mines *existing* bug-fix pull requests. We *generate new feature* tasks that don't exist anywhere upstream (checked against Click `main`), so they can't be in a model's training data. We also attach machine-checked validity evidence to every task: nop/oracle ×3, mutation, decoys, spec-sufficiency and traceability.

**11. Why Click and not zod or jsoncpp?**
Click installs with `pip install -e .`, builds in Docker in seconds, and pytest gives stable per-test IDs. So we use the *entire* existing suite, 2,434 tests, as the regression gate, and can afford mutation testing and ×3 flakiness runs. zod's pnpm monorepo is slow and network-heavy; jsoncpp's ctest granularity is coarse.

**12. How do you stop the tests from overfitting the reference solution?**
Tests are written from `instruction.md` only, never from the solution. Then they must fail on the base commit and pass with the solution. The spec-sufficiency audit then maps every hidden assertion to a behaviour a blind reader extracted from the instruction alone: 0 unfair assertions shipped.

**13. What if the reference solution itself is wrong?**
When tests and solution disagree, a maintainer step decides `fix_tests` vs `solution_wrong` and regenerates the right artifact. Task C's first solution mishandled `token_normalize_func`; it was blamed and regenerated automatically (in `repair_history.json`).

**14. Why did 3 mutants survive? Isn't 96% just a vanity number?**
We report survivors rather than filtering them. One is `__repr__` → `return None` (A), which no requirement specifies, so it's an equivalent-for-the-spec mutant. One is a boundary `> 1` → `>= 1` (C), and one deletes a type annotation (E). Mutants are generated only on lines the solution adds, seeded (`20261206`), and two per task are cross-checked through real `harbor run`.

**15. Why are decoys a meaningful check?**
A decoy is a near-miss implementation from a different model (Sonnet) given only the instruction: misread, edge-case and happy-path variants. It only counts if it keeps all 2,434 existing tests green, so it really is "plausible". All 15 valid decoys score < 1.0 (25%–89%).

**16. How is the reward computed?**
Exactly the official formula. Any pass-to-pass failure gives 0.0; otherwise the reward is the share of fail-to-pass tests passing, and a missing test counts as failed. pytest runs once over the whole suite, and the verifier always writes `reward.txt`, so a crash can't produce a null reward.

**17. How do you guarantee reproducibility?**
The base SHA is pinned and asserted in each Dockerfile; the Python image and pytest versions are pinned; mutation is seeded; and every LLM call is cached under a content hash. `make all REPLAY=1` re-runs everything with no key, and a cache miss fails loudly. We ran a clean-room test from a fresh clone with no login: tasks byte-identical, 0 live calls, matrix 5/5.

**18. Why `environment_mode = "shared"`?**
Harbor's separate verifier starts a fresh environment that doesn't inherit the agent's file changes, so it would grade an untouched repo. With shared verification the verifier sees the agent's edits. We confirmed this against the Harbor docs (recorded in `docs/DECISIONS.md`).

**19. What does the Variation Score measure, and is it weak?**
It averages pairwise Jaccard overlap of touched files, touched symbols and requirement vocabulary (0.842; 1 = nothing in common). It's lexical, and we say so in the limitations. The stronger argument is structural: five axes that each need a different kind of change (parser, cross-parameter rule, dispatch change, text layout, runtime state).

**20. Why are 4 of 5 tasks "easy" for the blind solvers? Shouldn't benchmark tasks be hard?**
Valid first, hard second. We ran a harder profile (`hard-mode` branch): solvers dropped to 3/5, and failed mostly by breaking existing tests. But that profile produced 2 unfair tests and weaker mutation/decoy scores, so our own gauntlet told us not to ship it. Difficulty is a dial; validity is the floor.

**21. Which models did you use, and why?**
Claude Opus 5.5 writes specs, solutions and tests. Claude Sonnet 5.5 writes decoys and judges and acts as a blind solver; Claude Haiku 5.5 is a second blind solver. They run through the Claude Code CLI in headless mode. The adversarial roles deliberately use a different model from the writer. Claude Code was also our development assistant, declared in `docs/MODELS_AND_TOOLS.md`.

**22. What's the security story?**
Task tests make no network calls (static check greps for `requests`, `urllib`, `socket`), there are no credentials, and nothing involves exploits. On the live site, only a fixed set of actions can run (no user text reaches a shell), jobs are queued one at a time, and containers are cleaned up after each run.

**23. How does it scale to 1,000 tasks?**
Generation is per-task and parallel (2 at a time today on a laptop, limited by rate limits). At ~$1.73 and a few minutes of model time per task, 1,000 tasks is roughly $1.7k of model usage plus Docker compute. The cost driver is the gauntlet's Docker runs, which parallelise across machines.

**24. What are the limitations?**
One repo so far; a lexical diversity score; calibration with one attempt per solver rather than k = 3 Harbor agents; mutation covers only lines the solution adds. All are listed in `docs/TECHNICAL.md` §10.

**25. Is the live demo real, or a recording?**
Real: "Mark it live" posts to our server, which runs `harbor run` in Docker on the shipped task. The Engineer view streams the raw log. If the server is unreachable, the page plays a recorded real run from the same server and labels it "recorded run".

## C. If you don't know
"Good question. I don't want to guess. The evidence is in [file], and I'll follow up after the session." Then write it down.
