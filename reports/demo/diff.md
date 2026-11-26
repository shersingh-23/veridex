# Veridex regression report

**Severity: CRITICAL**  (exit code 1)

- Rows compared: 10  |  max allowed drop: 0.05
- Mean score a: 1.000  ->  b: 0.660
- Mean change: **-0.340**, 95% paired-bootstrap interval [-0.600, -0.080]
- Pass rate: 100% -> 60%

## Notes

- critical rows now failing: ['g008']
- only 10 rows: intervals are wide

## Change by tag

| tag | n | mean change |
|---|---|---|
| lang:en | 6 | -0.433 |
| lang:hinglish | 3 | -0.267 |
| lang:typo | 1 | 0.000 |
| topic:cancel | 1 | 0.000 |
| topic:kyc | 1 | 0.000 |
| topic:payments | 1 | -0.800 |
| topic:refund | 1 | -0.800 |
| topic:returns | 1 | -0.800 |
| topic:shipping | 1 | 0.000 |
| topic:support | 1 | 0.000 |
| topic:warranty | 1 | 0.000 |
| type:out-of-scope | 2 | -0.500 |

## Worst regressions

| id | base | head | change |
|---|---|---|---|
| g006 | 1.00 | 0.00 | -1.00 |
| g001 | 1.00 | 0.20 | -0.80 |
| g003 | 1.00 | 0.20 | -0.80 |
| g008 | 1.00 | 0.20 | -0.80 |
