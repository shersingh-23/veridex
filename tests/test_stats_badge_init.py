import contextlib
import dataclasses
import io
import json
import tempfile
import unittest
from pathlib import Path

from veridex.badge import badge_markdown, kappa_color
from veridex.cli import main
from veridex.config import load_settings
from veridex.dataset import load_jsonl
from veridex.judge import load_rubrics
from veridex.scaffold import init_project
from veridex.schema import CalibrationRow, GoldenRow
from veridex.stats import jaccard, near_duplicates, profile_calibration, profile_golden, render_stats

ROOT = Path(__file__).resolve().parents[1]
GOLD = load_jsonl(ROOT / "data" / "sample_golden.jsonl", GoldenRow)
CAL = load_jsonl(ROOT / "data" / "sample_calibration.jsonl", CalibrationRow)


def cal_row(i, crit, verdict, split, **kw):
    base = {
        "id": f"x{i}", "criterion": crit, "question": f"question number {i} about topic {i * 7}",
        "answer": f"distinct answer text {i} with word{i * 13}", "human_verdict": verdict, "split": split,
        "note": "reason" if verdict == "fail" else "", "tags": ["lang:en"] if i % 2 else ["lang:hinglish"],
        "labeler": "a" if i % 3 else "b", "labeled_on": "2026-11-12",
    }
    base.update(kw)
    return CalibrationRow(**base)


def good_set():
    rows, i = [], 0
    for crit in ("correctness", "faithfulness"):
        for split in ("dev", "test"):
            for k in range(15):
                i += 1
                rows.append(cal_row(i, crit, "pass" if k % 2 == 0 else "fail", split))
    return rows


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main([str(a) for a in argv])
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class StatsTests(unittest.TestCase):
    def test_jaccard_and_near_duplicates(self):
        self.assertEqual(jaccard({"a"}, {"a"}), 1.0)
        self.assertEqual(jaccard(set(), set()), 1.0)
        pairs = [("1", "How many days do I have to return an item"),
                 ("2", "how many days do I have to return an item?"),
                 ("3", "Completely different question about shipping fees")]
        self.assertEqual([(a, b) for a, b, _ in near_duplicates(pairs)], [("1", "2")])
        self.assertEqual(near_duplicates(pairs, threshold=1.01), [])

    def test_golden_sample_profile(self):
        p = profile_golden(GOLD)
        self.assertEqual(p["n"], 10)
        self.assertEqual(p["behaviors"], {"answer": 8, "refuse": 2})
        self.assertEqual(p["critical"], 1)
        self.assertEqual(p["tags"]["lang"]["hinglish"], 3)
        text = " ".join(p["warnings"])
        self.assertIn("only 10 golden rows", text)
        self.assertIn("slice lang:hinglish has 3 rows", text)
        self.assertNotIn("no row is marked critical", text)
        self.assertNotIn("refuse rows are", text)

    def test_golden_detects_duplicates_untagged_and_no_critical(self):
        a = dataclasses.replace(GOLD[0], critical=False, tags=[])
        b = dataclasses.replace(GOLD[0], id="dup", critical=False, tags=[])
        p = profile_golden([a, b])
        text = " ".join(p["warnings"])
        self.assertIn("near-duplicate", text)
        self.assertIn("no tags", text)
        self.assertIn("no row is marked critical", text)
        self.assertIn("no lang:* tags", text)

    def test_calibration_sample_profile(self):
        p = profile_calibration(CAL)
        self.assertEqual(p["n"], 12)
        self.assertEqual(p["criteria"]["correctness"]["n"], 4)
        self.assertEqual(p["criteria"]["correctness"]["pass_rate"], 0.5)
        text = " ".join(p["warnings"])
        self.assertIn("targets about 30 per criterion", text)
        self.assertIn("one labeler only", text)
        self.assertIn("no note", text)
        self.assertIn("labeled_on", text)

    def test_well_formed_set_has_no_warnings(self):
        p = profile_calibration(good_set())
        self.assertEqual(p["warnings"], [], p["warnings"])
        text, warnings = render_stats(None, p)
        self.assertEqual(warnings, [])
        self.assertIn("None. The dataset matches", text)

    def test_imbalance_split_and_single_class_warnings(self):
        rows = [cal_row(i, "correctness", "pass", "dev") for i in range(1, 31)]
        text = " ".join(profile_calibration(rows)["warnings"])
        self.assertIn("outside 40-60%", text)
        self.assertIn("only one class", text)
        rows = [cal_row(i, "correctness", "pass" if i % 2 else "fail", "dev") for i in range(1, 25)]
        rows += [cal_row(100 + i, "correctness", "pass" if i % 2 else "fail", "test") for i in range(1, 5)]
        self.assertIn("unbalanced split", " ".join(profile_calibration(rows)["warnings"]))

    def test_missing_split_and_duplicates(self):
        rows = good_set()
        rows[0] = dataclasses.replace(rows[0], split="")
        rows.append(dataclasses.replace(rows[5], id="copy"))
        text = " ".join(profile_calibration(rows)["warnings"])
        self.assertIn("no split", text)
        self.assertIn("near-duplicate item pair", text)

    def test_stats_cli(self):
        code, out, _ = run_cli("stats", "--golden", ROOT / "data" / "sample_golden.jsonl",
                               "--calibration", ROOT / "data" / "sample_calibration.jsonl")
        self.assertEqual(code, 0)
        self.assertIn("Dataset profile", out)
        self.assertEqual(run_cli("stats", "--golden", ROOT / "data" / "sample_golden.jsonl", "--strict")[0], 1)
        self.assertEqual(run_cli("stats")[0], 2)
        self.assertEqual(run_cli("stats", "--golden", ROOT / "nope.jsonl")[0], 2)


class BadgeTests(unittest.TestCase):
    def test_colors(self):
        self.assertEqual([kappa_color(k) for k in (None, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.1, -0.2)],
                         ["lightgrey", "brightgreen", "brightgreen", "green", "green", "yellow", "yellow", "red", "red"])

    def test_markdown_shape_and_escaping(self):
        md = badge_markdown(0.714, 60)
        self.assertTrue(md.startswith("![judge kappa](https://img.shields.io/badge/judge_kappa-0.71_(n=60)-green)"))
        self.assertIn("lightgrey", badge_markdown(None, 0))
        self.assertIn("n%2Fa", badge_markdown(None, 0))
        self.assertIn("my--judge", badge_markdown(0.5, 10, label="my-judge"))

    def test_badge_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "cal.json"
            p.write_text(json.dumps({"report": {"pooled": {"kappa": 0.82, "n_parsed": 40}}}), encoding="utf-8")
            code, out, _ = run_cli("badge", "--from-json", p)
            self.assertEqual(code, 0)
            self.assertIn("0.82_(n=40)-brightgreen", out)
            self.assertEqual(run_cli("badge", "--from-json", Path(d) / "missing.json")[0], 2)
            p.write_text("{bad", encoding="utf-8")
            self.assertEqual(run_cli("badge", "--from-json", p)[0], 2)


class ScaffoldTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = Path(self.tmp.name) / "proj"

    def test_scaffold_files_are_valid_and_loadable(self):
        created, skipped = init_project(self.t)
        self.assertEqual(skipped, [])
        self.assertEqual(len(created), 7)
        settings = load_settings(self.t / "configs" / "veridex.toml")
        rubrics = load_rubrics(self.t / "rubrics", settings.rubrics)
        self.assertEqual(set(rubrics), {"correctness", "faithfulness", "refusal_correct"})
        self.assertEqual(len(load_jsonl(self.t / "data" / "golden_v1.example.jsonl", GoldenRow)), 2)
        self.assertEqual(len(load_jsonl(self.t / "data" / "calibration_v1.example.jsonl", CalibrationRow)), 2)

    def test_scaffold_rubrics_match_repo_rubrics(self):
        init_project(self.t)
        for name in ("correctness", "faithfulness", "refusal_correct"):
            mine = load_rubrics(self.t / "rubrics", [name])[name]
            repo = load_rubrics(ROOT / "rubrics", [name])[name]
            self.assertEqual(mine, repo)

    def test_never_overwrites_without_force(self):
        init_project(self.t)
        mark = self.t / "configs" / "veridex.toml"
        mark.write_text("# my edits\n", encoding="utf-8")
        created, skipped = init_project(self.t)
        self.assertEqual(created, [])
        self.assertEqual(len(skipped), 7)
        self.assertEqual(mark.read_text(encoding="utf-8"), "# my edits\n")
        created, _ = init_project(self.t, force=True)
        self.assertNotEqual(mark.read_text(encoding="utf-8"), "# my edits\n")
        self.assertTrue(created)

    def test_init_cli_and_stats_on_scaffold(self):
        code, out, _ = run_cli("init", self.t)
        self.assertEqual(code, 0)
        self.assertIn("created", out)
        self.assertEqual(run_cli("init", self.t)[0], 2)  # everything exists
        self.assertEqual(run_cli("init", self.t, "--force")[0], 0)
        code, _, _ = run_cli("validate", "--golden", self.t / "data" / "golden_v1.example.jsonl",
                             "--calibration", self.t / "data" / "calibration_v1.example.jsonl")
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
