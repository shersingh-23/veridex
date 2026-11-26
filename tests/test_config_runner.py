import json
import tempfile
import unittest
from pathlib import Path

from veridex.backends import ScriptedBackend, StubBackend
from veridex.cache import Cache
from veridex.config import ConfigError, build_backend, load_settings, settings_from_dict
from veridex.dataset import join_outputs, load_jsonl
from veridex.judge import load_rubrics
from veridex.runner import RunFileError, applicable, load_run, run, weighted_score, write_run
from veridex.schema import GoldenRow, OutputRow

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def pairs(outputs="sample_outputs_a.jsonl"):
    g = load_jsonl(DATA / "sample_golden.jsonl", GoldenRow)
    o = load_jsonl(DATA / outputs, OutputRow)
    return join_outputs(g, o)


def do_run(outputs="sample_outputs_a.jsonl", backend=None, cache=None, settings=None):
    s = settings or load_settings(ROOT / "configs" / "veridex.stub.toml")
    rub = load_rubrics(ROOT / "rubrics", s.rubrics)
    return run(pairs(outputs), rub, backend or StubBackend(), cache or Cache(), s,
               dataset_path=DATA / "sample_golden.jsonl", outputs_path=DATA / outputs,
               config_path=ROOT / "configs" / "veridex.stub.toml")


class ConfigTests(unittest.TestCase):
    def test_defaults_and_example_files_load(self):
        self.assertEqual(load_settings().rubrics, ["correctness", "faithfulness", "refusal_correct"])
        s = load_settings(ROOT / "configs" / "veridex.example.toml")
        self.assertEqual(s.backend.kind, "stub")
        self.assertEqual(s.gates.min_kappa, 0.6)

    def test_unknown_keys_rejected(self):
        with self.assertRaises(ConfigError):
            settings_from_dict({"gatess": {}})
        with self.assertRaises(ConfigError):
            settings_from_dict({"gates": {"min_kapa": 0.5}})
        with self.assertRaises(ConfigError):
            settings_from_dict({"backend": {"kindd": "stub"}})

    def test_type_errors(self):
        with self.assertRaises(ConfigError):
            settings_from_dict({"gates": {"min_n": "thirty"}})
        with self.assertRaises(ConfigError):
            settings_from_dict({"gates": {"min_n": True}})
        with self.assertRaises(ConfigError):
            settings_from_dict({"row_pass_threshold": 0})
        with self.assertRaises(ConfigError):
            settings_from_dict({"rubrics": []})
        with self.assertRaises(ConfigError):
            settings_from_dict({"weights": {"a": -1}})

    def test_int_accepted_for_float(self):
        self.assertEqual(settings_from_dict({"gates": {"min_kappa": 1}}).gates.min_kappa, 1.0)

    def test_openai_compat_needs_model(self):
        with self.assertRaises(ConfigError):
            settings_from_dict({"backend": {"kind": "openai_compat"}})
        s = settings_from_dict({"backend": {"kind": "openai_compat", "model": "m", "base_url": "http://x/v1"}})
        self.assertEqual(build_backend(s).model, "m")

    def test_missing_and_invalid_file(self):
        with self.assertRaises(ConfigError):
            load_settings("nope.toml")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.toml"
            p.write_text("x = [", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_settings(p)

    def test_unknown_rubric_gets_default_weight(self):
        s = settings_from_dict({"rubrics": ["tone"], "weights": {}})
        self.assertEqual(s.weights["tone"], 1.0)


class RunnerTests(unittest.TestCase):
    def test_applicable_rules(self):
        g = {r.id: r for r in load_jsonl(DATA / "sample_golden.jsonl", GoldenRow)}
        self.assertTrue(applicable("correctness", g["g001"]))
        self.assertFalse(applicable("correctness", g["g006"]))
        self.assertFalse(applicable("faithfulness", g["g006"]))
        self.assertTrue(applicable("refusal_correct", g["g006"]))

    def test_weighted_score_renormalises_and_counts_unparsed_as_fail(self):
        w = {"a": 0.5, "b": 0.5}
        self.assertEqual(weighted_score({"a": "pass", "b": "fail"}, w), 0.5)
        self.assertEqual(weighted_score({"a": "pass"}, w), 1.0)
        self.assertEqual(weighted_score({"a": "pass", "b": None}, w), 0.5)
        self.assertIsNone(weighted_score({}, w))

    def test_good_run_scores_high_and_bad_run_scores_lower(self):
        a, b = do_run("sample_outputs_a.jsonl"), do_run("sample_outputs_b.jsonl")
        self.assertEqual(a["summary"]["n"], 10)
        self.assertEqual(a["summary"]["pass_rate"], 1.0)
        self.assertEqual(a["summary"]["mean_score"], 1.0)
        self.assertLess(b["summary"]["mean_score"], a["summary"]["mean_score"])
        rows_b = {r["id"]: r for r in b["rows"]}
        for gid in ("g001", "g003", "g006", "g008"):
            self.assertFalse(rows_b[gid]["row_pass"], gid)
        self.assertTrue(rows_b["g002"]["row_pass"])
        self.assertEqual(b["summary"]["critical_failures"], 1)  # g008 is critical
        self.assertFalse(rows_b["g008"]["checks_ok"])  # must_not_include 'unlimited'

    def test_rubrics_applied_per_row_type(self):
        a = do_run()
        rows = {r["id"]: r for r in a["rows"]}
        self.assertEqual({j["criterion"] for j in rows["g006"]["judgements"]}, {"refusal_correct"})
        self.assertEqual({j["criterion"] for j in rows["g001"]["judgements"]},
                         {"correctness", "faithfulness", "refusal_correct"})

    def test_meta_fields(self):
        m = do_run()["meta"]
        self.assertEqual(len(m["dataset_sha256"]), 64)
        self.assertEqual(m["backend"], "stub")
        self.assertEqual(m["rubric_versions"]["correctness"], "r1")
        self.assertIn("created", m)

    def test_deterministic_rows_and_summary(self):
        x, y = do_run(), do_run()
        self.assertEqual(x["rows"], y["rows"])
        self.assertEqual(x["summary"], y["summary"])

    def test_second_run_uses_cache_only(self):
        c = Cache()
        do_run(cache=c)
        misses = c.misses
        do_run(cache=c)
        self.assertEqual(c.misses, misses)  # no new misses => no new backend calls

    def test_parse_failures_counted_and_scored_as_fail(self):
        s = load_settings(ROOT / "configs" / "veridex.stub.toml")
        r = do_run(backend=ScriptedBackend(["not json"]), settings=s)
        self.assertGreater(r["summary"]["parse_failures"], 0)
        self.assertEqual(r["summary"]["mean_score"], 0.0)
        self.assertEqual(r["summary"]["pass_rate"], 0.0)

    def test_tag_breakdown_includes_hinglish(self):
        s = do_run("sample_outputs_b.jsonl")["summary"]["by_tag"]
        self.assertEqual(s["lang:hinglish"]["n"], 3)
        self.assertLess(s["lang:hinglish"]["pass_rate"], 1.0)

    def test_write_and_load_roundtrip_with_unicode(self):
        r = do_run()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x" / "run.json"
            write_run(p, r)
            self.assertEqual(load_run(p)["rows"], r["rows"])

    def test_load_run_errors(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            p.write_text("{oops", encoding="utf-8")
            with self.assertRaises(RunFileError):
                load_run(p)
            p.write_text(json.dumps({"rows": []}), encoding="utf-8")
            with self.assertRaises(RunFileError):
                load_run(p)
            with self.assertRaises(RunFileError):
                load_run(Path(d) / "missing.json")


if __name__ == "__main__":
    unittest.main()
