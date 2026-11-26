import unittest

from veridex.metrics import (
    agreement,
    bootstrap_kappa_ci,
    bootstrap_mean_diff,
    cohen_kappa,
    confusion_matrix,
    group_by,
    wilson_interval,
)


def vec1():
    # both pass 20, judge pass/human fail 5, judge fail/human pass 10, both fail 15
    j = ["pass"] * 20 + ["pass"] * 5 + ["fail"] * 10 + ["fail"] * 15
    h = ["pass"] * 20 + ["fail"] * 5 + ["pass"] * 10 + ["fail"] * 15
    return j, h


class MetricsTests(unittest.TestCase):
    def test_agreement(self):
        j, h = vec1()
        self.assertAlmostEqual(agreement(j, h), 0.70)

    def test_kappa_vector1(self):
        j, h = vec1()
        self.assertAlmostEqual(cohen_kappa(j, h), 0.40, places=9)

    def test_kappa_undefined_when_one_class(self):
        self.assertIsNone(cohen_kappa(["pass"] * 10, ["pass"] * 10))

    def test_kappa_perfect_and_opposite(self):
        self.assertAlmostEqual(cohen_kappa(["pass", "fail"] * 5, ["pass", "fail"] * 5), 1.0)
        self.assertAlmostEqual(cohen_kappa(["pass", "fail"] * 5, ["fail", "pass"] * 5), -1.0)

    def test_always_pass_judge_has_zero_kappa_on_mixed_labels(self):
        human = ["pass", "fail"] * 10
        self.assertAlmostEqual(cohen_kappa(["pass"] * 20, human), 0.0)

    def test_kappa_matches_sklearn_if_available(self):
        try:
            from sklearn.metrics import cohen_kappa_score
        except ImportError:
            self.skipTest("scikit-learn not installed")
        import random
        rng = random.Random(1)
        for _ in range(5):
            j = [rng.choice(["pass", "fail"]) for _ in range(60)]
            h = [rng.choice(["pass", "fail"]) for _ in range(60)]
            self.assertAlmostEqual(cohen_kappa(j, h), cohen_kappa_score(j, h), places=9)

    def test_wilson_vector2(self):
        lo, hi = wilson_interval(35, 50)
        self.assertAlmostEqual(lo, 0.563, delta=0.002)
        self.assertAlmostEqual(hi, 0.809, delta=0.002)

    def test_wilson_edges(self):
        lo, hi = wilson_interval(0, 10)
        self.assertAlmostEqual(lo, 0.0, places=9)
        self.assertTrue(0 < hi < 0.4)
        lo, hi = wilson_interval(10, 10)
        self.assertAlmostEqual(hi, 1.0, places=9)
        with self.assertRaises(ValueError):
            wilson_interval(0, 0)

    def test_bootstrap_detects_real_drop(self):
        a = [1.0] * 40 + [0.0] * 10
        b = [1.0] * 25 + [0.0] * 25
        mean, _lo, hi = bootstrap_mean_diff(a, b)
        self.assertAlmostEqual(mean, -0.30)
        self.assertLess(hi, 0)

    def test_bootstrap_noise_includes_zero(self):
        a = [1.0, 0.0] * 10
        b = [1.0, 0.0] * 9 + [0.0, 1.0]
        _mean, lo, hi = bootstrap_mean_diff(a, b)
        self.assertTrue(lo <= 0 <= hi)

    def test_bootstrap_reproducible(self):
        a = [0.5] * 10
        b = [0.4, 0.6] * 5
        self.assertEqual(bootstrap_mean_diff(a, b, seed=7), bootstrap_mean_diff(a, b, seed=7))

    def test_bootstrap_seed_controls_result_exactly(self):
        a = [i / 37 for i in range(37)]
        b = [x * 0.9 + (0.01 if i % 3 else -0.02) for i, x in enumerate(a)]
        first = bootstrap_mean_diff(a, b, iterations=500, seed=7)
        self.assertEqual(first, bootstrap_mean_diff(a, b, iterations=500, seed=7))
        self.assertNotEqual(first[1:], bootstrap_mean_diff(a, b, iterations=500, seed=8)[1:])

    def test_kappa_ci_seed_controls_result_exactly(self):
        import random
        rng = random.Random(3)
        j = [rng.choice(["pass", "fail"]) for _ in range(60)]
        h = [x if rng.random() < 0.8 else rng.choice(["pass", "fail"]) for x in j]
        first = bootstrap_kappa_ci(j, h, iterations=400, seed=5)
        self.assertEqual(first, bootstrap_kappa_ci(j, h, iterations=400, seed=5))
        self.assertNotEqual(first, bootstrap_kappa_ci(j, h, iterations=400, seed=6))

    def test_kappa_ci_brackets_point_estimate(self):
        j, h = vec1()
        lo, hi = bootstrap_kappa_ci(j, h, iterations=500)
        k = cohen_kappa(j, h)
        self.assertTrue(lo <= k <= hi)
        self.assertLess(lo, hi)

    def test_kappa_ci_none_when_undefined(self):
        self.assertEqual(bootstrap_kappa_ci(["pass"] * 10, ["pass"] * 10, iterations=100), (None, None))

    def test_confusion_matrix(self):
        j, h = vec1()
        m = confusion_matrix(j, h)
        self.assertEqual(m["pass"]["pass"], 20)
        self.assertEqual(m["fail"]["pass"], 5)   # human fail, judge pass
        self.assertEqual(m["pass"]["fail"], 10)  # human pass, judge fail
        self.assertEqual(m["fail"]["fail"], 15)

    def test_group_by_multi_key(self):
        items = [{"t": ["a", "b"]}, {"t": ["a"]}, {"t": []}]
        g = group_by(items, lambda x: x["t"])
        self.assertEqual(len(g["a"]), 2)
        self.assertEqual(len(g["b"]), 1)

    def test_errors(self):
        with self.assertRaises(ValueError):
            agreement([], [])
        with self.assertRaises(ValueError):
            cohen_kappa(["a"], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
