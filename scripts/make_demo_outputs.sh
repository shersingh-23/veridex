#!/usr/bin/env bash
# Regenerates every demo output with the offline stub judge (toy). Run from the repo root with the venv active.
# Exit code 1 from `veridex diff` is EXPECTED (a critical row regresses on purpose); this script checks for it.
CACHE=/tmp/veridex_demo_cache.jsonl
C="--config configs/veridex.stub.toml --cache $CACHE"
FAIL=0
mkdir -p runs/demo reports/demo
rm -f "$CACHE"

echo "[1/9] dataset profile";   veridex stats --golden data/sample_golden.jsonl --calibration data/sample_calibration.jsonl --out reports/demo/stats.md || FAIL=1
echo "[2/9] run A";             veridex run --golden data/sample_golden.jsonl --outputs data/sample_outputs_a.jsonl $C --out runs/demo/a.json --report reports/demo/run_a.md 2>/dev/null | tail -1
echo "[3/9] run B";             veridex run --golden data/sample_golden.jsonl --outputs data/sample_outputs_b.jsonl $C --out runs/demo/b.json --report reports/demo/run_b.md 2>/dev/null | tail -1
echo "[4/9] regression diff";   veridex diff --base runs/demo/a.json --head runs/demo/b.json --out reports/demo/diff.md > /tmp/veridex_diff_out.txt; RC=$?; tail -1 /tmp/veridex_diff_out.txt
[ "$RC" -eq 1 ] || { echo "      UNEXPECTED diff exit code $RC (expected 1)"; FAIL=1; }
echo "[5/9] judge calibration"; veridex calibrate --calibration data/sample_calibration.jsonl $C --no-gate --out reports/demo/calibration.md --json-out reports/demo/calibration.json 2>/dev/null | tail -1
echo "[6/9] bias probes";       veridex probe --kind verbosity   --calibration data/sample_calibration.jsonl $C --out reports/demo/probe_verbosity.md   2>/dev/null | tail -1
                                veridex probe --kind consistency --calibration data/sample_calibration.jsonl $C --repeats 3 --out reports/demo/probe_consistency.md 2>/dev/null | tail -1
echo "[7/9] leaderboard + card"; veridex compare-judges --calibration data/sample_calibration.jsonl --configs configs/veridex.stub.toml --cache "$CACHE" --out reports/demo/leaderboard.md --html reports/demo/report_card.html 2>/dev/null | tail -1
echo "[8/9] offline reproduce"; veridex reproduce --calibration data/sample_calibration.jsonl --configs configs/veridex.stub.toml --cache "$CACHE" --out reports/demo/leaderboard_repro.md --html reports/demo/report_card_repro.html 2>/dev/null | tail -1
if cmp -s reports/demo/leaderboard.md reports/demo/leaderboard_repro.md && cmp -s reports/demo/report_card.html reports/demo/report_card_repro.html; then
  echo "      reproduce is byte-identical to the live run: OK"
else
  echo "      reproduce MISMATCH"; FAIL=1
fi
echo "[9/9] failure gallery";   veridex gallery --from-json reports/demo/calibration.json --out reports/demo/failure_gallery.md | tail -1
echo; echo "Generated files:"; ls -1 runs/demo reports/demo | sed 's/^/  /'
exit $FAIL
