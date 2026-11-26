"""Measure the judge against human labels: agreement, kappa, intervals, slices, gates."""

from collections import Counter

from .judge import judge_one
from .metrics import agreement, bootstrap_kappa_ci, cohen_kappa, confusion_matrix, group_by, wilson_interval


class CalibrationError(ValueError):
    pass


def majority(verdicts):
    """Majority of parsed verdicts; a tie counts as 'fail' (conservative); no parsed -> None."""
    parsed = [v for v in verdicts if v in ("pass", "fail")]
    if not parsed:
        return None
    c = Counter(parsed)
    if c["pass"] > c["fail"]:
        return "pass"
    return "fail"


def judge_calibration(rows, rubrics, backend, cache, *, repeats=1, temperature=0.0, parse_retries=2,
                      split=None, progress=None):
    """Run the judge over calibration rows. Returns a list of per-item dicts."""
    if repeats < 1:
        raise CalibrationError("repeats must be >= 1")
    selected = [r for r in rows if split is None or r.split == split]
    if not selected:
        raise CalibrationError(f"no calibration rows for split {split!r}")
    items = []
    for i, r in enumerate(selected):
        if r.criterion not in rubrics:
            raise CalibrationError(f"no rubric loaded for criterion {r.criterion!r} (row {r.id})")
        item = {"id": r.id, "question": r.question, "context": r.context,
                "reference": r.reference, "answer": r.answer}
        js = [judge_one(backend, rubrics[r.criterion], item, repeat=k, cache=cache,
                        temperature=temperature, max_retries=parse_retries) for k in range(repeats)]
        items.append({
            "id": r.id, "criterion": r.criterion, "human": r.human_verdict,
            "judge": majority([j.verdict for j in js]),
            "repeats": [j.verdict for j in js],
            "parse_failures": sum(not j.parse_ok for j in js),
            "judge_calls": len(js),
            "reasoning": js[0].reasoning, "note": r.note, "tags": list(r.tags), "split": r.split,
            "question": r.question, "answer": r.answer,
        })
        if progress:
            progress(i + 1, len(selected))
    return items


def metrics_for(items, *, iterations=2000, seed=42):
    n_total = len(items)
    parsed = [x for x in items if x["judge"] is not None]
    calls = sum(x["judge_calls"] for x in items)
    pf = sum(x["parse_failures"] for x in items)
    out = {"n_total": n_total, "n_parsed": len(parsed),
           "parse_failure_rate": (pf / calls) if calls else 0.0,
           "unparsed_items": n_total - len(parsed)}
    if not parsed:
        out.update(agreement=None, agreement_ci=None, kappa=None, kappa_ci=(None, None),
                   confusion=None, human_pass_rate=None)
        return out
    j = [x["judge"] for x in parsed]
    h = [x["human"] for x in parsed]
    matches = sum(a == b for a, b in zip(j, h))
    out["agreement"] = agreement(j, h)
    out["agreement_ci"] = wilson_interval(matches, len(parsed))
    out["kappa"] = cohen_kappa(j, h)
    out["kappa_ci"] = bootstrap_kappa_ci(j, h, iterations=iterations, seed=seed)
    out["confusion"] = confusion_matrix(j, h)
    out["human_pass_rate"] = sum(v == "pass" for v in h) / len(h)
    return out


def gate_reasons(m, gates):
    reasons = []
    if m["n_parsed"] < gates.min_n:
        reasons.append(f"n_parsed {m['n_parsed']} < min_n {gates.min_n}")
    if m["kappa"] is None:
        reasons.append("kappa undefined (a single class was used by everyone)")
    elif m["kappa"] < gates.min_kappa:
        reasons.append(f"kappa {m['kappa']:.2f} < {gates.min_kappa}")
    if m["agreement"] is not None and m["agreement"] < gates.min_agreement:
        reasons.append(f"agreement {m['agreement']:.2f} < {gates.min_agreement}")
    if m["parse_failure_rate"] > gates.max_parse_failure:
        reasons.append(f"parse-failure rate {m['parse_failure_rate']:.1%} > {gates.max_parse_failure:.1%}")
    return reasons


def slice_status(m, gates):
    if m["n_parsed"] < gates.min_slice_n:
        return "unproven"
    if m["kappa"] is not None and m["kappa"] >= gates.min_kappa and m["agreement"] >= gates.min_agreement:
        return "reliable"
    return "not reliable"


def calibrate(items, gates, *, iterations=2000, seed=42):
    """Compute the full calibration report from judged items."""
    if not items:
        raise CalibrationError("no items to calibrate")
    criteria = {}
    for name, group in group_by(items, lambda x: [x["criterion"]]).items():
        m = metrics_for(group, iterations=iterations, seed=seed)
        reasons = gate_reasons(m, gates)
        criteria[name] = {**m, "gate_pass": not reasons, "gate_reasons": reasons}
    slices = {}
    for tag, group in group_by(items, lambda x: x["tags"]).items():
        m = metrics_for(group, iterations=iterations, seed=seed)
        slices[tag] = {**m, "status": slice_status(m, gates)}
    disagreements = [x for x in items if x["judge"] != x["human"]]
    return {
        "criteria": criteria, "slices": slices, "disagreements": disagreements,
        "overall_gate_pass": all(c["gate_pass"] for c in criteria.values()),
        "n_items": len(items),
        "pooled": metrics_for(items, iterations=iterations, seed=seed),
    }
