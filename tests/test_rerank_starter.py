"""Run the developer exercise as an independent project on fictional files."""

import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SOURCE = Path(__file__).resolve().parents[1]


class StarterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.app = self.work / "private-marker"
        self.init = ("-m", "groundtruth", "demo", "rerank", "--init-example", self.app)

    def call(self, *args, code=0, cwd=None):
        result = subprocess.run(
            [sys.executable, "-B", *args],
            cwd=cwd or self.work,
            env={**os.environ, "PYTHONPATH": str(SOURCE), "PYTHONNOUSERSITE": "1"},
            text=True,
            capture_output=True,
            timeout=12,
        )
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result.stdout + result.stderr

    def test_exercise_fails_repairs_and_rejects_a_candidate_edit(self):
        self.call(*self.init)
        ranker = self.app / "ranker.py"
        original = ranker.read_text(encoding="utf-8")
        fixed = original.replace('FIELD = "snippet"', 'FIELD = "title"')

        def snapshot():
            return {p.name: p.read_bytes() for p in self.app.iterdir() if p != ranker}

        frozen = snapshot()
        self.assertEqual(len(frozen), 7)
        test = ("-m", "unittest", "discover", "-s", self.app)
        self.assertIn("TRY_RERANK", self.call(*test, code=1))
        a = json.loads(self.call(self.app / "test_search.py", code=1))
        self.assertEqual(a["after"]["diagnosis"]["guaranteed_depth"], 3)
        self.assertEqual(a["after"]["protection"]["overall"], "PASS")
        ranker.write_text(fixed, encoding="utf-8")
        self.assertIn("OK", self.call(*test))
        b = json.loads(self.call(self.app / "test_search.py"))
        self.assertEqual(b["status"], "PASS")
        self.assertEqual(a["before"], b["before"])
        self.assertEqual(b["after"]["b_hits"], [3, 3])
        self.assertEqual(b["last_changed_rank"], 3)
        ranker.write_text(
            "def rerank(query, hits, window):\n    return []\n", encoding="utf-8"
        )
        invalid = json.loads(self.call(self.app / "test_search.py", code=2))
        self.assertEqual(invalid, {"status": "ERROR", "reason": "POOL_CHANGED"})
        self.assertEqual(frozen, snapshot())

    def test_existing_paths_and_incompatible_flags_are_rejected(self):
        for flags in (("--init-example", self.app), ("--format=json",)):
            self.assertNotIn("private-marker", self.call(*self.init, *flags, code=2))
            self.assertFalse(self.app.exists())
        if os.name == "posix":
            self.app.symlink_to(self.work, target_is_directory=True)
            self.assertNotIn("private-marker", self.call(*self.init, code=2))
            self.app.unlink()
        self.call(*self.init)
        file = self.app / "ranker.py"
        file.write_text("keep my changes")
        self.assertNotIn("private-marker", self.call(*self.init, code=2))
        self.assertEqual(file.read_text(), "keep my changes")

    def test_skill_examples_against_the_generated_fixture(self):
        self.call(*self.init)
        shutil.copyfile(
            SOURCE / "examples/gate/fixed.jsonl", self.app / "reranked.jsonl"
        )
        guide = (SOURCE / "skills/check-retrieval/SKILL.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```sh\n(.+?)\n```", guide, re.DOTALL)
        self.assertEqual(len(blocks), 2)
        for block, command, code in zip(blocks, ("check", "verify-rerank"), (1, 0)):
            args = shlex.split(block.replace("\\\n", " "))
            self.assertEqual(args[:2], ["groundtruth-lab", command])
            self.assertNotIn("--details", args)
            data = json.loads(
                self.call("-m", "groundtruth", *args[1:], code=code, cwd=self.app)
            )
            self.assertEqual(data["status"], "PASS" if code == 0 else "FAIL")
            if code:
                self.assertEqual(data["diagnosis"]["action"], "TRY_RERANK")
            else:
                self.assertEqual(data["before"]["status"], "FAIL")

    def test_documented_minimal_files_in_both_languages(self):
        guide = (SOURCE / "examples/diagnose/README.md").read_text(encoding="utf-8")
        en, ko = guide.split("## 한국어 실습")
        rows = re.findall(r"\| [^|]*?`(\w+\.jsonl)`[^|]*\| `(\{.*?\})` \|", en)
        self.assertEqual(len(rows), 5)
        for name, row in rows:
            with (self.work / name).open("a", encoding="utf-8") as target:
                target.write(row + "\n")

        def commands(section):
            return re.findall(
                r"^python3 -B -m groundtruth ((?:check|verify-rerank) .*?)$",
                section,
                re.MULTILINE,
            )

        initial, verify = commands(en)
        self.assertEqual(commands(ko), [initial, verify])
        for cmd, status, code in (
            (initial, "FAIL", 1),
            (verify, "PASS", 0),
            (verify.replace("--window 3", "--window 2"), "ERROR", 2),
        ):
            data = json.loads(
                self.call("-m", "groundtruth", *shlex.split(cmd), code=code)
            )
            self.assertEqual(data["status"], status)
            if code == 1:
                self.assertEqual(data["diagnosis"]["possible_depth"], 2)
                self.assertEqual(data["diagnosis"]["guaranteed_depth"], 3)
            elif code == 2:
                self.assertEqual(data["reason"], "OUTSIDE_WINDOW")
            else:
                self.assertEqual(data["before"]["status"], "FAIL")
                self.assertEqual(data["last_changed_rank"], 3)
