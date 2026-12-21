"""Offline summaries of sanitized samples; does not change validation thresholds."""
import argparse
import json
import math
import os
import statistics
import stat
from fractions import Fraction
import sys


MAX_SAMPLES_BYTES = 16 * 1024 * 1024


def _finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def summarize_samples(samples, ceiling):
    """Summarize a non-empty list or tuple of finite numbers against a ceiling."""
    if not isinstance(samples, (list, tuple)) or not samples:
        raise ValueError("samples must be a non-empty list or tuple of finite numbers")
    if not all(_finite_number(value) for value in samples):
        raise ValueError("samples must contain only finite numbers")
    if not _finite_number(ceiling):
        raise ValueError("ceiling must be a finite number")

    ordered = sorted(samples)
    try:
        median = statistics.median(ordered)
    except OverflowError:
        median = ordered[(len(ordered) - 1) // 2] / 2 + ordered[len(ordered) // 2] / 2
    if not _finite_number(median):
        median = ordered[(len(ordered) - 1) // 2] / 2 + ordered[len(ordered) // 2] / 2
    if isinstance(ceiling, int) != isinstance(ordered[-1], int):
        difference = Fraction(ceiling) - Fraction(ordered[-1])
        try:
            headroom = float(difference) if difference else ceiling - ordered[-1]
        except OverflowError:
            raise ValueError("headroom is not representable as a finite number") from None
    else:
        headroom = ceiling - ordered[-1]
    if not _finite_number(headroom):
        raise ValueError("headroom is not representable as a finite number")
    return {
        "count": len(ordered),
        "min": ordered[0],
        "median": median,
        "p95": ordered[(95 * len(ordered) + 99) // 100 - 1],
        "max": ordered[-1],
        "headroom": headroom,
        "has_zero": any(value == 0 for value in ordered),
        "all_zero": all(value == 0 for value in ordered),
    }


def _read_samples(path):
    file_stat = os.stat(path)
    if stat.S_ISREG(file_stat.st_mode) and file_stat.st_size > MAX_SAMPLES_BYTES:
        raise ValueError(
            f"samples file is {file_stat.st_size} bytes; "
            f"input limit is {MAX_SAMPLES_BYTES} bytes"
        )

    with open(path, "rb") as samples_file:
        samples_bytes = samples_file.read(MAX_SAMPLES_BYTES + 1)
    if len(samples_bytes) > MAX_SAMPLES_BYTES:
        raise ValueError(
            f"samples input exceeds {MAX_SAMPLES_BYTES} byte input limit "
            f"(at least {len(samples_bytes)} bytes read)"
        )
    return samples_bytes.decode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Summarize sanitized numeric samples.")
    parser.add_argument("--samples", required=True, help="path to a JSON list of samples")
    parser.add_argument("--ceiling", required=True, help="finite numeric ceiling")
    args = parser.parse_args(argv)

    try:
        samples_text = _read_samples(args.samples)
        if samples_text.startswith("\ufeff"):
            raise ValueError("samples file must not start with a UTF-8 BOM")
        samples = json.loads(samples_text)
        ceiling = json.loads(args.ceiling)
        summary = summarize_samples(samples, ceiling)
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    print(json.dumps(summary, sort_keys=True, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
