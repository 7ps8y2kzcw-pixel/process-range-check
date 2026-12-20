import math, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from calibration import summarize_samples


class CalibrationSummary(unittest.TestCase):
    def test_summary_is_order_independent_and_does_not_mutate_samples(self):
        samples = [4, 0, 2, 1, 3]
        self.assertEqual(summarize_samples(samples, 6), {
            "count": 5, "min": 0, "median": 2, "p95": 4, "max": 4,
            "headroom": 2, "has_zero": True, "all_zero": False,
        })
        self.assertEqual(samples, [4, 0, 2, 1, 3])
        self.assertEqual(summarize_samples(tuple(reversed(samples)), 6),
                         summarize_samples(samples, 6))

    def test_median_p95_and_headroom_boundaries(self):
        result = summarize_samples(list(range(1, 21)), 19)
        self.assertEqual((result["median"], result["p95"], result["headroom"]),
                         (10.5, 19, -1))
        self.assertEqual(summarize_samples([3], 3), {
            "count": 1, "min": 3, "median": 3, "p95": 3, "max": 3,
            "headroom": 0, "has_zero": False, "all_zero": False,
        })

    def test_mixed_integer_float_headroom(self):
        difference = float(int(1e30) - 10 ** 30)
        for sample, ceiling, expected in (
                (1e30, 10 ** 30, -difference),
                (10 ** 30, 1e30, difference),
                (float(2 ** 53), 2 ** 53 + 1, 1.0),
                (2 ** 53 + 1, float(2 ** 53), -1.0),
                (1.5, 2, 0.5),
                (1, 1.5, 0.5)):
            with self.subTest(sample=sample, ceiling=ceiling):
                self.assertEqual(summarize_samples([sample], ceiling)["headroom"],
                                 expected)
        self.assertEqual(math.copysign(1, summarize_samples([0], -0.0)["headroom"]),
                         -1)

    def test_all_zero(self):
        result = summarize_samples([0, 0.0, -0.0], 1)
        self.assertTrue(result["has_zero"])
        self.assertTrue(result["all_zero"])

    def test_empty_and_invalid_samples(self):
        for samples in ([], (), None, "1", {}, [True], [None], ["1"],
                        [math.nan], [math.inf], [-math.inf], [10 ** 400]):
            with self.subTest(samples=samples):
                with self.assertRaises(ValueError):
                    summarize_samples(samples, 1)

    def test_invalid_ceiling(self):
        for ceiling in (None, True, "1", math.nan, math.inf, -math.inf, 10 ** 400):
            with self.subTest(ceiling=ceiling):
                with self.assertRaises(ValueError):
                    summarize_samples([1], ceiling)

    def test_extreme_arithmetic(self):
        self.assertEqual(summarize_samples([1e308, 1e308], 1e308)["median"], 1e308)
        for sample, ceiling in ((-1e308, 1e308),
                                (-1e308, 10 ** 308),
                                (-(10 ** 308), 1e308)):
            with self.subTest(sample=sample, ceiling=ceiling):
                with self.assertRaisesRegex(ValueError, "headroom is not representable"):
                    summarize_samples([sample], ceiling)


if __name__ == "__main__":
    unittest.main()
