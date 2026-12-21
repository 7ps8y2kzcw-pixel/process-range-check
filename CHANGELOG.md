# Changelog

## 0.1.0 (unreleased)

Prepared 2026-12-21. Version 0.1.0 is not released, tagged, or published.
Status remains early / shadow-use only, not production-ready.

- Four-channel predetermined range check; PASS, BREACH, INVALID and ERROR
  have exit codes 0, 1, 2 and 3 respectively. A missing required metric
  is INVALID, never a pass.
- Strict config validation requires `config_version`, explicit units and
  ordered ranges; unknown keys and duplicate metrics are rejected, with no
  silent correction.
- Duplicate JSON keys at any depth in validator config, metrics or
  previous-result files are INVALID. JSON files must be UTF-8 without a
  leading BOM. Validator JSON inputs are limited to 1 MiB per file;
  calibration sample files are limited to 16 MiB.
- Huge integers that cannot be represented as finite numbers, non-finite
  numbers and other invalid inputs are INVALID without coercion.
- Full previous-result objects with `channels` require a matching checksum;
  legacy empty and channel-to-streak mappings remain accepted. The checksum
  is tamper-evidence, not a signature. Canonicalisation uses the Python JSON
  serialization documented in the [README](README.md), not RFC 8785 / JCS.
- Includes an offline calibration helper and conformance corpus. The
  [dated shadow evidence](docs/shadow-evidence.md) is fixture/contract
  validation only, not a real consumer deployment or production proof.

## Public repository and verification (2026-12-20, unreleased)
- Previous-result objects with `channels` now require a matching checksum;
  unsigned empty and channel-to-streak mappings remain supported.
- Documented and tested the existing UTF-8-only, no-leading-BOM policy for
  config, metrics, previous-result and calibration samples files.
- Config, metrics and previous-result JSON with duplicate object keys at any
  depth now produce INVALID (exit 2) instead of silently using the last value.
- Repository is publicly available; package release status remains unreleased.
- Added coverage for hard latency limits, hard zero-width ranges, valid and
  invalid extra metrics, and breach streak increments and resets.
- Added an offline calibration summary helper; mixed integer/float headroom
  precision is covered.
- Calibration CLI sample files are now limited to 16 MiB; oversized input
  exits INVALID (2) before decoding or parsing.
- The offline conformance runner verifies the fixed expected outcomes,
  exit codes, state codes and streaks.

## Unreleased (2026-12-20)
- Publish-ready package prepared locally; repository is now public.
- Validator Action: four-channel range check, state code, deviation,
  streak, checksum. Apache-2.0.
- Consolidated the README quickstarts into one current example.

## P0 hardening (2026-12-20, unreleased)
- Strict config validation: config_version, explicit units, range ordering,
  unknown-key and duplicate-metric rejection; no silent correction.
- Explicit PASS/BREACH/INVALID outcomes; exit codes 0/1/2/3. Missing metric
  is INVALID (exit 2), previously soft-missing could pass and hard breach
  exited 2 — both superseded.
- Action inputs pass via env, not shell interpolation.
- 21 reproducible tests incl. threshold-regression fixture.

## P0 fixes round 2 (2026-12-20, unreleased)
- Previous-result strict validation; extreme finite range/deviation
  overflow is INVALID; 1 MiB JSON input limit; canonical README example;
  missing-metric terminology standardised (INVALID exit 2, hard or soft).
- 33 tests (21 prior + 12 new). Integration workflow added for CI exercise
  of PASS/BREACH/INVALID through the composite Action.

## Conformance corpus (2026-12-20, unreleased)
- Offline conformance corpus v1: 10 fixed cases (PASS/BREACH/INVALID,
  inclusive boundaries, missing/malformed input, streak increment) with
  expected outcome/exit/state/streaks and a local runner; corpus SHA-256
  printed by the runner. 34 tests total.
