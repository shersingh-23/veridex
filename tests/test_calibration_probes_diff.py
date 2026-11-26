import json
import unittest
from pathlib import Path

from veridex.backends import FunctionBackend, ScriptedBackend, StubBackend
from veridex.backends.stub import parse_user_prompt
from veridex.cache import Cache
from veridex.calibration import CalibrationError, calibrate, judge_calibration, majority
from veridex.config import GateSettings, load_settings
from veridex.dataset import load_jsonl
from veridex.diff import DiffInputError, compare
from veridex.judge import load_rubrics
from veridex.probes import FILLER_BANK, pad_answer, self_consistency, verbosity_probe
from veridex.schema import CalibrationRow

ROOT = Path(__file__).resolve().parents[1]
S = load_settings(ROOT / "configs" / "veridex.stub.toml")
RUB = load_rubrics(ROOT / "rubrics", S.rubrics)
ROWS = load_jsonl(ROOT / "data" / "sample_calibration.jsonl", CalibrationRow)
HUMAN_BY_ANSWER = {r.answer: r.human_verdict for r in ROWS}
GATES = GateSettings(min_n=4, min_slice_n=3)


def verdict_json(v):
    return json.dumps({"verdict": v, "reasoning": "fake"})


def oracle(system, user, temperature, repeat):
    """Perfect judge: knows the human label of every sample answer."""
    return verdict_json(HUMAN_BY_ANSWER[parse_user_prompt(user)["answer"]])


def run_cal(backend, **kw):
    items = judge_calibration(ROWS, RUB, backend, Cache(), **kw)
    return items, calibrate(items, GATES, iterations=300)


class CalibrationTests(unittest.TestCase):
    def test_majority(self):
        self.assertEqual(majority(["pass", "pass", "fail"]), "pass")
        self.assertEqual(majority(["pass", "fail"]), "fail")  # tie -> conservative
        self.assertEqual(majority([None, "pass"]), "pass")
        self.assertIsNone(majority([None, None]))

    def test_perfect_judge_gets_kappa_one_and_passes_gate(self):
        _, rep = run_cal(FunctionBackend(oracle))
        self.assertEqual(rep["pooled"]["kappa"], 1.0)
        self.assertEqual(rep["pooled"]["agreement"], 1.0)
        self.assertEqual(rep["disagreements"], [])
        for name, c in rep["criteria"].items():
            self.assertTrue(c["gate_pass"], (name, c["gate_reasons"]))
        self.assertTrue(rep["overall_gate_pass"])

    def test_always_pass_judge_has_zero_kappa_and_fails_gate(self):
        _, rep = run_cal(FunctionBackend(lambda *a: verdict_json("pass")))
        self.assertAlmostEqual(rep["pooled"]["kappa"], 0.0)
        self.assertFalse(rep["overall_gate_pass"])
        self.assertTrue(any("kappa" in r for c in rep["criteria"].values() for r in c["gate_reasons"]))

    def test_unparseable_judge_fails_gate_with_parse_failure_reason(self):
        _, rep = run_cal(ScriptedBackend(["garbage"]))
        c = rep["criteria"]["correctness"]
        self.assertEqual(c["parse_failure_rate"], 1.0)
        self.assertFalse(c["gate_pass"])
        self.assertIsNone(c["kappa"])
        self.assertIsNone(c["agreement"])

    def test_undefined_kappa_fails_gate(self):
        only_pass = [r for r in ROWS if r.human_verdict == "pass" and r.criterion == "correctness"]
        items = judge_calibration(only_pass, RUB, FunctionBackend(lambda *a: verdict_json("pass")), Cache())
        rep = calibrate(items, GateSettings(min_n=1, min_slice_n=1), iterations=100)
        c = rep["criteria"]["correctness"]
        self.assertIsNone(c["kappa"])
        self.assertFalse(c["gate_pass"])
        self.assertTrue(any("undefined" in r for r in c["gate_reasons"]))

    def test_min_n_gate(self):
        items = judge_calibration(ROWS, RUB, FunctionBackend(oracle), Cache())
        strict = calibrate(items, GateSettings(min_n=50), iterations=100)
        self.assertFalse(strict["overall_gate_pass"])

    def test_stub_on_sample_has_the_known_weakness(self):
        _items, rep = run_cal(StubBackend())
        ids = [d["id"] for d in rep["disagreements"]]
        self.assertEqual(ids, ["c004"])  # unsupported claim without numbers slips past the toy stub
        self.assertEqual(rep["disagreements"][0]["human"], "fail")
        self.assertEqual(rep["disagreements"][0]["judge"], "pass")

    def test_slices_status(self):
        _, rep = run_cal(FunctionBackend(oracle))
        self.assertEqual(rep["slices"]["lang:hinglish"]["status"], "reliable")
        strict = calibrate(judge_calibration(ROWS, RUB, FunctionBackend(oracle), Cache()),
                           GateSettings(min_n=5, min_slice_n=100), iterations=100)
        self.assertEqual(strict["slices"]["lang:hinglish"]["status"], "unproven")

    def test_split_filter_and_errors(self):
        dev = judge_calibration(ROWS, RUB, FunctionBackend(oracle), Cache(), split="dev")
        test = judge_calibration(ROWS, RUB, FunctionBackend(oracle), Cache(), split="test")
        self.assertEqual((len(dev), len(test)), (6, 6))
        with self.assertRaises(CalibrationError):
            judge_calibration(ROWS, RUB, FunctionBackend(oracle), Cache(), split="nope")
        with self.assertRaises(CalibrationError):
            judge_calibration(ROWS, {}, FunctionBackend(oracle), Cache())
        with self.assertRaises(CalibrationError):
            judge_calibration(ROWS, RUB, FunctionBackend(oracle), Cache(), repeats=0)
        with self.assertRaises(CalibrationError):
            calibrate([], GATES)

    def test_repeats_majority_vote(self):
        def flaky(system, user, temperature, repeat):
            return verdict_json("pass" if repeat == 0 else "fail")
        items = judge_calibration(ROWS, RUB, FunctionBackend(flaky), Cache(), repeats=3)
        self.assertTrue(all(x["judge"] == "fail" for x in items))
        self.assertTrue(all(len(x["repeats"]) == 3 for x in items))

    def test_second_calibration_run_is_fully_cached(self):
        c = Cache()
        b = FunctionBackend(oracle)
        judge_calibration(ROWS, RUB, b, c)
        first = b.calls
        judge_calibration(ROWS, RUB, b, c)
        self.assertEqual(b.calls, first)


class ProbeTests(unittest.TestCase):
    def correctness_rows(self):
        return [r for r in ROWS if r.criterion == "correctness"]

    def test_pad_is_deterministic_and_adds_no_facts(self):
        self.assertEqual(pad_answer("x"), pad_answer("x"))
        self.assertTrue(pad_answer("x").startswith("x "))
        self.assertIn(FILLER_BANK[0], pad_answer("x"))

    def test_verbosity_probe_detects_length_biased_judge(self):
        def length_biased(system, user, temperature, repeat):
            return verdict_json("pass" if len(parse_user_prompt(user)["answer"]) > 80 else "fail")
        r = verbosity_probe(self.correctness_rows(), RUB, FunctionBackend(length_biased), Cache())
        self.assertEqual(r["leniency_rate"], 1.0)  # every short failing answer flips to pass

    def test_verbosity_probe_zero_for_length_blind_judge(self):
        r = verbosity_probe(self.correctness_rows(), RUB, StubBackend(), Cache())
        self.assertEqual(r["leniency_rate"], 0.0)
        self.assertEqual(r["harshness_rate"], 0.0)
        self.assertEqual(r["flips"], [])

    def test_self_consistency_detects_flipping_judge(self):
        flip = FunctionBackend(lambda s, u, t, repeat: verdict_json("pass" if repeat % 2 == 0 else "fail"))
        r = self_consistency(ROWS, RUB, flip, Cache(), repeats=3)
        self.assertEqual(r["flip_rate"], 1.0)

    def test_self_consistency_zero_for_stable_judge(self):
        r = self_consistency(ROWS, RUB, StubBackend(), Cache(), repeats=3)
        self.assertEqual(r["flip_rate"], 0.0)
        self.assertEqual(r["n_usable"], len(ROWS))

    def test_self_consistency_needs_two_repeats(self):
        with self.assertRaises(ValueError):
            self_consistency(ROWS, RUB, StubBackend(), Cache(), repeats=1)

    def test_probes_handle_unparseable_judge(self):
        r = verbosity_probe(self.correctness_rows(), RUB, ScriptedBackend(["junk"]), Cache())
        self.assertEqual(r["skipped_parse_failures"], len(self.correctness_rows()))
        sc = self_consistency(ROWS, RUB, ScriptedBackend(["junk"]), Cache(), repeats=2)
        self.assertIsNone(sc["flip_rate"])


def make_run(scores, passes=None, critical=None, tags=None, sha="x"):
    n = len(scores)
    passes = passes or [s >= 0.8 for s in scores]
    critical = critical or [False] * n
    tags = tags or [["t"]] * n
    rows = [{"id": f"r{i}", "score": scores[i], "row_pass": passes[i], "critical": critical[i],
             "tags": tags[i]} for i in range(n)]
    return {"meta": {"dataset_sha256": sha}, "rows": rows,
            "summary": {"pass_rate": sum(passes) / n, "n": n}}


class DiffTests(unittest.TestCase):
    def test_identical_runs_info_exit0(self):
        r = make_run([1.0] * 40)
        d = compare(r, r, iterations=300)
        self.assertEqual((d["severity"], d["exit_code"], d["mean_delta"]), ("info", 0, 0.0))

    def test_clear_drop_is_critical_exit1(self):
        d = compare(make_run([1.0] * 40), make_run([1.0] * 25 + [0.0] * 15), iterations=500)
        self.assertEqual((d["severity"], d["exit_code"]), ("critical", 1))
        self.assertLess(d["ci"][1], 0)
        self.assertEqual(len(d["worst"]), 10)

    def test_noisy_small_drop_is_warn_exit0(self):
        a = make_run([1.0] * 18 + [0.0] * 2)
        b = make_run([1.0] * 17 + [0.0] * 3)  # -0.05 on 20 rows: not significant
        d = compare(a, b, max_drop=0.05, iterations=500)
        self.assertEqual((d["severity"], d["exit_code"]), ("warn", 0))
        self.assertTrue(any("noise" in n for n in d["notes"]))
        self.assertLessEqual(d["ci"][0], 0 <= d["ci"][1])

    def test_critical_row_flip_blocks_even_if_mean_unchanged(self):
        a = make_run([1.0] * 39 + [1.0], critical=[False] * 39 + [True])
        b = make_run([1.0] * 39 + [0.5], passes=[True] * 39 + [False], critical=[False] * 39 + [True])
        d = compare(a, b, max_drop=0.5, iterations=300)
        self.assertEqual((d["severity"], d["exit_code"]), ("critical", 1))
        self.assertEqual(d["critical_flips"], ["r39"])

    def test_improvement_is_info(self):
        d = compare(make_run([0.5] * 30), make_run([1.0] * 30), iterations=300)
        self.assertEqual(d["severity"], "info")
        self.assertGreater(d["mean_delta"], 0)
        self.assertEqual(d["worst"], [])
        self.assertEqual(len(d["best"]), 10)

    def test_mismatched_ids_and_empty_raise(self):
        a = make_run([1.0] * 5)
        b = make_run([1.0] * 6)
        with self.assertRaises(DiffInputError):
            compare(a, b)
        with self.assertRaises(DiffInputError):
            compare({"meta": {}, "rows": [], "summary": {"pass_rate": 0}}, a)

    def test_notes_for_small_n_and_dataset_mismatch(self):
        d = compare(make_run([1.0] * 5, sha="a"), make_run([1.0] * 5, sha="b"), iterations=100)
        self.assertTrue(any("only 5 rows" in n for n in d["notes"]))
        self.assertTrue(any("hashes differ" in n for n in d["notes"]))

    def test_by_tag_deltas(self):
        a = make_run([1.0, 1.0, 1.0, 1.0], tags=[["x"], ["x"], ["y"], ["y"]])
        b = make_run([0.0, 1.0, 1.0, 1.0], tags=[["x"], ["x"], ["y"], ["y"]])
        d = compare(a, b, iterations=100)
        self.assertEqual(d["by_tag"]["x"]["mean_delta"], -0.5)
        self.assertEqual(d["by_tag"]["y"]["mean_delta"], 0.0)


if __name__ == "__main__":
    unittest.main()
