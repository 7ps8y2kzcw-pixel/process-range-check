import json
import os
import re
import sys
import unittest

root = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, root)
from validate import validate, validate_config


class ReadmeQuickstart(unittest.TestCase):
    def test_quickstart_is_current_and_canonical(self):
        with open(os.path.join(root, "README.md"), encoding="utf-8") as readme_file:
            readme = readme_file.read()
        headings = re.findall(r"^## .*quick[\s-]*start.*$", readme, re.IGNORECASE | re.MULTILINE)
        self.assertEqual(headings, ["## Quick start"])
        quickstart = readme.split("## Quick start\n", 1)[1].split("\n## ", 1)[0]
        examples = re.findall(r"```json\n(.*?)\n```", quickstart, re.DOTALL)
        self.assertEqual(len(examples), 2)
        config, metrics = (json.loads(example) for example in examples)
        with open(os.path.join(root, "examples", "config.json"), encoding="utf-8") as config_file:
            self.assertEqual(config, json.load(config_file))
        validate_config(config)
        self.assertEqual(config["config_version"], 1)
        self.assertTrue(all(channel["unit"].strip() for channel in config["channels"].values()))
        self.assertEqual(validate(config, metrics)["outcome"], "PASS")
        quickstart = " ".join(quickstart.split())
        pinned_examples = re.findall(
            r"7ps8y2kzcw-pixel/process-range-check@([^\s`]+)",
            quickstart,
        )
        self.assertEqual(
            pinned_examples,
            ["003a3fc48338398227cf437bba0a3788d089d6c5"],
        )
        self.assertRegex(
            pinned_examples[0],
            r"^[0-9a-f]{40}$",
        )
        for text in (
            "full SHA",
            "does not claim a release or tag",
            "does not imply that the commit is production-ready or the latest code",
            "The README cannot contain the SHA of the merge commit that introduces "
            "this README change itself",
            "this pin may lag a docs-only merge",
            "follow-up reviewed change to the then-current reviewed `main` or release commit",
            "verify that the full SHA resolves to the intended commit",
            "Never use a branch or short SHA in this example",
            "`PASS` (exit 0)",
            "`BREACH` (exit 1",
            "`INVALID` (exit 2",
        ):
            with self.subTest(text=text):
                self.assertIn(text, quickstart)
        self.assertNotIn("<full-commit-SHA>", quickstart)
        self.assertNotIn("OWNER/", readme)
        self.assertNotIn("superseded", readme.lower())


if __name__ == "__main__":
    unittest.main()
