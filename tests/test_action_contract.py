import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent.parent
ACTION = ROOT / "action.yml"
INPUTS = {
    "config": (True, None),
    "metrics": (True, None),
    "previous": (False, ""),
}
EXAMPLES = {
    "metrics.json": ("PASS", 0),
    "metrics-breach.json": ("BREACH", 1),
    "metrics-invalid.json": ("INVALID", 2),
}


def _input_contracts(action):
    # This intentionally recognizes only the action's input declarations, not general YAML.
    section = re.search(
        r"(?ms)^inputs:\s*\n(?P<body>.*?)(?=^[^\s#][\w-]*\s*:|\Z)", action
    )
    if section is None:
        return {}

    body = section.group("body")
    entries = list(re.finditer(
        r"(?m)^  (?P<name>['\"]?[\w-]+['\"]?)\s*:\s*(?P<value>.*)$", body
    ))
    contracts = {}
    for index, entry in enumerate(entries):
        end = entries[index + 1].start() if index + 1 < len(entries) else len(body)
        name = entry.group("name").strip("'\"")
        value = entry.group("value") + body[entry.end():end]

        required = re.search(
            r"['\"]?required['\"]?\s*:\s*['\"]?(true|false)['\"]?", value
        )
        if required is None:
            contracts[name] = (None, None)
            continue
        default = re.search(
            r"['\"]?default['\"]?\s*:\s*(?:''|\"\")(?=\s*[,}]|$)", value
        )
        has_default = re.search(r"['\"]?default['\"]?\s*:", value) is not None
        contracts[name] = (
            required.group(1).lower() == "true",
            "" if default else None if not has_default else object(),
        )
    return contracts


def _run_script(action):
    marker = re.search(r"(?m)^      run:\s*\|\s*$", action)
    if marker is None:
        return ""
    lines = action[marker.end():].splitlines()[1:]
    script = []
    for line in lines:
        if line and not line.startswith("        "):
            break
        script.append(line[8:] if line else "")
    return "\n".join(script)


class ActionContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.action = ACTION.read_text(encoding="utf-8")
        cls.script = _run_script(cls.action)

    def test_action_metadata_and_inputs(self):
        self.assertRegex(self.action, r"(?m)^runs:\s*$")
        self.assertRegex(self.action, r"(?m)^\s+using:\s*['\"]?composite['\"]?\s*$")
        self.assertEqual(_input_contracts(self.action), INPUTS)
        self.assertEqual(
            len(re.findall(r"(?m)^\s*-\s*shell:\s*['\"]?bash['\"]?\s*$", self.action)),
            1,
        )

    def test_inputs_use_environment_and_quoted_cli_arguments(self):
        for name in INPUTS:
            with self.subTest(input=name):
                env_name = f"PRC_{name.upper()}"
                self.assertRegex(
                    self.action,
                    rf"(?m)^\s+{env_name}:\s*\$\{{\{{\s*inputs\.{name}\s*\}}\}}",
                )
                self.assertRegex(
                    self.script,
                    rf"--{name}\s+\"\${env_name}\"",
                )

        self.assertNotIn("${{ inputs.", self.script)
        self.assertRegex(
            self.script,
            r"if\s+\[\s+-n\s+\"\$PRC_PREVIOUS\"\s+\]\s*;\s*then\s+"
            r"args\+=\(\s*--previous\s+\"\$PRC_PREVIOUS\"\s*\)\s*;\s*fi",
        )
        args_initialization = re.search(r"(?m)^\s*args=\((.*)\)\s*$", self.script)
        self.assertIsNotNone(args_initialization)
        self.assertNotIn("--previous", args_initialization.group(1))

    def test_result_file_and_exit_propagation_contract(self):
        self.assertRegex(self.script, r"--output\s+range-check-result\.json")
        self.assertNotRegex(self.action, r"(?m)^outputs\s*:")
        # The result file is the contract; adding action outputs is a separate behavior change.
        self.assertRegex(
            self.script,
            r'(?m)^python3\s+"\$GITHUB_ACTION_PATH/validate\.py"\s+"\$\{args\[@\]\}"\s*$',
        )
        executable_lines = [
            line.strip() for line in self.script.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertRegex(
            executable_lines[-1],
            r'^python3 "\$GITHUB_ACTION_PATH/validate\.py" "\$\{args\[@\]\}"$',
        )

        invoked_files = (self.action, (ROOT / "validate.py").read_text(encoding="utf-8"))
        for content in invoked_files:
            self.assertNotRegex(content, r"\|\|\s*true(?:\s|$)")
            self.assertNotRegex(content, r"(?i)continue-on-error\s*:\s*true")
            self.assertNotRegex(content, r"(?m)\bset\s+\+e\b")

    def test_cli_examples_exit_and_write_result_json(self):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "range-check-result.json"
            for metrics_name, (outcome, exit_code) in EXAMPLES.items():
                with self.subTest(metrics=metrics_name):
                    completed = subprocess.run(
                        [
                            sys.executable, str(ROOT / "validate.py"),
                            "--config", str(ROOT / "examples" / "config.json"),
                            "--metrics", str(ROOT / "examples" / metrics_name),
                            "--output", str(output_path),
                        ],
                        cwd=ROOT, env=env, capture_output=True, timeout=5,
                        encoding="utf-8",
                    )
                    self.assertEqual(completed.returncode, exit_code, completed.stderr)
                    result = json.loads(completed.stdout)
                    self.assertEqual(result["outcome"], outcome)
                    self.assertEqual(result["exit_code"], exit_code)
                    self.assertEqual(output_path.read_text(encoding="utf-8"), completed.stdout)
                    self.assertEqual(json.loads(output_path.read_text(encoding="utf-8")), result)
                    self.assertEqual(completed.stderr, "")
                    self.assertNotIn("Traceback", completed.stdout)
                    self.assertNotIn("Traceback", completed.stderr)


if __name__ == "__main__":
    unittest.main()
