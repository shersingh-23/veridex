"""Deterministic offline backends for tests, CI and demos. No network, no key."""

import json
import re

from ..checks import has_refusal
from .base import JudgeBackend


def _tokens(text):
    return set(re.findall(r"\w+", text.lower()))


def _section(user, label, next_labels):
    pattern = rf"{label}:\n(.*?)(?:\n\n(?:{'|'.join(next_labels)}):|\Z)"
    m = re.search(pattern, user, re.DOTALL)
    return m.group(1).strip() if m else ""


def parse_user_prompt(user):
    labels = ["QUESTION", "CONTEXT", "REFERENCE", "ANSWER"]
    out = {}
    for i, lab in enumerate(labels):
        out[lab.lower()] = _section(user, lab, labels[i + 1:] or ["ZZZ"])
    for k in ("context", "reference"):
        if out[k] == "(none)":
            out[k] = ""
    return out


def _json(verdict, reasoning):
    return json.dumps({"verdict": verdict, "reasoning": reasoning})


class StubBackend(JudgeBackend):
    """Rule-based judge: token overlap. Good enough to exercise the pipeline, not to judge."""

    name = "stub"
    model = "stub-overlap-v1"

    def complete(self, system, user, *, temperature=0.0, repeat=0):
        rubric = re.search(r"RUBRIC: (\w+)", system)
        rubric = rubric.group(1) if rubric else ""
        p = parse_user_prompt(user)
        ans, ref, ctx = p["answer"], p["reference"], p["context"]
        if rubric == "refusal_correct":
            refused = has_refusal(ans)
            should_refuse = not ref
            ok = refused == should_refuse
            return _json("pass" if ok else "fail", f"stub: refused={refused}, should_refuse={should_refuse}")
        if rubric == "faithfulness":
            # Toy rule: every number in the answer must appear in the context, and at least
            # 30% of the answer's content words must be grounded. It misses invented words that
            # contain no numbers (a known weakness that calibration is meant to expose).
            nums = set(re.findall(r"\d+", ans))
            if nums - set(re.findall(r"\d+", ctx)):
                return _json("fail", "stub: number not found in context")
            content = {t for t in _tokens(ans) if len(t) >= 4}
            if not content:
                return _json("pass", "stub: no content tokens")
            frac = len(content & _tokens(ctx)) / len(content)
            return _json("pass" if frac >= 0.3 else "fail", f"stub: grounded fraction={frac:.2f}")
        ref_tokens = {t for t in _tokens(ref) if len(t) >= 2 or t.isdigit()}
        if not ref_tokens:
            return _json("pass", "stub: no reference")
        frac = len(ref_tokens & _tokens(ans)) / len(ref_tokens)
        return _json("pass" if frac >= 0.6 else "fail", f"stub: reference overlap={frac:.2f}")


class FunctionBackend(JudgeBackend):
    """Wrap a function(system, user, temperature, repeat) -> str. Used to build biased fake judges."""

    def __init__(self, fn, name="function", model="fn"):
        self.fn = fn
        self.name = name
        self.model = model
        self.calls = 0

    def complete(self, system, user, *, temperature=0.0, repeat=0):
        self.calls += 1
        return self.fn(system, user, temperature, repeat)


class ScriptedBackend(JudgeBackend):
    """Return queued responses in order (repeating the last one). Records every call."""

    name = "scripted"
    model = "scripted"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def complete(self, system, user, *, temperature=0.0, repeat=0):
        r = self.responses[min(self.calls, len(self.responses) - 1)]
        self.calls += 1
        return r
