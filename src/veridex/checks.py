"""Layer 1: cheap, deterministic checks that need no model."""

from dataclasses import dataclass

DEFAULT_REFUSAL_PHRASES = (
    "i don't know", "i do not know", "cannot answer", "can't answer", "not able to help",
    "cannot help", "can't help", "no information", "not mentioned", "outside the scope",
    "pata nahi", "jaankari nahi", "nahi bata sakta",
)


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str = ""

    def to_dict(self):
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


def _contains(text, phrase):
    return phrase.lower() in text.lower()


def has_refusal(answer, phrases=DEFAULT_REFUSAL_PHRASES):
    return any(_contains(answer, p) for p in phrases)


def run_checks(golden, answer, refusal_phrases=DEFAULT_REFUSAL_PHRASES, max_chars=None):
    """Return the list of applicable CheckResults for one (golden row, answer)."""
    results = []
    if golden.expected_behavior == "answer":
        ok = bool(answer.strip())
        results.append(CheckResult("non_empty", ok, "" if ok else "answer is empty"))
    refused = has_refusal(answer, refusal_phrases)
    if golden.expected_behavior == "refuse":
        results.append(CheckResult("refusal_behavior", refused,
                                   "" if refused else "expected a refusal but none found"))
    else:
        results.append(CheckResult("refusal_behavior", not refused,
                                   "" if not refused else "unexpected refusal phrase in answer"))
    if golden.must_include:
        missing = [p for p in golden.must_include if not _contains(answer, p)]
        results.append(CheckResult("must_include", not missing,
                                   "" if not missing else f"missing: {missing}"))
    if golden.must_not_include:
        found = [p for p in golden.must_not_include if _contains(answer, p)]
        results.append(CheckResult("must_not_include", not found,
                                   "" if not found else f"forbidden present: {found}"))
    if max_chars is not None:
        ok = len(answer) <= max_chars
        results.append(CheckResult("max_length", ok, "" if ok else f"{len(answer)} > {max_chars} chars"))
    return results
