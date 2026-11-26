# Limitations (be honest about these in the README of any results you publish)

- **The stub judge is a toy.** It uses token overlap and number matching. It deliberately misses unsupported claims that
  contain no numbers (see sample row c004). Never report stub numbers as judge quality.
- **Single labeler.** Until a second person labels a subset, agreement with "the human" means agreement with one person.
  Report the intra-rater kappa (relabel 30 items after 24 hours) and, if available, the human-to-human kappa.
- **Small datasets.** With 30-60 items per criterion the intervals are wide. Say so next to every number.
- **Refusal detection in deterministic checks is phrase-based** and will miss unusual refusals or flag answers that merely
  mention a refusal phrase. It is a floor, not a verdict.
- **Substring checks** (`must_include`) are case-insensitive but not semantic.
- **Free-tier judges change over time** (model updates, quotas, terms). Results are date-stamped snapshots.
- **Binary rubrics lose nuance.** Partial credit is not modelled.
- **No pairwise mode yet,** so position bias is not measured. Verbosity sensitivity and self-consistency are measured.
- **Bootstrap intervals assume items are exchangeable.** Items written from the same source document are not independent.
