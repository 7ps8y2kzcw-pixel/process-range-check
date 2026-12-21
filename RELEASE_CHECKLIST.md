# Release checklist

This is a blank procedure, not evidence that a release is ready. Work from
the repository root on the exact candidate commit. Record the date, candidate
SHA, commands, counts, evidence links and PASS/FAIL/BLOCKED for each item in
the release review; do not commit a completed checklist. Any failure or
unresolved blocker stops the release. Repeat checks if the candidate changes.

**Stop:** Tagging, publishing a release, a Marketplace listing and any
announcement each require separate maintainer approval. This checklist
authorises none of them. In a dry run, if any step would create a real tag,
release or publication, abort instead; these actions are out of scope.

## Before release

- [ ] Run `git status --short` and `git rev-parse HEAD`. Expected: a clean
  checkout; record the full candidate SHA and use that same commit for all
  checks below.
- [ ] Run `python3 -m unittest discover -s tests -v`. Expected: all tests pass;
  record the number run and failures.
- [ ] Run `python3 conformance/run_conformance.py`. Expected: all corpus
  cases pass; record the passed/total count and corpus SHA-256.
- [ ] Run `sha256sum -c MANIFEST.sha256` and
  `sha256sum -c conformance/MANIFEST.sha256`. Expected: every entry is OK.
  Compare the root manifest with all tracked files other than itself:
  `comm -3 <(git ls-files | grep -vx MANIFEST.sha256 | LC_ALL=C sort) <(sed 's/^[0-9a-f]*  //' MANIFEST.sha256 | LC_ALL=C sort)`.
  Expected: no output; investigate missing, extra or duplicate entries.
  Run `python3 -m unittest discover -s tests -p 'test_manifest.py' -v`;
  expected: all tests pass, including conformance inventory coverage.
- [ ] Inspect `CHANGELOG.md` against the proposed release and its changes.
  Expected: an entry for the chosen version identifies compatibility and
  behaviour changes, including duplicate JSON keys; BOM/UTF-8 encoding;
  validator 1 MiB and calibration 16 MiB limits; huge-integer INVALID;
  previous-result checksum requirements; and exit codes 0/1/2/3.
- [ ] Choose a version and inspect `git tag -l`. Expected: the version is
  `MAJOR.MINOR.PATCH` and its tag is `vMAJOR.MINOR.PATCH`, with no existing
  tag of that name. Record both; do not create the tag.
- [ ] Inspect every Process Range Check `uses:` example in `README.md`.
  Expected: each uses an actual full 40-character commit SHA, not a
  placeholder, branch or tag; record the SHA and confirm it identifies a
  reviewed, tested commit (`git cat-file -e '<SHA>^{commit}'`).
- [ ] Inspect the release review's shadow evidence references, including the
  [dated shadow evidence](docs/shadow-evidence.md). Expected:
  dated links identify the runs, inputs and observed outcomes; they are
  labelled shadow and do not claim production reliability or proof. If
  evidence is unavailable, record a blocker rather than infer it.
- [ ] Inspect `README.md`, `SECURITY.md` and `SUPPORT.md` and run
  `python3 -m unittest discover -s tests -p 'test_docs_consistency.py' -v`.
  Expected: tests pass; status, supported version, security reporting and
  support boundaries match reality at release time. Verify the advertised
  private vulnerability reporting route is enabled or accurately qualified.
- [ ] Inspect `LICENSE`, `NOTICE`, the README licence section and the root
  manifest. Expected: licence and attribution agree, both files are present
  and both are covered by the verified manifest.
- [ ] Run `python3 -m unittest discover -s tests -p 'test_examples.py' -v`
  and `python3 -m unittest discover -s tests -p 'test_action_contract.py' -v`.
  Expected: all tests pass; examples give PASS/0, BREACH/1 and INVALID/2,
  and the Action input, result-file and exit-propagation contract holds.
- [ ] Follow the [consumer rollback procedure](README.md#consumer-rollback-procedure)
  when preparing guidance. Expected: record the previous reviewed full SHA
  and its verification result. If there is no previous reviewed SHA, record
  that limitation and instruct consumers to disable or remove the Action step.

## After separately approved release

- [ ] Once a release exists, run `git rev-parse 'refs/tags/<tag>^{commit}'`
  after fetching the tag. Expected: the resulting full SHA equals the
  candidate SHA recorded above; otherwise stop and escalate.
- [ ] Inspect any proposed announcement against `CHANGELOG.md`. Expected:
  announce nothing beyond the changelog unless separately approved by a
  maintainer; making any announcement also requires its own approval.
