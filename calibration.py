"""Offline summaries of sanitized samples; does not change validation thresholds."""
import math
import statistics
from fractions import Fraction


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
