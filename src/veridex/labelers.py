"""Agreement between two sets of human labels (intra-rater relabel, or human vs human)."""

from .calibration import CalibrationError
from .metrics import agreement, bootstrap_kappa_ci, cohen_kappa, confusion_matrix, group_by, wilson_interval


def compare_labelers(rows_a, rows_b, *, iterations=2000, seed=42):
    """Rows are CalibrationRow objects. Items are matched on (id, criterion)."""
    a = {(r.id, r.criterion): r for r in rows_a}
    b = {(r.id, r.criterion): r for r in rows_b}
    common = sorted(set(a) & set(b))
    if not common:
        raise CalibrationError("the two label files share no (id, criterion) pairs")
    items = [{"id": k[0], "criterion": k[1], "a": a[k].human_verdict, "b": b[k].human_verdict,
              "note_a": a[k].note, "note_b": b[k].note} for k in common]

    def stats(group):
        ja, jb = [x["a"] for x in group], [x["b"] for x in group]
        matches = sum(x == y for x, y in zip(ja, jb))
        return {"n": len(group), "agreement": agreement(ja, jb), "agreement_ci": wilson_interval(matches, len(group)),
                "kappa": cohen_kappa(ja, jb),
                "kappa_ci": bootstrap_kappa_ci(ja, jb, iterations=iterations, seed=seed),
                "confusion": confusion_matrix(ja, jb)}

    return {
        "overall": stats(items),
        "criteria": {k: stats(v) for k, v in group_by(items, lambda x: [x["criterion"]]).items()},
        "only_in_a": len(set(a) - set(b)), "only_in_b": len(set(b) - set(a)),
        "disagreements": [x for x in items if x["a"] != x["b"]],
    }
