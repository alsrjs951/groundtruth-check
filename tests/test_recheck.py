"""Recheck only fictional data. Verify saved events against the replayed state."""

import io
import json
import os
import subprocess
import sys
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from groundtruth import AuditError
from groundtruth.audit_cli import _demo, audit_main
from groundtruth.audit_session import run
from groundtruth.review import digest


class Terminal(io.StringIO):
    def isatty(self):
        return True


@unittest.skipUnless(os.name == "posix", "Sessions require POSIX permissions")
class Recheck(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "private"
        self.path = self.folder / "progress.json"
        self.inputs = _demo("stale")
        self.shown = []

    def play(self, keys, mode="sensitive", budget=None, number=None):
        replies = iter(keys)

        def ask(q, p):
            self.shown.append((q, p))
            return next(replies)

        return run(
            self.inputs,
            "round",
            self.folder,
            budget,
            ask,
            recheck=mode,
            number=number,
            resolve=lambda *_: next(replies),
        )

    def test_old_history_correction_and_new_request(self):
        old = self.play("0", None)
        # Recorded by the v0.5.0 wheel for this fictional first answer.
        self.assertEqual(
            sha256(self.path.read_bytes()).hexdigest(),
            "909fb2db963a110c1dd26926d47b6505498eba34622467a8a486ccabf176bc5e",
        )
        self.assertEqual(old.result.status, "PASS")
        changed = self.play("2y")
        self.assertIsNone(changed.result.budget_remaining)
        self.assertEqual(changed.events[0], old.events[0])
        self.assertEqual(changed.events[1][4:], [0, 2, "replace", "PASS", "REVIEW"])
        self.assertEqual(changed.result.next_reviews[0].sid, "hold-v2")
        done = self.play("2", None)
        self.assertEqual(
            (done.result.status, done.saved, done.rechecked), ("FAIL", 2, 1)
        )
        self.assertIn("five days", self.shown[-1][1])
        raw = self.path.read_bytes()
        replay = run(self.inputs, "round", self.folder, None)
        self.assertEqual(replay.events, done.events)
        self.assertEqual(replay.result, done.result)
        self.assertEqual(self.path.read_bytes(), raw)
        for value in (b"proof", b"hold-v2", b"five days", b"library"):
            self.assertNotIn(value, raw)

    def test_multiple_errors_can_mask_a_loss_or_cancel_each_other(self):
        from groundtruth import snapshot

        def rows(s):
            return [
                dict(
                    qid="q",
                    question="How long?",
                    query="days",
                    passages=[dict(sid=s, boundary=s, text=s)],
                )
            ]

        a, b = rows("a"), rows("b")
        both = rows("a")
        both[0]["passages"].extend(b[0]["passages"])
        self.inputs = dict(
            baseline=a,
            candidate=b,
            policy="p",
            min_rel=2,
            k=1,
            history=snapshot(both, {"q": {"a": 2, "b": 2}}, policy="p"),
        )
        self.assertEqual(self.play("", budget=0).result.status, "PASS")
        partial = self.play("0y", budget=1)
        self.assertEqual(partial.result.status, "FAIL")
        restored = self.play("0y", mode="all")
        self.assertEqual(restored.result.status, "PASS")
        self.assertEqual((restored.corrected, restored.round), (2, 1))
        self.assertEqual([text for _, text in self.shown], ["b", "a"])

    def test_decline_disagreement_pause_and_retry(self):
        self.play("0", None)
        original = self.path.read_bytes()
        for keys in ["?", "q", "2q", "2?"]:
            self.play(keys)
            self.assertEqual(self.path.read_bytes(), original)
        kept = self.play("2n", budget=1)
        self.assertEqual(len(set(self.shown)), 1)
        self.assertEqual(
            (kept.corrected, kept.disagreements, kept.rechecked), (0, 1, 1)
        )
        self.assertEqual(kept.events[-1][4:], [0, 2, "keep", "PASS", "PASS"])
        self.play("?", budget=1)
        self.assertNotEqual(self.shown[-1], self.shown[0])
        changed = self.play("2y", budget=1, number=2)
        self.assertEqual((changed.round, changed.result.status), (2, "REVIEW"))
        with self.assertRaises(AuditError):
            self.play("", number=1)

    def test_recheck_all_and_resume_without_duplicates(self):
        self.inputs = _demo("reviewed")
        self.play("", budget=0)
        rechecked = self.play("102", budget=3)
        self.assertEqual(rechecked.corrected, 0)
        rechecked = self.play("210")
        self.assertEqual((rechecked.rechecked, rechecked.result.status), (6, "FAIL"))
        self.assertEqual(len(set(self.shown)), 6)
        complete = self.play("012", "all")
        self.assertEqual(complete.rechecked, 9)
        self.assertEqual(complete.saved, 0)
        self.assertEqual(len(set(self.shown)), 9)
        self.assertEqual(self.play("", "all").events, complete.events)

    def test_reused_grade_reversal_and_recomputed_queue(self):
        self.inputs = _demo("reviewed")
        original = self.inputs["history"]
        new = self.play("2y", budget=1)
        self.assertEqual(new.result.status, "PASS")
        self.assertEqual(new.saved, 0)
        self.assertEqual(new.corrected, 1)
        self.assertEqual(self.inputs["history"], original)
        self.assertEqual(new.next_recheck("sensitive", 1), ("renew", "account"))
        replay = self.play("?", budget=1)
        self.assertEqual(replay.result.status, "PASS")
        self.assertIn("password", self.shown[-1][1])

    def test_incomplete_session_and_same_side_correction(self):
        self.assertEqual(self.play("").result.status, "REVIEW")
        r = self.play("0y", "all", budget=1)
        self.assertEqual(r.events[-1][4:], [1, 0, "replace", "REVIEW", "REVIEW"])
        self.assertEqual(self.play("22", None).result.status, "FAIL")
        self.assertEqual(self.play("", budget=0).corrected, 1)

    def test_reject_modified_recheck_even_after_rehashing(self):
        self.play("0", None)
        self.play("2y")
        old = self.path.read_bytes()
        for i, value in enumerate(
            ("other", "unknown", 3, "bad key", 1, True, "agree", "FAIL", "PASS")
        ):
            payload, _ = json.loads(old)
            payload[1][-1][i] = value
            self.path.write_text(json.dumps([payload, digest(payload)]) + "\n")
            with self.assertRaises(AuditError):
                self.play("")
        self.path.write_bytes(old)
        self.inputs["policy"] = "changed"
        with self.assertRaises(AuditError):
            self.play("")

    def test_failed_save_never_commits_the_correction(self):
        self.play("0", None)
        old = self.path.read_bytes()
        with patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
            self.play("2y")
        self.assertEqual(self.path.read_bytes(), old)
        self.assertEqual(self.play("2y").result.status, "REVIEW")

    def test_cli_prompt_hides_score_and_summaries_hide_keys(self):
        self.play("0", None)
        options = ["--demo", "--session", str(self.folder)]
        output, terminal = Terminal(), Terminal()
        with (
            patch("sys.stdin", Terminal("2\ny\n")),
            patch("sys.stdout", output),
            patch("sys.stderr", terminal),
            patch.dict(os.environ, {}, clear=True),
        ):
            code = audit_main(
                "audit", options + ["--interactive", "--recheck", "--budget", "1"]
            )
        self.assertEqual(code, 3)
        before, after = terminal.getvalue().split(" > ", 1)
        self.assertIn("utility bill", before)
        for value in (
            "Previous",
            "rank",
            "proof of address",
            "card-overview",
            "baseline",
        ):
            self.assertNotIn(value, before)
        self.assertIn("Previous", after)
        self.assertIn("PASS → REVIEW", after)
        self.assertNotIn("utility bill", output.getvalue())
        self.assertIn("Other errors can remain", output.getvalue())
        for style in ("json", "markdown"):
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "groundtruth",
                    "audit",
                    *options,
                    "--sensitivity",
                    "--format",
                    style,
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 3)
            for value in ("utility bill", "proof", "card-overview", str(self.folder)):
                self.assertNotIn(value, proc.stdout + proc.stderr)
            if style == "json":
                report = json.loads(proc.stdout)
                self.assertEqual(report["session"]["corrected"], 1)
                self.assertEqual(report["session"]["saved"], 1)
                self.assertTrue(report["sensitivity"]["pending"])

    def test_invalid_flags_and_redirected_recheck(self):
        for flags in (
            ["--recheck"],
            ["--recheck-round", "2"],
            ["--interactive", "--recheck", "all"],
            ["--interactive", "--recheck", "--format", "json"],
        ):
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "groundtruth",
                    "audit",
                    "--demo",
                    "--session",
                    self.folder,
                    *flags,
                ],
                input="",
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn(str(self.folder), proc.stdout + proc.stderr)
        self.assertFalse(self.folder.exists())
