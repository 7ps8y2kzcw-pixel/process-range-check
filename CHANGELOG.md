# Changelog

## Unreleased (pre-publish, 2026-12-20)
- Publish-ready package prepared locally. Not yet published.
- Validator Action: four-channel range check, state code, deviation,
  streak, checksum. Apache-2.0.

## P0 hardening (2026-12-20, unreleased)
- Strict config validation: config_version, explicit units, range ordering,
  unknown-key and duplicate-metric rejection; no silent correction.
- Explicit PASS/BREACH/INVALID outcomes; exit codes 0/1/2/3. Missing metric
  is INVALID (exit 2), previously soft-missing could pass and hard breach
  exited 2 — both superseded.
- Action inputs pass via env, not shell interpolation.
- 21 reproducible tests incl. threshold-regression fixture.
