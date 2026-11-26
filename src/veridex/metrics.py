"""Pure metric functions. No I/O, no randomness except a seeded bootstrap."""

import math
import random
from collections import Counter, defaultdict


def agreement(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("need equal-length, non-empty lists")
    return sum(x == y for x, y in zip(a, b)) / len(a)


def cohen_kappa(judge, human):
    n = len(judge)
    if n == 0 or n != len(human):
        raise ValueError("need equal-length, non-empty lists")
    po = sum(j == h for j, h in zip(judge, human)) / n
    cj, ch = Counter(judge), Counter(human)
    pe = sum((cj[c] / n) * (ch[c] / n) for c in set(cj) | set(ch))
    if pe == 1.0:
        return None  # undefined: everyone used one class
    return (po - pe) / (1 - pe)


def wilson_interval(successes, n, z=1.96):
    if n == 0:
        raise ValueError("n must be > 0")
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return center - half, center + half


def bootstrap_mean_diff(a, b, iterations=2000, seed=42, alpha=0.05):
    """Paired bootstrap of mean(b - a). Returns (mean_delta, ci_low, ci_high)."""
    if len(a) != len(b) or not a:
        raise ValueError("paired lists must match and be non-empty")
    deltas = [y - x for x, y in zip(a, b)]
    rng = random.Random(seed)
    n = len(deltas)
    means = []
    for _ in range(iterations):
        sample = [deltas[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    lo = means[int((alpha / 2) * iterations)]
    hi = means[int((1 - alpha / 2) * iterations) - 1]
    return sum(deltas) / n, lo, hi


def bootstrap_kappa_ci(judge, human, iterations=2000, seed=42, alpha=0.05):
    """Bootstrap percentile CI for kappa (resampling items). Returns (lo, hi) or (None, None)."""
    n = len(judge)
    if n == 0 or n != len(human):
        raise ValueError("need equal-length, non-empty lists")
    rng = random.Random(seed)
    vals = []
    for _ in range(iterations):
        idx = [rng.randrange(n) for _ in range(n)]
        k = cohen_kappa([judge[i] for i in idx], [human[i] for i in idx])
        if k is not None:
            vals.append(k)
    if len(vals) < max(10, iterations // 10):
        return None, None
    vals.sort()
    lo = vals[int((alpha / 2) * len(vals))]
    hi = vals[min(len(vals) - 1, int((1 - alpha / 2) * len(vals)))]
    return lo, hi


def confusion_matrix(judge, human, labels=("pass", "fail")):
    """Rows are human labels, columns are judge labels: {human: {judge: count}}."""
    if len(judge) != len(human):
        raise ValueError("need equal-length lists")
    m = {h: {j: 0 for j in labels} for h in labels}
    for j, h in zip(judge, human):
        if h in m and j in m[h]:
            m[h][j] += 1
    return m


def group_by(items, key_fn):
    """Group items by one or many keys: key_fn returns a list of keys per item."""
    groups = defaultdict(list)
    for it in items:
        for k in key_fn(it):
            groups[k].append(it)
    return dict(groups)
