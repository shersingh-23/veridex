# Open-source resources for Veridex (what to download, and what each is good for)

Researched 12 November 2026 from public pages. Free-tier limits, licenses and model names change often: open the linked
page and confirm before you depend on anything. "Seen" means I read it in search results; I did not run any of this code.

## 1. A judge model (you need at least one)

### Option A: local with Ollama (free, private, slower, weaker as a judge)
- Install on Ubuntu: `curl -fsSL https://ollama.com/install.sh | sh` (the official script; read it first if you prefer).
- RAM guide from the install guides I read: about 8 GB for 3B models, 16 GB for 7B-8B models. CPU works, a GPU is optional.
- Starter pulls named in those guides: `ollama pull llama3.2:3b` (about 2 GB), `ollama pull gemma3:4b`, `ollama pull llama3.1:8b`,
  and the qwen3 family. Check each model's license on its Ollama page.
- The server listens on `http://127.0.0.1:11434`; the OpenAI-compatible base URL for Veridex is `http://localhost:11434/v1`.
- Expect small models to break the JSON output format sometimes. Veridex records those as parse failures; use a stronger judge for real numbers.

### Option B: a free API tier (stronger judge, quota-limited)
Phone verification and quotas differ; limits below are what third-party trackers reported in Sept-Oct 2026. Confirm on the official page.
| provider | get a key | official limits page | OpenAI-compatible base URL | reported free limits |
|---|---|---|---|---|
| Groq | https://console.groq.com/keys | https://console.groq.com/docs/rate-limits | https://api.groq.com/openai/v1 | about 30 requests/min and 1,000/day on most free chat models; token caps apply (a tracker saw a limit cut on one model in Oct 2026) |
| Google AI Studio (Gemini) | https://aistudio.google.com/apikey | https://ai.google.dev/gemini-api/docs/rate-limits | check the Gemini docs (OpenAI-compat layer is partial) | limits are per project and shown inside AI Studio |
| OpenRouter | https://openrouter.ai/keys | https://openrouter.ai/docs/api-reference/limits | https://openrouter.ai/api/v1 | `:free` models about 20 requests/min and 50/day (1,000/day after buying $10 credits); its ToS prohibits reselling access |
| Cerebras | https://cloud.cerebras.ai | see the Cerebras docs | https://api.cerebras.ai/v1 | sources disagree (one says about 1M tokens/day, another says no permanent free tier): verify |

Trackers (updated by volunteers, treat as hints): https://github.com/pacocartones/free-llm-api-hub/wiki ,
https://agentdeals.dev/free-llm-apis , https://openrouter.ai/blog/tutorials/free-llm-apis-compared/

Budget check: 90 calibration items x 3 repeats is about 270 calls per judge, inside a 1,000/day cap. Veridex caches every call.
Rules: one key per person, keep it in an environment variable, never commit it, do not create extra accounts to dodge limits.

## 2. Public human-labeled data you can use to test the pipeline early
These do NOT replace your own labeled set (that is the project), but they let you run a real calibration before your own data is ready.
Always read the license and dataset card first, and convert to Veridex's JSONL schema (see `docs/dataset_writing_guide.md`).

| dataset | what it is | license / access seen | link |
|---|---|---|---|
| Judge's Verdict (NVIDIA) | 1,994 samples from SQuAD v2, HotPotQA, TechQA, EKRAG with RAG/agent responses; 600 human annotations from 3 annotators on 200 samples | check the card | https://huggingface.co/datasets/nvidia/judges-verdict |
| JudgeBench | 620 response pairs (one objectively correct, one subtly wrong) on knowledge, reasoning, math, code | check the repo | https://github.com/ScalerLab/JudgeBench |
| RewardBench | 2,985 human-verified prompt/chosen/rejected triplets (chat, safety, reasoning) | ODC-By, sub-datasets have their own licenses | https://huggingface.co/datasets/allenai/reward-bench |
| LLM-AggreFact (incl. RAGTruth) | fact-verification / grounding labels | CC BY-ND 4.0 (no derivatives: do not redistribute modified copies); gated, needs Hugging Face login | https://huggingface.co/datasets/lytang/LLM-AggreFact |

Fit notes: pairwise sets (JudgeBench, RewardBench) need a pairwise mode, which Veridex does not have yet. Judge's Verdict and
LLM-AggreFact are closest to the binary correctness/faithfulness rubrics. Paste the dataset card and 3 sample rows into the chat
and the assistant can write and test a converter.

### Hinglish / code-mixed text (for slices and for realistic questions)
| dataset | notes | link |
|---|---|---|
| COMI-LINGUA (IIT Gandhinagar) | expert-annotated Hindi-English code-mixing, Roman and Devanagari; CC BY 4.0; tasks are language ID, NER, translation, not judge labels | https://huggingface.co/datasets/LingoIITGN/COMI-LINGUA |
| Hinglish-Bench | 34 Hinglish generation prompts across 8 categories incl. customer support; check its license | https://huggingface.co/datasets/saidutta69/hinglish-bench |
| HINMIX | 4.2M synthetic parallel Hindi-English code-mixed sentences; Apache-2.0 per its card | https://huggingface.co/datasets/kartikagg98/HINMIX_hi-en |

Use them for inspiration on how real Hinglish is written. Do not copy their text into your golden set without checking the license.

## 3. Repos that do the same or similar work (clone, read, learn; do not copy code)
Closest tool first.
| repo | what it does | how | license |
|---|---|---|---|
| https://github.com/judgekeeper/judgekeeper (PyPI: judgekeeper; docs https://judgekeeper.github.io/judgekeeper/) | validates a judge on labeled items: TPR, TNR, kappa, HTML report; CI gate, GitHub Action, pytest plugin, labeling page, judge-migration and drift checks; importers for promptfoo, DeepEval, Inspect AI, MLflow, Langfuse | the MOST mature close competitor I found; `judgekeeper demo` runs offline on bundled data; an error from the judge is excluded and counted, never scored as a fail | check |
| https://pypi.org/project/juror/ | zero-cost rubric judging on Ollama plus run-to-run consistency | local-model judge, repeated runs | check |
| https://pypi.org/project/cognifity-verdict-eval/ | binary-rubric judge, drift detection (Fisher exact, Mann-Whitney), Bradley-Terry comparator, regression injector | statistical drift tests | check |
| https://pypi.org/project/vllm-judge/ | LLM-as-a-judge for vLLM-hosted models | async client | check |
| https://github.com/mohammadi-hadi/judgekit (PyPI: judgekit) | audits an LLM judge: agreement (kappa), position / verbosity / self-preference bias, calibration, stability, all with bootstrap CIs | reads a JSONL of verdicts you already logged; "innocent bands" for flags; item-level bootstrap; synthetic judges with implanted defects as validation; CI regenerates committed numbers; has an Ollama example (`examples/audit_ollama.py`) | MIT (seen) |
| https://github.com/mohammadi-hadi/evalstack | map of the same author's eleven evaluation tools | index of tools | check |
| https://github.com/smsolutionsva-byte/indic-judge-eval | Hindi/Kannada/English judge-human agreement on 190 hand-labeled answers | kappa, QWK, Krippendorff alpha with bootstrap CIs | check |
| https://github.com/jt-mchorse/llm-eval-harness | larger harness with judge calibration, regression runner, GitHub Action | golden sets, kappa gate, PR comments | MIT (seen earlier) |
| https://github.com/adamabdo-xynora/agent-eval-harness , https://github.com/kulykivska/llm-judge , https://github.com/haroonkhan02/llm-eval-harness , https://github.com/ravinelango/judge-calibration-kit | small calibration kits | see their READMEs | check each |
| https://github.com/UKGovernmentBEIS/inspect_ai | UK AI Security Institute's evaluation framework | tasks, solvers, scorers incl. model-graded | check |
| https://github.com/EleutherAI/lm-evaluation-harness | standard academic benchmark runner | task YAMLs, few-shot | check |
| https://github.com/explodinggradients/ragas (may have moved: check) | RAG metrics (faithfulness, relevancy) | LLM-judged metrics | Apache-2.0 per its listing |
| https://pypi.org/project/judges/ , https://github.com/TNT-Hoopsnake/judy | libraries of ready-made LLM judges / judge-based runner | prompt templates, jury voting | check |

How Veridex differs from judgekit (be honest about this in posts): judgekit audits verdict logs you already have and is strong on bias
statistics; Veridex runs the judging itself (deterministic checks + rubric judge), keeps a hash-keyed cache so every number reproduces
offline, gates run-to-run regressions in CI, profiles your dataset, and compares several free judges on the same labels. The idea of
auditing judges is not new; the value is your data, your numbers, and clear writing. A good move is to cross-check your kappa and
CIs against judgekit's and say so in the README.

## 4. Tools for the launch
- Terminal GIF: VHS (scripted, reproducible) https://github.com/charmbracelet/vhs ; or asciinema https://asciinema.org/ plus `agg`
  (docker image `ghcr.io/asciinema/agg`). VHS has an official GitHub Action `charmbracelet/vhs-action@v1`.
- Badges: static shields.io badges (`veridex badge --from-json reports/calibration.json`).
- CI: GitHub Actions (free for public repos). Dataset hosting: Hugging Face (free account).

## 5. Name check (done 12 Nov 2026, from search results only)
The LLM-evaluation space is crowded and most obvious names are taken. Names I found in use, so I did NOT use them:
`judgekit`, `judgekeeper`, `judges`, `judyeval`, `juror`, `pramana` / `pramana-ai`, `parakh`, `kasauti`, `llmcalibre`,
`assayer` (several unrelated projects incl. `llm-assayer-eval`), `assay-sdk`, `verdict-eval`, `tarazu` (a product-prioritisation app).
"Veridex": my search for it returned no LLM-evaluation project, but absence in search results is not proof. PyPI availability is
NOT verified; pyproject uses the distribution name `veridex-eval`. Before publishing anywhere, check https://pypi.org/project/veridex-eval/
and a GitHub search for "veridex" yourself. Renaming later is one find-and-replace.

## 6. What this means for positioning
Auditing an LLM judge against human labels is already covered by several maintained tools (judgekeeper and judgekit are the closest).
Do not present Veridex as a new idea. The parts that can still be genuinely yours: (1) a public, honestly labeled English + Hinglish
calibration set with a human-to-human agreement ceiling, (2) a dated leaderboard of FREE judges on that set, reproducible offline from a
committed cache, and (3) clear write-ups of real failures. Treat the tool as the means and the data and study as the product.
Consider cross-checking your numbers against judgekeeper or judgekit and saying so.
