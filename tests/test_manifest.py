import hashlib
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parent.parent


class ManifestIntegrity(unittest.TestCase):
    def assert_manifest(self, manifest, required):
        entries = {}
        for line in (ROOT / manifest).read_text(encoding="utf-8").splitlines():
            match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
            self.assertIsNotNone(match, f"Invalid manifest entry: {line!r}")
            digest, name = match.groups()
            self.assertNotIn(name, entries, f"Duplicate manifest entry: {name}")
            entries[name] = digest

        self.assertFalse(required - entries.keys(), f"Missing entries: {sorted(required - entries.keys())}")
        for name, digest in sorted(entries.items()):
            with self.subTest(path=name):
                path = ROOT / name
                self.assertTrue(path.is_file(), f"Missing file: {name}")
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_manifest_covers_release_files_and_matches_hashes(self):
        required = {
            "validate.py",
            "calibration.py",
            "action.yml",
            "README.md",
            "SECURITY.md",
            "SUPPORT.md",
            "CHANGELOG.md",
            "LICENSE",
            "NOTICE",
            "RELEASE_CHECKLIST.md",
            ".gitignore",
        }
        for directory in (".github/workflows", "conformance", "docs", "examples",
                          "github/workflows", "tests"):
            required.update(
                path.relative_to(ROOT).as_posix()
                for path in (ROOT / directory).rglob("*")
                if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
            )

        self.assert_manifest("MANIFEST.sha256", required)

    def test_conformance_manifest_covers_files_and_matches_hashes(self):
        required = {
            "conformance/cases.json",
            "conformance/run_conformance.py",
            "tests/test_conformance.py",
        }
        required.update(
            path.relative_to(ROOT).as_posix()
            for path in (ROOT / "conformance").rglob("*")
            if path.is_file() and path != ROOT / "conformance/MANIFEST.sha256"
            and "__pycache__" not in path.parts and path.suffix != ".pyc"
        )
        self.assert_manifest("conformance/MANIFEST.sha256", required)


if __name__ == "__main__":
    unittest.main()
