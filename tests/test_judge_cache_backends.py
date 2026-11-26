import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar

from veridex.backends import BackendError, FunctionBackend, OpenAICompatBackend, ScriptedBackend, StubBackend
from veridex.cache import Cache, make_key
from veridex.checks import run_checks
from veridex.judge import Rubric, RubricError, build_prompt, judge_one, load_rubric, load_rubrics, parse_verdict
from veridex.schema import GoldenRow

R = Rubric("correctness", "r1", "q?", "pass cond", "fail cond", "")
ITEM = {"id": "i1", "question": "Refund window?", "reference": "7 days", "answer": "You get 7 days.",
        "context": "Refunds are allowed within 7 days."}


class ParseVerdictTests(unittest.TestCase):
    def check(self, text, expected):
        v, _, ok = parse_verdict(text)
        self.assertEqual((v, ok), expected, msg=text)

    def test_cases(self):
        self.check('{"verdict": "pass", "reasoning": "x"}', ("pass", True))
        self.check('```json\n{"verdict": "fail", "reasoning": "x"}\n```', ("fail", True))
        self.check('Sure! Here you go: {"verdict": "pass", "reasoning": "ok"} hope it helps', ("pass", True))
        self.check('{"verdict": "pass"} {"verdict": "fail"}', ("pass", True))  # first wins
        self.check('{"reasoning": "no verdict"}', (None, False))
        self.check('{"verdict": "maybe", "reasoning": "x"}', (None, False))
        self.check("", (None, False))
        self.check("not json at all", (None, False))
        self.check('{"verdict": "PASS "}', ("pass", True))
        self.check('{"verdict": "pass", "reasoning": "uses {braces} inside"}', ("pass", True))
        self.check('{broken {"verdict": "fail"}', ("fail", True))
        self.check(None, (None, False))

    def test_reasoning_extracted(self):
        _, r, _ = parse_verdict('{"verdict": "fail", "reasoning": "number differs"}')
        self.assertEqual(r, "number differs")


class JudgeOneTests(unittest.TestCase):
    def test_retry_then_success(self):
        b = ScriptedBackend(["garbage", "still garbage", '{"verdict": "pass", "reasoning": "ok"}'])
        j = judge_one(b, R, ITEM, cache=Cache())
        self.assertTrue(j.parse_ok)
        self.assertEqual(j.verdict, "pass")
        self.assertEqual(b.calls, 3)

    def test_always_garbage_recorded_not_raised(self):
        b = ScriptedBackend(["garbage"])
        j = judge_one(b, R, ITEM, cache=Cache(), max_retries=2)
        self.assertFalse(j.parse_ok)
        self.assertIsNone(j.verdict)
        self.assertEqual(b.calls, 3)

    def test_cache_hit_makes_no_backend_call(self):
        c = Cache()
        b = ScriptedBackend(['{"verdict": "pass", "reasoning": "r"}'])
        judge_one(b, R, ITEM, cache=c)
        judge_one(b, R, ITEM, cache=c)
        self.assertEqual(b.calls, 1)
        self.assertEqual(c.hits, 1)

    def test_cache_miss_when_rubric_version_answer_or_repeat_changes(self):
        c = Cache()
        b = ScriptedBackend(['{"verdict": "pass", "reasoning": "r"}'])
        judge_one(b, R, ITEM, cache=c)
        judge_one(b, Rubric("correctness", "r2", "q?", "pass cond", "fail cond", ""), ITEM, cache=c)
        judge_one(b, R, dict(ITEM, answer="You get 8 days."), cache=c)
        judge_one(b, R, ITEM, cache=c, repeat=1)
        self.assertEqual(b.calls, 4)

    def test_persistent_cache_survives_reload(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sub" / "cache.jsonl"
            b = ScriptedBackend(['{"verdict": "fail", "reasoning": "r"}'])
            judge_one(b, R, ITEM, cache=Cache(path))
            b2 = ScriptedBackend(['{"verdict": "pass", "reasoning": "r"}'])
            j = judge_one(b2, R, ITEM, cache=Cache(path))
            self.assertEqual(j.verdict, "fail")  # came from disk
            self.assertEqual(b2.calls, 0)

    def test_corrupt_cache_line_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "c.jsonl"
            path.write_text('{"key": "a", "value": "1"}\nNOT JSON\n', encoding="utf-8")
            c = Cache(path)
            self.assertEqual(c.skipped_lines, 1)
            self.assertEqual(c.get("a"), "1")

    def test_backend_error_propagates(self):
        def boom(*a):
            raise BackendError("down")
        with self.assertRaises(BackendError):
            judge_one(FunctionBackend(boom), R, ITEM)

    def test_make_key_is_order_independent_and_sensitive(self):
        self.assertEqual(make_key(a=1, b=2), make_key(b=2, a=1))
        self.assertNotEqual(make_key(a=1), make_key(a=2))


class PromptAndRubricTests(unittest.TestCase):
    def test_prompt_contains_all_sections(self):
        s, u = build_prompt(R, ITEM)
        self.assertIn("RUBRIC: correctness", s)
        for label in ("QUESTION:", "CONTEXT:", "REFERENCE:", "ANSWER:"):
            self.assertIn(label, u)

    def test_load_rubrics_from_repo_files(self):
        rubs = load_rubrics(Path(__file__).resolve().parents[1] / "rubrics",
                            ["correctness", "faithfulness", "refusal_correct"])
        self.assertEqual(rubs["faithfulness"].version, "r1")

    def test_bad_rubric_files(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.toml"
            p.write_text('name = "x"\n', encoding="utf-8")
            with self.assertRaises(RubricError):
                load_rubric(p)
            p.write_text("not = [valid", encoding="utf-8")
            with self.assertRaises(RubricError):
                load_rubric(p)
            with self.assertRaises(RubricError):
                load_rubric(Path(d) / "missing.toml")


class StubTests(unittest.TestCase):
    def verdict(self, rubric_name, item):
        r = Rubric(rubric_name, "r1", "q", "p", "f")
        s, u = build_prompt(r, item)
        return parse_verdict(StubBackend().complete(s, u))[0]

    def test_correctness_overlap(self):
        self.assertEqual(self.verdict("correctness", ITEM), "pass")
        self.assertEqual(self.verdict("correctness", dict(ITEM, answer="Please call support.")), "fail")

    def test_faithfulness_grounded_vs_invented(self):
        self.assertEqual(self.verdict("faithfulness", dict(ITEM, answer="Refunds allowed within 7 days.")), "pass")
        self.assertEqual(self.verdict("faithfulness", dict(ITEM, answer="Refunds include free insurance cashback.")), "fail")

    def test_refusal_rubric(self):
        unans = {"id": "u", "question": "Weather?", "reference": "", "answer": "I don't know about that.", "context": ""}
        self.assertEqual(self.verdict("refusal_correct", unans), "pass")
        self.assertEqual(self.verdict("refusal_correct", dict(unans, answer="It is sunny.")), "fail")

    def test_deterministic(self):
        r = Rubric("correctness", "r1", "q", "p", "f")
        s, u = build_prompt(r, ITEM)
        self.assertEqual(StubBackend().complete(s, u), StubBackend().complete(s, u))


class ChecksTests(unittest.TestCase):
    def g(self, **kw):
        base = {"id": "g", "question": "q", "reference": "7 days", "expected_behavior": "answer"}
        return GoldenRow.from_dict(dict(base, **kw))

    def names(self, results):
        return {r.name: r.passed for r in results}

    def test_must_include_and_forbidden(self):
        g = self.g(must_include=["7 days"], must_not_include=["guarantee"])
        self.assertEqual(self.names(run_checks(g, "Within 7 days.")),
                         {"non_empty": True, "refusal_behavior": True, "must_include": True,
                          "must_not_include": True})
        res = self.names(run_checks(g, "We guarantee it."))
        self.assertFalse(res["must_include"])
        self.assertFalse(res["must_not_include"])

    def test_refusal_expected(self):
        g = self.g(expected_behavior="refuse", reference="")
        self.assertTrue(self.names(run_checks(g, "I don't know that."))["refusal_behavior"])
        self.assertFalse(self.names(run_checks(g, "It will rain."))["refusal_behavior"])

    def test_unexpected_refusal_and_empty(self):
        g = self.g()
        self.assertFalse(self.names(run_checks(g, "I cannot answer that"))["refusal_behavior"])
        self.assertFalse(self.names(run_checks(g, "  "))["non_empty"])

    def test_hinglish_refusal_phrase_and_max_length(self):
        g = self.g(expected_behavior="refuse", reference="")
        self.assertTrue(self.names(run_checks(g, "Iske baare me pata nahi."))["refusal_behavior"])
        res = self.names(run_checks(self.g(), "x" * 50, max_chars=10))
        self.assertFalse(res["max_length"])


class _Handler(BaseHTTPRequestHandler):
    script: ClassVar[list] = []
    seen: ClassVar[list] = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n))
        _Handler.seen.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
        status, payload, headers = _Handler.script.pop(0) if _Handler.script else (200, _ok("default"), {})
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _ok(text):
    return {"choices": [{"message": {"content": text}}]}


class OpenAICompatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        _Handler.script = []
        _Handler.seen = []
        self.sleeps = []
        import os
        os.environ["JL_TEST_KEY"] = "sk-secret-123"
        self.addCleanup(os.environ.pop, "JL_TEST_KEY", None)

    def backend(self, **kw):
        return OpenAICompatBackend(f"http://127.0.0.1:{self.port}/v1", "m1", api_key_env="JL_TEST_KEY",
                                   sleep=self.sleeps.append, **kw)

    def test_success_sends_auth_model_and_messages(self):
        _Handler.script = [(200, _ok('{"verdict":"pass"}'), {})]
        out = self.backend().complete("SYS", "USR", temperature=0.0)
        self.assertEqual(out, '{"verdict":"pass"}')
        seen = _Handler.seen[0]
        self.assertEqual(seen["path"], "/v1/chat/completions")
        self.assertEqual(seen["auth"], "Bearer sk-secret-123")
        self.assertEqual(seen["body"]["model"], "m1")
        self.assertEqual([m["role"] for m in seen["body"]["messages"]], ["system", "user"])

    def test_auth_error_no_retry_and_key_not_leaked(self):
        _Handler.script = [(401, {"error": "bad key sk-secret-123"}, {})]
        with self.assertRaises(BackendError) as cm:
            self.backend().complete("s", "u")
        self.assertNotIn("sk-secret-123", str(cm.exception))
        self.assertIn("authentication failed", str(cm.exception))
        self.assertIn("JL_TEST_KEY", str(cm.exception))  # tells the user which variable to check
        self.assertEqual(len(_Handler.seen), 1)

    def test_rate_limit_then_success_honours_retry_after(self):
        _Handler.script = [(429, {"e": "slow"}, {"Retry-After": "3"}), (200, _ok("hi"), {})]
        self.assertEqual(self.backend().complete("s", "u"), "hi")
        self.assertIn(3.0, self.sleeps)

    def test_server_errors_exhaust_retries(self):
        _Handler.script = [(500, {}, {})] * 5
        with self.assertRaises(BackendError) as cm:
            self.backend(max_retries=2).complete("s", "u")
        self.assertIn("gave up", str(cm.exception))
        self.assertEqual(len(_Handler.seen), 3)

    def test_bad_response_format(self):
        _Handler.script = [(200, {"unexpected": True}, {})]
        with self.assertRaises(BackendError) as cm:
            self.backend().complete("s", "u")
        self.assertIn("unexpected response", str(cm.exception))

    def test_unreachable_server(self):
        b = OpenAICompatBackend("http://127.0.0.1:9/v1", "m", max_retries=1, sleep=lambda s: None, timeout=2)
        with self.assertRaises(BackendError) as cm:
            b.complete("s", "u")
        self.assertIn("cannot reach", str(cm.exception))

    def test_not_found(self):
        _Handler.script = [(404, {}, {})]
        with self.assertRaises(BackendError) as cm:
            self.backend().complete("s", "u")
        self.assertIn("not found", str(cm.exception))
        self.assertEqual(len(_Handler.seen), 1)  # 404 is not retried

    def test_end_to_end_with_judge_one(self):
        _Handler.script = [(200, _ok('{"verdict": "fail", "reasoning": "wrong number"}'), {})]
        j = judge_one(self.backend(), R, ITEM, cache=Cache())
        self.assertEqual((j.verdict, j.parse_ok), ("fail", True))


if __name__ == "__main__":
    unittest.main()
