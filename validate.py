#!/usr/bin/env python3
"""Process range check: predetermined ranges -> outcome, deviation, streak, state code.

Exit-code contract (deterministic, documented in README):
  0 = PASS    every channel reported and no hard breach
  1 = BREACH  a hard channel is out of range
  2 = INVALID config/input structurally invalid, or a metric is missing
  3 = internal evaluation error (unexpected; result JSON still emitted)
Missing data is never a pass. Invalid input is never collapsed into breach.
"""
import argparse, hashlib, json, math, sys

CHANNELS = ["channel_a", "channel_b", "channel_c", "channel_d"]
EXIT_PASS, EXIT_BREACH, EXIT_INVALID, EXIT_INTERNAL = 0, 1, 2, 3
CONFIG_KEYS = {"config_version", "channels"}
CHANNEL_KEYS = {"metric", "range", "hard", "unit"}
MAX_INPUT_BYTES = 1_048_576  # 1 MiB per JSON input file, documented in SECURITY.md


class InvalidInput(ValueError):
    """Structurally invalid config or metrics; maps to exit 2."""


def _is_number(v):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        return False


def validate_config(cfg):
    if not isinstance(cfg, dict):
        raise InvalidInput("config must be a JSON object")
    unknown = set(cfg) - CONFIG_KEYS
    if unknown:
        raise InvalidInput(f"config has unknown keys: {sorted(unknown)}")
    version = cfg.get("config_version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise InvalidInput("config_version must be an integer >= 1")
    channels = cfg.get("channels")
    if not isinstance(channels, dict) or set(channels) != set(CHANNELS):
        raise InvalidInput(f"channels must be exactly {CHANNELS}")
    seen = set()
    for channel in CHANNELS:
        spec = channels[channel]
        if not isinstance(spec, dict):
            raise InvalidInput(f"{channel} must be an object")
        unknown = set(spec) - CHANNEL_KEYS
        if unknown:
            raise InvalidInput(f"{channel} has unknown keys: {sorted(unknown)}")
        metric = spec.get("metric")
        if not isinstance(metric, str) or not metric.strip():
            raise InvalidInput(f"{channel}.metric must be a non-empty string")
        if metric in seen:
            raise InvalidInput(f"metric {metric!r} mapped by more than one channel")
        seen.add(metric)
        unit = spec.get("unit")
        if not isinstance(unit, str) or not unit.strip():
            raise InvalidInput(f"{channel}.unit must be a non-empty string (explicit units required)")
        rng = spec.get("range")
        if not isinstance(rng, list) or len(rng) != 2 or not all(_is_number(v) for v in rng):
            raise InvalidInput(f"{channel}.range must be [low, high] finite numbers")
        if rng[0] > rng[1]:
            raise InvalidInput(f"{channel}.range low must be <= high")
        if not math.isfinite(rng[1] - rng[0]):
            raise InvalidInput(f"{channel}.range width is not representable as a finite number")
        if "hard" in spec and not isinstance(spec["hard"], bool):
            raise InvalidInput(f"{channel}.hard must be true or false")
    return cfg


def validate_metrics(metrics):
    if not isinstance(metrics, dict):
        raise InvalidInput("metrics must be a JSON object")
    for key, value in metrics.items():
        if not isinstance(key, str) or not key:
            raise InvalidInput("metric names must be non-empty strings")
        if value is not None and not _is_number(value):
            raise InvalidInput(f"metric {key!r} must be a finite number, got {type(value).__name__}")
    return metrics


def _check_streak(channel, entry):
    if not isinstance(entry, dict):
        raise InvalidInput(f"previous entry for {channel} must be an object")
    if "streak" not in entry:
        raise InvalidInput(f"previous entry for {channel} is missing streak")
    streak = entry["streak"]
    if not isinstance(streak, int) or isinstance(streak, bool) or streak < 0:
        raise InvalidInput(f"previous streak for {channel} must be an integer >= 0")
    return streak


def validate_previous(previous):
    """Strict previous-result validation; malformed history is INVALID,
    never silently treated as a fresh streak. Accepts None, {} or a
    {channel: {streak: int}} mapping. Returns normalised mapping."""
    if previous is None:
        return {}
    if not isinstance(previous, dict):
        raise InvalidInput("previous result must be a JSON object")
    unknown = set(previous) - set(CHANNELS)
    if unknown:
        raise InvalidInput(f"previous result has unknown channels: {sorted(map(str, unknown))}")
    return {channel: {"streak": _check_streak(channel, entry)}
            for channel, entry in previous.items()}


def parse_previous_file(obj):
    """Parse a previous-result file: either a full result object with a
    checksummed channels list, {}, or a {channel: {streak}} mapping.
    Anything else, including a list, unknown/duplicate/non-string channel
    names or bad streaks, is INVALID."""
    if isinstance(obj, dict) and "channels" in obj:
        checksum = obj.get("checksum")
        try:
            payload = json.dumps({key: value for key, value in obj.items() if key != "checksum"},
                                 sort_keys=True, allow_nan=False).encode()
        except (TypeError, ValueError, RecursionError, UnicodeEncodeError):
            raise InvalidInput("previous result cannot be checksummed") from None
        if not isinstance(checksum, str) or checksum != hashlib.sha256(payload).hexdigest():
            raise InvalidInput("previous result checksum missing or invalid")
        entries = obj["channels"]
        if not isinstance(entries, list):
            raise InvalidInput("previous.channels must be a list")
        mapping = {}
        for entry in entries:
            if not isinstance(entry, dict):
                raise InvalidInput("previous.channels entries must be objects")
            channel = entry.get("channel")
            if not isinstance(channel, str) or channel not in CHANNELS:
                raise InvalidInput(f"previous channel name must be one of {CHANNELS}")
            if channel in mapping:
                raise InvalidInput(f"previous result has duplicate channel {channel}")
            mapping[channel] = {"streak": _check_streak(channel, entry)}
        return mapping
    return validate_previous(obj)


def _previous_streak(previous, channel):
    entry = previous.get(channel)
    return 0 if entry is None else entry["streak"]


def validate(cfg, metrics, previous=None):
    validate_config(cfg)
    validate_metrics(metrics)
    previous = validate_previous(previous)  # before evaluation: bad history
    # is INVALID even when every current metric is in range
    channels, digits = [], []
    for channel in CHANNELS:
        spec = cfg["channels"][channel]
        lo, hi = spec["range"]
        actual = metrics.get(spec["metric"])
        if actual is None:
            status, digit, deviation, in_range = "missing", 3, None, False
            reason = f"{spec['metric']} missing; missing is never a pass"
        else:
            span = hi - lo or 1
            in_range = lo <= actual <= hi
            deviation = 0.0 if in_range else (actual - lo) / span if actual < lo else (actual - hi) / span
            if not math.isfinite(deviation):
                raise InvalidInput(f"{spec['metric']} deviation is not representable as a finite number")
            status = "in_range" if in_range else "below" if actual < lo else "above"
            digit = 1 if in_range else 0 if actual < lo else 2
            reason = (f"{spec['metric']}={actual} {spec['unit']} within [{lo}, {hi}]" if in_range
                      else f"{spec['metric']}={actual} {spec['unit']} {status} [{lo}, {hi}]")
        streak = 0 if in_range else _previous_streak(previous, channel) + 1
        hard = bool(spec.get("hard", False)) and status in ("below", "above")
        channels.append({"channel": channel, "metric": spec["metric"], "unit": spec["unit"],
                         "actual": actual, "range": [lo, hi], "status": status,
                         "in_range": in_range, "deviation": deviation, "streak": streak,
                         "hard_breach": hard, "reason": reason})
        digits.append(digit)
    base = 4 if 3 in digits else 3
    state = sum(d * (base ** (3 - i)) for i, d in enumerate(digits))
    missing = [c["channel"] for c in channels if c["status"] == "missing"]
    hard_breach = any(c["hard_breach"] for c in channels)
    if missing:
        outcome, exit_code = "INVALID", EXIT_INVALID
    elif hard_breach:
        outcome, exit_code = "BREACH", EXIT_BREACH
    else:
        outcome, exit_code = "PASS", EXIT_PASS
    result = {"schema_version": 2, "config_version": cfg["config_version"],
              "state_space": 256 if base == 4 else 81, "state_code": state, "digits": digits,
              "channels": channels,
              "sample_count": sum(1 for c in channels if c["actual"] is not None),
              "missing_channels": missing, "hard_breach": hard_breach,
              "outcome": outcome, "decision": "pass" if outcome == "PASS" else "fail",
              "exit_code": exit_code}
    result["checksum"] = hashlib.sha256(
        json.dumps(result, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return result


def _invalid_result(message):
    result = {"schema_version": 2, "outcome": "INVALID", "decision": "fail",
              "exit_code": EXIT_INVALID, "error": message}
    result["checksum"] = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    return result


def _load_json(path, label):
    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise InvalidInput(f"{label} file has duplicate JSON key: {key!r}")
            obj[key] = value
        return obj

    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_INPUT_BYTES + 1)
    except FileNotFoundError:
        raise InvalidInput(f"{label} file not found: {path}")
    except OSError as e:
        raise InvalidInput(f"{label} file unreadable: {e.strerror or e}")
    if len(raw) > MAX_INPUT_BYTES:
        raise InvalidInput(f"{label} file exceeds {MAX_INPUT_BYTES} byte input limit")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise InvalidInput(f"{label} file must not start with a UTF-8 BOM")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except UnicodeDecodeError:
        raise InvalidInput(f"{label} file is not valid UTF-8")
    except json.JSONDecodeError as e:
        raise InvalidInput(f"{label} file is not valid JSON: {e.msg} at line {e.lineno}")
    except RecursionError:
        raise InvalidInput(f"{label} file JSON nesting too deep")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--metrics", required=True)
    p.add_argument("--previous")
    p.add_argument("--output")
    a = p.parse_args(argv)
    try:
        cfg = _load_json(a.config, "config")
        metrics = _load_json(a.metrics, "metrics")
        prev = {}
        if a.previous:
            prev = parse_previous_file(_load_json(a.previous, "previous"))
        result = validate(cfg, metrics, prev)
    except InvalidInput as e:
        result = _invalid_result(str(e))
    except Exception as e:
        result = {"schema_version": 2, "outcome": "ERROR", "decision": "fail",
                  "exit_code": EXIT_INTERNAL, "error": f"{type(e).__name__}: {e}"}
    out = json.dumps(result, indent=2, allow_nan=False)
    print(out)
    if a.output:
        with open(a.output, "w") as f:
            f.write(out + "\n")
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
