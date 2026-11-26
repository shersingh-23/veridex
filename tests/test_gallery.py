import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from veridex.cli import main
from veridex.report import render_gallery

ROOT = Path(__file__).resolve().parents[1]


def item(i, human, judge, **kw):
    base = {"id": i, "criterion": "correctness", "human": human, "judge": judge, "note": "n", "tags": ["lang:en"],
            "reasoning": "because", "question": "Q?", "answer": "line one\nline two"}
    base.update(kw)
    return base


class GalleryTests(unittest.TestCase):
    def test_orders_false_pass_first_and_limits(self):
        items = [item("a", "pass", "fail"), item("b", "fail", "pass"), item("c", "pass", None), item("d", "pass", "pass")]
        md = render_gallery(items, top=2)
        self.assertIn("3 disagreement(s) out of 4 items; showing 2", md)
        self.assertLess(md.index("FALSE PASS"), md.index("FALSE FAIL"))
        self.assertNotIn("UNPARSED", md)  # cut by top=2
        self.assertNotIn("`d`", md)       # agreeing item never shown

    def test_unparsed_labelled_and_multiline_quoted(self):
        md = render_gallery([item("c", "pass", None)])
        self.assertIn("UNPARSED", md)
        self.assertIn("> line one\n> line two", md)

    def test_no_disagreements(self):
        self.assertIn("agreed with the human on every item", render_gallery([item("d", "pass", "pass")]))

    def test_cli_pipeline_from_calibrate_json(self):
        cwd = os.getcwd()
        os.chdir(ROOT)
        self.addCleanup(os.chdir, cwd)
        with tempfile.TemporaryDirectory() as d:
            cal = Path(d) / "cal.json"
            sink = io.StringIO()
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                main(["calibrate", "--calibration", "data/sample_calibration.jsonl", "--config", "configs/veridex.stub.toml",
                      "--cache", str(Path(d) / "c.jsonl"), "--json-out", str(cal), "--no-gate"])
                code = main(["gallery", "--from-json", str(cal), "--out", str(Path(d) / "g.md")])
                bad = main(["gallery", "--from-json", str(Path(d) / "nope.json")])
            self.assertEqual((code, bad), (0, 2))
            md = (Path(d) / "g.md").read_text(encoding="utf-8")
            self.assertIn("FALSE PASS", md)   # the known stub miss: sample row c004
            self.assertIn("`c004`", md)


if __name__ == "__main__":
    unittest.main()
