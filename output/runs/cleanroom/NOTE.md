# Clean-room result: what passed and what did not

Run: `make cleanroom` on commit dc7f808, REPLAY=1, no API key in the environment (152.6 min).
Full numbers: `cleanroom.json` in this folder; logs: `plan.log`, `all.log`, `matrix/`.

| | Result |
|---|---|
| Live LLM calls | **0** (64 answers served from the replay cache) |
| Official Harbor matrix on the regenerated packages | **5 / 5** (nop 0.0, oracle 1.0 on every task) |
| Regenerated packages byte-identical to `output/tasks/` | **4 / 5** (A, B, D, E identical; C differs) |

## Why task C is not byte-identical

The replay reached task C's first mutation round and asked the survivor judge a question that is
not in the cache (`CacheMiss role=survivor_judge`). The cause is one mutant, not the cache:

- The 36 mutants are byte-for-byte the same as in the original run (checked file by file).
- In the original run, mutant `m008` survived round 0 (the cached judge prompt lists m008, m034, m035, m036).
- In the clean room, the same tests killed `m008` (several REQ-6 / REQ-7 tests fail on it), so only
  m034, m035 and m036 survived. A different survivor list is a different prompt, and REPLAY=1 refuses
  to call a model, so the C attempt stopped there.

So one mutation result for task C was not repeatable between two runs. We have not found the root
cause yet. The shipped task C itself is unaffected: it passed all 10 gates in the original run, and the
clean room's package for C still passes the official matrix (nop 0.0, oracle 1.0).

Two other cache misses in `all.log` are expected and harmless: the first ideas for D
(`examples-section`) and E (`prompts-log`) were rejected in the original run by an older pipeline
with no build-repair loop. The current pipeline tries a repair whose answer was never recorded, so the
replay moves to the backup idea, which is the task that shipped.
