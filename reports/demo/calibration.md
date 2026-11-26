# Judge calibration report

Judge: `stub/stub-overlap-v1`

Items: 12  |  overall gate: **FAIL**

## Per criterion

| criterion | n | agreement [95% Wilson] | kappa [95% bootstrap] | parse fail | gate |
|---|---|---|---|---|---|
| correctness | 4 | 1.00 [0.51, 1.00] | 1.00 [1.00, 1.00] | 0% | FAIL: n_parsed 4 < min_n 5 |
| faithfulness | 4 | 0.75 [0.30, 0.95] | 0.50 [0.00, 1.00] | 0% | FAIL: n_parsed 4 < min_n 5; kappa 0.50 < 0.6 |
| refusal_correct | 4 | 1.00 [0.51, 1.00] | 1.00 [1.00, 1.00] | 0% | FAIL: n_parsed 4 < min_n 5 |

## Confusion matrices (rows = human, columns = judge)

**correctness**: human pass -> judge pass 2, judge fail 0; human fail -> judge pass 0, judge fail 2

**faithfulness**: human pass -> judge pass 2, judge fail 0; human fail -> judge pass 1, judge fail 1

**refusal_correct**: human pass -> judge pass 2, judge fail 0; human fail -> judge pass 0, judge fail 2

## Slices (pooled across criteria)

| slice | n | agreement | kappa | status |
|---|---|---|---|---|
| lang:en | 8 | 0.88 | 0.75 | unproven |
| lang:hinglish | 4 | 1.00 | 1.00 | unproven |

'unproven' means too few items to say anything about this slice.

## Disagreements (judge differs from human)

| id | criterion | human | judge | human note | judge reasoning |
|---|---|---|---|---|---|
| c004 | faithfulness | fail | pass | - | stub: grounded fraction=0.50 |
