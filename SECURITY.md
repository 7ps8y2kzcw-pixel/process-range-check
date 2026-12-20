# Security policy

## Scope and design

- The Action runs only in your GitHub runner. It makes no network calls,
  reads only the config/metrics/previous files you name, and writes
  `range-check-result.json`. It needs no secrets and should never be
  given any.
- Standard-library Python only; no third-party dependencies.
- Config and metrics are data. A hostile metrics file can at most produce
  a breach result or a parse error; it cannot execute code. Treat result
  files as untrusted input in downstream steps (parse JSON, never `eval`).
- The checksum detects result tampering after the fact; it is not a
  signature and proves nothing about who produced the metrics.

## Recommended use

- Pin the Action to a full commit SHA (or a reviewed release tag), not a
  moving branch.
- Run with least-privilege `permissions: contents: read` unless your
  workflow needs more for other steps.
- Keep hard ranges predetermined and version-controlled; changing a range
  to make a failing run pass defeats the purpose. Adapt thresholds
  slowly, between runs, with the change reviewed like code.
- Missing required metrics produce `INVALID` and exit code 2, regardless
  of whether their channels are marked hard or soft. Do not suppress this
  by writing default values when a producer is down.

## Reporting a vulnerability

Until a public repository exists, report privately to the maintainer.
After publishing: use GitHub private vulnerability reporting on the repo;
do not open a public issue for an exploitable flaw. No bug bounty is
offered. Supported version: latest release only.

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
