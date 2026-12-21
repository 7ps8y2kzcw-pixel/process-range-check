# Security policy

## Scope and design

- Status: early / shadow-use only. Not production-ready and not a
  safety-critical control.
- Supported version: latest release only.
- The Action runs only in your GitHub runner. It makes no network calls,
  reads only the config/metrics/previous files you name, and writes
  `range-check-result.json`. It needs no secrets and should never be
  given any.
- Standard-library Python only; no third-party dependencies.
- Config and metrics are data. A hostile metrics file can at most produce
  a breach result or a parse error; it cannot execute code. Treat result
  files as untrusted input in downstream steps (parse JSON, never `eval`).
- The checksum is a tamper-evidence check, not a signature; anyone who can
  edit a result can also recompute it. It proves nothing about who produced
  the metrics.

## Recommended use

- Pin a commit from the latest release by its full SHA, not a moving branch
  or tag.
- Run with least-privilege `permissions: contents: read` unless your
  workflow needs more for other steps.
- Keep hard ranges predetermined and version-controlled; changing a range
  to make a failing run pass defeats the purpose. Adapt thresholds
  slowly, between runs, with the change reviewed like code.
- Missing required metrics produce `INVALID` and exit code 2, regardless
  of whether their channels are marked hard or soft. Do not suppress this
  by writing default values when a producer is down.

## Reporting a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/7ps8y2kzcw-pixel/process-range-check/security/advisories/new)
for exploitable flaws; do not open a public issue. The maintainer must
enable or verify private vulnerability reporting for this repository; its
availability has not been confirmed. No bug bounty is offered.

## Support

For the support boundary, see [SUPPORT.md](SUPPORT.md).

## Update 2026-12-20
- Action inputs are passed through environment variables, never interpolated
  into the shell script, so hostile filenames cannot inject commands.
- The Action needs no secrets and no write permission; `contents: read`
  suffices. Config/metrics are treated as untrusted data and strictly
  validated before evaluation.

## Update 2026-12-20 — input bounds
- Each JSON input file (config, metrics, previous) is limited to 1 MiB
  (1,048,576 bytes); larger or deeply nested input is `INVALID` (exit 2).
- Previous-result history is strictly validated; malformed history never
  resets streaks silently.
