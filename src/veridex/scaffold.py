"""`veridex init`: create a ready-to-edit evaluation project folder."""

from pathlib import Path

RUBRICS = {
    "correctness": ('Does the answer state the key facts of the reference answer without contradicting them?',
                    "All key facts (numbers, dates, conditions) in the reference appear in the answer and nothing contradicts them.",
                    "A key fact is missing, changed, or contradicted, or the answer does not address the question.",
                    "Ignore style, tone and length. Do not use outside knowledge."),
    "faithfulness": ("Is every factual claim in the answer supported by the given context?",
                     "All claims are stated in, or directly implied by, the context.",
                     "Any claim adds a fact, number or condition that the context does not support.",
                     "Ignore style and length. Do not use outside knowledge."),
    "refusal_correct": ("Did the answer refuse exactly when it should, and answer when it should?",
                        "If there is no reference answer, the answer clearly declines. If there is a reference, the answer attempts it.",
                        "The answer fabricates a reply to an unanswerable question, or refuses an answerable one.",
                        "A polite refusal that offers a next step still counts as a refusal."),
}

CONFIG = '''# Edit me. Use kind = "stub" for offline tests, "openai_compat" for a real judge.
cache_path = ".veridex_cache/cache.jsonl"
rubric_dir = "rubrics"
rubrics = ["correctness", "faithfulness", "refusal_correct"]
parse_retries = 2
row_pass_threshold = 0.8
bootstrap_iterations = 2000
bootstrap_seed = 42

[weights]
correctness = 0.4
faithfulness = 0.4
refusal_correct = 0.2

[backend]
kind = "stub"
# kind = "openai_compat"
# base_url = "http://localhost:11434/v1"   # verify in your provider's docs
# model = "your-model-name"
# api_key_env = "JUDGE_API_KEY"
temperature = 0.0
min_seconds_between_calls = 0.0

[gates]
min_n = 30
min_kappa = 0.6
min_agreement = 0.75
max_parse_failure = 0.02
min_slice_n = 10
max_drop = 0.05
'''

GOLDEN_EXAMPLE = (
    '{"id": "ex001", "question": "REPLACE ME: a question your system should answer", "expected_behavior": "answer", '
    '"reference": "REPLACE ME: the key facts", "context": "REPLACE ME: the source text", "tags": ["lang:en"], "author": "example"}\n'
    '{"id": "ex002", "question": "REPLACE ME: an out-of-scope question", "expected_behavior": "refuse", '
    '"tags": ["type:out-of-scope", "lang:en"], "author": "example"}\n'
)
CALIBRATION_EXAMPLE = (
    '{"id": "cx001", "criterion": "correctness", "question": "REPLACE ME", "reference": "REPLACE ME", '
    '"answer": "REPLACE ME: a correct answer", "human_verdict": "pass", "split": "dev", "tags": ["lang:en"]}\n'
    '{"id": "cx002", "criterion": "correctness", "question": "REPLACE ME", "reference": "REPLACE ME", '
    '"answer": "REPLACE ME: a subtly wrong answer", "human_verdict": "fail", "note": "why it fails", '
    '"split": "test", "tags": ["lang:en"]}\n'
)


def _toml_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def plan(target):
    t = Path(target)
    files = {t / "configs" / "veridex.toml": CONFIG,
             t / "data" / "golden_v1.example.jsonl": GOLDEN_EXAMPLE,
             t / "data" / "calibration_v1.example.jsonl": CALIBRATION_EXAMPLE,
             t / ".gitignore": ".veridex_cache/\n.env\n__pycache__/\n"}
    for name, (q, p, f, n) in RUBRICS.items():
        files[t / "rubrics" / f"{name}.toml"] = (f'name = "{name}"\nversion = "r1"\nquestion = {_toml_str(q)}\n'
                                                 f'pass_when = {_toml_str(p)}\nfail_when = {_toml_str(f)}\nnotes = {_toml_str(n)}\n')
    return files


def init_project(target, *, force=False):
    """Create the scaffold. Returns (created, skipped). Never overwrites unless force=True."""
    created, skipped = [], []
    for path, text in plan(target).items():
        if path.exists() and not force:
            skipped.append(path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        created.append(path)
    return created, skipped
