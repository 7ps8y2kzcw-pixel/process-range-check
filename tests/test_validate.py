import copy, hashlib, json, math, os, random, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from validate import validate, parse_previous_file, CHANNELS, InvalidInput, MAX_INPUT_BYTES

CFG = {"config_version": 1, "channels": {
    c: {"metric": c + "_value", "unit": "count", "range": [0, 10], "hard": c == "channel_a"}
    for c in CHANNELS}}

def metrics(**over):
    m = {c + "_value": 5 for c in CHANNELS}
    m.update(over)
    return m

def cfg_with(channel, **spec_over):
    cfg = copy.deepcopy(CFG)
    cfg["channels"][channel].update(spec_over)
    return cfg

def previous_with_channels(entries):
    previous = {"channels": entries}
    previous["checksum"] = hashlib.sha256(
        json.dumps(previous, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return previous

class Outcome(unittest.TestCase):
    def test_checksum_canonical_bytes(self):
        payload = {
            "channels": [],
            "label": "café",
            "nested": {"z": 1, "a": "é"},
        }
        serialized = json.dumps(payload, sort_keys=True, allow_nan=False)
        expected = '{"channels": [], "label": "caf\\u00e9", "nested": {"a": "\\u00e9", "z": 1}}'
        expected_bytes = b'{"channels": [], "label": "caf\\u00e9", "nested": {"a": "\\u00e9", "z": 1}}'
        expected_digest = "efeb899096ad38cdf741dbb989585ec1bdb4a49667204e215ca36e626c3c1b12"
        self.assertEqual(serialized, expected)
        self.assertEqual(serialized.encode("utf-8"), expected_bytes)
        self.assertEqual(hashlib.sha256(expected_bytes).hexdigest(), expected_digest)
        payload["checksum"] = expected_digest
        self.assertEqual(parse_previous_file(payload), {})

    def test_all_in_range_pass(self):
        r = validate(CFG, metrics())
        self.assertEqual((r["state_space"], r["state_code"], r["outcome"], r["exit_code"]),
                         (81, 40, "PASS", 0))
        self.assertEqual(r["sample_count"], 4)
    def test_hard_breach_exit1(self):
        r = validate(CFG, metrics(channel_a_value=11))
        self.assertEqual((r["outcome"], r["exit_code"], r["decision"]), ("BREACH", 1, "fail"))
        self.assertIn("above", r["channels"][0]["reason"])
    def test_soft_breach_still_passes_but_visible(self):
        r = validate(CFG, metrics(channel_b_value=99))
        self.assertEqual(r["outcome"], "PASS")
        self.assertEqual(r["channels"][1]["status"], "above")
    def test_missing_is_invalid_never_pass(self):
        m = metrics(); del m["channel_d_value"]  # soft channel missing
        r = validate(CFG, m)
        self.assertEqual((r["outcome"], r["exit_code"], r["state_space"]), ("INVALID", 2, 256))
        self.assertEqual(r["missing_channels"], ["channel_d"])
        self.assertEqual(r["sample_count"], 3)
    def test_null_metric_is_missing(self):
        r = validate(CFG, metrics(channel_a_value=None))
        self.assertEqual(r["outcome"], "INVALID")
    def test_boundaries_inclusive(self):
        for v in (0, 10):
            self.assertEqual(validate(CFG, metrics(channel_a_value=v))["outcome"], "PASS")
        for v in (-0.001, 10.001):
            self.assertEqual(validate(CFG, metrics(channel_a_value=v))["outcome"], "BREACH")
    def test_external_api_latency_hard_upper_bound(self):
        cfg = cfg_with("channel_a", metric="external_api_latency", unit="seconds",
                       range=[0, 5.0], hard=True)
        m = metrics()
        del m["channel_a_value"]
        m["external_api_latency"] = 11.171
        result = validate(cfg, m)
        self.assertEqual((result["outcome"], result["exit_code"]), ("BREACH", 1))
        self.assertEqual(result["channels"][0]["actual"], 11.171)

        m["external_api_latency"] = 5.0
        result = validate(cfg, m)
        self.assertEqual((result["outcome"], result["exit_code"]), ("PASS", 0))
    def test_streak_and_reset(self):
        r = validate(CFG, metrics(channel_b_value=99), {"channel_b": {"streak": 2}})
        self.assertEqual(r["channels"][1]["streak"], 3)
        r = validate(CFG, metrics(), {"channel_b": {"streak": 2}})
        self.assertEqual(r["channels"][1]["streak"], 0)
    def test_reproducible_checksum(self):
        a, b = validate(CFG, metrics()), validate(CFG, metrics())
        self.assertEqual(a, b); self.assertEqual(len(a["checksum"]), 64)
        self.assertEqual(a["config_version"], 1)

class StrictConfig(unittest.TestCase):
    def test_range_ordering_rejected(self):
        with self.assertRaises(InvalidInput):
            validate(cfg_with("channel_a", range=[10, 0]), metrics())
    def test_unit_required(self):
        cfg = copy.deepcopy(CFG); del cfg["channels"]["channel_a"]["unit"]
        with self.assertRaises(InvalidInput):
            validate(cfg, metrics())
    def test_config_version_required(self):
        cfg = copy.deepcopy(CFG); del cfg["config_version"]
        with self.assertRaises(InvalidInput):
            validate(cfg, metrics())
    def test_unknown_keys_rejected(self):
        with self.assertRaises(InvalidInput):
            validate(cfg_with("channel_a", bogus=1), metrics())
        cfg = copy.deepcopy(CFG); cfg["extra"] = 1
        with self.assertRaises(InvalidInput):
            validate(cfg, metrics())
    def test_duplicate_metric_rejected(self):
        with self.assertRaises(InvalidInput):
            validate(cfg_with("channel_b", metric="channel_a_value"), metrics())
    def test_non_bool_hard_rejected(self):
        with self.assertRaises(InvalidInput):
            validate(cfg_with("channel_a", hard="yes"), metrics())
    def test_wrong_channel_set_rejected(self):
        cfg = copy.deepcopy(CFG); del cfg["channels"]["channel_d"]
        with self.assertRaises(InvalidInput):
            validate(cfg, metrics())
    def test_original_threshold_error_visible_not_silent(self):
        # Regression: memory-used % checked against a floor meant for
        # memory-available % caused 120/120 false failures. Structurally
        # valid but miscalibrated config must breach loudly with a reason,
        # never pass silently and never be auto-corrected.
        cfg = cfg_with("channel_a", metric="memory_used_pct", unit="percent", range=[2, 100])
        m = metrics(); del m["channel_a_value"]; m["memory_used_pct"] = 1.5
        r = validate(cfg, m)
        self.assertEqual(r["outcome"], "BREACH")
        self.assertIn("below", r["channels"][0]["reason"])

class StrictMetrics(unittest.TestCase):
    def test_bool_string_nan_inf_rejected(self):
        for bad in (True, "5", math.nan, math.inf):
            with self.assertRaises(InvalidInput):
                validate(CFG, metrics(channel_a_value=bad))
    def test_valid_extra_metrics_do_not_change_result(self):
        for configured in (metrics(), metrics(channel_a_value=99),
                           {k: v for k, v in metrics().items() if k != "channel_d_value"}):
            expected = validate(CFG, configured)
            for extra in (-1e100, 0, 1.5, None):
                with self.subTest(outcome=expected["outcome"], extra=extra):
                    self.assertEqual(validate(CFG, {**configured, "extra": extra}), expected)
    def test_invalid_extra_metrics_rejected(self):
        for bad in (True, False, "5", [], {}, math.nan, math.inf, -math.inf):
            with self.subTest(extra=bad):
                with self.assertRaises(InvalidInput):
                    validate(CFG, metrics(extra=bad))
        with self.assertRaises(InvalidInput):
            validate(CFG, {**metrics(), "": 5})
    def test_metrics_must_be_object(self):
        with self.assertRaises(InvalidInput):
            validate(CFG, [1, 2, 3])
    def test_bad_previous_streak_rejected(self):
        with self.assertRaises(InvalidInput):
            validate(CFG, metrics(channel_b_value=99), {"channel_b": {"streak": -1}})

class Cli(unittest.TestCase):
    def run_cli(self, cfg_text, metrics_text):
        with tempfile.TemporaryDirectory() as d:
            c, m = os.path.join(d, "c.json"), os.path.join(d, "m.json")
            open(c, "w").write(cfg_text); open(m, "w").write(metrics_text)
            p = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "..", "validate.py"),
                                "--config", c, "--metrics", m],
                               capture_output=True, text=True)
            return p.returncode, json.loads(p.stdout)
    def test_cli_exit_codes(self):
        code, r = self.run_cli(json.dumps(CFG), json.dumps(metrics()))
        self.assertEqual((code, r["outcome"]), (0, "PASS"))
        code, r = self.run_cli(json.dumps(CFG), json.dumps(metrics(channel_a_value=99)))
        self.assertEqual((code, r["outcome"]), (1, "BREACH"))
        code, r = self.run_cli("{not json", json.dumps(metrics()))
        self.assertEqual((code, r["outcome"]), (2, "INVALID"))
        code, r = self.run_cli(json.dumps(CFG), json.dumps({"channel_a_value": 5}))
        self.assertEqual((code, r["outcome"]), (2, "INVALID"))
    def test_cli_extra_metrics(self):
        cfg = json.dumps(CFG)
        code, expected = self.run_cli(cfg, json.dumps(metrics()))
        self.assertEqual(code, 0)
        code, result = self.run_cli(cfg, json.dumps(metrics(extra=42)))
        self.assertEqual((code, result), (0, expected))
        for bad in (True, "5", [], {}, math.nan, math.inf, -math.inf):
            with self.subTest(extra=bad):
                code, result = self.run_cli(cfg, json.dumps(metrics(extra=bad)))
                self.assertEqual((code, result["outcome"], result["exit_code"]),
                                 (2, "INVALID", 2))
                self.assertIn("extra", result["error"])
    def test_action_yml_no_shell_interpolation(self):
        text = open(os.path.join(os.path.dirname(__file__), "..", "action.yml")).read()
        run_block = text.split("run: |", 1)[1]
        self.assertNotIn("${{", run_block)
        self.assertNotIn("uses:", text)  # no sub-actions/deps to pin

class PreviousValidation(unittest.TestCase):
    def test_list_channel_name_invalid(self):
        with self.assertRaises(InvalidInput):
            parse_previous_file(previous_with_channels([{"channel": ["channel_a"], "streak": 2}]))
    def test_unknown_channel_invalid(self):
        with self.assertRaises(InvalidInput):
            parse_previous_file(previous_with_channels([{"channel": "channel_z", "streak": 1}]))
        with self.assertRaises(InvalidInput):
            validate(CFG, metrics(), {"channel_z": {"streak": 1}})
    def test_duplicate_channel_invalid(self):
        with self.assertRaises(InvalidInput):
            parse_previous_file(previous_with_channels([{"channel": "channel_a", "streak": 1},
                                                       {"channel": "channel_a", "streak": 2}]))
    def test_negative_streak_invalid_even_when_passing(self):
        with self.assertRaises(InvalidInput):
            validate(CFG, metrics(), {"channel_b": {"streak": -1}})
    def test_previous_empty_list_invalid(self):
        with self.assertRaises(InvalidInput):
            parse_previous_file([])
        with self.assertRaises(InvalidInput):
            validate(CFG, metrics(), [])
    def test_missing_or_bool_streak_invalid(self):
        for entry in ({}, {"streak": True}, {"streak": 1.5}, "x"):
            with self.assertRaises(InvalidInput):
                validate(CFG, metrics(), {"channel_a": entry})
        for streak in (-1, True, 1.5):
            with self.subTest(streak=streak), self.assertRaises(InvalidInput):
                parse_previous_file(previous_with_channels([{"channel": "channel_a", "streak": streak}]))
    def test_previous_channels_must_be_list(self):
        with self.assertRaises(InvalidInput):
            parse_previous_file(previous_with_channels({}))
    def test_valid_previous_restores_and_resets(self):
        prev = parse_previous_file(previous_with_channels([{"channel": "channel_b", "streak": 2}]))
        r = validate(CFG, metrics(channel_b_value=99), prev)
        self.assertEqual(r["channels"][1]["streak"], 3)
        r = validate(CFG, metrics(), prev)
        self.assertEqual(r["channels"][1]["streak"], 0)
    def test_partial_previous_mapping(self):
        previous = {"channel_a": {"streak": 2}, "channel_b": {"streak": 4}}
        result = validate(CFG, metrics(channel_a_value=11, channel_c_value=-1), previous)
        self.assertEqual(
            {c["channel"]: (c["status"], c["streak"]) for c in result["channels"]},
            {"channel_a": ("above", 3), "channel_b": ("in_range", 0),
             "channel_c": ("below", 1), "channel_d": ("in_range", 0)})
    def test_previous_result_checksum(self):
        previous = validate(CFG, metrics(channel_b_value=99))
        self.assertEqual(parse_previous_file(previous)["channel_b"], {"streak": 1})
        for change in ("streak", "other field", "checksum", "missing", "non-string", "nan"):
            altered = copy.deepcopy(previous)
            if change == "streak":
                altered["channels"][1]["streak"] = 42
            elif change == "other field":
                altered["outcome"] = "BREACH"
            elif change == "checksum":
                altered["checksum"] = "0" * 64
            elif change == "missing":
                del altered["checksum"]
            elif change == "non-string":
                altered["checksum"] = None
            else:
                altered["extra"] = math.nan
            with self.subTest(change=change), self.assertRaises(InvalidInput):
                parse_previous_file(altered)
    def test_legacy_previous_formats(self):
        self.assertEqual(parse_previous_file({}), {})
        previous = {"channel_b": {"streak": 2}}
        self.assertEqual(parse_previous_file(previous), previous)

    def test_seeded_result_roundtrips_and_tampering(self):
        rng = random.Random(30230)
        values = (-1, 5, 11, None)
        previous = {}
        streaks = [0] * len(CHANNELS)
        for step in range(64):
            current = [values[(step + i) % len(values)] if step < 4
                       else values[(step + i) % 3] if step < 7
                       else rng.choice(values) for i in range(len(CHANNELS))]
            with self.subTest(step=step, current=current):
                result = validate(CFG, dict(zip((c + "_value" for c in CHANNELS), current)),
                                  previous)
                digits = [0 if value == -1 else 1 if value == 5 else
                          2 if value == 11 else 3 for value in current]
                base = 4 if 3 in digits else 3
                streaks = [0 if value == 5 else streak + 1
                           for value, streak in zip(current, streaks)]
                self.assertEqual(result["digits"], digits)
                self.assertEqual(result["state_space"], base ** len(CHANNELS))
                self.assertEqual(result["state_code"],
                                 sum(digit * base ** (len(CHANNELS) - i - 1)
                                     for i, digit in enumerate(digits)))
                self.assertEqual([entry["streak"] for entry in result["channels"]], streaks)

                restored = json.loads(json.dumps(result))
                checksum = restored.pop("checksum")
                self.assertEqual(checksum, hashlib.sha256(
                    json.dumps(restored, sort_keys=True, allow_nan=False).encode()).hexdigest())
                restored["checksum"] = checksum
                previous = parse_previous_file(restored)
                self.assertEqual(previous, {channel: {"streak": streak}
                                            for channel, streak in zip(CHANNELS, streaks)})

                tampered = copy.deepcopy(restored)
                tampered["channels"][0]["streak"] += 1
                tampered_checksum = tampered.pop("checksum")
                self.assertNotEqual(tampered_checksum, hashlib.sha256(
                    json.dumps(tampered, sort_keys=True, allow_nan=False).encode()).hexdigest())
                tampered["checksum"] = tampered_checksum
                with self.assertRaisesRegex(InvalidInput, "checksum"):
                    parse_previous_file(tampered)

        for tamper in ("negative", "bool", "missing", "unknown", "duplicate", "not_object"):
            with self.subTest(tamper=tamper):
                tampered = copy.deepcopy(result)
                entry = tampered["channels"][0]
                if tamper == "negative":
                    entry["streak"] = -1
                elif tamper == "bool":
                    entry["streak"] = True
                elif tamper == "missing":
                    del entry["streak"]
                elif tamper == "unknown":
                    entry["channel"] = "channel_z"
                elif tamper == "duplicate":
                    tampered["channels"].append(copy.deepcopy(entry))
                else:
                    tampered["channels"][0] = "invalid"
                del tampered["checksum"]
                tampered["checksum"] = hashlib.sha256(
                    json.dumps(tampered, sort_keys=True, allow_nan=False).encode()).hexdigest()
                with self.assertRaises(InvalidInput) as error:
                    parse_previous_file(tampered)
                self.assertNotIn("checksum", str(error.exception))

class NumericEdges(unittest.TestCase):
    def test_seeded_boundary_sweep(self):
        rng = random.Random(22022)
        ranges = ((-100, -10), (-5, 5), (0, 10), (0.25, 0.75),
                  (-3.5, -3.5), (0, 0), (2, 2))
        for lo, hi in ranges:
            scale = max(hi - lo, 1)
            cases = (
                (lo - scale * rng.randint(1, 1000) / 1000, "below", -1),
                (lo - scale / 1000, "below", -1),
                (lo, "in_range", 0),
                (lo + (hi - lo) * rng.randint(1, 999) / 1000, "in_range", 0),
                (hi, "in_range", 0),
                (hi + scale / 1000, "above", 1),
                (hi + scale * rng.randint(1, 1000) / 1000, "above", 1),
            )
            for hard in (True, False):
                cfg = cfg_with("channel_a", range=[lo, hi], hard=hard)
                for value, status, sign in cases:
                    with self.subTest(lo=lo, hi=hi, hard=hard, value=value):
                        result = validate(cfg, metrics(channel_a_value=value))
                        channel = result["channels"][0]
                        breach = hard and status != "in_range"
                        self.assertEqual((result["outcome"], result["exit_code"]),
                                         ("BREACH", 1) if breach else ("PASS", 0))
                        self.assertEqual(channel["status"], status)
                        self.assertEqual(channel["in_range"], status == "in_range")
                        self.assertEqual(channel["hard_breach"], breach)
                        self.assertTrue(math.isfinite(channel["deviation"]))
                        self.assertEqual((channel["deviation"] > 0) -
                                         (channel["deviation"] < 0), sign)

    def test_hard_zero_width_range_deviations(self):
        cfg = cfg_with("channel_a", range=[2, 2], hard=True)
        cases = (
            (2, "PASS", "in_range", 0),
            (1.9, "BREACH", "below", -1),
            (2.1, "BREACH", "above", 1),
        )
        for value, outcome, status, deviation_sign in cases:
            with self.subTest(value=value):
                result = validate(cfg, metrics(channel_a_value=value))
                channel = result["channels"][0]
                self.assertEqual(result["outcome"], outcome)
                self.assertEqual(channel["status"], status)
                self.assertEqual(channel["hard_breach"], outcome == "BREACH")
                self.assertTrue(math.isfinite(channel["deviation"]))
                if deviation_sign == 0:
                    self.assertEqual(channel["deviation"], 0)
                elif deviation_sign < 0:
                    self.assertLess(channel["deviation"], 0)
                else:
                    self.assertGreater(channel["deviation"], 0)

    def test_extreme_range_width_invalid(self):
        with self.assertRaises(InvalidInput):
            validate(cfg_with("channel_a", range=[-1e308, 1e308]), metrics())
    def test_extreme_deviation_invalid_not_crash(self):
        # span finite but deviation overflows: range width tiny, actual huge
        cfg = cfg_with("channel_a", range=[0, 1e-308])
        with self.assertRaises(InvalidInput):
            validate(cfg, metrics(channel_a_value=1e308))

class CliRobustness(unittest.TestCase):
    def run_cli_files(self, files):
        with tempfile.TemporaryDirectory() as d:
            paths = {}
            for name, text in files.items():
                paths[name] = os.path.join(d, name)
                with open(paths[name], "wb") as file:
                    file.write(text if isinstance(text, bytes) else text.encode("utf-8"))
            args = [sys.executable, os.path.join(os.path.dirname(__file__), "..", "validate.py"),
                    "--config", paths["c.json"], "--metrics", paths["m.json"]]
            if "p.json" in paths:
                args += ["--previous", paths["p.json"]]
            p = subprocess.run(args, capture_output=True, text=True)
            return p.returncode, json.loads(p.stdout)
    def test_cli_result_file_roundtrip_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            config = os.path.join(d, "config.json")
            current = os.path.join(d, "metrics.json")
            previous = os.path.join(d, "result.json")
            with open(config, "w") as f:
                json.dump(CFG, f)
            with open(current, "w") as f:
                json.dump(metrics(channel_a_value=11, channel_b_value=-1), f)
            args = [sys.executable, os.path.join(os.path.dirname(__file__), "..", "validate.py"),
                    "--config", config, "--metrics", current]
            first = subprocess.run(args + ["--output", previous], capture_output=True, text=True)
            self.assertEqual(first.returncode, 1)
            with open(previous) as f:
                result = json.load(f)
            self.assertEqual(result, json.loads(first.stdout))

            with open(current, "w") as f:
                json.dump(metrics(channel_a_value=11, channel_c_value=None), f)
            second = subprocess.run(args + ["--previous", previous], capture_output=True, text=True)
            replayed = json.loads(second.stdout)
            self.assertEqual((second.returncode, replayed["outcome"]), (2, "INVALID"))
            self.assertEqual([entry["streak"] for entry in replayed["channels"]], [2, 0, 1, 0])
            self.assertEqual((replayed["digits"], replayed["state_space"], replayed["state_code"]),
                             ([2, 1, 3, 1], 256, 157))

            with open(current, "w") as f:
                json.dump(metrics(), f)
            result["channels"][0]["streak"] += 1
            with open(previous, "w") as f:
                json.dump(result, f)
            rejected = subprocess.run(args + ["--previous", previous], capture_output=True, text=True)
            self.assertEqual((rejected.returncode, json.loads(rejected.stdout)["outcome"]),
                             (2, "INVALID"))
            self.assertIn("checksum", json.loads(rejected.stdout)["error"])
    def test_json_file_encodings(self):
        cfg = copy.deepcopy(CFG)
        cfg["channels"]["channel_a"]["unit"] = "café\ufeff"
        files = {"c.json": json.dumps(cfg, ensure_ascii=False),
                 "m.json": json.dumps(metrics()), "p.json": "{}"}
        code, result = self.run_cli_files(files)
        self.assertEqual((code, result["outcome"]), (0, "PASS"))
        self.assertEqual(result["channels"][0]["unit"], "café\ufeff")
        for name, label in (("c.json", "config"), ("m.json", "metrics"),
                            ("p.json", "previous")):
            text = files[name]
            for encoding, raw in (
                    ("bom", b"\xef\xbb\xbf" + text.encode("utf-8")),
                    ("invalid utf-8", text.encode("utf-8") + b"\xff"),
                    ("truncated utf-8", text.encode("utf-8") + b"\xc3"),
                    ("utf-16", text.encode("utf-16")),
                    ("utf-32", text.encode("utf-32")),
                    ("utf-16 without bom", text.encode("utf-16-le"))):
                with self.subTest(file=name, encoding=encoding):
                    code, result = self.run_cli_files({**files, name: raw})
                    self.assertEqual((code, result["outcome"], result["exit_code"]),
                                     (2, "INVALID", 2))
                    self.assertIn(label, result["error"])
                    if encoding == "bom":
                        self.assertIn("UTF-8 BOM", result["error"])
    def test_duplicate_json_keys_invalid(self):
        cfg = json.dumps(CFG)
        m = json.dumps(metrics())
        cases = (
            ("c.json", cfg.replace('"config_version": 1', '"config_version": 2, "config_version": 1'), "config"),
            ("c.json", cfg.replace('"unit": "count"', '"unit": "other", "unit": "count"', 1), "config"),
            ("m.json", m.replace('"channel_a_value": 5', '"channel_a_value": 99, "channel_a_value": 5'), "metrics"),
            ("m.json", m.replace('"channel_a_value": 5', '"channel_a_value": 99, "channel_a_\\u0076alue": 5'), "metrics"),
            ("m.json", m[:-1] + ', "extra": {"x": 1, "x": 2}}', "metrics"),
            ("p.json", '{"channel_a": {"streak": 2}, "channel_a": {"streak": 1}}', "previous"),
            ("p.json", '{"channel_a": {"streak": 2, "streak": 1}}', "previous"),
            ("p.json", '{"channels": [{"channel": "channel_a", "streak": 2, "streak": 1}]}', "previous"),
            ("p.json", '{"channels": [], "metadata": {"x": 1, "x": 2}}', "previous"),
        )
        for name, text, label in cases:
            with self.subTest(name=name, text=text):
                files = {"c.json": cfg, "m.json": m, name: text}
                code, result = self.run_cli_files(files)
                self.assertEqual((code, result["outcome"], result["exit_code"]), (2, "INVALID", 2))
                self.assertIn(label, result["error"])
                self.assertIn("duplicate", result["error"])
    def test_valid_json_with_repeated_keys_in_separate_objects(self):
        files = {"c.json": json.dumps(CFG), "m.json": json.dumps(metrics()),
                 "p.json": '{"channel_a": {"streak": 1}, "channel_b": {"streak": 2}}'}
        code, result = self.run_cli_files(files)
        self.assertEqual((code, result["outcome"]), (0, "PASS"))
    def test_oversized_input_invalid(self):
        big = json.dumps(CFG) + " " * MAX_INPUT_BYTES
        code, r = self.run_cli_files({"c.json": big, "m.json": json.dumps(metrics())})
        self.assertEqual((code, r["outcome"]), (2, "INVALID"))
    def test_cli_previous_list_channel_invalid_exit2(self):
        code, r = self.run_cli_files({
            "c.json": json.dumps(CFG), "m.json": json.dumps(metrics()),
            "p.json": json.dumps(previous_with_channels([{"channel": ["channel_a"], "streak": 2}]))})
        self.assertEqual((code, r["outcome"]), (2, "INVALID"))
    def test_cli_previous_checksum_and_legacy_formats(self):
        previous = validate(CFG, metrics(channel_b_value=99))
        files = {"c.json": json.dumps(CFG), "m.json": json.dumps(metrics(channel_b_value=99))}
        for history, expected_streak in ((previous, 2), ({}, 1),
                                         ({"channel_b": {"streak": 2}}, 3)):
            with self.subTest(history=history):
                code, result = self.run_cli_files({**files, "p.json": json.dumps(history)})
                self.assertEqual((code, result["outcome"], result["channels"][1]["streak"]),
                                 (0, "PASS", expected_streak))
        for change in ("streak", "checksum", "missing"):
            altered = copy.deepcopy(previous)
            if change == "streak":
                altered["channels"][1]["streak"] = 42
            elif change == "checksum":
                altered["checksum"] = "0" * 64
            else:
                del altered["checksum"]
            with self.subTest(change=change):
                code, result = self.run_cli_files({**files, "p.json": json.dumps(altered)})
                self.assertEqual((code, result["outcome"], result["exit_code"]), (2, "INVALID", 2))
                self.assertIn("checksum", result["error"])
    def test_readme_canonical_example_executes(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        cfg = json.load(open(os.path.join(root, "examples", "config.json")))
        m = json.load(open(os.path.join(root, "examples", "metrics.json")))
        self.assertEqual(validate(cfg, m)["outcome"], "PASS")
        readme = open(os.path.join(root, "README.md")).read()
        self.assertIn('"config_version": 1', readme.split("## Run locally")[0])
        self.assertIn('"unit":', readme.split("## Run locally")[0])


if __name__ == "__main__":
    unittest.main()
