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
    # These helpers recognize this action's indentation and declarations, not general YAML.
    # Mutation tests cover selected unsupported shapes; they are not a YAML validator.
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
        if name in contracts:
            return {}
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

    def assert_action_metadata_and_inputs(self, action):
        self.assertRegex(action, r"(?m)^runs:\s*$")
        self.assertRegex(action, r"(?m)^\s+using:\s*['\"]?composite['\"]?\s*$")
        self.assertEqual(_input_contracts(action), INPUTS)
        self.assertEqual(len(re.findall(r"(?m)^    -(?:\s|$)", action)), 1)
        self.assertEqual(
            len(re.findall(r"(?m)^    -\s*shell:\s*['\"]?bash['\"]?\s*$", action)),
            1,
        )

    def test_action_metadata_and_inputs(self):
        self.assert_action_metadata_and_inputs(self.action)

    def assert_inputs_use_environment_and_quoted_cli_arguments(self, action):
        script = _run_script(action)
        self.assertNotIn("${{", script)
        env = re.search(
            r"(?m)^      env:[ \t]*\n(?P<body>(?:        [^\n]*\n)+)"
            r"      run:[ \t]*\|[ \t]*$",
            action,
        )
        self.assertIsNotNone(env)
        env_lines = [
            line for line in env.group("body").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertEqual(len(env_lines), len(INPUTS))
        for name in INPUTS:
            env_name = f"PRC_{name.upper()}"
            self.assertEqual(
                sum(bool(re.fullmatch(
                    rf"        {env_name}:[ \t]*(?P<quote>['\"]?)"
                    rf"\$\{{\{{\s*inputs\.{name}\s*\}}\}}(?P=quote)[ \t]*",
                    line,
                )) for line in env_lines),
                1,
            )
            self.assertRegex(script, rf"--{name}\s+\"\${env_name}\"")

        self.assertEqual(action.count("${{"), len(INPUTS))
        self.assertRegex(
            script,
            r"if\s+\[\s+-n\s+\"\$PRC_PREVIOUS\"\s+\]\s*;\s*then\s+"
            r"args\+=\(\s*--previous\s+\"\$PRC_PREVIOUS\"\s*\)\s*;\s*fi",
        )
        args_initialization = re.search(r"(?m)^\s*args=\((.*)\)\s*$", script)
        self.assertIsNotNone(args_initialization)
        self.assertNotIn("--previous", args_initialization.group(1))

    def test_inputs_use_environment_and_quoted_cli_arguments(self):
        self.assert_inputs_use_environment_and_quoted_cli_arguments(self.action)

    def assert_result_file_and_exit_propagation_contract(self, action):
        script = _run_script(action)
        self.assertRegex(script, r"--output\s+range-check-result\.json")
        self.assertNotRegex(action, r"(?m)^outputs\s*:")
        # The result file is the contract; adding action outputs is a separate behavior change.
        invocation = r'python3[ \t]+"\$GITHUB_ACTION_PATH/validate\.py"[ \t]+"\$\{args\[@\]\}"'
        self.assertRegex(
            script,
            rf'(?m)^[ \t]*{invocation}[ \t]*$',
        )
        executable_lines = [
            line.strip() for line in script.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertTrue(executable_lines)
        self.assertRegex(executable_lines[-1], rf'^{invocation}$')

        invoked_files = (action, (ROOT / "validate.py").read_text(encoding="utf-8"))
        for content in invoked_files:
            self.assertNotRegex(content, r"\|\|\s*true(?:\s|$)")
            self.assertNotRegex(content, r"(?i)continue-on-error\s*:\s*true")
            self.assertNotRegex(content, r"(?m)\bset\s+\+e\b")

    def test_result_file_and_exit_propagation_contract(self):
        self.assert_result_file_and_exit_propagation_contract(self.action)

    def test_exit_masking_mutations_are_rejected(self):
        invocation = 'python3 "$GITHUB_ACTION_PATH/validate.py" "${args[@]}"'
        for suffix in (
            " || true", " || :", " || exit 0", " || echo ignored",
            " || return 0", "; true", "; exit 0", " | cat",
            "\n        exit 0", "\n        true",
        ):
            with self.subTest(suffix=suffix):
                mutated = self.action.replace(invocation, invocation + suffix)
                self.assertNotEqual(mutated, self.action)
                with self.assertRaises(AssertionError):
                    self.assert_result_file_and_exit_propagation_contract(mutated)

        for addition in ("      continue-on-error: true\n", "        set +e\n"):
            with self.subTest(addition=addition):
                marker = "      run: |\n" if "continue-on-error" in addition else invocation
                mutated = self.action.replace(marker, addition + marker)
                self.assertNotEqual(mutated, self.action)
                with self.assertRaises(AssertionError):
                    self.assert_result_file_and_exit_propagation_contract(mutated)

    def test_unsupported_action_shapes_are_rejected(self):
        mutations = (
            ("duplicate input", "  config: {", "  config: {required: true}\n  config: {",
             self.assert_action_metadata_and_inputs),
            ("extra step", "    - shell: bash", "    - uses: example/action@v1\n    - shell: bash",
             self.assert_action_metadata_and_inputs),
            ("extra shell step", '        python3 "$GITHUB_ACTION_PATH/validate.py" "${args[@]}"',
             '        python3 "$GITHUB_ACTION_PATH/validate.py" "${args[@]}"\n'
             "    - shell: bash\n      run: echo extra",
             self.assert_action_metadata_and_inputs),
            ("nonempty previous", "default: ''", "default: 'previous.json'",
             self.assert_action_metadata_and_inputs),
            ("missing env", "        PRC_CONFIG: ${{ inputs.config }}\n", "",
             self.assert_inputs_use_environment_and_quoted_cli_arguments),
            ("renamed env", "PRC_CONFIG: ${{ inputs.config }}", "PRC_OTHER: ${{ inputs.config }}",
             self.assert_inputs_use_environment_and_quoted_cli_arguments),
            ("interpolation in script", "        args=(",
             "        echo '${{ github.workspace }}'\n        args=(",
             self.assert_inputs_use_environment_and_quoted_cli_arguments),
            ("extra interpolation", "name: Process Range Check",
             "name: ${{ github.action }}", self.assert_inputs_use_environment_and_quoted_cli_arguments),
        )
        for label, old, new, check in mutations:
            with self.subTest(shape=label):
                mutated = self.action.replace(old, new)
                self.assertNotEqual(mutated, self.action)
                with self.assertRaises(AssertionError):
                    check(mutated)

        moved = self.action.replace(
            "PRC_CONFIG: ${{ inputs.config }}", "PRC_CONFIG: unused",
        ).replace('"$PRC_CONFIG"', '"${{ inputs.config }}"')
        self.assertNotEqual(moved, self.action)
        with self.assertRaises(AssertionError):
            self.assert_inputs_use_environment_and_quoted_cli_arguments(moved)

    def test_harmless_formatting_is_accepted(self):
        action = self.action.replace(
            'python3 "$GITHUB_ACTION_PATH/validate.py" "${args[@]}"',
            'python3  "$GITHUB_ACTION_PATH/validate.py"\t"${args[@]}"',
        ).replace(
            "PRC_CONFIG: ${{ inputs.config }}",
            'PRC_CONFIG: "${{ inputs.config }}"',
        )
        self.assertNotEqual(action, self.action)
        self.assert_action_metadata_and_inputs(action)
        self.assert_inputs_use_environment_and_quoted_cli_arguments(action)
        self.assert_result_file_and_exit_propagation_contract(action)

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
