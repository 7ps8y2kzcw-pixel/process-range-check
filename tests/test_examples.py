import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = {
    "config.json": ("PASS", 0, "metrics.json"),
    "metrics.json": ("PASS", 0, "metrics.json"),
    "metrics-breach.json": ("BREACH", 1, "metrics-breach.json"),
    "metrics-invalid.json": ("INVALID", 2, "metrics-invalid.json"),
}


class ShippedExamples(unittest.TestCase):
    def test_inventory_and_documented_outcomes(self):
        files = {
            path.relative_to(ROOT / "examples").as_posix()
            for path in (ROOT / "examples").rglob("*")
            if path.is_file()
        }
        self.assertEqual(files, set(EXAMPLES))

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        section = readme.split("### Shipped example outcomes\n", 1)[1]
        section = section.split("\n## ", 1)[0]
        rows = re.findall(r"^\| `examples/.*$", section, re.MULTILINE)
        expected = []
        for name, (outcome, exit_code, _) in EXAMPLES.items():
            label = outcome if outcome == "PASS" else f"expected {outcome}"
            expected.append(f"| `examples/{name}` | {label} | {exit_code} |")
        self.assertCountEqual(rows, expected)

    def test_examples_are_json_without_home_paths(self):
        for name in EXAMPLES:
            with self.subTest(example=name):
                text = (ROOT / "examples" / name).read_text(encoding="utf-8")
                data = json.loads(text)
                normalized = json.dumps(data, ensure_ascii=False).replace("\\\\", "/")
                self.assertNotRegex(
                    normalized,
                    r'(?i)(?:/home(?:/|")|/users(?:/|")|/root(?:/|")|'
                    r'[a-z]:/users(?:/|"))',
                )

    def test_cli_outcomes(self):
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        for name, (outcome, exit_code, metrics) in EXAMPLES.items():
            with self.subTest(example=name):
                completed = subprocess.run(
                    [
                        sys.executable, str(ROOT / "validate.py"),
                        "--config", str(ROOT / "examples" / "config.json"),
                        "--metrics", str(ROOT / "examples" / metrics),
                    ],
                    cwd=ROOT, env=env, capture_output=True, timeout=5,
                    encoding="utf-8",
                )
                self.assertEqual(completed.returncode, exit_code, completed.stderr)
                result = json.loads(completed.stdout)
                self.assertEqual(result["outcome"], outcome)
                self.assertEqual(result["exit_code"], exit_code)


if __name__ == "__main__":
    unittest.main()
