# Changelog

## [Unreleased]
- Core library: schema and dataset validation, metrics (agreement, Cohen's kappa, Wilson, paired bootstrap),
  deterministic checks, cached judge calls with strict verdict parsing, stub and OpenAI-compatible backends,
  runner and run files, calibration with gates and slices, probes (self-consistency, verbosity),
  regression diff with exit-code contract, leaderboard and offline reproduce, static HTML report card.
- `gallery` failure-gallery generator; docs: dataset_writing_guide, launch_kit.
- `stats` dataset profiler, `agree` (intra-rater / human-human kappa), `init` scaffold, `badge` generator,
  mutation-check script (15 injected bugs, all caught).
- Real calibration numbers: NOT YET. They require the maintainer's hand-labeled dataset and a real judge run.
