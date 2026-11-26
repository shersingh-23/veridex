# Labeling protocol (write your own details into this file before labeling)

Goal: produce human labels you can defend. Follow this order exactly.

1. **Rubrics first.** Finalise the wording of `rubrics/*.toml` for the first pass (version r1).
2. **Write items.** For each criterion write ~20-30 items covering: clearly correct, clearly wrong, subtly wrong
   (one changed number or condition), partially correct, polite refusal, garbled or truncated answer.
   Include slices: `lang:en`, `lang:hinglish`, `lang:typo`. Keep 40-60% passes.
3. **Shuffle** the file so similar items are not adjacent.
4. **Label BEFORE running any judge.** Set `human_verdict` to `pass` or `fail`. Write a one-line `note` for every fail.
5. **Borderline rule:** if you hesitate, apply the rubric's FAIL condition literally. Write the reason in `note`.
6. **Two sessions on different days.** Note `labeled_on`.
7. **Split:** mark half the items `"split": "dev"` and half `"split": "test"` (balanced by criterion and class).
   You may improve rubric wording by looking at DEV disagreements only. TEST is frozen: run it once, report it.
8. **Intra-rater check:** after at least 24 hours relabel ~30 random items WITHOUT looking at your old labels, into a
   separate file, and compute kappa between the two passes. Target >= 0.7; if lower, your rubric is ambiguous.
9. **Second labeler (optional but valuable):** a friend, with consent, labels 30-40 items using only this protocol and the
   rubric files. They must not see your labels or any judge output. Report human-to-human kappa as the ceiling.
10. Record who labeled what, when, and any rubric version changes in `docs/devlog.md`.
