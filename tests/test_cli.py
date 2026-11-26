import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from veridex.cli import main

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data"
CFG = ROOT / "configs" / "veridex.stub.toml"


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main([str(a) for a in argv])
        except SystemExit as e:  # argparse errors
            code = e.code
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = Path(self.tmp.name)
        self.cwd = os.getcwd()
        os.chdir(ROOT)  # rubric_dir in configs is relative to the repo root
        self.addCleanup(os.chdir, self.cwd)

    def cache(self, name="c.jsonl"):
        return ["--cache", self.t / name]

    def test_validate_ok_and_bad(self):
        code, out, _ = run_cli("validate", "--golden", D / "sample_golden.jsonl",
                               "--outputs", D / "sample_outputs_a.jsonl",
                               "--calibration", D / "sample_calibration.jsonl")
        self.assertEqual(code, 0)
        self.assertIn("ids match", out)
        bad = self.t / "bad.jsonl"
        bad.write_text('{oops\n{"id": "x"}\n', encoding="utf-8")
        code, _, err = run_cli("validate", "--golden", bad)
        self.assertEqual(code, 2)
        self.assertIn("malformed JSON", err)
        self.assertEqual(run_cli("validate")[0], 2)
        self.assertEqual(run_cli("validate", "--golden", self.t / "nope.jsonl")[0], 2)

    def test_run_writes_run_file_and_report(self):
        out_json, rep = self.t / "a.json", self.t / "a.md"
        code, out, _ = run_cli("run", "--golden", D / "sample_golden.jsonl", "--outputs", D / "sample_outputs_a.jsonl",
                               "--config", CFG, "--out", out_json, "--report", rep, *self.cache())
        self.assertEqual(code, 0, out)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertEqual(data["summary"]["n"], 10)
        self.assertIn("Veridex run report", rep.read_text(encoding="utf-8"))

    def test_run_fail_under_exit_1(self):
        code, _, err = run_cli("run", "--golden", D / "sample_golden.jsonl", "--outputs", D / "sample_outputs_b.jsonl",
                               "--config", CFG, "--out", self.t / "b.json", "--fail-under", "0.99", *self.cache())
        self.assertEqual(code, 1)
        self.assertIn("gate failed", err)

    def test_dry_run_makes_no_files(self):
        code, out, _ = run_cli("run", "--golden", D / "sample_golden.jsonl", "--outputs", D / "sample_outputs_a.jsonl",
                               "--config", CFG, "--out", self.t / "x.json", "--dry-run", *self.cache())
        self.assertEqual(code, 0)
        self.assertIn("dry run: 10 rows", out)
        self.assertFalse((self.t / "x.json").exists())

    def test_run_mismatched_outputs_exit_2(self):
        short = self.t / "short.jsonl"
        short.write_text(json.dumps({"id": "g001", "answer": "x"}) + "\n", encoding="utf-8")
        code, _, err = run_cli("run", "--golden", D / "sample_golden.jsonl", "--outputs", short,
                               "--config", CFG, "--out", self.t / "x.json", *self.cache())
        self.assertEqual(code, 2)
        self.assertIn("missing output", err)

    def test_diff_end_to_end_exit_codes(self):
        for name in ("a", "b"):
            run_cli("run", "--golden", D / "sample_golden.jsonl", "--outputs", D / f"sample_outputs_{name}.jsonl",
                    "--config", CFG, "--out", self.t / f"{name}.json", *self.cache())
        code, _out, _ = run_cli("diff", "--base", self.t / "a.json", "--head", self.t / "a.json")
        self.assertEqual(code, 0)
        code, _out, _ = run_cli("diff", "--base", self.t / "a.json", "--head", self.t / "b.json",
                               "--out", self.t / "diff.md")
        self.assertEqual(code, 1)  # g008 is a critical row that flips to failing
        self.assertIn("CRITICAL", (self.t / "diff.md").read_text(encoding="utf-8"))
        self.assertEqual(run_cli("diff", "--base", self.t / "a.json", "--head", self.t / "missing.json")[0], 2)

    def test_calibrate_gate_and_no_gate(self):
        code, _out, _ = run_cli("calibrate", "--calibration", D / "sample_calibration.jsonl", "--config", CFG,
                               "--out", self.t / "cal.md", "--json-out", self.t / "cal.json", *self.cache())
        self.assertEqual(code, 1)  # stub misses the unsupported claim (c004) -> kappa below gate
        text = (self.t / "cal.md").read_text(encoding="utf-8")
        self.assertIn("c004", text)
        self.assertIn("Disagreements", text)
        self.assertIn("items", json.loads((self.t / "cal.json").read_text(encoding="utf-8")))
        code, _, _ = run_cli("calibrate", "--calibration", D / "sample_calibration.jsonl", "--config", CFG,
                             "--no-gate", "--out", self.t / "cal2.md", *self.cache())
        self.assertEqual(code, 0)

    def test_calibrate_split_dev(self):
        code, out, _ = run_cli("calibrate", "--calibration", D / "sample_calibration.jsonl", "--config", CFG,
                               "--split", "dev", "--no-gate", *self.cache())
        self.assertEqual(code, 0)
        self.assertIn("Items: 6", out)

    def test_probes_via_cli(self):
        code, out, _ = run_cli("probe", "--kind", "verbosity", "--calibration", D / "sample_calibration.jsonl",
                               "--config", CFG, *self.cache())
        self.assertEqual(code, 0)
        self.assertIn("Verbosity probe", out)
        code, out, _ = run_cli("probe", "--kind", "consistency", "--calibration", D / "sample_calibration.jsonl",
                               "--config", CFG, "--repeats", "2", *self.cache())
        self.assertIn("Flip rate: **0%**", out)

    def test_report_command(self):
        run_cli("run", "--golden", D / "sample_golden.jsonl", "--outputs", D / "sample_outputs_b.jsonl",
                "--config", CFG, "--out", self.t / "b.json", *self.cache())
        code, out, _ = run_cli("report", "--run", self.t / "b.json")
        self.assertEqual(code, 0)
        self.assertIn("Lowest-scoring rows", out)
        self.assertIn("g008", out)

    def test_offline_mode_fails_cleanly_on_empty_cache_then_works_after_warmup(self):
        args = ["calibrate", "--calibration", D / "sample_calibration.jsonl", "--config", CFG, "--no-gate",
                *self.cache("off.jsonl")]
        code, _, err = run_cli(*args, "--offline")
        self.assertEqual(code, 2)
        self.assertIn("offline mode", err)
        self.assertEqual(run_cli(*args)[0], 0)             # warm the cache
        code, _out, _ = run_cli(*args, "--offline")         # now fully offline
        self.assertEqual(code, 0)

    def test_compare_judges_and_reproduce_are_identical_offline(self):
        cfg2 = self.t / "judge_b.toml"
        cfg2.write_text(CFG.read_text(encoding="utf-8").replace('kind = "stub"', 'kind = "stub"'), encoding="utf-8")
        md1, html1 = self.t / "lb1.md", self.t / "card1.html"
        common = ["--calibration", D / "sample_calibration.jsonl", "--configs", CFG, cfg2, "--cache", self.t / "lb.jsonl"]
        code, _, _ = run_cli("compare-judges", *common, "--out", md1, "--html", html1)
        self.assertEqual(code, 0)
        md2, html2 = self.t / "lb2.md", self.t / "card2.html"
        code, _, _ = run_cli("reproduce", *common, "--out", md2, "--html", html2)
        self.assertEqual(code, 0)
        self.assertEqual(md1.read_text(encoding="utf-8"), md2.read_text(encoding="utf-8"))
        self.assertEqual(html1.read_text(encoding="utf-8"), html2.read_text(encoding="utf-8"))
        self.assertIn("<table>", html1.read_text(encoding="utf-8"))
        self.assertIn("rank", md1.read_text(encoding="utf-8"))

    def test_reproduce_with_empty_cache_exit_2(self):
        code, _, _err = run_cli("reproduce", "--calibration", D / "sample_calibration.jsonl", "--configs", CFG,
                               "--cache", self.t / "empty.jsonl")
        self.assertEqual(code, 2)

    def test_bad_config_and_args_exit_2(self):
        bad = self.t / "bad.toml"
        bad.write_text("gatess = 1\n", encoding="utf-8")
        code, _, err = run_cli("run", "--golden", D / "sample_golden.jsonl", "--outputs", D / "sample_outputs_a.jsonl",
                               "--config", bad, "--out", self.t / "x.json")
        self.assertEqual(code, 2)
        self.assertIn("unknown top-level key", err)
        self.assertEqual(run_cli("run")[0], 2)  # argparse error

    def test_python_dash_m_entry(self):
        import subprocess
        import sys
        r = subprocess.run([sys.executable, "-m", "veridex", "--version"], capture_output=True, text=True,
                           check=False, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        self.assertEqual(r.returncode, 0)
        self.assertIn("veridex", r.stdout)


if __name__ == "__main__":
    unittest.main()
