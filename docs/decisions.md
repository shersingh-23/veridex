# Design decisions

1. **Standard library only.** No third-party runtime dependencies. Installs anywhere, tests run offline,
   fewer moving parts to explain. Trade-off: hand-written statistics (kept small and cross-checked with scikit-learn in tests).
2. **TOML for config and rubrics** (`tomllib`, Python 3.11+). Strict: unknown keys are errors, so typos never silently change behaviour.
3. **Binary verdicts (pass/fail), one rubric per question.** Makes kappa, Wilson intervals and confusion matrices clean.
4. **Undefined kappa fails the gate.** If everyone used one class, agreement says nothing about skill.
5. **Parse failures are data.** A judge reply that cannot be parsed is retried (each attempt cached separately), then recorded
   as `parse_ok=false`. In run scores it counts as a fail (conservative); in calibration it is excluded from kappa and reported
   as a parse-failure rate that has its own gate.
6. **Ties in repeated judging count as fail** (conservative).
7. **Cache key = sha256 of backend, model, rubric name and version, system text, user text, temperature, repeat, attempt.**
   Changing the rubric version, the answer text, or the repeat index is a miss; anything else is a hit. This is what makes
   `reproduce` possible.
8. **Rubric applicability:** `correctness` needs an answerable row with a reference; `faithfulness` needs a context;
   `refusal_correct` applies to every row. Weights are renormalised over the applicable rubrics.
9. **Regression decision:** critical if a critical-tagged row flips from pass to fail, or the mean drop reaches `max_drop` and
   the whole 95% paired-bootstrap interval is below zero. A drop that reaches the threshold but is not distinguishable from
   noise is a `warn` (exit 0) with an explanatory note.
10. **DEV/TEST split for calibration.** Rubric wording may be tuned on DEV only; the reported kappa comes from the frozen TEST split.
11. **Offline mode** swaps in a backend with the same name/model as the real one (so cache keys match) that refuses to call anything.
