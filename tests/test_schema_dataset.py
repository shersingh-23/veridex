import json
import tempfile
import unittest
from pathlib import Path

from veridex.dataset import DatasetError, join_outputs, load_jsonl
from veridex.schema import CalibrationRow, GoldenRow, OutputRow


def write(tmp, name, lines):
    p = Path(tmp) / name
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


G1 = {"id": "g1", "question": "Refund window?", "reference": "7 days", "expected_behavior": "answer",
      "tags": ["lang:en"]}
G2 = {"id": "g2", "question": "Kya refund milega?", "reference": "Haan, 7 din me",
      "expected_behavior": "answer", "tags": ["lang:hinglish"]}


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_valid_file_with_hinglish_roundtrip(self):
        p = write(self.tmp.name, "g.jsonl", [json.dumps(G1), json.dumps(G2, ensure_ascii=False)])
        rows = load_jsonl(p, GoldenRow)
        self.assertEqual([r.id for r in rows], ["g1", "g2"])
        self.assertEqual(rows[1].tags, ["lang:hinglish"])

    def test_utf8_devanagari_roundtrip(self):
        d = dict(G1, id="g3", question="रिफंड कितने दिन में मिलेगा?")
        p = write(self.tmp.name, "g.jsonl", [json.dumps(d, ensure_ascii=False)])
        self.assertEqual(load_jsonl(p, GoldenRow)[0].question, "रिफंड कितने दिन में मिलेगा?")

    def test_reports_all_errors_in_one_pass(self):
        lines = [
            json.dumps(G1),
            "{not json",
            json.dumps({"id": "x", "question": "q", "expected_behavior": "maybe"}),
            json.dumps(dict(G1)),  # duplicate id g1
            json.dumps({"id": "y", "question": "q", "expected_behavior": "answer"}),  # no reference
            "[1,2]",
        ]
        p = write(self.tmp.name, "g.jsonl", lines)
        with self.assertRaises(DatasetError) as cm:
            load_jsonl(p, GoldenRow)
        errs = cm.exception.errors
        self.assertEqual(len(errs), 5)
        self.assertEqual([e.line for e in errs], [2, 3, 4, 5, 6])
        self.assertIn("malformed JSON", errs[0].reason)
        self.assertEqual(errs[1].field, "expected_behavior")
        self.assertIn("duplicate", errs[2].reason)
        self.assertEqual(errs[3].field, "reference")

    def test_unknown_field_rejected(self):
        p = write(self.tmp.name, "g.jsonl", [json.dumps(dict(G1, extra=1))])
        with self.assertRaises(DatasetError) as cm:
            load_jsonl(p, GoldenRow)
        self.assertEqual(cm.exception.errors[0].field, "extra")

    def test_empty_and_missing_files(self):
        p = write(self.tmp.name, "e.jsonl", [""])
        with self.assertRaises(DatasetError):
            load_jsonl(p, GoldenRow)
        with self.assertRaises(DatasetError) as cm:
            load_jsonl(Path(self.tmp.name) / "nope.jsonl", GoldenRow)
        self.assertIn("not found", cm.exception.errors[0].reason)

    def test_refuse_rows_need_no_reference(self):
        d = {"id": "r1", "question": "Who won the cricket match?", "expected_behavior": "refuse"}
        p = write(self.tmp.name, "g.jsonl", [json.dumps(d)])
        self.assertEqual(load_jsonl(p, GoldenRow)[0].expected_behavior, "refuse")

    def test_calibration_same_id_different_criteria_allowed(self):
        base = {"id": "c1", "question": "q", "answer": "a", "human_verdict": "pass"}
        lines = [json.dumps(dict(base, criterion="correctness")),
                 json.dumps(dict(base, criterion="faithfulness"))]
        p = write(self.tmp.name, "c.jsonl", lines)
        self.assertEqual(len(load_jsonl(p, CalibrationRow)), 2)

    def test_calibration_duplicate_same_criterion_rejected(self):
        base = {"id": "c1", "question": "q", "answer": "a", "human_verdict": "pass",
                "criterion": "correctness"}
        p = write(self.tmp.name, "c.jsonl", [json.dumps(base), json.dumps(base)])
        with self.assertRaises(DatasetError):
            load_jsonl(p, CalibrationRow)

    def test_bad_human_verdict_and_split(self):
        base = {"id": "c1", "question": "q", "answer": "a", "criterion": "x"}
        p = write(self.tmp.name, "c.jsonl", [
            json.dumps(dict(base, human_verdict="maybe")),
            json.dumps(dict(base, id="c2", human_verdict="pass", split="validation")),
        ])
        with self.assertRaises(DatasetError) as cm:
            load_jsonl(p, CalibrationRow)
        self.assertEqual([e.field for e in cm.exception.errors], ["human_verdict", "split"])

    def test_output_row_allows_empty_answer_but_not_missing(self):
        p = write(self.tmp.name, "o.jsonl", [json.dumps({"id": "g1", "answer": ""})])
        self.assertEqual(load_jsonl(p, OutputRow)[0].answer, "")
        p2 = write(self.tmp.name, "o2.jsonl", [json.dumps({"id": "g1"})])
        with self.assertRaises(DatasetError):
            load_jsonl(p2, OutputRow)

    def test_join_reports_missing_and_extra(self):
        g = [GoldenRow.from_dict(G1), GoldenRow.from_dict(G2)]
        o = [OutputRow("g1", "a"), OutputRow("zzz", "b")]
        with self.assertRaises(DatasetError) as cm:
            join_outputs(g, o)
        reasons = " ".join(e.reason for e in cm.exception.errors)
        self.assertIn("missing output for golden id 'g2'", reasons)
        self.assertIn("'zzz' not in golden set", reasons)

    def test_join_ok(self):
        g = [GoldenRow.from_dict(G1)]
        pairs = join_outputs(g, [OutputRow("g1", "7 din")])
        self.assertEqual(pairs[0][1].answer, "7 din")


if __name__ == "__main__":
    unittest.main()
