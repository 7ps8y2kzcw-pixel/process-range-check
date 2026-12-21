from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parent.parent


class DocsConsistency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
        cls.support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        cls.changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    def test_unreleased_010_changelog_contract(self):
        sections = re.split(r"(?m)^## ", self.changelog)
        self.assertGreater(len(sections), 2)
        heading, _, entry = sections[1].partition("\n")
        self.assertEqual(heading, "0.1.0 (unreleased)")
        text = " ".join(entry.split())
        for statement in (
            "Version 0.1.0 is not released, tagged, or published.",
            "early / shadow-use only, not production-ready",
            "Four-channel predetermined range check",
            "PASS, BREACH, INVALID and ERROR have exit codes 0, 1, 2 and 3",
            "A missing required metric is INVALID, never a pass",
            "Strict config validation requires `config_version`, explicit units and ordered ranges",
            "unknown keys and duplicate metrics are rejected, with no silent correction",
            "Duplicate JSON keys at any depth in validator config, metrics or previous-result files are INVALID",
            "UTF-8 without a leading BOM",
            "Validator JSON inputs are limited to 1 MiB per file",
            "calibration sample files are limited to 16 MiB",
            "Huge integers that cannot be represented as finite numbers, non-finite numbers and other invalid inputs are INVALID without coercion",
            "Full previous-result objects with `channels` require a matching checksum",
            "legacy empty and channel-to-streak mappings remain accepted",
            "checksum is tamper-evidence, not a signature",
            "Python JSON serialization documented in the [README](README.md), not RFC 8785 / JCS",
            "offline calibration helper and conformance corpus",
            "fixture/contract validation only, not a real consumer deployment or production proof",
        ):
            with self.subTest(statement=statement):
                self.assertIn(statement, text)
        self.assertNotRegex(text, r"(?i)(?<!not )production-ready")
        self.assertNotRegex(
            text,
            r"(?i)\b(?:0\.1\.0|this version|it)\s+"
            r"(?:is|was|has been)\s+(?:released|tagged|published)\b",
        )

    def test_status_and_supported_version_agree(self):
        for document in (self.security, self.support, self.readme):
            with self.subTest(document=document[:40]):
                self.assertIn("early / shadow-use only", document)
                self.assertIn("latest release only", document)
                self.assertIn("not production-ready", document.lower())
                self.assertRegex(
                    document.lower(),
                    r"not\s+(?:a\s+)?(?:>\s*)?safety-critical\s+control",
                )

    def test_security_reporting_route_is_canonical(self):
        route = "https://github.com/7ps8y2kzcw-pixel/process-range-check/security/advisories/new"
        self.assertIn(route, self.security)
        self.assertNotIn(route, self.support + self.readme)
        self.assertIn("[SECURITY.md](SECURITY.md)", self.support)
        self.assertIn("[`SECURITY.md`](SECURITY.md)", self.readme)
        self.assertIn("[SUPPORT.md](SUPPORT.md)", self.security)
        self.assertIn("availability has not been confirmed", self.security)
        self.assertNotIn("Until a public repository exists", self.security)
        self.assertIn("non-security bugs", self.support)

    def test_safe_use_and_support_boundary_are_stated(self):
        self.assertIn("full SHA", self.security)
        self.assertIn("full SHA", self.readme)
        self.assertRegex(self.security, r"permissions:\s+contents: read")
        self.assertRegex(self.readme, r"permissions:\s+contents: read")
        self.assertIn("needs no secrets", self.security)
        self.assertIn("needs no secrets", self.readme)
        self.assertRegex(self.security, r"not a\s+signature")
        self.assertIn("not a signature", self.readme)
        self.assertIn("untrusted input", self.security)
        self.assertIn("untrusted input", self.readme)
        self.assertIn("No SLA", self.support)
        self.assertIn("Best-effort only", self.support)
        self.assertIn("forks", self.support)
        self.assertIn("custom threshold tuning", self.support)
        self.assertIn("workflow debugging", self.support)

    def test_checksum_canonicalization_is_exactly_documented(self):
        readme = " ".join(self.readme.split())
        for statement in (
            "`json.dumps(payload, sort_keys=True, allow_nan=False)`",
            "`separators=(', ', ': ')`",
            "`ensure_ascii=True`",
            "`indent=None`",
            "keys are sorted at every nesting level",
            "UTF-8 bytes",
            "SHA-256 hexadecimal digest",
            "not RFC 8785 / JCS canonicalization",
            "not byte-for-byte interoperable with JCS implementations",
            "number formatting, which follows Python `json`",
            "anyone who can edit a result can also recompute its checksum",
        ):
            with self.subTest(statement=statement):
                self.assertIn(statement, readme)
        self.assertIn(
            "tamper-evidence check, not a signature; anyone who can edit a result "
            "can also recompute it",
            " ".join(self.security.split()),
        )

    def test_no_positive_production_or_guarantee_claims(self):
        documents = self.security + self.support + self.readme
        self.assertNotRegex(documents, r"(?i)(?<!not )production-ready")
        self.assertNotRegex(
            documents,
            r"(?i)\b(?:we|this project|the action) guarantees?\b|"
            r"\bguaranteed (?:safe|reliable|support)\b",
        )

    def test_consumer_rollback_procedure_and_checklist(self):
        section = self.readme.split("## Consumer rollback procedure\n", 1)[1]
        section = section.split("\n## ", 1)[0]
        text = " ".join(section.split())
        statements = (
            "Before changing the pin, record the current full 40-character SHA as the "
            "previous SHA and record the candidate new full 40-character SHA.",
            "Never use a branch, tag, or short SHA as the rollback target.",
            "Before the upgrade, record the baseline run URL or identifier, "
            "outcome/conclusion, exit code, and full Action pin from a previously "
            "verified workflow run that used the previous SHA.",
            "Verify both SHAs resolve to the intended commits before relying on them.",
            "Step 2 in short: sanity-check each SHA on its commit page; take the "
            "trusted tip only from an independent review record; fetch the reviewed "
            "branch explicitly (for single-branch clones use the explicit refspec "
            "below) and confirm the clone is full-history and fresh; "
            "confirm every SHA resolves and is reachable from the trusted tip.",
            "Any check that fails means stop.",
            "Stopping is the expected outcome when no independent review record exists.",
            "compare the displayed full 40-character SHA character-for-character with "
            "the recorded SHA; confirm the commit contents match the intended commit.",
            "Record one trusted reviewed-history tip's full 40-character SHA "
            "from an independent trusted review record for both the previous and "
            "candidate SHAs, and verify it character-for-character against that record.",
            "For example, use the merged "
            "PR's recorded merge commit or a maintainer review record separate from the "
            "page or clone being checked.",
            "Do not take the tip from the same untrusted commit page or clone being checked.",
            "Confirm the merged PR or review record covers each SHA; otherwise stop.",
            "In a full-history clone of this Action repository, confirm the `origin` URL "
            "is `https://github.com/7ps8y2kzcw-pixel/process-range-check.git`; accept an "
            "equivalent SSH form only if it identifies the same owner and repository exactly.",
            "Then fetch first with `git fetch origin '<reviewed-branch>'`, which under "
            "the default fetch refspec updates `refs/remotes/origin/<reviewed-branch>`.",
            "A single-branch clone may not have that refspec or that remote-tracking "
            "ref; in that case fetch with the explicit refspec "
            "`git fetch origin '+refs/heads/<reviewed-branch>:refs/remotes/origin/<reviewed-branch>'`.",
            "If `refs/remotes/origin/<reviewed-branch>` still cannot be resolved "
            "after the fetch, stop: the freshness check fails closed rather than guessing.",
            "The fetch itself must exit 0; if it exits non-zero, stop before any "
            "freshness comparison, because a remote-tracking ref left over from an "
            "earlier fetch could otherwise resolve and look fresh.",
            "This exit-0 requirement applies equally to the explicit-refspec fetch above.",
            "Run `git rev-parse --is-shallow-repository`; it must print `false`.",
            "The `<reviewed-branch>` is the branch the trusted PR was merged into.",
            "To check freshness, compare the full SHA from "
            "`git ls-remote origin 'refs/heads/<reviewed-branch>'` with "
            "`git rev-parse --verify 'refs/remotes/origin/<reviewed-branch>^{commit}'`; "
            "both must return full 40-character SHAs that match character-for-character.",
            "Refuse shallow or stale verification; if the fetch or either check fails, stop.",
            "For each recorded SHA, run `git rev-parse --verify '<SHA>^{commit}'`; "
            "its output must equal the recorded full SHA character-for-character.",
            "Likewise, run `git rev-parse --verify '<trusted-tip-SHA>^{commit}'` "
            "and compare its output character-for-character with the recorded tip.",
            "Confirm the trusted tip equals or is an ancestor of the verified "
            "`origin/<reviewed-branch>` head by running "
            "`git merge-base --is-ancestor '<trusted-tip-SHA>' "
            "'refs/remotes/origin/<reviewed-branch>'`.",
            "Exit 0 is required; exit 1 means not reachable, so stop; any other non-zero "
            "exit means an error, so stop.",
            "Verify each commit is reachable from reviewed branch or PR history: run "
            "`git merge-base --is-ancestor '<SHA>' '<trusted-tip-SHA>'` for each "
            "SHA against the same trusted tip.",
            "Exit 0 means reachable; exit 1 means not reachable, so stop; any other "
            "non-zero exit means an error, so stop.",
            "Both commands must exit 0.",
            "Ancestor-of-tip proves only that a commit is contained in history up to "
            "the reviewed tip, not that it was reviewed.",
            "Freshness and ancestry checks confirm reachability only; the trusted tip "
            "SHA itself must come from an independent record.",
            "A resolving commit page alone is not proof of reviewed history.",
            "The commit-page check is only a sanity check; the ancestry check "
            "against the independently recorded trusted tip is the actual gate.",
            "If either SHA, trusted tip, or its reachability cannot be verified, stop; "
            "do not upgrade or rely on it for rollback.",
            "If the previous SHA is not an ancestor of the single trusted tip, including "
            "after divergence or a force-push, the procedure stops by design: disable or "
            "remove the Action step, or obtain a new independently reviewed record and "
            "repeat the checks.",
            "Do not invent a tip.",
            "re-pin the Action's `uses:` line to exactly the recorded previous full SHA.",
            "Change nothing else in the same step; keep config and metrics unchanged "
            "so the rollback is attributable.",
            "Before committing or running, inspect the diff and compare the SHA in the "
            "edited `uses:` line character-for-character with the recorded previous full SHA.",
            "If it differs, correct it and check again.",
            "Commit the verified re-pin, then trigger a new workflow run from that "
            "updated workflow revision.",
            "Do not use “Re-run jobs” on the original upgraded run: it uses the original "
            "candidate pin and does not verify the rollback pin.",
            "Confirm the new run's `uses:` line contains the recorded previous full SHA "
            "before comparing its outcome/conclusion and exit code with the recorded baseline run.",
            "The baseline must exist from a workflow run that used that previous SHA; if no "
            "baseline exists, stop and disable or remove the Action step.",
            "If the expected outcome and exit behaviour do not return, stop and escalate "
            "rather than trying random SHAs.",
            "If there is no previous reviewed SHA, including when starting from the current "
            "unreleased state, disable or remove the Action step instead of inventing a rollback target.",
            "Rollback restores only the earlier pinned code; it is not a release.",
            "The Action remains not production-ready; rollback does not make any version "
            "ready for production.",
            "It does not fix config, metrics, thresholds, or runner problems.",
        )
        position = 0
        for statement in statements:
            with self.subTest(statement=statement):
                position = text.index(statement, position) + len(statement)
        self.assertIn(
            "https://github.com/7ps8y2kzcw-pixel/process-range-check/commit/<SHA>",
            text,
        )
        self.assertNotRegex(text, r"(?i)(?<!not )production-ready")
        self.assertNotRegex(
            text,
            r"(?i)\b(?:0\.1\.0|this version|it)\s+"
            r"(?:is|was|has been)\s+(?:released|tagged|published)\b",
        )

        checklist = (ROOT / "RELEASE_CHECKLIST.md").read_text(encoding="utf-8")
        self.assertIn(
            "- [ ] Follow the [consumer rollback procedure](README.md#consumer-rollback-procedure)",
            checklist,
        )
        self.assertIn(
            "record the previous reviewed full SHA and its verification result",
            " ".join(checklist.split()),
        )
        self.assertIn("each require separate maintainer approval", " ".join(checklist.split()))
        self.assertNotRegex(checklist, r"(?m)^- \[[xX]\]")

    def test_dated_shadow_evidence_and_scope(self):
        evidence = (ROOT / "docs/shadow-evidence.md").read_text(encoding="utf-8")
        text = " ".join(evidence.split())
        for statement in (
            "fixture/contract shadow validations of the committed sanitised sample",
            "not live monitoring of changing external conditions",
            "not a real consumer deployment",
            "not proof of production reliability, safety, false-positive rate or detection quality",
            "Scheduled payload check",
            "`examples/config.json` and `examples/metrics.json`",
            "Each completed successfully, including the validation step.",
        ):
            with self.subTest(statement=statement):
                self.assertIn(statement, text)
        self.assertNotRegex(evidence, r"(?i)(?<!not )production-ready")
        self.assertNotRegex(
            evidence,
            r"(?i)\b(?:proven|guaranteed|established)\s+"
            r"(?:production\s+)?(?:reliability|safety|detection quality)\b",
        )
        runs = (
            ("2026-12-20T20:11:14Z", "3a958cb241fa0c2c9232ff0f81c30fc38254ff35", "50674134104"),
            ("2026-12-20T23:38:07Z", "620e229662b92089cbc4a066e4be913577b438c7", "50695799726"),
            ("2026-12-21T02:43:02Z", "0870546bc1a7613ff447b65d7fbfc0b66ff32baa", "50716174751"),
            ("2026-12-21T09:45:39Z", "cfba9c431d74bfd5ee7975ce4826d146b7c46aae", "50773126000"),
        )
        for date, sha, run in runs:
            with self.subTest(run=run):
                self.assertIn(
                    f"| {date} | `{sha}` | Success | "
                    "https://github.com/7ps8y2kzcw-pixel/process-range-check/"
                    f"actions/runs/{run} |",
                    evidence,
                )
        link = "[dated shadow evidence](docs/shadow-evidence.md)"
        self.assertIn(link, self.readme.split("## Validation and limits", 1)[1])
        checklist = (ROOT / "RELEASE_CHECKLIST.md").read_text(encoding="utf-8")
        self.assertIn(link, checklist)
        self.assertNotRegex(checklist, r"(?m)^- \[[xX]\]")


if __name__ == "__main__":
    unittest.main()
