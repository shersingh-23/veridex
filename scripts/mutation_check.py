"""Mutation check: inject deliberate bugs one at a time and confirm the test-suite catches each.

Run from the repo root:  python scripts/mutation_check.py
Every line must say KILLED. A SURVIVED line means a test is too weak. Files are restored after each run.
"""
import os
import pathlib
import subprocess
import sys

MUTS = [
 ("metrics kappa formula",       "src/veridex/metrics.py",     "return (po - pe) / (1 - pe)", "return (po - pe) / 1"),
 ("metrics wilson center",       "src/veridex/metrics.py",     "center = (p + z * z / (2 * n)) / denom", "center = p / denom"),
 ("diff significance",           "src/veridex/diff.py",        "significant_drop = mean_delta <= -max_drop and hi < 0", "significant_drop = mean_delta <= -max_drop"),
 ("calibration tie rule",        "src/veridex/calibration.py", "    if c[\"pass\"] > c[\"fail\"]:", "    if c[\"pass\"] >= c[\"fail\"]:"),
 ("parse verdict normalisation", "src/veridex/judge.py",       "v = v.strip().lower() if isinstance(v, str) else None", "v = v if isinstance(v, str) else None"),
 ("unparsed counts as fail",     "src/veridex/runner.py",      "(1.0 if v == \"pass\" else 0.0)", "(0.0 if v == \"fail\" else 1.0)"),
 ("cache key ignores attempt",   "src/veridex/judge.py",       "repeat=repeat, attempt=attempt)", "repeat=repeat)"),
 ("undefined kappa passes gate", "src/veridex/calibration.py", "    if m[\"kappa\"] is None:\n        reasons.append", "    if False:\n        reasons.append"),
 ("critical flip ignored",       "src/veridex/diff.py",        "if critical_flips or significant_drop:", "if significant_drop:"),
 ("stats balance bound",         "src/veridex/stats.py",       "if not 0.4 <= passes / len(rs) <= 0.6:", "if False:"),
 ("offline backend calls out",   "src/veridex/cli.py",         "        raise BackendError(\"offline mode:", "        return '{\"verdict\": \"pass\"}'\n        raise BackendError(\"offline mode:"),
 ("auth error retried silently", "src/veridex/backends/openai_compat.py", "if code in (401, 403):", "if code in (999,):"),
 ("bootstrap not seeded",        "src/veridex/metrics.py",     "rng = random.Random(seed)\n    n = len(deltas)", "rng = random.Random()\n    n = len(deltas)"),
 ("dataset stops at first error","src/veridex/dataset.py",     "            errors.append(DataError(name, lineno, e.field, e.reason))\n            continue", "            errors.append(DataError(name, lineno, e.field, e.reason))\n            break"),
 ("parent repo hash leaks",        "src/veridex/runner.py",       "if top.returncode != 0 or Path(top.stdout.strip()).resolve() != base:", "if top.returncode != 0:"),
 ("html not escaped",            "src/veridex/report.py",      "e = html.escape", "e = lambda x: x"),
]
survived = []
for name, path, old, new in MUTS:
    p = pathlib.Path(path)
    src = p.read_text(encoding="utf-8")
    if old not in src:
        print(f"SKIP   {name}: pattern not found")
        continue
    p.write_text(src.replace(old, new, 1), encoding="utf-8")
    try:
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], capture_output=True, text=True, check=False,
                           env={**os.environ, "PYTHONPATH": "src"}, timeout=120)
        killed = r.returncode != 0
    except subprocess.TimeoutExpired:
        killed = True
    finally:
        p.write_text(src, encoding="utf-8")
    print(("KILLED " if killed else "SURVIVED ") + name)
    if not killed:
        survived.append(name)
print("\nsurvivors:", survived or "none")
sys.exit(1 if survived else 0)
