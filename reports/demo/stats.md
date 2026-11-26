# Dataset profile

## Golden set

- Rows: **10**  |  behaviors: {'answer': 8, 'refuse': 2}  |  difficulty: {'easy': 10}
- Critical rows: 1  |  rows with context: 8  |  untagged: 0
- lang: {'en': 6, 'hinglish': 3, 'typo': 1}
- topic: {'cancel': 1, 'kyc': 1, 'payments': 1, 'refund': 1, 'returns': 1, 'shipping': 1, 'support': 1, 'warranty': 1}
- type: {'out-of-scope': 2}

## Calibration set

- Items: **12**  |  labelers: ['sample']  |  untagged: 0

| criterion | n | pass | fail | pass rate | splits |
|---|---|---|---|---|---|
| correctness | 4 | 2 | 2 | 50% | {'dev': 2, 'test': 2} |
| faithfulness | 4 | 2 | 2 | 50% | {'dev': 2, 'test': 2} |
| refusal_correct | 4 | 2 | 2 | 50% | {'dev': 2, 'test': 2} |

- lang: {'en': 8, 'hinglish': 4}

## Warnings

- only 10 golden rows; the plan targets 60-100
- slice lang:en has 6 rows; slice results need at least 10
- slice lang:hinglish has 3 rows; slice results need at least 10
- slice lang:typo has 1 rows; slice results need at least 10
- correctness: 4 items; the plan targets about 30 per criterion
- faithfulness: 4 items; the plan targets about 30 per criterion
- refusal_correct: 4 items; the plan targets about 30 per criterion
- 6 fail label(s) have no note (protocol: one line per fail): ['c002', 'c004', 'c006', 'c008', 'c010']
- some items have no labeled_on date (protocol: label in two sessions on different days)
- one labeler only: say so in limitations, and run `veridex agree` against a relabel or a second person
- slice lang:en has 8 items; it will be reported as 'unproven'
- slice lang:hinglish has 4 items; it will be reported as 'unproven'
