"""Dataset profiling: catch imbalance, duplicates and protocol slips BEFORE you spend judge calls."""

import re
from collections import Counter, defaultdict


def _tokens(text):
    return set(re.findall(r"\w+", text.lower()))


def jaccard(a, b):
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def near_duplicates(pairs, threshold=0.85):
    """pairs: list of (id, text). Returns [(id_a, id_b, similarity)] at or above the threshold."""
    toks = [(i, _tokens(t)) for i, t in pairs]
    out = []
    for x in range(len(toks)):
        for y in range(x + 1, len(toks)):
            s = jaccard(toks[x][1], toks[y][1])
            if s >= threshold:
                out.append((toks[x][0], toks[y][0], round(s, 3)))
    return out


def _tag_groups(tag_lists):
    groups = defaultdict(Counter)
    untagged = 0
    for tags in tag_lists:
        if not tags:
            untagged += 1
        for t in tags:
            prefix, _, value = t.partition(":")
            groups[prefix if value else "(plain)"][value or t] += 1
    return {k: dict(v) for k, v in groups.items()}, untagged


def profile_golden(rows, *, dup_threshold=0.85):
    n = len(rows)
    warnings = []
    tags, untagged = _tag_groups([r.tags for r in rows])
    behaviors = Counter(r.expected_behavior for r in rows)
    dups = near_duplicates([(r.id, r.question) for r in rows], dup_threshold)
    if n < 60:
        warnings.append(f"only {n} golden rows; the plan targets 60-100")
    refuse_share = behaviors.get("refuse", 0) / n if n else 0
    if n and not 0.05 <= refuse_share <= 0.30:
        warnings.append(f"refuse rows are {refuse_share:.0%} of the set; 10-20% is typical")
    if untagged:
        warnings.append(f"{untagged} rows have no tags, so they appear in no slice")
    for value, count in tags.get("lang", {}).items():
        if count < 10:
            warnings.append(f"slice lang:{value} has {count} rows; slice results need at least 10")
    if "lang" not in tags:
        warnings.append("no lang:* tags; you cannot report per-language results")
    if dups:
        warnings.append(f"{len(dups)} near-duplicate question pair(s): " + ", ".join(f"{a}~{b}" for a, b, _ in dups[:5]))
    if not any(r.critical for r in rows):
        warnings.append("no row is marked critical, so the regression gate has no hard stops")
    return {
        "n": n, "behaviors": dict(behaviors), "difficulty": dict(Counter(r.difficulty for r in rows)),
        "critical": sum(r.critical for r in rows), "with_context": sum(bool(r.context.strip()) for r in rows),
        "tags": tags, "untagged": untagged, "near_duplicates": dups, "warnings": warnings,
    }


def profile_calibration(rows, *, dup_threshold=0.9):
    n = len(rows)
    warnings = []
    by_crit = defaultdict(list)
    for r in rows:
        by_crit[r.criterion].append(r)
    criteria = {}
    for name, rs in sorted(by_crit.items()):
        passes = sum(r.human_verdict == "pass" for r in rs)
        splits = Counter(r.split or "(none)" for r in rs)
        criteria[name] = {"n": len(rs), "pass": passes, "fail": len(rs) - passes,
                          "pass_rate": passes / len(rs), "splits": dict(splits)}
        if len(rs) < 30:
            warnings.append(f"{name}: {len(rs)} items; the plan targets about 30 per criterion")
        if not 0.4 <= passes / len(rs) <= 0.6:
            warnings.append(f"{name}: pass rate {passes / len(rs):.0%} is outside 40-60%; kappa gets unstable")
        dev, test = splits.get("dev", 0), splits.get("test", 0)
        if dev + test and abs(dev - test) > max(2, 0.2 * (dev + test)):
            warnings.append(f"{name}: unbalanced split (dev {dev}, test {test})")
        for s in ("dev", "test"):
            ps = sum(1 for r in rs if r.split == s and r.human_verdict == "pass")
            tot = sum(1 for r in rs if r.split == s)
            if tot >= 4 and (ps == 0 or ps == tot):
                warnings.append(f"{name}: the {s} split contains only one class, so kappa will be undefined there")
        dups = near_duplicates([(r.id, r.question + " " + r.answer) for r in rs], dup_threshold)
        if dups:
            warnings.append(f"{name}: {len(dups)} near-duplicate item pair(s): " + ", ".join(f"{a}~{b}" for a, b, _ in dups[:5]))
    nosplit = sum(1 for r in rows if not r.split)
    if nosplit:
        warnings.append(f"{nosplit} items have no split; without a frozen TEST split you will tune on your reported numbers")
    missing_notes = [r.id for r in rows if r.human_verdict == "fail" and not r.note.strip()]
    if missing_notes:
        warnings.append(f"{len(missing_notes)} fail label(s) have no note (protocol: one line per fail): {missing_notes[:5]}")
    if any(not r.labeled_on for r in rows):
        warnings.append("some items have no labeled_on date (protocol: label in two sessions on different days)")
    labelers = {r.labeler for r in rows if r.labeler}
    if len(labelers) <= 1:
        warnings.append("one labeler only: say so in limitations, and run `veridex agree` against a relabel or a second person")
    tags, untagged = _tag_groups([r.tags for r in rows])
    for value, count in tags.get("lang", {}).items():
        if count < 10:
            warnings.append(f"slice lang:{value} has {count} items; it will be reported as 'unproven'")
    if untagged:
        warnings.append(f"{untagged} items have no tags")
    return {"n": n, "criteria": criteria, "tags": tags, "untagged": untagged, "labelers": sorted(labelers),
            "warnings": warnings}


def render_stats(golden=None, calibration=None):
    lines = ["# Dataset profile", ""]
    if golden is not None:
        g = golden
        lines += ["## Golden set", "", f"- Rows: **{g['n']}**  |  behaviors: {g['behaviors']}  |  difficulty: {g['difficulty']}",
                  f"- Critical rows: {g['critical']}  |  rows with context: {g['with_context']}  |  untagged: {g['untagged']}"]
        for prefix, counts in sorted(g["tags"].items()):
            lines.append(f"- {prefix}: {dict(sorted(counts.items()))}")
        lines.append("")
    if calibration is not None:
        c = calibration
        lines += ["## Calibration set", "", f"- Items: **{c['n']}**  |  labelers: {c['labelers'] or 'none recorded'}  |  untagged: {c['untagged']}", "",
                  "| criterion | n | pass | fail | pass rate | splits |", "|---|---|---|---|---|---|"]
        for name, v in c["criteria"].items():
            lines.append(f"| {name} | {v['n']} | {v['pass']} | {v['fail']} | {v['pass_rate']:.0%} | {v['splits']} |")
        for prefix, counts in sorted(c["tags"].items()):
            lines.append(f"\n- {prefix}: {dict(sorted(counts.items()))}")
        lines.append("")
    warnings = (golden["warnings"] if golden else []) + (calibration["warnings"] if calibration else [])
    lines += ["## Warnings", ""] + ([f"- {w}" for w in warnings] if warnings else ["None. The dataset matches the protocol checks."])
    return "\n".join(lines) + "\n", warnings
