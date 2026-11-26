import contextlib
import dataclasses
import io
import json
import tempfile
import unittest
from pathlib import Path

from veridex.backends import FunctionBackend, ScriptedBackend
from veridex.backends.stub import parse_user_prompt
from veridex.cache import Cache
from veridex.calibration import CalibrationError, calibrate, judge_calibration
from veridex.cli import main
from veridex.config import GateSettings, load_settings
from veridex.dataset import load_jsonl
from veridex.judge import load_rubrics
from veridex.labelers import compare_labelers
from veridex.report import leaderboard_rows, render_agreement, render_html_card, render_leaderboard
from veridex.schema import CalibrationRow

ROOT = Path(__file__).resolve().parents[1]
S = load_settings(ROOT / "configs" / "veridex.stub.toml")
RUB = load_rubrics(ROOT / "rubrics", S.rubrics)
ROWS = load_jsonl(ROOT / "data" / "sample_calibration.jsonl", CalibrationRow)
HUMAN = {r.answer: r.human_verdict for r in ROWS}
GATES = GateSettings(min_n=4, min_slice_n=3)


def vj(v):
    return json.dumps({"verdict": v, "reasoning": "x"})


def entry(label, backend):
    items = judge_calibration(ROWS, RUB, backend, Cache())
    return {"label": label, "model": backend.model, "report": calibrate(items, GATES, iterations=200)}


class LabelerTests(unittest.TestCase):
    def flipped(self, rows, ids):
        return [dataclasses.replace(r, human_verdict="fail" if r.human_verdict == "pass" else "pass")
                if r.id in ids else r for r in rows]

    def test_identical_labels_kappa_one(self):
        res = compare_labelers(ROWS, ROWS, iterations=100)
        self.assertEqual(res["overall"]["kappa"], 1.0)
        self.assertEqual(res["disagreements"], [])

    def test_one_flip_lowers_agreement_and_is_listed(self):
        other = self.flipped(ROWS, {"c001"})
        res = compare_labelers(ROWS, other, iterations=100)
        self.assertAlmostEqual(res["overall"]["agreement"], 11 / 12)
        self.assertEqual([d["id"] for d in res["disagreements"]], ["c001"])
        self.assertLess(res["overall"]["kappa"], 1.0)

    def test_partial_overlap_counted(self):
        res = compare_labelers(ROWS, ROWS[:6], iterations=100)
        self.assertEqual(res["overall"]["n"], 6)
        self.assertEqual(res["only_in_a"], 6)

    def test_no_overlap_raises(self):
        other = [dataclasses.replace(r, id="z" + r.id) for r in ROWS]
        with self.assertRaises(CalibrationError):
            compare_labelers(ROWS, other)

    def test_matches_on_id_and_criterion_not_id_alone(self):
        a = [dataclasses.replace(ROWS[0], criterion="correctness"), dataclasses.replace(ROWS[0], criterion="tone")]
        b = [dataclasses.replace(ROWS[0], criterion="correctness")]
        self.assertEqual(compare_labelers(a, b, iterations=50)["overall"]["n"], 1)

    def test_render_and_cli(self):
        res = compare_labelers(ROWS, self.flipped(ROWS, {"c001", "c002"}), iterations=100)
        self.assertIn("Disagreements", render_agreement(res))
        with tempfile.TemporaryDirectory() as d:
            other = Path(d) / "b.jsonl"
            other.write_text("\n".join(json.dumps(dataclasses.asdict(r), ensure_ascii=False)
                                       for r in self.flipped(ROWS, {"c001", "c002", "c003"})), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                ok = main(["agree", "--a", str(ROOT / "data" / "sample_calibration.jsonl"), "--b", str(other)])
                gate = main(["agree", "--a", str(ROOT / "data" / "sample_calibration.jsonl"), "--b", str(other),
                             "--min-kappa", "0.99"])
            self.assertEqual((ok, gate), (0, 1))


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        def oracle(system, user, temperature, repeat):
            return vj(HUMAN[parse_user_prompt(user)["answer"]])
        self.perfect = entry("perfect", FunctionBackend(oracle, model="perfect-m"))
        self.always = entry("always-pass", FunctionBackend(lambda *a: vj("pass"), model="always-m"))
        self.junk = entry("unparseable", ScriptedBackend(["junk"]))

    def test_ranking_perfect_then_always_pass_then_unparseable(self):
        rows = leaderboard_rows([self.junk, self.always, self.perfect])
        self.assertEqual([r["label"] for r in rows], ["perfect", "always-pass", "unparseable"])
        self.assertEqual(rows[0]["pooled"]["kappa"], 1.0)
        self.assertAlmostEqual(rows[1]["pooled"]["kappa"], 0.0)
        self.assertIsNone(rows[2]["pooled"]["kappa"])

    def test_ranks_by_lower_bound_not_point_estimate(self):
        def fake(kappa, lo):
            return {"label": str(kappa), "model": "m", "report": {
                "overall_gate_pass": True,
                "pooled": {"kappa": kappa, "kappa_ci": (lo, 1.0), "n_parsed": 10, "agreement": 0.9,
                           "agreement_ci": (0.5, 1.0), "parse_failure_rate": 0.0}}}
        rows = leaderboard_rows([fake(0.95, 0.10), fake(0.80, 0.60)])
        self.assertEqual([r["label"] for r in rows], ["0.8", "0.95"])  # narrower interval wins

    def test_markdown_table_and_gate_column(self):
        md = render_leaderboard([self.perfect, self.always, self.junk])
        self.assertIn("| 1 | perfect (perfect-m) |", md)
        self.assertIn("LOWER bound", md)
        self.assertNotIn("- -", md)
        self.assertEqual(md.count("| fail |"), 2)

    def test_html_escapes_untrusted_text(self):
        e = entry("<script>alert(1)</script>", FunctionBackend(lambda *a: vj("pass"), model="<b>x</b>"))
        html = render_html_card([e], note="a & b <i>")
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("a &amp; b &lt;i&gt;", html)
        self.assertIn("prefers-color-scheme", html)
        self.assertNotIn("<script", html.replace("&lt;script", ""))

    def test_html_is_deterministic(self):
        self.assertEqual(render_html_card([self.perfect]), render_html_card([self.perfect]))


if __name__ == "__main__":
    unittest.main()
