"""Compare two runs: paired bootstrap on score change, tiered severity, exit-code contract."""

from .metrics import bootstrap_mean_diff, group_by


class DiffInputError(ValueError):
    """Runs cannot be compared (mismatched ids, empty). The CLI maps this to exit 2."""


def compare(base, head, *, max_drop=0.05, iterations=2000, seed=42, top=10):
    b_rows = {r["id"]: r for r in base["rows"]}
    h_rows = {r["id"]: r for r in head["rows"]}
    if not b_rows or not h_rows:
        raise DiffInputError("a run has no rows")
    missing = sorted(set(b_rows) - set(h_rows))
    extra = sorted(set(h_rows) - set(b_rows))
    if missing or extra:
        raise DiffInputError(f"row ids differ: only in base {missing[:5]}, only in head {extra[:5]}")
    ids = sorted(b_rows)
    a = [b_rows[i]["score"] for i in ids]
    b = [h_rows[i]["score"] for i in ids]
    mean_delta, lo, hi = bootstrap_mean_diff(a, b, iterations=iterations, seed=seed)
    rows = [{"id": i, "base": b_rows[i]["score"], "head": h_rows[i]["score"],
             "delta": h_rows[i]["score"] - b_rows[i]["score"], "tags": h_rows[i]["tags"]} for i in ids]
    critical_flips = [i for i in ids if h_rows[i]["critical"] and b_rows[i]["row_pass"]
                      and not h_rows[i]["row_pass"]]
    significant_drop = mean_delta <= -max_drop and hi < 0
    if critical_flips or significant_drop:
        severity = "critical"
    elif mean_delta <= -max_drop:
        severity = "warn"
    else:
        severity = "info"
    notes = []
    if critical_flips:
        notes.append(f"critical rows now failing: {critical_flips}")
    if severity == "warn":
        notes.append("mean drop reaches the threshold but the 95% interval includes zero: "
                     "not distinguishable from noise at this sample size")
    if len(ids) < 30:
        notes.append(f"only {len(ids)} rows: intervals are wide")
    if base["meta"].get("dataset_sha256") != head["meta"].get("dataset_sha256"):
        notes.append("dataset hashes differ between runs")
    by_tag = {}
    for tag, items in group_by(rows, lambda r: r["tags"]).items():
        by_tag[tag] = {"n": len(items), "mean_delta": sum(x["delta"] for x in items) / len(items)}
    ordered = sorted(rows, key=lambda r: r["delta"])
    return {
        "severity": severity, "exit_code": 1 if severity == "critical" else 0,
        "n": len(ids), "max_drop": max_drop,
        "mean_base": sum(a) / len(a), "mean_head": sum(b) / len(b),
        "mean_delta": mean_delta, "ci": (lo, hi),
        "pass_rate_base": base["summary"]["pass_rate"], "pass_rate_head": head["summary"]["pass_rate"],
        "critical_flips": critical_flips, "notes": notes, "by_tag": by_tag,
        "worst": [r for r in ordered if r["delta"] < 0][:top],
        "best": [r for r in reversed(ordered) if r["delta"] > 0][:top],
    }
