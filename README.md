# Process Range Check

A free GitHub Action that adds deterministic range validation to a process
that is already working. You declare predetermined acceptable ranges for
four metric channels; the Action checks actual values against them and
reports a plain in-range yes/no per channel, a combined state code,
deviation, breach streak and a checksum. A hard breach fails the job.

It runs entirely in your runner. No hosting, no account, no data leaves
your repository, no subscription, no lock-in. Your config and results are
yours.

> Status: early / shadow-use only. Not production-ready and not a
> safety-critical control. Thresholds are yours to calibrate; example
> ranges are uncalibrated illustrations.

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

1. Copy `examples/config.json` to `range-check.json` and set each metric,
   explicit unit and predetermined range. Mark channels that must fail the
   job on a breach `"hard": true`. The example config is:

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

3. Add the Action to your workflow, pinned to the following reviewed commit
   by its full SHA. This pin does not claim a release or tag, production
   readiness, or the latest code:

```yaml
permissions:
  contents: read
steps:
  - uses: actions/checkout@v4
  # ... your existing process writes metrics.json ...
  - uses: 7ps8y2kzcw-pixel/process-range-check@003a3fc48338398227cf437bba0a3788d089d6c5
    with:
      config: range-check.json
      metrics: metrics.json
```

The README cannot contain the SHA of the merge commit that introduces this
README change itself, so this pin may lag a docs-only merge. Update it in a
follow-up reviewed change to the then-current reviewed `main` or release
commit. Before merging that update, verify that the full SHA resolves to the
intended commit. Never use a branch or short SHA in this example.

The result is printed and written to `range-check-result.json`: `PASS`
(exit 0), `BREACH` (exit 1, hard channel out of range), `INVALID` (exit 2,
invalid config/input or missing metric), or `ERROR` (exit 3, internal error).
To track breach streaks across runs, pass the previous result file via
`previous:` (for example restored from cache or an artifact).

Previous-result objects containing `channels` must have a valid `checksum`.
Remove the top-level `checksum` key to get the payload, then serialize it with
`json.dumps(payload, sort_keys=True, allow_nan=False)`. All other options use
Python defaults: `separators=(', ', ': ')`, `ensure_ascii=True`, and
`indent=None`; keys are sorted at every nesting level. Encode the resulting
string as UTF-8 bytes and compute its SHA-256 hexadecimal digest. This is
Python `json` serialization, not RFC 8785 / JCS canonicalization, and it is not
byte-for-byte interoperable with JCS implementations (including number
formatting, which follows Python `json`). A missing or mismatched checksum is
`INVALID` (exit 2). For compatibility, `{}` and partial mappings such as
`{"channel_b": {"streak": 2}}` remain accepted without a checksum; missing
channels start at zero. These mappings have no integrity check. Checksums are
tamper-evidence checks, not signatures: anyone who can edit a result can also
recompute its checksum.

Start in shadow with `continue-on-error: true`, observe results and calibrate
your ranges before letting hard breaches fail the job. The example ranges are
uncalibrated illustrations.

The Action needs no secrets; do not provide any. See
[`SECURITY.md`](SECURITY.md) for security guidance, including checksum
limitations and handling result files as untrusted input.

## Consumer rollback procedure

1. Before changing the pin, record the current full 40-character SHA as the
   previous SHA and record the candidate new full 40-character SHA. Never use
   a branch, tag, or short SHA as the rollback target. Before the upgrade,
   record the baseline run URL or identifier, outcome/conclusion, exit code,
   and full Action pin from a previously verified workflow run that used the
   previous SHA.
2. Verify both SHAs resolve to the intended commits before relying on them.
   Step 2 in short: sanity-check each SHA on its commit page; take the
   trusted tip only from an independent review record; fetch the reviewed
   branch explicitly (for single-branch clones use the explicit refspec
   below) and confirm the clone is full-history and fresh;
   confirm every SHA resolves and is reachable from the trusted tip. Any
   check that fails means stop. Stopping is the expected outcome when no
   independent review record exists.
   For each SHA, inspect the repository's commit page at
   `https://github.com/7ps8y2kzcw-pixel/process-range-check/commit/<SHA>`
   and compare the displayed full 40-character SHA character-for-character
   with the recorded SHA; confirm the commit contents match the intended
   commit. Record one trusted reviewed-history tip's full 40-character SHA
   from an independent trusted review record for both the previous and
   candidate SHAs, and verify it character-for-character against that record.
   For example, use the merged PR's recorded merge commit or a maintainer
   review record separate from the page or clone being checked. Do not take
   the tip from the same untrusted commit page or clone being checked. Confirm
   the merged PR or review record covers each SHA; otherwise stop.

   In a full-history clone of this Action repository, confirm the `origin`
   URL is `https://github.com/7ps8y2kzcw-pixel/process-range-check.git`;
   accept an equivalent SSH form only if it identifies the same owner and
   repository exactly. Then fetch first with
   `git fetch origin '<reviewed-branch>'`, which under the default fetch
   refspec updates `refs/remotes/origin/<reviewed-branch>`. A single-branch
   clone may not have that refspec or that remote-tracking ref; in that
   case fetch with the explicit refspec
   `git fetch origin '+refs/heads/<reviewed-branch>:refs/remotes/origin/<reviewed-branch>'`.
   If `refs/remotes/origin/<reviewed-branch>` still cannot be resolved
   after the fetch, stop: the freshness check fails closed rather than
   guessing. The fetch itself must exit 0; if it exits non-zero, stop
   before any freshness comparison, because a remote-tracking ref left
   over from an earlier fetch could otherwise resolve and look fresh.
   This exit-0 requirement applies equally to the explicit-refspec fetch
   above. Run
   `git rev-parse --is-shallow-repository`; it must print `false`. The
   `<reviewed-branch>` is the branch the trusted PR was merged into. To check
   freshness, compare the full SHA from
   `git ls-remote origin 'refs/heads/<reviewed-branch>'` with
   `git rev-parse --verify 'refs/remotes/origin/<reviewed-branch>^{commit}'`;
   both must return full 40-character SHAs that match character-for-character.
   Refuse shallow or stale verification; if the fetch or either check fails,
   stop.

   For each recorded SHA, run `git rev-parse --verify '<SHA>^{commit}'`;
   its output must equal the recorded full SHA character-for-character.
   Likewise, run `git rev-parse --verify '<trusted-tip-SHA>^{commit}'` and
   compare its output character-for-character with the recorded tip. Confirm
   the trusted tip equals or is an ancestor of the verified
   `origin/<reviewed-branch>` head by running
   `git merge-base --is-ancestor '<trusted-tip-SHA>' 'refs/remotes/origin/<reviewed-branch>'`.
   Exit 0 is required; exit 1 means not reachable, so stop; any other non-zero
   exit means an error, so stop.
   Verify each commit is reachable from reviewed branch or PR history: run
   `git merge-base --is-ancestor '<SHA>' '<trusted-tip-SHA>'` for each SHA
   against the same trusted tip. Exit 0 means reachable; exit 1 means not
   reachable, so stop; any other non-zero exit means an error, so stop. Both
   commands must exit 0. Ancestor-of-tip proves only that a commit is
   contained in history up to the reviewed tip, not that it was reviewed.
   Freshness and ancestry checks confirm reachability only; the trusted tip
   SHA itself must come from an independent record. A resolving commit page
   alone is not proof of reviewed history. The commit-page check is only a
   sanity check; the ancestry check against the independently recorded
   trusted tip is the actual gate. If either SHA, trusted tip, or its
   reachability cannot be verified, stop; do not upgrade or rely on it for
   rollback. If the previous SHA is not an ancestor of the single trusted tip,
   including after divergence or a force-push, the procedure stops by design:
   disable or remove the Action step, or obtain a new independently reviewed
   record and repeat the checks. Do not invent a tip.
3. If rollback is needed, re-pin the Action's `uses:` line to exactly the
   recorded previous full SHA. Change nothing else in the same step; keep
   config and metrics unchanged so the rollback is attributable. Before
   committing or running, inspect the diff and compare the SHA in the edited
   `uses:` line character-for-character with the recorded previous full SHA.
   If it differs, correct it and check again.
4. Commit the verified re-pin, then trigger a new workflow run from that
   updated workflow revision. Do not use “Re-run jobs” on the original
   upgraded run: it uses the original candidate pin and does not verify the
   rollback pin. Confirm the new run's `uses:` line contains the recorded
   previous full SHA before comparing its outcome/conclusion and exit code
   with the recorded baseline run. The baseline must exist from a workflow
   run that used that previous SHA; if no baseline exists, stop and disable
   or remove the Action step. If the expected outcome and exit behaviour do
   not return, stop and escalate rather than trying random SHAs.

If there is no previous reviewed SHA, including when starting from the
current unreleased state, disable or remove the Action step instead of
inventing a rollback target.

Rollback restores only the earlier pinned code; it is not a release. The
Action remains not production-ready; rollback does not make any version ready
for production. It does not fix config, metrics, thresholds, or runner
problems.

## Run locally

```bash
python3 validate.py --config examples/config.json --metrics examples/metrics.json
python3 -m unittest discover -s tests -v
```

### Shipped example outcomes

These files contain synthetic data. Each outcome uses `examples/config.json`;
the config row uses `examples/metrics.json` as its metrics input.

| Example file | Expected outcome | Exit |
| --- | --- | --- |
| `examples/config.json` | PASS | 0 |
| `examples/metrics.json` | PASS | 0 |
| `examples/metrics-breach.json` | expected BREACH | 1 |
| `examples/metrics-invalid.json` | expected INVALID | 2 |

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

Run the same summary from the command line with a JSON file containing the
sample list and a JSON numeric ceiling:

```bash
python3 calibration.py --samples samples.json --ceiling 5
```

The CLI prints a deterministic JSON summary. Invalid or empty input exits
nonzero with an error on stderr.

Calibration samples are limited to 16 MiB (16,777,216 bytes), independently
of the validator's 1 MiB JSON-file limit. Calibration samples can contain many
numeric values, so this larger cap accommodates substantially larger datasets;
the largest in-repository calibration sample list has 20 values (about 71
bytes as JSON), making the cap far more than four times that example. If a
legitimate samples file exceeds the cap, split or downsample it. Raising the
cap requires a reviewed code change; there is no CLI override.

## JSON encoding compatibility

Config, metrics, previous-result and calibration samples files must be
UTF-8 JSON without a leading BOM. A UTF-8 BOM, invalid UTF-8 or another
encoding such as UTF-16 is rejected, not stripped or converted. The
validator returns `INVALID` (exit 2); calibration exits 2 with an error on
stderr. Calibration input exceeding 16 MiB is also rejected as invalid (exit
2), rather than being read without a size bound. This preserves the existing
BOM rejection; producers that add a BOM must write UTF-8 without it.
Non-ASCII UTF-8 text inside JSON strings remains supported.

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

Supported version: latest release only. Support is best-effort with no SLA;
forks are unsupported, and custom threshold tuning or workflow debugging are
out of scope. See [`SUPPORT.md`](SUPPORT.md). For vulnerability reporting,
follow [`SECURITY.md`](SECURITY.md).

## Validation and limits

- Config is strictly validated (units, range ordering, unknown keys,
  duplicate metrics) and never silently corrected. Result JSON carries
  `config_version`, `sample_count`, per-channel `reason`, deviation, streak
  and checksum.
- Previous-result files are strictly validated (recognised string channel
  names, no duplicates, non-negative integer streaks) before evaluation;
  malformed history is `INVALID` (exit 2), never a fresh streak.
- Range widths / deviations that overflow finite arithmetic are `INVALID`.
- Each JSON input file is limited to 1 MiB (1,048,576 bytes).
- Duplicate JSON object keys at any depth in config, metrics or previous-result
  files are `INVALID` (exit 2); previously the last value was silently used.
- See the [dated shadow evidence](docs/shadow-evidence.md) for scheduled
  fixture/contract validation and its limits. Reliability has not yet been
  established. No claim of zero false positives or validated swap-in detection
  is made.

## Conformance corpus

`conformance/cases.json` is a frozen, offline set of fixed inputs with
expected outcome, exit code, state code and streaks (PASS, BREACH and
INVALID, boundaries, missing/malformed input, streak increment). Verify
independently, no network or GitHub Actions needed:

```bash
python3 conformance/run_conformance.py
```
