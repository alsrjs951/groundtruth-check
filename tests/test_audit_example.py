"""Ensure both fictional walkthroughs use the same rankings and claims."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from groundtruth import audit, check, snapshot
from groundtruth.audit_cli import _EXAMPLE_FILES

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples" / "audit"
RANKS = ROOT / "examples" / "rerank"


def cli(*args):
    return subprocess.run(
        [sys.executable, "-B", "-m", "groundtruth", "audit", *args],
        cwd=ROOT,
        encoding="utf-8",
        capture_output=True,
    )


class LibraryTests(unittest.TestCase):
    def test_old_zero_hides_one_loss(self):
        for name in ("before.jsonl", "after.jsonl"):
            runs = [
                json.loads(line) for line in (DATA / name).read_bytes().splitlines()
            ]
            self.assertEqual(
                [
                    dict(qid=r["qid"], ids=[p["sid"] for p in r["passages"]])
                    for r in runs
                ],
                [json.loads(line) for line in (RANKS / name).read_bytes().splitlines()],
            )
        stale = DATA / "past-grades.jsonl"
        unsafe = check(
            RANKS / "before.jsonl", RANKS / "after.jsonl", stale, k=2, min_rel=2
        )
        self.assertEqual((unsafe.status, unsafe.delta_hits), ("PASS", (0, 1)))
        evidence = snapshot(DATA / "past.jsonl", stale, policy="direct-v1")
        checked = audit(
            DATA / "before.jsonl",
            DATA / "after.jsonl",
            k=2,
            min_rel=2,
            policy="direct-v1",
            history=evidence,
            budget=1,
        )
        self.assertEqual(checked.decision.delta_hits, (-1, 1))
        self.assertEqual(
            checked.to_dict()["audit"],
            dict(
                pairs=9,
                reused=7,
                unresolved=2,
                reasons=dict(missing=1, text_changed=1),
                out_of_scope=1,
            ),
        )
        self.assertEqual([r.sid for r in checked.decision.next_reviews], ["proof"])

    def test_four_outcomes(self):
        for name, code, delta, reused in (
            ("stale", 3, [-1, 1], 7),
            ("reviewed", 1, [-1, -1], 9),
            ("unchanged", 0, [0, 0], 6),
            ("conflict", 2, None, None),
        ):
            proc = cli("--demo", name, "--format", "json")
            self.assertEqual(proc.returncode, code)
            if code == 2:
                self.assertEqual(proc.stdout, "")
                self.assertIn("conflicting", proc.stderr)
            else:
                report = json.loads(proc.stdout)
                self.assertEqual(report["delta_hits"], delta)
                self.assertEqual(report["audit"]["reused"], reused)
            for word in ("proof", "pickup", "five days", "utility", str(DATA)):
                self.assertNotIn(word, proc.stdout + proc.stderr)
        self.assertEqual(cli("--demo").returncode, 3)

    def test_installed_example_contract(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "trial"
            self.assertEqual(cli("--init-example", out).returncode, 0)
            self.assertEqual(cli("--init-example", out).returncode, 2)
            self.assertEqual(
                sorted(_EXAMPLE_FILES), sorted(p.name for p in out.iterdir())
            )
            for name in _EXAMPLE_FILES:
                self.assertEqual((out / name).read_bytes(), (DATA / name).read_bytes())
            for option in (
                "--history",
                "--legacy-qrels",
                "--policy",
                "--candidate",
                "--k",
                "--min-rel",
            ):
                self.assertEqual(cli("--demo", option, "1").returncode, 2)
            self.assertEqual(
                cli("--init-example", out / "two", "--budget", "1").returncode, 2
            )
            self.assertFalse((out / "two").exists())
