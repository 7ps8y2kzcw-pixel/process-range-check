import copy, json, math, os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from validate import validate, CHANNELS, InvalidInput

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

class Outcome(unittest.TestCase):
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
    def test_action_yml_no_shell_interpolation(self):
        text = open(os.path.join(os.path.dirname(__file__), "..", "action.yml")).read()
        run_block = text.split("run: |", 1)[1]
        self.assertNotIn("${{", run_block)
        self.assertNotIn("uses:", text)  # no sub-actions/deps to pin

if __name__ == "__main__":
    unittest.main()
