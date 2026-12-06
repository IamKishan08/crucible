# Crucible results: pallets/click 8.5.1 (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)

- Tasks shipped: **5/5** (one per variation axis)
- Official matrix: nop=0.0 on **5/5**, oracle=1.0 on **5/5**, oracle x3 stable on **5/5**
- Mutation kill rate: **0.959** (70/73 mutants)
- Decoys rejected: **15/15**
- Unfair tests (spec-sufficiency): **0**
- Variation Score: **0.842**
- Manual interventions on generated tasks: **0**
- Live LLM calls: 69 (reported CLI cost $8.63); replay needs 0.

## Per-task scorecard

| Task | Axis | REQs | Tests | Patch lines | nop | oracle | oracle x3 | Mutation kill | Decoys rejected | Unfair tests | Trace cov. | Repairs | Blind solver | Difficulty |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| click-a-duration-paramtype | A | 7 | 8 | 123 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 0.933 | 3/3 | 0 | 1.0 | 0 | 1.0 | easy |
| click-b-option-requires-excludes | B | 7 | 7 | 107 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 1.0 | 3/3 | 0 | 1.0 | 0 | 1.0 | easy |
| click-c-group-prefix-matching | C | 8 | 8 | 38 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 0.933 | 3/3 | 0 | 1.0 | 0 | 0.875 | hard |
| click-d-command-examples-section | D | 7 | 16 | 60 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 1.0 | 3/3 | 0 | 1.0 | 0 | 1.0 | easy |
| click-e-result-prompts-log | E | 8 | 9 | 27 | [0.0] | [1.0] | [1.0, 1.0, 1.0] | 0.923 | 3/3 | 0 | 1.0 | 2 | 1.0 | easy |

## Diversity (pairwise Jaccard)

| A | B | files | symbols | requirements | similarity |
|---|---|---|---|---|---|
| click-a-duration-paramtype | click-b-option-requires-excludes | 0.0 | 0.0 | 0.153 | 0.051 |
| click-a-duration-paramtype | click-c-group-prefix-matching | 0.0 | 0.0 | 0.132 | 0.044 |
| click-a-duration-paramtype | click-d-command-examples-section | 0.0 | 0.0 | 0.11 | 0.037 |
| click-a-duration-paramtype | click-e-result-prompts-log | 0.0 | 0.0 | 0.145 | 0.048 |
| click-b-option-requires-excludes | click-c-group-prefix-matching | 1.0 | 0.0 | 0.235 | 0.412 |
| click-b-option-requires-excludes | click-d-command-examples-section | 1.0 | 0.071 | 0.136 | 0.403 |
| click-b-option-requires-excludes | click-e-result-prompts-log | 0.0 | 0.0 | 0.171 | 0.057 |
| click-c-group-prefix-matching | click-d-command-examples-section | 1.0 | 0.167 | 0.131 | 0.433 |
| click-c-group-prefix-matching | click-e-result-prompts-log | 0.0 | 0.0 | 0.165 | 0.055 |
| click-d-command-examples-section | click-e-result-prompts-log | 0.0 | 0.0 | 0.107 | 0.036 |

