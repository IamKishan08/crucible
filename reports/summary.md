# Crucible results: pallets/click 8.5.1 (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)

- Tasks shipped: **5/5** (one per variation axis)
- Official matrix: nop=0.0 on **5/5**, oracle=1.0 on **5/5**, oracle x3 stable on **5/5**
- Mutation kill rate: **0.92** (69/75 mutants)
- Decoys rejected: **12/12**
- Unfair tests (spec-sufficiency): **2**
- Variation Score: **0.86**
- Manual interventions on generated tasks: **0**
- Live LLM calls: 143 (reported CLI cost $23.79); replay needs 0.

## Per-task scorecard

| Task | Axis | REQs | Tests | Patch lines | nop | oracle | oracle x3 | Mutation kill | Decoys rejected | Unfair tests | Trace cov. | Repairs | Blind solver | Difficulty |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| click-a-duration-paramtype | A | 10 | 11 | 283 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 0.867 | 3/3 | 2 | 1.0 | 2 | 1.0 | easy |
| click-b-option-requires-excludes | B | 10 | 11 | 184 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 0.867 | 1/1 | 0 | 1.0 | 0 | 0.0 | hard |
| click-c-group-prefix-matching | C | 10 | 11 | 76 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 1.0 | 3/3 | 0 | 1.0 | 0 | 1.0 | easy |
| click-d-command-examples-section | D | 10 | 10 | 215 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 1.0 | 2/2 | 0 | 1.0 | 0 | 0.0 | hard |
| click-e-result-prompts-log | E | 10 | 12 | 53 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 0.867 | 3/3 | 0 | 1.0 | 0 | 1.0 | easy |

## Diversity (pairwise Jaccard)

| A | B | files | symbols | requirements | similarity |
|---|---|---|---|---|---|
| click-a-duration-paramtype | click-b-option-requires-excludes | 0.5 | 0.071 | 0.187 | 0.253 |
| click-a-duration-paramtype | click-c-group-prefix-matching | 0.25 | 0.0 | 0.102 | 0.117 |
| click-a-duration-paramtype | click-d-command-examples-section | 0.4 | 0.0 | 0.219 | 0.206 |
| click-a-duration-paramtype | click-e-result-prompts-log | 0.2 | 0.0 | 0.175 | 0.125 |
| click-b-option-requires-excludes | click-c-group-prefix-matching | 0.5 | 0.0 | 0.137 | 0.212 |
| click-b-option-requires-excludes | click-d-command-examples-section | 0.25 | 0.04 | 0.197 | 0.162 |
| click-b-option-requires-excludes | click-e-result-prompts-log | 0.0 | 0.0 | 0.173 | 0.058 |
| click-c-group-prefix-matching | click-d-command-examples-section | 0.333 | 0.0 | 0.137 | 0.157 |
| click-c-group-prefix-matching | click-e-result-prompts-log | 0.0 | 0.0 | 0.126 | 0.042 |
| click-d-command-examples-section | click-e-result-prompts-log | 0.0 | 0.0 | 0.207 | 0.069 |

