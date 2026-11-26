"""Score system outputs: deterministic checks + LLM judge, then write a run file."""

import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

from . import __version__
from .checks import run_checks
from .judge import judge_one
from .metrics import group_by


class RunFileError(ValueError):
    pass


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def git_commit(cwd=None):
    """Short commit hash, but ONLY when cwd is the root of its own git repository.

    A parent repository's hash (for example when the project sits inside another repo) would be misleading
    provenance, so it returns None in that case, and also when git is missing or there are no commits.
    """
    try:
        base = Path(cwd or ".").resolve()
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=base, capture_output=True,
                             text=True, timeout=5, check=False)
        if top.returncode != 0 or Path(top.stdout.strip()).resolve() != base:
            return None
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=base, capture_output=True,
                             text=True, timeout=5, check=False)
        return (out.stdout.strip() or None) if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def applicable(rubric_name, golden):
    """Which rubrics make sense for a golden row."""
    if rubric_name == "correctness":
        return golden.expected_behavior == "answer" and bool(golden.reference.strip())
    if rubric_name == "faithfulness":
        return golden.expected_behavior == "answer" and bool(golden.context.strip())
    return True


def weighted_score(verdicts, weights):
    """verdicts: {rubric: 'pass'|'fail'|None}. Unparsed (None) counts as fail (conservative)."""
    total_w = sum(weights.get(r, 1.0) for r in verdicts)
    if total_w == 0:
        return None
    return sum(weights.get(r, 1.0) * (1.0 if v == "pass" else 0.0) for r, v in verdicts.items()) / total_w


def run(pairs, rubrics, backend, cache, settings, *, dataset_path=None, outputs_path=None,
        config_path=None, progress=None):
    """pairs: list of (GoldenRow, OutputRow). rubrics: {name: Rubric}. Returns the run dict."""
    rows = []
    for i, (g, o) in enumerate(pairs):
        checks = run_checks(g, o.answer, max_chars=settings.max_chars)
        checks_ok = all(c.passed for c in checks)
        item = {"id": g.id, "question": g.question, "context": g.context,
                "reference": g.reference, "answer": o.answer}
        judgements = []
        verdicts = {}
        for name in settings.rubrics:
            if not applicable(name, g):
                continue
            j = judge_one(backend, rubrics[name], item, cache=cache,
                          temperature=settings.backend.temperature, max_retries=settings.parse_retries)
            judgements.append(j.to_dict())
            verdicts[name] = j.verdict
        score = weighted_score(verdicts, settings.weights)
        rows.append({
            "id": g.id, "tags": list(g.tags), "critical": g.critical,
            "expected_behavior": g.expected_behavior,
            "checks": [c.to_dict() for c in checks], "checks_ok": checks_ok,
            "judgements": judgements,
            "score": score if score is not None else 0.0,
            "row_pass": bool(checks_ok and score is not None and score >= settings.row_pass_threshold),
            "parse_failures": sum(1 for j in judgements if not j["parse_ok"]),
        })
        if progress:
            progress(i + 1, len(pairs))
    run_dict = {
        "meta": {
            "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "veridex_version": __version__,
            "git_commit": git_commit(),
            "dataset_sha256": file_sha256(dataset_path) if dataset_path else None,
            "outputs_sha256": file_sha256(outputs_path) if outputs_path else None,
            "config_sha256": file_sha256(config_path) if config_path else None,
            "backend": backend.name, "judge_model": backend.model,
            "rubric_versions": {n: rubrics[n].version for n in settings.rubrics},
            "weights": dict(settings.weights), "row_pass_threshold": settings.row_pass_threshold,
            "bootstrap_seed": settings.bootstrap_seed,
            "cache_hits": getattr(cache, "hits", 0), "cache_misses": getattr(cache, "misses", 0),
        },
        "rows": rows,
    }
    run_dict["summary"] = summarize(rows)
    return run_dict


def summarize(rows):
    n = len(rows)
    if n == 0:
        raise RunFileError("run has no rows")
    by_tag = {}
    for tag, items in group_by(rows, lambda r: r["tags"]).items():
        by_tag[tag] = {"n": len(items),
                       "mean_score": sum(r["score"] for r in items) / len(items),
                       "pass_rate": sum(r["row_pass"] for r in items) / len(items)}
    crit = {}
    for r in rows:
        for j in r["judgements"]:
            c = crit.setdefault(j["criterion"], {"n": 0, "pass": 0, "parse_failures": 0})
            c["n"] += 1
            c["pass"] += j["verdict"] == "pass"
            c["parse_failures"] += not j["parse_ok"]
    return {
        "n": n,
        "mean_score": sum(r["score"] for r in rows) / n,
        "pass_rate": sum(r["row_pass"] for r in rows) / n,
        "checks_failed_rows": sum(not r["checks_ok"] for r in rows),
        "critical_failures": sum(r["critical"] and not r["row_pass"] for r in rows),
        "parse_failures": sum(r["parse_failures"] for r in rows),
        "by_tag": by_tag, "by_criterion": crit,
    }


def write_run(path, run_dict):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(run_dict, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_run(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RunFileError(f"run file not found: {path}") from None
    except json.JSONDecodeError as e:
        raise RunFileError(f"{path}: invalid JSON: {e.msg}") from None
    if not isinstance(data, dict) or "rows" not in data or "meta" not in data or "summary" not in data:
        raise RunFileError(f"{path}: not a Veridex run file (needs meta, rows, summary)")
    for r in data["rows"]:
        for k in ("id", "score", "row_pass", "critical"):
            if k not in r:
                raise RunFileError(f"{path}: row missing field {k!r}")
    return data
