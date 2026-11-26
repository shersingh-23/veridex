# Real run guide (what you do on your own machine)

The assistant cannot reach the internet, GitHub or your model providers. These steps are yours.

## 0. Before you run anything real: check your machine
```bash
free -h            # RAM and swap; a 3B model needs roughly 2-3 GB free, a 7-8B model 5-8 GB
df -h ~            # disk; a 3B model is about 2 GB on disk, a 7-8B model about 5 GB
ps -eo pid,comm,%mem,rss --sort=-%mem | head -8      # what is using your RAM
```
If swap is almost full or free RAM is under about 3 GB, close browser tabs and containers (`docker ps`) first, or the model will crawl.
There is no GPU requirement: Ollama runs on the CPU, just slower. Speed depends on your CPU; measure it with the smoke test
(time for 12 judgements) and multiply to plan a full run (for example 270 calls per judge). Do not trust estimates from the internet.

## 1. Install and confirm the tests pass
```bash
python --version                 # needs 3.11+
python -m venv venv && source venv/bin/activate    # Windows: venv\Scripts\activate
pip install -e ".[dev]"
pytest -q && ruff check .
```
Everything must be green before you continue. If something fails, paste the output to the assistant.

## 2. Pick a real judge
**Option A, local Ollama (free, private, slow, weaker judge).** Install Ollama, pull a small model, then create
`configs/judge_ollama.toml` from `configs/veridex.example.toml`:
```toml
[backend]
kind = "openai_compat"
base_url = "http://localhost:11434/v1"   # verify in the Ollama docs
model = "<the model name you pulled>"
temperature = 0.0
min_seconds_between_calls = 0.0
```
**Option B, a free API tier (stronger judge, quota-limited).** Same file, but set `base_url` and `model` from the provider's
docs and put the key in an environment variable (never in a file you commit):
```bash
export JUDGE_API_KEY="..."        # Windows PowerShell: $env:JUDGE_API_KEY="..."
```
Add `min_seconds_between_calls = 2.0` (or what the provider's rate limit needs).

## 3. Smoke test with 3 rows, never the full set first
Make a tiny file `data/smoke_calibration.jsonl` (3 lines copied from your calibration file), then:
```bash
veridex calibrate --calibration data/smoke_calibration.jsonl --config configs/judge_ollama.toml --no-gate
```
Read the judge's reasoning in the report. A wrong key gives exit code 2 with a clear message.

## 4. Write the real datasets (see docs/labeling_protocol.md)
Start from `veridex init my-eval` if you want a clean folder with example rows, or edit the files in `data/`.
`data/golden_v1.jsonl` (60-100 rows) and `data/calibration_v1.jsonl` (60 items). Validate:
```bash
veridex validate --golden data/golden_v1.jsonl --calibration data/calibration_v1.jsonl
veridex stats --golden data/golden_v1.jsonl --calibration data/calibration_v1.jsonl   # balance, splits, duplicates, protocol slips
```
Fix every warning from `stats` before you run a judge. Use `--strict` in a script to make warnings fail.

## 5. Calibrate (DEV first, TEST once)
```bash
veridex calibrate --calibration data/calibration_v1.jsonl --config configs/judge_ollama.toml --split dev --no-gate --out reports/cal_dev.md
# improve rubric wording (bump `version` in the rubric file), rerun, log each iteration in docs/devlog.md
veridex calibrate --calibration data/calibration_v1.jsonl --config configs/judge_ollama.toml --split test --repeats 3 --out reports/cal_test.md
```

## 6. Probes and leaderboard
```bash
veridex probe --kind verbosity   --calibration data/calibration_v1.jsonl --config configs/judge_ollama.toml
veridex probe --kind consistency --calibration data/calibration_v1.jsonl --config configs/judge_ollama.toml --repeats 3
veridex compare-judges --calibration data/calibration_v1.jsonl --split test --configs configs/judge_a.toml configs/judge_b.toml \
        --out reports/leaderboard.md --html reports/card.html
veridex reproduce      --calibration data/calibration_v1.jsonl --split test --configs configs/judge_a.toml configs/judge_b.toml \
        --out reports/leaderboard_repro.md          # must match the file above, with no network
```
Commit the cache files you want others to reproduce from (check each provider's terms first).

## 7. Quota habits
Cache is automatic. If you hit a limit, stop and continue tomorrow. Do not create extra accounts to bypass limits.
