"""TOML configuration with strict validation (typos in keys are errors, not silently ignored)."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(ValueError):
    pass


@dataclass
class BackendSettings:
    kind: str = "stub"
    base_url: str = "http://localhost:11434/v1"
    model: str = ""
    api_key_env: str = "JUDGE_API_KEY"
    temperature: float = 0.0
    max_retries: int = 3
    min_seconds_between_calls: float = 0.0
    timeout: float = 60.0


@dataclass
class GateSettings:
    min_n: int = 30
    min_kappa: float = 0.6
    min_agreement: float = 0.75
    max_parse_failure: float = 0.02
    min_slice_n: int = 10
    max_drop: float = 0.05


@dataclass
class Settings:
    cache_path: str = ".veridex_cache/cache.jsonl"
    rubric_dir: str = "rubrics"
    rubrics: list = field(default_factory=lambda: ["correctness", "faithfulness", "refusal_correct"])
    parse_retries: int = 2
    weights: dict = field(default_factory=lambda: {"correctness": 0.4, "faithfulness": 0.4,
                                                    "refusal_correct": 0.2})
    row_pass_threshold: float = 0.8
    max_chars: int | None = None
    bootstrap_iterations: int = 2000
    bootstrap_seed: int = 42
    backend: BackendSettings = field(default_factory=BackendSettings)
    gates: GateSettings = field(default_factory=GateSettings)


_TOP = {"cache_path", "rubric_dir", "rubrics", "parse_retries", "weights", "row_pass_threshold",
        "max_chars", "bootstrap_iterations", "bootstrap_seed", "backend", "gates"}


def _fill(dc_obj, table, where):
    allowed = set(dc_obj.__dataclass_fields__)
    for k, v in table.items():
        if k not in allowed:
            raise ConfigError(f"unknown key [{where}] {k!r} (allowed: {sorted(allowed)})")
        want = type(getattr(dc_obj, k))
        if want is float and isinstance(v, int) and not isinstance(v, bool):
            v = float(v)
        if want is not type(None) and not isinstance(v, want) or isinstance(v, bool) and want is not bool:
            raise ConfigError(f"[{where}] {k} must be {want.__name__}, got {type(v).__name__}")
        setattr(dc_obj, k, v)


def settings_from_dict(data):
    s = Settings()
    unknown = sorted(set(data) - _TOP)
    if unknown:
        raise ConfigError(f"unknown top-level key {unknown[0]!r} (allowed: {sorted(_TOP)})")
    for k, v in data.items():
        if k == "backend":
            _fill(s.backend, v, "backend")
        elif k == "gates":
            _fill(s.gates, v, "gates")
        elif k == "weights":
            if not isinstance(v, dict) or not all(isinstance(x, (int, float)) and x >= 0 for x in v.values()):
                raise ConfigError("weights must be a table of non-negative numbers")
            s.weights = dict(v)
        elif k == "rubrics":
            if not isinstance(v, list) or not v or not all(isinstance(x, str) for x in v):
                raise ConfigError("rubrics must be a non-empty list of names")
            s.rubrics = list(v)
        elif k == "max_chars":
            if v is not None and (not isinstance(v, int) or v <= 0):
                raise ConfigError("max_chars must be a positive integer")
            s.max_chars = v
        else:
            default = getattr(s, k)
            if isinstance(default, float) and isinstance(v, int) and not isinstance(v, bool):
                v = float(v)
            if not isinstance(v, type(default)) or isinstance(v, bool):
                raise ConfigError(f"{k} must be {type(default).__name__}")
            setattr(s, k, v)
    if s.backend.kind not in ("stub", "openai_compat"):
        raise ConfigError("backend.kind must be 'stub' or 'openai_compat'")
    if s.backend.kind == "openai_compat" and not s.backend.model:
        raise ConfigError("backend.model is required for openai_compat")
    if not 0 < s.row_pass_threshold <= 1:
        raise ConfigError("row_pass_threshold must be in (0, 1]")
    for r in s.rubrics:
        if r not in s.weights:
            s.weights[r] = 1.0
    return s


def load_settings(path=None):
    if path is None:
        return Settings()
    p = Path(path)
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: invalid TOML: {e}") from None
    return settings_from_dict(data)


def build_backend(settings):
    from .backends import OpenAICompatBackend, StubBackend
    b = settings.backend
    if b.kind == "stub":
        return StubBackend()
    return OpenAICompatBackend(b.base_url, b.model, api_key_env=b.api_key_env, timeout=b.timeout,
                               max_retries=b.max_retries,
                               min_seconds_between_calls=b.min_seconds_between_calls)
