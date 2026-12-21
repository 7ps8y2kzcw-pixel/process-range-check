import json, math, os, subprocess, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from calibration import MAX_SAMPLES_BYTES, main, summarize_samples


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


class CalibrationCli(unittest.TestCase):
    def run_cli(self, samples_text, ceiling="5"):
        with tempfile.TemporaryDirectory() as directory:
            samples_path = os.path.join(directory, "samples.json")
            with open(samples_path, "wb") as samples_file:
                samples_file.write(samples_text if isinstance(samples_text, bytes)
                                   else samples_text.encode("utf-8"))
            return subprocess.run(
                [sys.executable, os.path.join(os.path.dirname(__file__), "..", "calibration.py"),
                 "--samples", samples_path, "--ceiling", ceiling],
                capture_output=True, text=True)

    def test_valid_input_prints_deterministic_json(self):
        process = self.run_cli("[3, 1, 2]")
        self.assertEqual(process.returncode, 0)
        self.assertEqual(process.stderr, "")
        self.assertEqual(json.loads(process.stdout), {
            "count": 3, "min": 1, "median": 2, "p95": 3, "max": 3,
            "headroom": 2, "has_zero": False, "all_zero": False,
        })
        self.assertEqual(process.stdout, self.run_cli("[3, 1, 2]").stdout)

    def test_empty_input_exits_nonzero_with_clear_error(self):
        process = self.run_cli("[]")
        self.assertNotEqual(process.returncode, 0)
        self.assertEqual(process.stdout, "")
        self.assertIn("non-empty list", process.stderr)

    def test_sample_file_encodings(self):
        for encoding, raw in (
                ("bom", b"\xef\xbb\xbf[1, 2]"),
                ("invalid utf-8", b"[1, 2]\xff"),
                ("truncated utf-8", b"[1, 2]\xc3"),
                ("utf-16", "[1, 2]".encode("utf-16")),
                ("utf-32", "[1, 2]".encode("utf-32")),
                ("utf-16 without bom", "[1, 2]".encode("utf-16-le"))):
            with self.subTest(encoding=encoding):
                process = self.run_cli(raw)
                self.assertEqual(process.returncode, 2)
                self.assertEqual(process.stdout, "")
                self.assertIn("error:", process.stderr)
                self.assertNotIn("Traceback", process.stderr)
                if encoding == "bom":
                    self.assertIn("UTF-8 BOM", process.stderr)

    def test_invalid_input_and_ceiling_are_not_coerced(self):
        for samples, ceiling in (("{not json", "5"), ('["1"]', "5"),
                                 ("[1]", '"5"')):
            with self.subTest(samples=samples, ceiling=ceiling):
                process = self.run_cli(samples, ceiling)
                self.assertNotEqual(process.returncode, 0)
                self.assertEqual(process.stdout, "")
                self.assertIn("error:", process.stderr)

    def test_samples_file_size_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            samples_path = os.path.join(directory, "samples.json")
            for size, accepted in ((MAX_SAMPLES_BYTES - 1, True),
                                   (MAX_SAMPLES_BYTES, True),
                                   (MAX_SAMPLES_BYTES + 1, False)):
                with self.subTest(size=size):
                    with open(samples_path, "wb") as samples_file:
                        samples_file.write(b"[1]")
                        remaining = size - 3
                        while remaining:
                            chunk_size = min(65536, remaining)
                            samples_file.write(b" " * chunk_size)
                            remaining -= chunk_size
                    process = subprocess.run(
                        [sys.executable,
                         os.path.join(os.path.dirname(__file__), "..", "calibration.py"),
                         "--samples", samples_path, "--ceiling", "5"],
                        capture_output=True, text=True)
                    if accepted:
                        self.assertEqual(process.returncode, 0)
                        self.assertEqual(json.loads(process.stdout)["count"], 1)
                        self.assertEqual(process.stderr, "")
                    else:
                        self.assertEqual(process.returncode, 2)
                        self.assertEqual(process.stdout, "")
                        self.assertIn(str(MAX_SAMPLES_BYTES), process.stderr)
                        self.assertIn(str(size), process.stderr)
                        self.assertNotIn("Traceback", process.stderr)

    def test_stream_reads_are_capped_at_limit_plus_one(self):
        class TrackingStream(BytesIO):
            def read(self, size=-1):
                self.requested_size = size
                return super().read(size)

        for size, accepted in ((MAX_SAMPLES_BYTES - 1, True),
                               (MAX_SAMPLES_BYTES, True),
                               (MAX_SAMPLES_BYTES + 1, False)):
            with self.subTest(size=size):
                stream = TrackingStream(b"[1]" + b" " * (size - 3))
                stdout, stderr = StringIO(), StringIO()
                with patch("calibration.os.stat",
                           return_value=SimpleNamespace(
                               st_mode=0o010000, st_size=0)), \
                        patch("calibration.open", return_value=stream, create=True), \
                        redirect_stdout(stdout), redirect_stderr(stderr):
                    result = main(["--samples", "stream", "--ceiling", "5"])
                self.assertEqual(stream.requested_size, MAX_SAMPLES_BYTES + 1)
                if accepted:
                    self.assertEqual(result, 0)
                    self.assertEqual(json.loads(stdout.getvalue())["count"], 1)
                    self.assertEqual(stderr.getvalue(), "")
                else:
                    self.assertEqual(result, 2)
                    self.assertEqual(stdout.getvalue(), "")
                    self.assertIn(str(MAX_SAMPLES_BYTES), stderr.getvalue())
                    self.assertIn(str(size), stderr.getvalue())
                    self.assertNotIn("Traceback", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
