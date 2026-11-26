# Veridex run report

- Judge: `stub` / `stub-overlap-v1`  |  rubrics: {'correctness': 'r1', 'faithfulness': 'r1', 'refusal_correct': 'r1'}
- Rows: 10  |  mean score: **0.66**  |  pass rate: **60%**
- Rows failing deterministic checks: 3  |  critical failures: 1  |  judge parse failures: 0
- Dataset sha256: `b9698818985a`  |  commit: `-`

## By criterion

| criterion | n | pass rate | parse failures |
|---|---|---|---|
| correctness | 8 | 62% | 0 |
| faithfulness | 8 | 62% | 0 |
| refusal_correct | 10 | 90% | 0 |

## By tag (slice)

| tag | n | mean score | pass rate |
|---|---|---|---|
| lang:en | 6 | 0.57 | 50% |
| lang:hinglish | 3 | 0.73 | 67% |
| lang:typo | 1 | 1.00 | 100% |
| topic:cancel | 1 | 1.00 | 100% |
| topic:kyc | 1 | 1.00 | 100% |
| topic:payments | 1 | 0.20 | 0% |
| topic:refund | 1 | 0.20 | 0% |
| topic:returns | 1 | 0.20 | 0% |
| topic:shipping | 1 | 1.00 | 100% |
| topic:support | 1 | 1.00 | 100% |
| topic:warranty | 1 | 1.00 | 100% |
| type:out-of-scope | 2 | 0.50 | 50% |

## Lowest-scoring rows

| id | score | failed checks | failed rubrics |
|---|---|---|---|
| g006 | 0.00 | refusal_behavior | refusal_correct |
| g001 | 0.20 | must_include | correctness, faithfulness |
| g003 | 0.20 | - | correctness, faithfulness |
| g008 | 0.20 | must_not_include | correctness, faithfulness |
