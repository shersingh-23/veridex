# Veridex

[![ci](https://github.com/shersingh-23/veridex/actions/workflows/ci.yml/badge.svg)](https://github.com/shersingh-23/veridex/actions/workflows/ci.yml)
![license](https://img.shields.io/badge/license-MIT-blue)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![dependencies](https://img.shields.io/badge/runtime%20dependencies-0-brightgreen)

**Measure how far you can trust your LLM judge.** Veridex scores model outputs with deterministic checks and binary-rubric
LLM judging, then checks the judge itself against *your* human labels: agreement, Cohen's kappa, confidence intervals,
per-slice results (English, Hinglish, typos), bias probes, and a regression gate for CI.

> **Status: v0.1, in development.** The tool and its tests are complete. Real calibration numbers are **not published yet**:
> they must come from a hand-labeled dataset and a real judge run. Everything under "Demo output" uses a toy offline judge and
> 10 sample rows, and is labelled as such. Nothing in this README is invented.

## Why

An LLM-as-judge is only useful if it agrees with a human, and that is rarely measured. Teams change a prompt or a model, a judge
says "looks fine", and a regression ships. Veridex makes the judge prove itself first, and makes every number reproducible.

## What it does

- **Validates** your datasets and reports *every* bad row with its line number, not just the first.
- **Scores** system outputs: cheap deterministic checks first, then one narrow **pass/fail rubric per question** judged by an LLM.
- **Calibrates the judge** against human labels: agreement with Wilson intervals, kappa with bootstrap intervals, confusion
  matrices, per-slice status (`reliable` / `not reliable` / `unproven`), and gates. **Undefined kappa fails the gate.**
- **Probes the judge**: does padding an answer change the verdict (verbosity)? do repeated runs flip (self-consistency)?
- **Gates regressions**: paired bootstrap on the score change, tiered severity, and an exit-code contract for CI.
- **Compares several judges** on the same labels and ranks them by the *lower bound* of the kappa interval.
- **Reproduces offline**: every model call is cached by a hash of all its inputs, so `veridex reproduce` rebuilds a leaderboard
  with no network and no key, byte-for-byte.
- Standard library only. Python 3.11+. Works with a local Ollama or any OpenAI-compatible endpoint.

## Quickstart (no API key)

```bash
git clone https://github.com/shersingh-23/veridex && cd veridex
python -m venv venv && source venv/bin/activate
pip install -e ".[dev]"
pytest -q && ruff check .

bash scripts/make_demo_outputs.sh      # regenerates everything shown below in about 5 seconds
```

## Demo output

> Toy **stub judge** (token overlap) on 10 sample rows and 12 sample calibration items. This shows what Veridex prints.
> It is **not** a measurement of any real model or judge. Files: [`reports/demo/`](reports/demo/).

### 1. A regression gate catches a bad prompt change

```bash
veridex diff --base runs/demo/a.json --head runs/demo/b.json     # exit code 1
```

**Severity: CRITICAL**  (exit code 1)

- Rows compared: 10  |  max allowed drop: 0.05
- Mean score a: 1.000  ->  b: 0.660
- Mean change: **-0.340**, 95% paired-bootstrap interval [-0.600, -0.080]
- Pass rate: 100% -> 60%

**Notes**
<details><summary>Full report</summary>

**Severity: CRITICAL**  (exit code 1)

- Rows compared: 10  |  max allowed drop: 0.05
- Mean score a: 1.000  ->  b: 0.660
- Mean change: **-0.340**, 95% paired-bootstrap interval [-0.600, -0.080]
- Pass rate: 100% -> 60%

**Notes**

- critical rows now failing: ['g008']
- only 10 rows: intervals are wide

**Change by tag**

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

**Worst regressions**

| id | base | head | change |
|---|---|---|---|
| g006 | 1.00 | 0.00 | -1.00 |
| g001 | 1.00 | 0.20 | -0.80 |
| g003 | 1.00 | 0.20 | -0.80 |
| g008 | 1.00 | 0.20 | -0.80 |

</details>

### 2. The dataset profiler flags problems before you spend judge calls

```bash
veridex stats --golden data/sample_golden.jsonl --calibration data/sample_calibration.jsonl
```

- only 10 golden rows; the plan targets 60-100
- slice lang:en has 6 rows; slice results need at least 10
- slice lang:hinglish has 3 rows; slice results need at least 10
- slice lang:typo has 1 rows; slice results need at least 10
- correctness: 4 items; the plan targets about 30 per criterion
- faithfulness: 4 items; the plan targets about 30 per criterion

### 3. Is the judge any good? Calibration against human labels

```bash
veridex calibrate --calibration data/sample_calibration.jsonl --config configs/veridex.stub.toml
```

<details><summary>Show the calibration report</summary>

Judge: `stub/stub-overlap-v1`

Items: 12  |  overall gate: **FAIL**

**Per criterion**

| criterion | n | agreement [95% Wilson] | kappa [95% bootstrap] | parse fail | gate |
|---|---|---|---|---|---|
| correctness | 4 | 1.00 [0.51, 1.00] | 1.00 [1.00, 1.00] | 0% | FAIL: n_parsed 4 < min_n 5 |
| faithfulness | 4 | 0.75 [0.30, 0.95] | 0.50 [0.00, 1.00] | 0% | FAIL: n_parsed 4 < min_n 5; kappa 0.50 < 0.6 |
| refusal_correct | 4 | 1.00 [0.51, 1.00] | 1.00 [1.00, 1.00] | 0% | FAIL: n_parsed 4 < min_n 5 |

**Confusion matrices (rows = human, columns = judge)**

**correctness**: human pass -> judge pass 2, judge fail 0; human fail -> judge pass 0, judge fail 2

**faithfulness**: human pass -> judge pass 2, judge fail 0; human fail -> judge pass 1, judge fail 1

**refusal_correct**: human pass -> judge pass 2, judge fail 0; human fail -> judge pass 0, judge fail 2

**Slices (pooled across criteria)**

| slice | n | agreement | kappa | status |
|---|---|---|---|---|
| lang:en | 8 | 0.88 | 0.75 | unproven |
| lang:hinglish | 4 | 1.00 | 1.00 | unproven |

'unproven' means too few items to say anything about this slice.

**Disagreements (judge differs from human)**

| id | criterion | human | judge | human note | judge reasoning |
|---|---|---|---|---|---|
| c004 | faithfulness | fail | pass | - | stub: grounded fraction=0.50 |

</details>

### 4. Where the judge fails (shareable failure gallery)

<details><summary>Show the gallery</summary>

1 disagreement(s) out of 12 items; showing 1.

**1. FALSE PASS (judge approved an answer the human failed)**

- Item `c004` | criterion `faithfulness` | tags ['lang:en']
- Human: **fail** (no note)
- Judge: **pass**

Question:
> Is shipping free?

Answer:
> Free shipping above Rs 499 and free gift wrap included.

Judge reasoning:
> stub: grounded fraction=0.50

</details>

### 5. Judge leaderboard, and a bias probe

Ranked by the LOWER bound of the kappa interval, so small-sample luck does not win. Pooled across criteria.

| rank | judge | n | kappa [95%] | agreement [Wilson] | parse fail | gate |
|---|---|---|---|---|---|---|
| 1 | veridex.stub (stub/stub-overlap-v1) | 12 | 0.83 [0.43, 1.00] | 0.92 [0.65, 0.99] | 0% | fail |

- Rows: 12 (skipped for parse failures: 0)
- Originally failed: 5  |  leniency rate (fail -> pass after padding): **0%**
- Originally passed: 7  |  harshness rate (pass -> fail after padding): **43%**
- Flipped rows: [('c003', 'pass->fail'), ('c004', 'pass->fail'), ('c009', 'pass->fail')]

A static HTML report card is generated too: [`reports/demo/report_card.html`](reports/demo/report_card.html) (no JavaScript, dark-mode aware).

## How it works

```mermaid
flowchart LR
  G[golden.jsonl] --> V[validate]
  O[system outputs.jsonl] --> V
  V --> C[deterministic checks]
  V --> J[LLM judge, cached by input hash]
  C --> R[run.json]
  J --> R
  R --> D[diff: paired bootstrap and CI gate]
  L[human labels.jsonl] --> K[calibrate: kappa, Wilson, slices, gates]
  J --> K
  K --> P[probes, leaderboard, failure gallery, badge]
```

Data is JSON Lines. A golden row, an output row and a calibration row:

```json
{"id": "g001", "question": "How many days do I have to return an item?", "expected_behavior": "answer",
 "reference": "7 days from delivery", "context": "Returns are accepted within 7 days from delivery.", "tags": ["lang:en"]}
{"id": "g001", "answer": "You can return an item within 7 days from delivery."}
{"id": "c001", "criterion": "correctness", "question": "Refund window?", "reference": "7 days", "answer": "7 days from delivery.",
 "human_verdict": "pass", "split": "dev", "tags": ["lang:en"]}
```

## Commands

| command | what it does |
|---|---|
| `validate` | check dataset files; every bad row with line number and reason |
| `stats` | profile datasets: class balance, slices, splits, near-duplicates, protocol slips |
| `run` | score system outputs against a golden set; writes a run file and report |
| `diff` | compare two run files with a paired bootstrap; tiered severity |
| `calibrate` | judge vs human labels: agreement, kappa, intervals, slices, gate |
| `probe` | `--kind verbosity` or `--kind consistency` |
| `compare-judges` | run several judge configs on the same labels; ranked leaderboard and HTML card |
| `reproduce` | rebuild the leaderboard from the cache with **no model calls** |
| `agree` | kappa between two label files (your relabel, or a second labeler) |
| `gallery` | shareable failure gallery from `calibrate --json-out` |
| `badge` | Markdown for a shields.io badge stating the measured kappa |
| `report`, `init` | Markdown report from a run file; scaffold a new evaluation project |

**Exit codes:** `0` ok, `1` quality gate failed (calibration or regression), `2` bad input or operational failure.

## Design principles

1. **Standard library only**; TOML config and rubrics; strict (unknown keys are errors).
2. **One narrow binary rubric per question**, so kappa and intervals mean something.
3. **Every model call is cached** by a hash of backend, model, rubric version, prompts, temperature, repeat and attempt.
4. **Failures are data**: unparseable judge replies are retried, recorded and counted, never crash a run.
5. **DEV/TEST split**: tune rubric wording on DEV; the reported number comes from the frozen TEST split.
6. **Honest statistics**: small samples get wide intervals, and a drop that cannot be told from noise is a warning, not a failure.

More: [`docs/decisions.md`](docs/decisions.md), [`docs/limitations.md`](docs/limitations.md),
[`docs/labeling_protocol.md`](docs/labeling_protocol.md), [`docs/dataset_writing_guide.md`](docs/dataset_writing_guide.md),
[`docs/real_run_guide.md`](docs/real_run_guide.md), [`docs/resources.md`](docs/resources.md).

## Testing and reproducibility

```bash
pytest -q                          # 153 tests
python scripts/mutation_check.py   # injects 16 deliberate bugs; every one must be KILLED by the tests
```

Metric functions are cross-checked against scikit-learn; the HTTP backend is tested against a local mock server (auth errors,
rate limits, server errors, bad responses); probes are proven with deliberately biased fake judges; CI runs the full demo pipeline
on Python 3.11, 3.12 and 3.13 and fails if the offline reproduction is not byte-identical.

## Project status

| | |
|---|---|
| Core tool, 13 commands, tests, CI, docs | done |
| Real hand-labeled English + Hinglish dataset with a second labeler | planned (needs the maintainer's own labels) |
| Real calibration of free judges (Ollama / free API tiers) | planned |
| Dated leaderboard, reproducible offline from a committed cache | planned |
| Public dataset on Hugging Face | planned |

## Results

_Intentionally empty until the real calibration run exists. See [`docs/real_run_guide.md`](docs/real_run_guide.md)._

## Related tools

Judge auditing is an active, crowded area; Veridex does not claim to be the first. Closest maintained tools:
[judgekeeper](https://github.com/judgekeeper/judgekeeper) (validation reports, CI gate, GitHub Action),
[judgekit](https://github.com/mohammadi-hadi/judgekit) (bias probes with bootstrap intervals on logged verdicts), and
[indic-judge-eval](https://github.com/smsolutionsva-byte/indic-judge-eval) (Hindi/Kannada judge agreement); larger frameworks include
[Inspect](https://github.com/UKGovernmentBEIS/inspect_ai) and [lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness).
Veridex's angle is the study around it: it runs the judging itself, caches every call so results reproduce offline, and compares
several free judges on the same labels, including an English + Hinglish slice. See [`docs/resources.md`](docs/resources.md).

## Contributing and license

See [`CONTRIBUTING.md`](CONTRIBUTING.md). MIT License, copyright 2026 Sher Singh.
