# Crucible demo narration

## Scene 1: 01_title

Crucible, by Vektor Labs. A self-auditing coding task factory, built for Track one of the Innodata A I Hackathon.

## Scene 2: 02_problem

Evaluating A I coders needs realistic, trustworthy tasks. Hand-made tasks don't scale, and L L M made tasks are often silently broken: tests that pass without the feature, or that demand things the spec never said. Crucible audits every task before it ships.

## Scene 3: 03_architecture

It reads pallets click at release eight point five point one, plans one feature per variation axis, writes a numbered spec, has a Claude Code agent implement it, writes hidden tests from the spec alone, and verifies everything in Docker. Every task then runs a nine-check gauntlet, and failures are repaired automatically.

## Scene 4: 04_tasks

Five tasks, five different axes: a new value type, a cross-option constraint, a flag-gated behaviour change, help rendering, and a testing utility. All pinned to the same release commit, with all two thousand four hundred thirty four existing tests as the regression set.

## Scene 5: 05_terminal_cli

Here is the crucible command line, and its unit tests. Below is the recorded clean-room run: a fresh clone, replaying from the committed cache with no A P I key and no login. The regenerated task packages were byte-identical to the committed ones.

## Scene 6: 06_anatomy

Each task is a standard Harbor package. The instruction is the only thing the agent sees, with numbered requirements. Then a reference patch, and hidden tests named by requirement id.

## Scene 7: 07_harbor_nop

Now the official validation, live. First the no-op agent, which does nothing. Harbor reports a reward of zero point zero.

## Scene 8: 08_harbor_oracle

Now the oracle agent, which applies the reference patch. Reward one point zero. All five tasks pass this matrix, and the oracle stays at one point zero over three repeats.

## Scene 9: 09_gauntlet

On top of the matrix sits the gauntlet. Every task ships with zero unfair tests, zero manual fixes, full requirement traceability, and the feature confirmed absent from upstream Click. The Variation Score is zero point eight four two.

## Scene 10: 10_mutation_decoys

Mutation testing kills seventy of seventy-three mutants of the reference solution, ninety-six percent. We report the three survivors honestly. And fifteen of fifteen plausible but wrong decoy implementations are rejected.

## Scene 11: 11_calibration

Blind solvers, Claude Sonnet and Haiku, see only the instruction. Both fully solve four of five tasks, and both miss the same requirement on the prefix-matching task. In a harder experiment, solvers implemented the feature but broke existing tests, which the full regression suite catches.

## Scene 12: 12_criteria

Each judging criterion maps to concrete evidence in the repo: a one-command replay, real Harbor validation, a measured variation score, the gauntlet itself, and calibration of real A I coders.

## Scene 13: 13_closing

Crucible: trustworthy, reproducible, diverse coding tasks, with zero hand edits. The code is at github dot com, slash Iam Kishan zero eight, slash crucible. Thank you.
