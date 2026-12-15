"""Repeat a fictional retrieval comparison without editing the original grades."""

import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from groundtruth import audit, snapshot
from groundtruth.audit_cli import _demo
from groundtruth.audit_session import run


@unittest.skipUnless(os.name == "posix", "Local sessions use POSIX permissions")
class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "private-review"
        self.progress = self.folder / "progress.json"
        self.target = self.root / "private-history.json"
        self.data = _demo("stale")

    def play(self, keys, **kwargs):
        keys = iter(keys)
        return run(
            self.data, "round", self.folder, None, lambda *_: next(keys), **kwargs
        )

    def cli(self, *args, env=None):
        local = {
            k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS")
        }
        result = subprocess.run(
            [sys.executable, "-B", "-m", "groundtruth", "audit", *args],
            input="",
            text=True,
            capture_output=True,
            env=dict(local, **(env or {})),
        )
        for private in (
            "private-review",
            "private-history",
            "utility bill",
            "hold-v2",
            "direct-v1",
            "Traceback",
            "proof",
            str(self.root),
        ):
            self.assertNotIn(private, result.stdout + result.stderr)
        return result

    def save(self, *extra, **kwargs):
        return self.cli(
            "--demo",
            "--session",
            self.folder,
            "--save-snapshot",
            self.target,
            *extra,
            **kwargs,
        )

    def test_correction_survives_a_new_ranking_without_editing_progress(self):
        first = self.play("0")
        self.assertEqual(first.result.status, "PASS")
        self.play("2", recheck="sensitive", resolve=lambda *_: "y")
        last = self.play("2")
        before = self.progress.read_bytes()
        saved = self.save("--format", "json", "--sensitivity")
        self.assertEqual(saved.returncode, 1, saved.stderr)
        counts = json.loads(saved.stdout)["session"]
        self.assertEqual((counts["snapshot_pairs"], counts["corrected"]), (9, 1))
        self.assertEqual(self.progress.read_bytes(), before)
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        self.assertEqual(self.target.read_bytes(), _demo("reviewed")["history"])
        self.assertEqual(self.play("").events, last.events)
        rows = [json.loads(x) for x in self.data["candidate"].read_text().splitlines()]
        rows[0]["passages"][:2] = reversed(rows[0]["passages"][:2])
        changed = dict(self.data, candidate=rows)
        self.assertEqual(audit(**changed).status, "REVIEW")
        result = audit(**dict(changed, history=self.target))
        self.assertEqual(result.to_dict()["audit"]["reused"], 9)
        self.assertEqual(
            (result.status, result.decision.delta_hits), ("FAIL", (-1, -1))
        )

    def test_incomplete_and_early_decisions_keep_unknown_pairs_unknown(self):
        self.play("2?")
        partial = self.save()
        self.assertEqual(partial.returncode, 3, partial.stderr)
        self.assertIn("8", partial.stdout)
        old = self.target.read_bytes()
        self.assertEqual(audit(**dict(self.data, history=old)).status, "REVIEW")
        self.play("2")
        self.assertEqual(self.target.read_bytes(), old)
        self.folder = self.root / "another"
        self.target = self.root / "early.json"
        self.play("0")
        self.play("2q", recheck="sensitive", resolve=lambda *_: "n")
        early = self.save("--format", "json")
        self.assertEqual(early.returncode, 0, early.stderr)
        self.assertEqual(json.loads(early.stdout)["session"]["snapshot_pairs"], 8)
        current = audit(**dict(self.data, history=self.target))
        self.assertEqual(current.status, "PASS")
        self.assertEqual(current.to_dict()["audit"]["unresolved"], 1)

    def test_both_lists_and_arbitrary_question_order(self):
        rows = [json.loads(x) for x in self.data["baseline"].read_text().splitlines()]
        a = [dict(r, passages=r["passages"][:2]) for r in rows]
        b = [dict(r, passages=r["passages"][1:]) for r in reversed(rows)]
        self.data = dict(_demo("reviewed"), baseline=iter(a), candidate=iter(b))
        self.play("")
        self.data.update(baseline=iter(a), candidate=iter(b))
        result = run(self.data, "round", self.folder, None, save_snapshot=self.target)
        self.assertEqual(
            self.target.read_bytes(), snapshot(rows, result.grades, policy="direct-v1")
        )
        self.assertEqual(self.target.read_bytes(), _demo("reviewed")["history"])
