"""Check the CLI boundary in a fresh process, including privacy on failures."""

import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from groundtruth import audit, check
from groundtruth.audit_cli import _export, _write

ROOT = Path(__file__).resolve().parents[1]
Q = "never-print-this-question"
S = "local-article"
T = "local-sidebar"
POLICY = "private-rubric"
TEXT = "sample-private-content"


def rows(*ids, suffix=""):
    return {
        "qid": Q,
        "question": TEXT,
        "query": "감춘-질의",
        "passages": [
            dict(sid=sid, boundary=sid + "@p2", text=TEXT + sid + suffix) for sid in ids
        ],
    }


def write(path, *values):
    path.write_text("".join(json.dumps(d) + "\n" for d in values), encoding="utf8")
    return path


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


class Commands(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.a = write(self.tmp / "a.jsonl", rows(S))
        self.b = write(self.tmp / "b.jsonl", rows(T))
        self.old = write(self.tmp / "original.jsonl", rows(S, T))
        self.known = write(
            self.tmp / "labels.jsonl",
            dict(qid=Q, sid=S, label=2),
            dict(qid=Q, sid=T, label=0),
        )
        self.hist = self.tmp / "history.json"
        self.out = self.tmp / "unpublished"
        self.save = (
            "snapshot",
            "--context",
            self.old,
            "--qrels",
            self.known,
            "--policy",
            POLICY,
            "--out",
            self.hist,
        )
        self.current = (
            "audit",
            "--baseline",
            self.a,
            "--candidate",
            self.b,
            "--policy",
            POLICY,
            "--k",
            "1",
        )
        self.cmd = (*self.current, "--history", self.hist)

    def cli(self, code, *args):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "groundtruth", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        for word in (
            Q,
            S,
            T,
            TEXT,
            "감춘-질의",
            POLICY,
            str(self.tmp),
            self.tmp.name,
            "Traceback",
        ):
            self.assertNotIn(word, result.stdout + result.stderr)
        if code == 2:
            self.assertIn("ERROR", result.stderr)
            self.assertEqual(result.stdout, "")
        else:
            self.assertEqual(result.stderr, "")
        return result.stdout

    def test_snapshot_and_all_decisions_match_api(self):
        self.cli(0, *self.save)
        old = self.hist.read_bytes()
        for code, a in ((1, rows(S)), (3, rows(S, suffix="changed")), (0, rows(T))):
            write(self.a, a)
            report = json.loads(self.cli(code, *self.cmd, "--format", "json"))
            expected = audit(self.a, self.b, k=1, history=old, policy=POLICY)
            self.assertEqual(report, expected.to_dict())
            self.assertIn(
                expected.status, self.cli(code, *self.cmd, "--format", "markdown")
            )
            self.assertIn(expected.status, self.cli(code, *self.cmd))
        self.assertEqual(old, self.hist.read_bytes())
        self.assertEqual(
            set(self.tmp.iterdir()), {self.hist, self.a, self.b, self.old, self.known}
        )

    def test_local_exports_preserve_zero_and_mark_request_order(self):
        self.cli(0, *self.save)
        write(self.a, rows(S, suffix="changed"))
        self.cli(3, *self.cmd, "--export", self.out)
        accepted, review = self.out / "accepted.jsonl", self.out / "review.jsonl"
        self.assertEqual(read(accepted), [dict(qid=Q, sid=T, label=0)])
        self.assertEqual(
            read(review), [dict(qid=Q, sid=S, reason="text_changed", request=1)]
        )
        self.assertEqual(check({Q: [S]}, {Q: [T]}, accepted, k=1).status, "REVIEW")
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o700)
            for path in (self.hist, accepted, review):
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.cli(2, *self.cmd, "--export", self.out)
        self.assertEqual(read(accepted), [dict(qid=Q, sid=T, label=0)])

    def test_missing_without_a_request(self):
        write(self.b, rows(S))
        report = json.loads(
            self.cli(
                0,
                *self.current,
                "--legacy-qrels",
                self.known,
                "--export",
                self.out,
                "--format",
                "json",
            )
        )
        self.assertEqual(report["missing_pairs"], 1)
        self.assertEqual(report["request_count"], 0)
        self.assertEqual(read(self.out / "accepted.jsonl"), [])
        self.assertEqual(
            read(self.out / "review.jsonl"),
            [dict(qid=Q, sid=S, reason="unverified", request=None)],
        )

    def test_missing_inputs_explain_the_required_flags_without_values(self):
        text = self.cli(0, "audit", "--help")
        required = "--baseline, --candidate, --policy and --k"
        self.assertIn(required, " ".join(text.split()))
        error = subprocess.run(
            [sys.executable, "-B", "-m", "groundtruth", "audit", "--baseline", self.a],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(error.returncode, 2)
        self.assertIn(required, error.stderr)
        self.assertNotIn(str(self.tmp), error.stderr)

    def test_budget_and_options(self):
        self.cli(
            3,
            *self.current,
            "--strategy",
            "short",
            "--budget",
            "0",
            "--export",
            self.out,
        )
        self.assertEqual(
            [p["request"] for p in read(self.out / "review.jsonl")], [None, None]
        )
        for more in (
            ("--format", "markdown", "--export", self.hist),
            ("--format=markdown", "--format=json", "--export", self.hist),
            ("--k", Q),
            ("--budget", Q),
            ("--budget", "-1"),
            ("--min-rel", "0"),
            ("--" + S, T),
            ("--format", POLICY),
            ("--history", self.old, "--legacy-qrels", self.known),
        ):
            self.cli(2, *self.current, *more)
        self.assertFalse(self.hist.exists())

    def test_conflicts_and_bad_inputs_do_not_create_files(self):
        self.cli(0, *self.save)
        write(self.b, rows(S, suffix=" conflict"))
        self.assertFalse(self.cli(2, *self.cmd, "--format", "markdown"))
        self.cli(2, *self.cmd, "--export", self.out)
        write(self.b, rows(T))
        self.hist.write_bytes(b"{bad")
        self.cli(2, *self.cmd, "--export", self.out)
        self.hist.unlink()
        self.cli(2, *self.cmd)
        self.old.write_bytes(b"\xff")
        self.cli(2, *self.save)
        self.assertFalse(self.out.exists() or self.hist.exists())

    def test_snapshot_cannot_clobber_inputs_or_follow_a_link(self):
        before = self.known.read_bytes()
        self.cli(2, *self.save[:-1], self.known)
        self.assertEqual(self.known.read_bytes(), before)
        self.cli(2, *self.save[:-1], self.out / "does-not-exist")
        if os.name == "posix":
            self.hist.symlink_to(self.out)
            self.cli(2, *self.save)
            self.assertTrue(self.hist.is_symlink())
            self.assertFalse(self.out.exists())

    def test_export_rolls_back_an_interrupted_write(self):
        data = audit(self.a, self.b, k=1, policy=POLICY)

        def interrupt(path, content):
            if path.name == "review.jsonl":
                raise OSError
            _write(path, content)

        with patch("groundtruth.audit_cli._write", side_effect=interrupt):
            with self.assertRaises(OSError):
                _export(self.out, data)
        self.assertFalse(self.out.exists())
