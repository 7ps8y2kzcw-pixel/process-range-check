import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from validate import validate, CHANNELS

CFG = {"channels": {c: {"metric": c + "_value", "range": [0, 10], "hard": c == "channel_a"} for c in CHANNELS}}

def metrics(**over):
    m = {c + "_value": 5 for c in CHANNELS}
    m.update(over)
    return m

class T(unittest.TestCase):
    def test_all_in_range(self):
        r = validate(CFG, metrics())
        self.assertEqual((r["state_space"], r["state_code"], r["decision"]), (81, 40, "pass"))
    def test_hard_breach_fails(self):
        r = validate(CFG, metrics(channel_a_value=11))
        self.assertTrue(r["hard_breach"]); self.assertEqual(r["decision"], "fail")
    def test_missing_never_passes_channel(self):
        m = metrics(); del m["channel_d_value"]
        r = validate(CFG, m)
        self.assertEqual(r["state_space"], 256); self.assertFalse(r["channels"][3]["in_range"])
        self.assertEqual(r["channels"][3]["status"], "missing")
    def test_streak(self):
        r = validate(CFG, metrics(channel_b_value=99), {"channel_b": {"streak": 2}})
        self.assertEqual(r["channels"][1]["streak"], 3)
    def test_checksum(self):
        r = validate(CFG, metrics())
        self.assertEqual(len(r["checksum"]), 64)

if __name__ == "__main__":
    unittest.main()
