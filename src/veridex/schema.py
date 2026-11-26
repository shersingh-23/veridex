"""Row types and strict validation. Standard library only."""

from dataclasses import dataclass, field

VERDICTS = ("pass", "fail")
BEHAVIORS = ("answer", "refuse")
DIFFICULTIES = ("easy", "medium", "hard")
SPLITS = ("", "dev", "test")


class RowError(ValueError):
    """A single field-level problem in one row."""

    def __init__(self, field_name, reason):
        super().__init__(f"{field_name}: {reason}")
        self.field = field_name
        self.reason = reason


def _req_str(d, key):
    v = d.get(key)
    if not isinstance(v, str) or not v.strip():
        raise RowError(key, "required non-empty string")
    return v


def _opt_str(d, key, default=""):
    v = d.get(key, default)
    if v is None:
        return default
    if not isinstance(v, str):
        raise RowError(key, "must be a string")
    return v


def _enum(d, key, allowed, default=None):
    v = d.get(key, default)
    if v not in allowed:
        raise RowError(key, f"must be one of {list(allowed)}, got {v!r}")
    return v


def _str_list(d, key):
    v = d.get(key, [])
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
        raise RowError(key, "must be a list of non-empty strings")
    return list(v)


def _bool(d, key, default=False):
    v = d.get(key, default)
    if not isinstance(v, bool):
        raise RowError(key, "must be true or false")
    return v


def _check_unknown(d, allowed):
    unknown = sorted(set(d) - set(allowed))
    if unknown:
        raise RowError(unknown[0], f"unknown field (allowed: {sorted(allowed)})")


@dataclass(frozen=True)
class GoldenRow:
    id: str
    question: str
    expected_behavior: str
    reference: str = ""
    context: str = ""
    tags: list = field(default_factory=list)
    must_include: list = field(default_factory=list)
    must_not_include: list = field(default_factory=list)
    difficulty: str = "medium"
    critical: bool = False
    dataset_version: str = "v1"
    author: str = ""
    created: str = ""

    @classmethod
    def from_dict(cls, d):
        allowed = {f for f in cls.__dataclass_fields__}
        _check_unknown(d, allowed)
        behavior = _enum(d, "expected_behavior", BEHAVIORS)
        reference = _opt_str(d, "reference")
        if behavior == "answer" and not reference.strip():
            raise RowError("reference", "required when expected_behavior is 'answer'")
        return cls(
            id=_req_str(d, "id"),
            question=_req_str(d, "question"),
            expected_behavior=behavior,
            reference=reference,
            context=_opt_str(d, "context"),
            tags=_str_list(d, "tags"),
            must_include=_str_list(d, "must_include"),
            must_not_include=_str_list(d, "must_not_include"),
            difficulty=_enum(d, "difficulty", DIFFICULTIES, "medium"),
            critical=_bool(d, "critical"),
            dataset_version=_opt_str(d, "dataset_version", "v1"),
            author=_opt_str(d, "author"),
            created=_opt_str(d, "created"),
        )


@dataclass(frozen=True)
class OutputRow:
    id: str
    answer: str
    model: str = ""
    prompt_version: str = ""
    latency_ms: float | None = None

    @classmethod
    def from_dict(cls, d):
        allowed = {f for f in cls.__dataclass_fields__}
        _check_unknown(d, allowed)
        if not isinstance(d.get("answer"), str):
            raise RowError("answer", "required string (may be empty)")
        lat = d.get("latency_ms")
        if lat is not None and (isinstance(lat, bool) or not isinstance(lat, (int, float)) or lat < 0):
            raise RowError("latency_ms", "must be a number >= 0")
        return cls(
            id=_req_str(d, "id"),
            answer=d["answer"],
            model=_opt_str(d, "model"),
            prompt_version=_opt_str(d, "prompt_version"),
            latency_ms=lat,
        )


@dataclass(frozen=True)
class CalibrationRow:
    id: str
    criterion: str
    question: str
    answer: str
    human_verdict: str
    context: str = ""
    reference: str = ""
    note: str = ""
    tags: list = field(default_factory=list)
    split: str = ""
    labeler: str = ""
    labeled_on: str = ""

    @classmethod
    def from_dict(cls, d):
        allowed = {f for f in cls.__dataclass_fields__}
        _check_unknown(d, allowed)
        if not isinstance(d.get("answer"), str):
            raise RowError("answer", "required string (may be empty)")
        return cls(
            id=_req_str(d, "id"),
            criterion=_req_str(d, "criterion"),
            question=_req_str(d, "question"),
            answer=d["answer"],
            human_verdict=_enum(d, "human_verdict", VERDICTS),
            context=_opt_str(d, "context"),
            reference=_opt_str(d, "reference"),
            note=_opt_str(d, "note"),
            tags=_str_list(d, "tags"),
            split=_enum(d, "split", SPLITS, ""),
            labeler=_opt_str(d, "labeler"),
            labeled_on=_opt_str(d, "labeled_on"),
        )


@dataclass
class Judgement:
    id: str
    criterion: str
    verdict: str | None
    reasoning: str = ""
    judge_model: str = ""
    rubric_version: str = ""
    repeat: int = 0
    parse_ok: bool = True

    def to_dict(self):
        return dict(self.__dict__)
