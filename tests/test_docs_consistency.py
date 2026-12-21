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


if __name__ == "__main__":
    unittest.main()
