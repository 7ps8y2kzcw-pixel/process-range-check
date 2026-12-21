import copy
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from validate import (
    CHANNELS,
    InvalidInput,
    _load_json,
    parse_previous_file,
    validate,
    validate_config,
    validate_metrics,
)


SEED = 20261221
ROOT = Path(__file__).resolve().parent.parent
CONFIG = {
    "config_version": 1,
    "channels": {
        channel: {
            "metric": channel + "_value",
            "unit": "count",
            "range": [0, 10],
            "hard": channel == "channel_a",
        }
        for channel in CHANNELS
    },
}
METRICS = {channel + "_value": 5 for channel in CHANNELS}
PREVIOUS = {channel: {"streak": 2} for channel in CHANNELS}


def _ordered(value):
    if isinstance(value, dict):
        return {key: _ordered(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [_ordered(item) for item in value]
    return value


def _diagnostic(surface, index, value):
    return (
        f"seed={SEED} surface={surface} iteration={index} "
        f"input={_ordered(value)!r}"
    )


def _checksum_result(entries):
    result = {"channels": entries}
    payload = json.dumps(result, sort_keys=True, allow_nan=False).encode("utf-8")
    result["checksum"] = hashlib.sha256(payload).hexdigest()
    return result


def _mutate_config(rng):
    cfg = copy.deepcopy(CONFIG)
    channel = rng.choice(CHANNELS)
    operation = rng.choice((
        "root_type", "missing_version", "version_type", "version_low",
        "missing_channels", "extra_root", "channels_type", "missing_channel",
        "extra_channel", "spec_type", "missing_metric", "extra_spec",
        "duplicate_metric", "blank_metric", "unit_type", "blank_unit",
        "range_type", "range_length", "bool_bound", "nan_bound", "inf_bound",
        "inverted_range", "unrepresentable_width", "hard_type",
    ))
    spec = cfg["channels"][channel]
    if operation == "root_type":
        cfg = rng.choice((None, [], "config"))
    elif operation == "missing_version":
        del cfg["config_version"]
    elif operation == "version_type":
        cfg["config_version"] = rng.choice((None, True, "1", [], {}))
    elif operation == "version_low":
        cfg["config_version"] = 0
    elif operation == "missing_channels":
        del cfg["channels"]
    elif operation == "extra_root":
        cfg["unexpected"] = 1
    elif operation == "channels_type":
        cfg["channels"] = rng.choice((None, [], "channels"))
    elif operation == "missing_channel":
        del cfg["channels"][channel]
    elif operation == "extra_channel":
        cfg["channels"]["unexpected"] = copy.deepcopy(spec)
    elif operation == "spec_type":
        cfg["channels"][channel] = rng.choice((None, [], "channel"))
    elif operation == "missing_metric":
        del spec["metric"]
    elif operation == "extra_spec":
        spec["unexpected"] = 1
    elif operation == "duplicate_metric":
        other = next(item for item in CHANNELS if item != channel)
        spec["metric"] = cfg["channels"][other]["metric"]
    elif operation == "blank_metric":
        spec["metric"] = rng.choice(("", "   ", None, 1))
    elif operation == "unit_type":
        spec["unit"] = rng.choice((None, True, [], {}))
    elif operation == "blank_unit":
        spec["unit"] = " \t "
    elif operation == "range_type":
        spec["range"] = rng.choice((None, "0,10", {"low": 0, "high": 10}))
    elif operation == "range_length":
        spec["range"] = [0]
    elif operation == "bool_bound":
        spec["range"] = [False, 10]
    elif operation == "nan_bound":
        spec["range"] = [float("nan"), 10]
    elif operation == "inf_bound":
        spec["range"] = [0, float("inf")]
    elif operation == "inverted_range":
        spec["range"] = [11, 10]
    elif operation == "unrepresentable_width":
        spec["range"] = [-1e308, 1e308]
    elif operation == "hard_type":
        spec["hard"] = "true"
    return _ordered(cfg)


def _mutate_metrics(rng):
    metrics = copy.deepcopy(METRICS)
    metric = rng.choice(tuple(sorted(METRICS)))
    operation = rng.choice((
        "root_type", "bool", "string", "list", "dict", "nan", "positive_inf",
        "negative_inf", "huge_integer", "empty_name", "bad_extra", "missing",
    ))
    if operation == "root_type":
        metrics = rng.choice((None, [], "metrics"))
    elif operation == "bool":
        metrics[metric] = True
    elif operation == "string":
        metrics[metric] = "5"
    elif operation == "list":
        metrics[metric] = [5]
    elif operation == "dict":
        metrics[metric] = {"value": 5}
    elif operation == "nan":
        metrics[metric] = float("nan")
    elif operation == "positive_inf":
        metrics[metric] = float("inf")
    elif operation == "negative_inf":
        metrics[metric] = float("-inf")
    elif operation == "huge_integer":
        metrics[metric] = 10**400
    elif operation == "empty_name":
        metrics[""] = 5
    elif operation == "bad_extra":
        metrics["unconfigured_metric"] = True
    elif operation == "missing":
        metrics[metric] = None
    return _ordered(metrics)


def _mutate_previous(rng):
    previous = copy.deepcopy(PREVIOUS)
    channel = rng.choice(CHANNELS)
    operation = rng.choice((
        "root_type", "unknown_channel", "entry_type", "missing_streak",
        "negative_streak", "bool_streak", "float_streak", "string_streak",
        "duplicate_channel", "unknown_full_channel", "full_missing_streak",
        "full_bad_streak",
    ))
    if operation == "root_type":
        return rng.choice(([], "previous", 1))
    if operation == "unknown_channel":
        previous["unknown_channel"] = {"streak": 1}
    elif operation == "entry_type":
        previous[channel] = []
    elif operation == "missing_streak":
        previous[channel] = {}
    elif operation == "negative_streak":
        previous[channel]["streak"] = -1
    elif operation == "bool_streak":
        previous[channel]["streak"] = True
    elif operation == "float_streak":
        previous[channel]["streak"] = 1.0
    elif operation == "string_streak":
        previous[channel]["streak"] = "1"
    elif operation in ("duplicate_channel", "unknown_full_channel",
                       "full_missing_streak", "full_bad_streak"):
        entries = [{"channel": channel, "streak": 1}]
        if operation == "duplicate_channel":
            entries.append({"channel": channel, "streak": 2})
        elif operation == "unknown_full_channel":
            entries = [{"channel": "unknown_channel", "streak": 1}]
        elif operation == "full_missing_streak":
            entries = [{"channel": channel}]
        else:
            entries = [{"channel": channel, "streak": -1}]
        return _checksum_result(entries)
    return _ordered(previous)


def _raw_cases():
    duplicate_top = b'{"config_version":1,"config_version":1}'
    duplicate_nested = b'{"config_version":1,"channels":{"channel_a":{},"channel_a":{}}}'
    deep = b"[" * 1000 + b"0" + b"]" * 1000
    return (
        (b'{"config_version":', "config"),
        (b'{} trailing', "config"),
        (duplicate_top, "config"),
        (duplicate_nested, "config"),
        (b"\xff\xfe", "config"),
        (b"\xef\xbb\xbf{}", "config"),
        (b"\xff\xfe{\x00}\x00", "config"),
        (b"\xfe\xff\x00{\x00}", "config"),
        (b"\xff\xfe\x00\x00{\x00\x00\x00}\x00\x00\x00", "config"),
        (b"\x00\x00\xfe\xff\x00\x00\x00{\x00\x00\x00}", "config"),
        (b'{"config_version":"bad\nvalue"}', "config"),
        (deep, "config"),
        (b"", "config"),
        (b"[]", "config"),
        (b'"string"', "config"),
        (b"42", "config"),
        (b"null", "config"),
        (
            json.dumps(
                {**METRICS, "unconfigured_metric": 10**400},
                sort_keys=True,
            ).encode("utf-8"),
            "metrics",
        ),
    )


def _check_invalid(test, function, value, surface, index):
    diagnostic = _diagnostic(surface, index, value)
    try:
        result = function()
    except InvalidInput:
        return
    except Exception as exc:
        test.fail(f"{diagnostic}: unexpected {type(exc).__name__}: {exc}")
    if isinstance(result, dict):
        test.assertEqual(result.get("outcome"), "INVALID", diagnostic)
        test.assertEqual(result.get("exit_code"), 2, diagnostic)
    else:
        test.fail(f"{diagnostic}: input was accepted: {result!r}")


class InvalidInputFuzz(unittest.TestCase):
    def test_valid_control_and_named_huge_integer_regression(self):
        result = validate(CONFIG, METRICS, PREVIOUS)
        self.assertEqual((result["outcome"], result["exit_code"]), ("PASS", 0))
        diagnostic = (
            f"seed={SEED} surface=metrics iteration=explicit-huge-integer "
            f"input={repr({'metric': 10**400})}"
        )
        with self.assertRaises(InvalidInput, msg=diagnostic):
            validate_metrics({"metric": 10**400})

    def test_seeded_invalid_mutations(self):
        rng = random.Random(SEED)
        for index in range(200):
            cfg = _mutate_config(rng)
            _check_invalid(self, lambda: validate_config(cfg), cfg, "config", index)

        for index in range(200):
            metrics = _mutate_metrics(rng)
            _check_invalid(
                self, lambda: validate(CONFIG, metrics, PREVIOUS),
                metrics, "metrics", index,
            )

        for index in range(100):
            previous = _mutate_previous(rng)
            _check_invalid(
                self, lambda: parse_previous_file(previous),
                previous, "previous", index,
            )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            cases = _raw_cases()
            for index in range(100):
                raw, surface = cases[rng.randrange(len(cases))]
                path.write_bytes(raw)
                diagnostic = _diagnostic(f"raw-{surface}", index, raw)
                try:
                    value = _load_json(path, surface)
                    if surface == "config":
                        validate_config(value)
                    else:
                        validate_metrics(value)
                except InvalidInput:
                    continue
                except Exception as exc:
                    self.fail(
                        f"{diagnostic}: unexpected {type(exc).__name__}: {exc}"
                    )
                self.fail(f"{diagnostic}: raw input was accepted: {value!r}")

    def test_cli_invalid_subset(self):
        cases = (
            ("config", b'{"config_version":0,"channels":{}}'),
            ("config", b'{"config_version":1,"channels":{},"extra":1}'),
            ("metrics", b'{"channel_a_value":true}'),
            ("metrics", b'{"channel_a_value":1e999}'),
            ("metrics", b'{"channel_a_value":' + str(10**400).encode() + b"}"),
            ("previous", b'{"channel_a":{"streak":-1}}'),
            ("previous", b'{"unknown_channel":{"streak":1}}'),
            ("config", b'{"config_version":1,"config_version":1}'),
            ("config", b'{"channels":{"x":"bad"}}'),
            ("config", b"\xef\xbb\xbf{}"),
            ("config", b'{"config_version":'),
            ("config", b"[]"),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_path = root / "config.json"
            metrics_path = root / "metrics.json"
            previous_path = root / "previous.json"
            config_path.write_text(
                json.dumps(CONFIG, sort_keys=True), encoding="utf-8"
            )
            metrics_path.write_text(
                json.dumps(METRICS, sort_keys=True), encoding="utf-8"
            )
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            for index, (surface, raw) in enumerate(cases):
                config_path.write_text(
                    json.dumps(CONFIG, sort_keys=True), encoding="utf-8"
                )
                metrics_path.write_text(
                    json.dumps(METRICS, sort_keys=True), encoding="utf-8"
                )
                previous_path.unlink(missing_ok=True)
                if surface == "config":
                    config_path.write_bytes(raw)
                elif surface == "metrics":
                    metrics_path.write_bytes(raw)
                else:
                    previous_path.write_bytes(raw)
                args = [
                    sys.executable,
                    str(ROOT / "validate.py"),
                    "--config", str(config_path),
                    "--metrics", str(metrics_path),
                ]
                if surface == "previous":
                    args.extend(("--previous", str(previous_path)))
                diagnostic = _diagnostic(f"cli-{surface}", index, raw)
                try:
                    completed = subprocess.run(
                        args, capture_output=True, timeout=5, env=env, cwd=ROOT
                    )
                except subprocess.TimeoutExpired as exc:
                    self.fail(f"{diagnostic}: CLI timed out: {exc}")
                try:
                    stdout = completed.stdout.decode("utf-8")
                    stderr = completed.stderr.decode("utf-8")
                except UnicodeDecodeError as exc:
                    self.fail(f"{diagnostic}: CLI output is not UTF-8: {exc}")
                self.assertEqual(completed.returncode, 2, diagnostic)
                self.assertNotIn("Traceback", stderr, diagnostic)
                try:
                    result = json.loads(stdout)
                except json.JSONDecodeError as exc:
                    self.fail(f"{diagnostic}: CLI stdout is not JSON: {exc}")
                self.assertEqual(result.get("outcome"), "INVALID", diagnostic)
                self.assertEqual(result.get("decision"), "fail", diagnostic)
                self.assertEqual(result.get("exit_code"), 2, diagnostic)
                self.assertTrue(result.get("error"), diagnostic)


if __name__ == "__main__":
    unittest.main()
