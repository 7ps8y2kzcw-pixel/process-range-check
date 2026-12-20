# Process Range Check

A free GitHub Action that adds deterministic range validation to a process
that is already working. You declare predetermined acceptable ranges for
four metric channels; the Action checks actual values against them and
reports a plain in-range yes/no per channel, a combined state code,
deviation, breach streak and a checksum. A hard breach fails the job.

It runs entirely in your runner. No hosting, no account, no data leaves
your repository, no subscription, no lock-in. Your config and results are
yours.

> Status: early / shadow use recommended. Thresholds are yours to
> calibrate; example ranges are uncalibrated illustrations, not safety
> claims. This is not a safety-critical control system.

## How it works

- Four channels (`channel_a` to `channel_d`), each mapping one metric to a
  predetermined range `[low, high]`. Name the metrics after whatever your
  process already measures.
- Actual inside range → `in_range` (digit 1). Below → `below` (0).
  Above → `above` (2). Missing → `missing` (3), never counted as a pass.
- With every channel reporting, the four digits form a base-3 state code
  (81 possible codes; all in range = code 40). If any channel is missing,
  the code is base-4 (256 possible codes).
- Output includes per-channel `in_range`, signed deviation (in units of
  range span), breach streak (if you pass the previous result), and a
  SHA-256 checksum of the result (a local tamper check, not a signature).
- A channel marked `"hard": true` that is out of range is a `BREACH`
  (exit 1). Missing required metrics produce `INVALID` and exit code 2,
  regardless of whether their channels are marked hard or soft.
- Extra, unconfigured metrics are validated but not evaluated: a finite
  number or `null` leaves the result unchanged. Invalid values (including
  booleans, strings, arrays, objects and non-finite numbers) produce
  `INVALID` (exit 2); they are never coerced. All metric names must be
  non-empty strings.

## Quick start

1. Add a config, e.g. `range-check.json`:

```json
{"config_version": 1, "channels": {
  "channel_a": {"metric": "error_count",     "unit": "count",   "range": [0, 0],   "hard": true},
  "channel_b": {"metric": "failed_tasks",    "unit": "count",   "range": [0, 2],   "hard": true},
  "channel_c": {"metric": "stale_seconds",   "unit": "seconds", "range": [0, 300], "hard": false},
  "channel_d": {"metric": "failed_requests", "unit": "count",   "range": [0, 1],   "hard": false}}}
```

2. Have your process write a metrics file, e.g. `metrics.json`:

```json
{"error_count": 0, "failed_tasks": 1, "stale_seconds": 42, "failed_requests": 0}
```

3. Add the Action to your workflow (pin a release tag or commit SHA):

```yaml
permissions:
  contents: read
steps:
  - uses: actions/checkout@v4
  # ... your existing process writes metrics.json ...
  - uses: OWNER/process-range-check@v1   # placeholder until published
    with:
      config: range-check.json
      metrics: metrics.json
```

The result is printed and written to `range-check-result.json`. To track
breach streaks across runs, pass the previous result file via `previous:`
(for example restored from cache or an artifact).

## Run locally

```bash
python3 validate.py --config examples/config.json --metrics examples/metrics.json
python3 -m unittest discover -s tests -v
```

Python 3 standard library only. No network calls, no dependencies.

## Calibration summary

For already sanitized samples, the optional offline helper reports descriptive
statistics without changing any configured ranges or validator behavior:

```python
from calibration import summarize_samples
summary = summarize_samples([0, 1, 2, 3], ceiling=5)
```

It returns `count`, `min`, `median` (middle value, or mean of the two middle
values), `p95` (nearest-rank: sorted value at rank `ceil(0.95 * count)`),
`max`, and `headroom` (ceiling minus max; negative when exceeded).
`has_zero` and `all_zero` flag zero-valued samples. Input must be a non-empty
list or tuple of finite numbers and a finite numeric ceiling; booleans are
not numbers. Empty or invalid input, or unrepresentable headroom, raises
`ValueError`. The helper does not sanitize samples or recommend thresholds.

## Free core, optional paid packs

The validator Action is free. Optional one-time paid template packs
(agent/tool-call, data-pipeline, release, compliance) may be offered
separately; the core keeps working without them. No subscription is
required.

## What this is not

- Not an AI judge: no model scores anything; ranges are predetermined.
- Not monitoring or hosting: it validates numbers you supply, in your
  runner.
- Not a substitute for tests or checksums; it is a range check on process
  metrics you already produce.
- Missing required metrics produce `INVALID` and exit code 2, regardless
  of whether their channels are marked hard or soft; never a silent pass.

## Licence

Apache-2.0. Full text in `LICENSE`, attribution in `NOTICE`.
Copyright 2026 Chris John Alexander. Paid packs, if offered, are separate
proprietary works.

## Security / support

See `SECURITY.md` and `SUPPORT.md`.

## Update 2026-12-20 — P0 hardening (supersedes quick-start config above)

The quick-start config above is superseded: config now requires
`"config_version": 1` and an explicit `"unit"` per channel. See
`examples/config.json` for the current canonical example.

- Outcomes are explicit: `PASS` / `BREACH` / `INVALID`, with deterministic
  exit codes `0` pass, `1` hard breach, `2` invalid config/input or missing
  metric, `3` internal error. Missing data is `INVALID`, never a pass.
- Config is strictly validated (units, range ordering, unknown keys,
  duplicate metrics) and never silently corrected. Result JSON carries
  `config_version`, `sample_count`, per-channel `reason`, deviation, streak
  and checksum.
- Current validation evidence comes from shadow testing. Production
  reliability has not yet been established. No claim of zero false
  positives or validated swap-in detection is made.

## Update 2026-12-20 — P0 fixes round 2

- Previous-result files are strictly validated (recognised string channel
  names, no duplicates, non-negative integer streaks) before evaluation;
  malformed history is `INVALID` (exit 2), never a fresh streak.
- Range widths / deviations that overflow finite arithmetic are `INVALID`.
- Each JSON input file is limited to 1 MiB (1,048,576 bytes).
- Quick-start config above is the canonical valid example (the earlier
  superseded example is retained in the project archive, not here).

## Conformance corpus

`conformance/cases.json` is a frozen, offline set of fixed inputs with
expected outcome, exit code, state code and streaks (PASS, BREACH and
INVALID, boundaries, missing/malformed input, streak increment). Verify
independently, no network or GitHub Actions needed:

```bash
python3 conformance/run_conformance.py
```

## 5-minute quickstart

Already have a process that works — a CI job, a data pipeline, an agent
loop? Add a deterministic range check beside it, without replacing your
existing observability (it complements tools like OpenTelemetry or
LangGraph; it does not replace them):

1. Pick four numbers your process already produces (error count, failed
   tasks, staleness seconds, cost, latency...).
2. Copy `examples/config.json`, set each channel's metric, unit and
   predetermined acceptable range. Mark the ones that must fail the job
   `"hard": true`.
3. Have your process write those numbers to `metrics.json`.
4. Add one step to your workflow:

```yaml
permissions:
  contents: read
steps:
  - uses: actions/checkout@v4
  # ... your existing process writes metrics.json ...
  - uses: 7ps8y2kzcw-pixel/process-range-check@main  # pin a commit SHA for production
    with:
      config: range-check.json
      metrics: metrics.json
```

5. Read the result: `PASS` (exit 0), `BREACH` (exit 1, hard channel out
   of range) or `INVALID` (exit 2, bad config/input or missing metric —
   never a silent pass), in `range-check-result.json` with per-channel
   reason, deviation, streak and checksum.

Start in shadow: run it with `continue-on-error: true`, watch a week of
results, calibrate your ranges, then let hard breaches fail the job.
Thresholds are yours; the examples are uncalibrated illustrations.
