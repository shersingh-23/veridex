# Launch kit (templates; fill ONLY with your real results)

Positioning: judge-auditing tools already exist (see README Related tools). Lead with YOUR data and findings
(the labeled English + Hinglish set, the free-judge leaderboard, the failure gallery), not with "a new tool".

Rules: no bought stars, no bots, no star swaps. Date-stamp every number. Use "to my knowledge" for novelty claims,
and run fresh searches before writing the word "first". Check each community's self-promotion rules.

## 1. README hero (first screen)
- Title: Veridex
- One line: Find out which free LLM you can trust as a judge, and check your own judge against human labels in one command.
- Badges: CI, license, Python version, the judge-kappa badge from `veridex badge`.
- A 20-30 second terminal recording of `veridex compare-judges` printing the leaderboard.
- "Try it in 60 seconds": install, `veridex reproduce ...` (no API key), open the HTML report card.
- The leaderboard table, with the date and exact model ids.
- Three use cases: choose a judge for free; gate a prompt change in CI; audit a RAG or fine-tuned model.
- "How we measured" (2-3 lines) + link to the dataset card and docs/limitations.md.

## 2. Show HN template
Title: Show HN: Veridex, which free LLM can you trust as a judge? [add only what is true]
First comment skeleton:
- What it is (2 sentences) and why you built it (one honest sentence).
- What you measured: [N] items, [N] judges, [date]. The main finding in one sentence, with the interval, not just the point value.
- Limitations you already know (single labeler, small n, free-tier models change).
- How to reproduce with no key (one command).
- What feedback you want (specific): "Which rubric would you add?"
Stay in the thread for the first day and answer everything, including criticism.

## 3. Blog post outline: "I tested [N] free LLMs as judges against my own labels"
1. The problem: an unmeasured judge is an opinion. 2. Setup: dataset, rubrics, labeling protocol, DEV/TEST split.
3. Results table with intervals; rank by the kappa lower bound. 4. Three surprising failures (from `veridex gallery`).
5. Bias probes: verbosity and self-consistency. 6. What the intra-rater and human-human kappa say about the ceiling.
7. Limitations and what you would do next. 8. How to reproduce, and an invitation to add a judge via a pull request.

## 4. Tester round (before launch, 5 people on clean machines)
Ask each to: clone, install, run `pytest -q`, run the 60-second quickstart, and tell you the first thing that confused them.
Record: time to finish, errors, questions. Fix the top three problems. Thank them; ask for feedback, not stars.

## 5. Launch-day checklist
- [ ] CI green; fresh-clone quickstart tested today. - [ ] Every README number matches `veridex reproduce` output.
- [ ] LICENSE, CHANGELOG, limitations.md, dataset card present. - [ ] No keys or private data in history.
- [ ] Post to HN, then the communities where it fits, then LinkedIn/X with the leaderboard image.
- [ ] Be reachable for 24 hours; reply to every comment and issue.

## 6. After launch
Label a few `good first issue`s; ship v0.2 within 2-3 weeks; publish the failure gallery as a follow-up; add the project
to your resume, profile README, and freelance proposals; keep a short list of what users asked for.
