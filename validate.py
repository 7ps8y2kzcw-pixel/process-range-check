#!/usr/bin/env python3
"""Process range check: predetermined ranges -> pass/fail, deviation, streak, state code."""
import argparse, hashlib, json, sys
CHANNELS = ["channel_a", "channel_b", "channel_c", "channel_d"]

def validate(cfg, metrics, previous=None):
    previous = previous or {}
    channels = []
    digits = []
    for channel in CHANNELS:
        spec = cfg["channels"][channel]
        actual = metrics.get(spec["metric"])
        if actual is None:
            status, digit, deviation, in_range = "missing", 3, None, False
        else:
            lo, hi = spec["range"]
            span = hi - lo or 1
            in_range = lo <= actual <= hi
            deviation = 0.0 if in_range else (actual - lo) / span if actual < lo else (actual - hi) / span
            status = "in_range" if in_range else "below" if actual < lo else "above"
            digit = 1 if in_range else 0 if actual < lo else 2
        streak = 0 if in_range else int(previous.get(channel, {}).get("streak", 0)) + 1
        hard = bool(spec.get("hard")) and not in_range
        channels.append({"channel": channel, "metric": spec["metric"], "actual": actual,
                         "range": spec["range"], "status": status, "in_range": in_range,
                         "deviation": deviation, "streak": streak, "hard_breach": hard})
        digits.append(digit)
    # Base-3 code when every channel reports; base-4 code if any channel is missing.
    base = 4 if 3 in digits else 3
    state = sum(d * (base ** (3 - i)) for i, d in enumerate(digits))
    hard_breach = any(c["hard_breach"] for c in channels)
    result = {"state_space": 256 if base == 4 else 81, "state_code": state, "digits": digits,
              "channels": channels, "hard_breach": hard_breach,
              "decision": "fail" if hard_breach else "pass"}
    result["checksum"] = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    return result

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--metrics", required=True)
    p.add_argument("--previous")
    p.add_argument("--output")
    a = p.parse_args()
    with open(a.config) as f: cfg = json.load(f)
    with open(a.metrics) as f: metrics = json.load(f)
    prev = {}
    if a.previous:
        with open(a.previous) as f: prev = json.load(f)
    if "channels" in prev:
        prev = {c["channel"]: c for c in prev["channels"]}
    r = validate(cfg, metrics, prev)
    out = json.dumps(r, indent=2)
    print(out)
    if a.output:
        with open(a.output, "w") as f: f.write(out + "\n")
    return 2 if r["hard_breach"] else 0

if __name__ == "__main__":
    sys.exit(main())
