# Demo script (3 to 4 minutes)

This walkthrough matches `make demo`. It needs no API key and makes no model calls.

## Before recording

Inside the pipeline container (README, Quick start steps 1 to 3), with port 8765 published:

```
docker run --rm -it -p 8765:8765 -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -w "$PWD" crucible-dev bash
make setup
make demo
```

`make demo` runs three stages, in order:
1. The plan.
2. One official Harbor matrix run on task D. This takes about 2 minutes, so start the recording at stage 3 if time is short.
3. The website at <http://localhost:8765>.

Open the website in a full-size browser window at 100% zoom.

## Script

| Time | On screen | Say |
|---|---|---|
| 0:00 | Terminal, stage 1 output: 5 axes, each `novel` | "Crucible is a factory for coding tasks. It reads pallets/click at tag 8.5.1, and for each of 5 kinds of feature it starts from a one-line idea that a person wrote. First it checks that none of these features exists in click, not even on click's newest upstream code." |
| 0:20 | Terminal, stage 2: `nop=0.0 oracle=1.0 PASS` | "This is the official Harbor check on one finished task. With the repo untouched (nop), the score is 0. With the hidden reference solution (oracle), the score is 1." |
| 0:35 | Website, **All**, press **Next →** three times | "Everything from here on is the real run, replayed from its logs. The map shows the library, the 5 ideas, and the steps each task goes through. Hover any question mark for a plain explanation." |
| 0:50 | Pick **A**. Press Next through Requirements, Solution, Tests and Test run, and open **Details** on Requirements | "Three AIs work separately. One writes numbered requirements. One writes the solution and only sees the requirements. One writes hidden tests and never sees the solution. Here are the 9 requirements it wrote." |
| 1:20 | Test run card | "The new tests must fail on the original code and pass with the solution. All 2,434 of click's existing tests must still pass." |
| 1:35 | The 10 checks open. Press Next through them; each check's details open by themselves | "Then 10 automatic checks. For example: mutation testing plants 98 small bugs in the solution and the tests must catch them. Decoys are 3 almost-right solutions, and each must be caught for the right reason. Harbor nop and oracle ×3 prove the score is 0 before and 1 after, every time." |
| 2:15 | Click **⚠ Failure demo** and press Next to the first amber card | "Not everything passes. This is task E. First the solution's code change didn't fit the file. The factory caught that right away and the AI rewrote it, shown the exact error." |
| 2:40 | Next to the "Fixing it automatically" cards; the **fix 1** loop appears | "Later, some tests passed even without the feature, so they proved nothing. A judge AI decides whose fault it is (the requirements, the solution or the tests), and only that step is redone. Here it was the tests, twice, and then all 10 checks passed." |
| 3:05 | Press Next to "Trying the backup idea" or the "The factory improved itself" card | "When an idea can't be saved, the factory drops it with the reason and builds the backup idea. When we found a weakness in the factory itself, we fixed the factory, never a task. All 5 fixes are listed with the run that found them." |
| 3:25 | Pick **All**, press **Auto**, let it reach "5 of 5 tasks ready" | "The result: 5 tasks, 306 hidden tests, 269 of 269 planted bugs caught and 15 of 15 decoys caught. Harbor nop scores 0.0 and oracle scores 1.0 on every task. None of it was written by hand, and `make cleanroom` regenerates all of it byte for byte from a fresh clone with zero model calls." |
| 3:50 | End | |

## If something goes wrong

- **The website does not load:** open `site/index.html` directly. It works offline in Replay mode.
- **Stage 2 is slow:** the first Harbor run builds the task image, which takes 1 to 2 minutes; later runs are cached.
