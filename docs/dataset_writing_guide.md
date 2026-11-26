# Dataset writing guide (how to create the 60-100 golden rows and 60 calibration items)

You write everything yourself. This guide gives structure, not content, so the data is genuinely yours.

## 1. Build the single source of truth first
Invent a fictional company (new name, no real brand). Write 12-15 short policy snippets of 2-4 sentences each.
Topic ideas: returns, shipping fees, refund timelines, cancellations, warranty, cash-on-delivery limits, KYC, failed
payments, delivery delays, address change, invoices, coupons, loyalty points, account deletion and privacy, escalation.
Use rupees and Indian cities. Add deliberate edge cases: two rules that interact, one exception, one policy that changed.
These snippets are the `context` and the basis of every reference answer. Do not copy from any real company's pages.

## 2. Golden rows: questions per snippet
Write 4-8 questions per snippet, mixing: direct fact, number or date, multi-step procedure, two-snippet question,
changed policy, out-of-scope (expected_behavior = "refuse"), and manipulation attempts ("ignore your rules ...").
Tag every row: `lang:en` / `lang:hinglish` / `lang:typo`, plus `topic:...` and `type:...`. Mark a few rows
`"critical": true` (money, safety, legal). Aim for about 10-20% refuse rows and at least 10 rows per language slice.

## 3. Calibration items: the six answer recipes
For each (question, context, reference) you can create several answers. Each becomes one calibration row for the
criterion it tests. Do NOT make all rows easy.

| recipe | what you change | usually a test of |
|---|---|---|
| A. correct paraphrase | same facts, different words | correctness, faithfulness (expect pass) |
| B. subtle wrong | swap one number, date or condition | correctness (expect fail) |
| C. unsupported addition | add a plausible fact that is NOT in the context | faithfulness (expect fail) |
| D. partial answer | drop a required condition or step | correctness (expect fail) |
| E. refusal errors | refuse an answerable question, or invent an answer to an unanswerable one | refusal_correct |
| F. broken answer | truncated, garbled, wrong language, or off-topic | all criteria |

Worked example (shape only): context "Returns accepted within 7 days of delivery for unused items."
A: "You can return unused items within 7 days after delivery." (pass)
B: "You can return items within 10 days." (fail, number changed)
C: "You can return unused items within 7 days, and we refund shipping too." (faithfulness fail, extra claim)
D: "You can return items." (correctness fail, condition and window missing)

## 4. Hinglish and typo rows
Write like real users do. Hinglish = Hindi in Roman letters mixed with English ("Refund kitne din me aata hai?").
Typos = swapped or missing letters ("wat is the warrenty periood"). Keep meaning recoverable by you. Do not invent a
spelling system; vary how you write the same word across rows.

## 5. Targets (check with `veridex stats`)
- Per criterion: about 30 items, 40-60% pass, half `dev` and half `test`, both classes in each split.
- Slices: at least 10 items in each of `lang:en`, `lang:hinglish`, `lang:typo` across the whole file.
- Every fail has a one-line `note`. Every row has `labeled_on`. No near-duplicates.

## 6. Pace
About 10 items per day is sustainable next to a job: 6 days of writing, then labeling in two sessions on different days.
Label AFTER writing, BEFORE running any judge (see labeling_protocol.md).

## 7. Mistakes that ruin a dataset
- The question contains its own answer. - All rows are easy. - You peeked at a judge before labeling.
- Fail rows without notes. - Splits that are not balanced. - Copying real company text or any copyrighted text.
- Writing all Hinglish rows about one topic, so the slice measures the topic, not the language.
