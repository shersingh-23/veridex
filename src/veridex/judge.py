"""Rubrics, prompts, strict verdict parsing, and the cached judge call."""

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .cache import make_key
from .schema import VERDICTS, Judgement

SYSTEM_TEMPLATE = (
    "You are a strict evaluator. Apply ONE rubric to the answer. "
    "Use only the information given below.\n"
    "RUBRIC: {name}\n"
    "QUESTION TO DECIDE: {question}\n"
    "PASS WHEN: {pass_when}\n"
    "FAIL WHEN: {fail_when}\n"
    "NOTES: {notes}\n"
    'Return ONLY a JSON object: {{"verdict": "pass" or "fail", '
    '"reasoning": "one or two sentences quoting the evidence"}}. No other text.'
)
RETRY_REMINDER = "\n\nREMINDER: respond with ONLY the JSON object and nothing else."


class RubricError(ValueError):
    pass


@dataclass(frozen=True)
class Rubric:
    name: str
    version: str
    question: str
    pass_when: str
    fail_when: str
    notes: str = ""


def load_rubric(path):
    p = Path(path)
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RubricError(f"rubric file not found: {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise RubricError(f"{path}: invalid TOML: {e}") from None
    for key in ("name", "version", "question", "pass_when", "fail_when"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise RubricError(f"{path}: missing or empty field {key!r}")
    return Rubric(data["name"], data["version"], data["question"], data["pass_when"],
                  data["fail_when"], data.get("notes", ""))


def load_rubrics(rubric_dir, names):
    return {n: load_rubric(Path(rubric_dir) / f"{n}.toml") for n in names}


def build_prompt(rubric, item):
    """item: dict with question, answer and optional context, reference."""
    system = SYSTEM_TEMPLATE.format(name=rubric.name, question=rubric.question,
                                    pass_when=rubric.pass_when, fail_when=rubric.fail_when,
                                    notes=rubric.notes or "(none)")
    user = (f"QUESTION:\n{item['question']}\n\n"
            f"CONTEXT:\n{item.get('context') or '(none)'}\n\n"
            f"REFERENCE:\n{item.get('reference') or '(none)'}\n\n"
            f"ANSWER:\n{item['answer']}")
    return system, user


def parse_verdict(text):
    """Extract the first JSON object that has a valid verdict. Returns (verdict, reasoning, ok)."""
    if not isinstance(text, str):
        return None, "", False
    decoder = json.JSONDecoder()
    pos = text.find("{")
    while pos != -1:
        try:
            obj, _ = decoder.raw_decode(text[pos:])
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict) and "verdict" in obj:
            v = obj["verdict"]
            v = v.strip().lower() if isinstance(v, str) else None
            if v in VERDICTS:
                reasoning = obj.get("reasoning", "")
                return v, reasoning if isinstance(reasoning, str) else str(reasoning), True
        pos = text.find("{", pos + 1)
    return None, "", False


def judge_one(backend, rubric, item, *, repeat=0, cache=None, temperature=0.0, max_retries=2):
    """Judge one item on one rubric. Parse failures are recorded, never raised.

    Backend errors (BackendError) propagate: they are operational, not data problems.
    """
    system, user = build_prompt(rubric, item)
    raw = ""
    for attempt in range(max_retries + 1):
        user_try = user if attempt == 0 else user + RETRY_REMINDER
        key = make_key(backend=backend.name, model=backend.model, rubric=rubric.name,
                       rubric_version=rubric.version, system=system, user=user_try,
                       temperature=temperature, repeat=repeat, attempt=attempt)
        cached = cache.get(key) if cache is not None else None
        if cached is None:
            raw = backend.complete(system, user_try, temperature=temperature, repeat=repeat)
            if cache is not None:
                cache.put(key, raw)
        else:
            raw = cached
        verdict, reasoning, ok = parse_verdict(raw)
        if ok:
            return Judgement(item.get("id", ""), rubric.name, verdict, reasoning, backend.model,
                             rubric.version, repeat, True)
    return Judgement(item.get("id", ""), rubric.name, None, (raw or "")[:200], backend.model,
                     rubric.version, repeat, False)
