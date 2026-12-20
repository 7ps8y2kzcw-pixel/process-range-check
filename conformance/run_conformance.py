#!/usr/bin/env python3
"""Offline conformance runner: no network, no GitHub Actions.
Executes every case in cases.json through validate.validate() and checks
expected outcome/exit/state/streaks. Exit 0 only if all cases match."""
import copy, hashlib, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from validate import validate, InvalidInput, EXIT_INVALID

def run(path=None):
    path = path or os.path.join(os.path.dirname(__file__), "cases.json")
    raw = open(path, "rb").read()
    corpus = json.loads(raw)
    failures = []
    for case in corpus["cases"]:
        cfg = copy.deepcopy(corpus["base_config"])
        patch = case.get("config_patch", {})
        if "channel_b_range" in patch:
            cfg["channels"]["channel_b"]["range"] = patch["channel_b_range"]
        if "unknown_key" in patch:
            cfg["unknown_key"] = patch["unknown_key"]
        try:
            result = validate(cfg, case["metrics"], case.get("previous"))
            got = {"outcome": result["outcome"], "exit_code": result["exit_code"],
                   "state_code": result["state_code"], "state_space": result["state_space"],
                   "streaks": [c["streak"] for c in result["channels"]]}
        except InvalidInput as e:
            got = {"outcome": "INVALID", "exit_code": EXIT_INVALID, "error": str(e)}
        exp = case["expected"]
        bad = {k: (exp[k], got.get(k)) for k in exp if got.get(k) != exp[k]}
        status = "FAIL" if bad else "ok"
        if bad: failures.append((case["name"], bad))
        print(f"{status} {case['name']}: {got['outcome']} exit={got['exit_code']}")
    print(f"corpus_version={corpus['corpus_version']} sha256={hashlib.sha256(raw).hexdigest()}")
    print(f"{len(corpus['cases']) - len(failures)}/{len(corpus['cases'])} conformance cases passed")
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(run())
