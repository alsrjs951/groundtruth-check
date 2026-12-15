"""Run the exact fictional adapter and exercise the agent's aggregate command."""

import ast
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from groundtruth import __version__


SOURCE = Path(__file__).resolve().parents[1]


def read(path):
    return (SOURCE / path).read_text(encoding="utf-8")


def blocks(guide):
    return re.findall(r"```(\w+)\n(.*?)\n```", guide, re.S)


class GuideTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_module(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-B", *args],
            cwd=self.root,
            env={**os.environ, "PYTHONPATH": str(SOURCE), "CI": "true"},
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, code)
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_guides_use_the_same_cases_and_adapter_as_the_readme(self):
        english, korean = read("examples/stress/README.md").split("## 한국어 실습")
        sample = blocks(english)
        self.assertEqual(sample, blocks(korean))
        self.assertEqual(len(sample), 12)
        self.assertIn(f"groundtruth_lab-{__version__}-py3-none-any.whl", sample[0][1])
        (self.root / "retrieval_cases.jsonl").write_text(
            sample[8][1] + "\n", encoding="utf8"
        )
        (self.root / "ranker.py").write_text(sample[9][1], encoding="utf8")
        argv = shlex.split(sample[10][1].replace("\\\n", " "))
        self.assertEqual(argv[:2], ["groundtruth-lab", "stress"])
        actual = json.loads(self.run_module("-m", "groundtruth", *argv[1:]))
        self.assertIn(sample[11], blocks(read("README.md")))
        api = ast.literal_eval(self.run_module("-c", sample[11][1]))
        self.assertEqual(actual, api)
        self.assertEqual(
            (actual["status"], actual["trials"], actual["questions"]), ("PASS", 7, 1)
        )
        self.assertNotIn("billing", str(actual))

    def test_agent_command_separates_original_and_changed_results(self):
        self.run_module("-m", "groundtruth", "stress", "--init-example", "library")
        guide = read("skills/check-retrieval/SKILL.md")
        (line,) = re.findall(r"`(groundtruth-lab stress --ranker [^`]+)`", guide)
        args = shlex.split(line)[1:]
        self.assertNotIn("--save-failure", args)
        before = json.loads(self.run_module("-m", "groundtruth", *args, code=1))
        self.assertEqual(
            (before["original"], before["status"], before["first_failure"]),
            ("PASS", "FAIL", 4),
        )
        script = self.root / "library" / "ranker.py"
        script.write_text(
            script.read_text().replace("USE_TITLE = False", "USE_TITLE = True")
        )
        after = json.loads(self.run_module("-m", "groundtruth", *args))
        self.assertEqual(after["status"], "PASS")
        self.assertEqual(after["order"]["coverage"], "partial")
        self.assertEqual(after["ids"]["coverage"], "complete")
