"""Exercise local review and recovery with the fictional library only."""

import io
import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from groundtruth import AuditError
from groundtruth.audit_cli import _demo
from groundtruth.audit_session import Review, _locked, prompt, run
from groundtruth.review import digest


@unittest.skipUnless(os.name == "posix", "Private sessions need POSIX permissions")
class Sessions(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "secret-session"
        self.path = self.folder / "progress.json"
        self.data = _demo("stale")
        self.shown = []

    def play(self, answers, budget=None):
        def ask(q, p):
            self.shown.append((q, p))
            return next(lines)

        lines = iter(answers)
        return run(self.data, "round", self.folder, budget, ask)

    def cli(self, *opts):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "groundtruth",
                "audit",
                "--demo",
                "--session",
                self.folder,
                *opts,
            ],
            input="",
            text=True,
            capture_output=True,
        )
        for token in ("secret-session", "utility bill", "hold-v2", "Traceback"):
            self.assertNotIn(token, result.stdout + result.stderr)
        return result

    def test_budget_resume_and_terminal_stop(self):
        self.assertEqual(self.play("", 0).result.status, "REVIEW")
        first = self.play("2", 1)
        self.assertEqual(first.result.budget_remaining, 0)
        self.assertEqual(first.result.status, "REVIEW")
        self.assertEqual(self.cli("--format", "markdown").returncode, 3)
        self.assertEqual(self.play("2").result.delta_hits, (-1, -1))
        self.assertEqual(len(self.play("").events), 2)
        self.assertEqual(len(self.shown), 2)
        self.assertIn("utility bill", self.shown[0][1])
        self.assertIn("five days", self.shown[1][1])
        report = self.cli("--format", "json")
        self.assertEqual(report.returncode, 1)
        self.assertEqual(
            json.loads(report.stdout)["session"], {"reused": 7, "saved": 2}
        )

    def test_defer_and_stop_leave_same_request(self):
        for key in "?q":
            self.assertEqual(self.play(key).events, [])
        self.assertEqual(self.play("0").result.status, "PASS")
        self.assertEqual(len(set(self.shown)), 1)
        self.assertEqual(self.play("").events[0][1], 0)

    def test_partial_credit(self):
        self.assertEqual(self.play("1").result.status, "PASS")
        self.assertEqual(len(self.shown), 1)

    def test_no_prompt_for_decided_or_conflicting_inputs(self):
        self.data = _demo("conflict")
        with self.assertRaises(AuditError):
            self.play("")
        self.assertFalse(self.folder.exists())
        self.data = _demo("unchanged")
        self.assertEqual(self.play("").result.status, "PASS")

    def test_private_file_and_session_lock(self):
        self.play("2q")
        self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        for token in ("card", "proof", "utility", "direct-v1", "pickup"):
            self.assertNotIn(token, self.path.read_text())
        with _locked(self.folder, False), self.assertRaises(AuditError):
            self.play("")
        self.path.chmod(0o644)
        with self.assertRaises(AuditError):
            self.play("")
        self.path.chmod(0o600)
        other = self.folder / "backup"
        self.path.rename(other)
        self.path.symlink_to(other)
        with self.assertRaises(AuditError):
            self.play("")

    def test_interrupted_write_preserves_last_answer(self):
        self.play("2q")
        old = self.path.read_bytes()
        with patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
            self.play("2")
        self.assertEqual(self.path.read_bytes(), old)
        self.assertEqual(list(self.folder.iterdir()), [self.path])
        self.assertEqual(self.play("2").result.status, "FAIL")

    def test_changed_settings_history_and_content(self):
        self.play("2q")
        for changes in (
            dict(k=1),
            dict(policy="v2"),
            dict(min_rel=1),
            dict(history=None),
            dict(history=self.data["history"] + b" "),
        ):
            with self.assertRaises(AuditError):
                run(dict(self.data, **changes), "round", self.folder, None)
        with self.assertRaises(AuditError):
            run(self.data, "short", self.folder, None)
        rows = [
            json.loads(line) for line in self.data["baseline"].read_text().splitlines()
        ]
        rows[0]["passages"].reverse()
        self.data["baseline"] = rows
        with self.assertRaises(AuditError):
            self.play("")

    def test_reject_bad_checksum_reordered_duplicate_and_extra(self):
        self.play("22")
        raw = self.path.read_bytes()
        (identity, events), _ = json.loads(raw)
        for altered in (
            events[::-1],
            events * 2,
            [events[0]] * 2,
            [[events[0][0], True]],
            [[events[0][0], 3]],
            [[events[0][0], 0], events[1]],
        ):
            payload = [identity, altered]
            self.path.write_text(json.dumps([payload, digest(payload)]) + "\n")
            with self.assertRaises(AuditError):
                self.play("")
        for data in (raw[:-2], raw.replace(b", 2]", b", 1]"), b""):
            self.path.write_bytes(data)
            self.assertEqual(self.cli().returncode, 2)

    def test_closed_pipe_and_unsafe_combinations(self):
        for args in (
            (),
            ("--interactive",),
            ("--interactive", "--format", "json"),
            ("--interactive", "--format", "markdown"),
            ("--export", self.folder),
            ("--budget", "0"),
        ):
            self.assertEqual(self.cli(*args).returncode, 2)
        self.assertFalse(self.folder.exists())

    def test_terminal_retry_eof_interrupt_and_control_escaping(self):
        for source, expected in (("9\n\n2\n", "2"), ("", "q"), ("?\n", "?")):
            with (
                patch("sys.stdin", io.StringIO(source)),
                patch("sys.stderr", io.StringIO()) as out,
            ):
                self.assertEqual(prompt("a\x1b[2J", "b\n\u202ec"), expected)
                self.assertNotIn("\x1b", out.getvalue())
                self.assertNotIn("\u202e", out.getvalue())
        with (
            patch("sys.stdin.readline", side_effect=KeyboardInterrupt),
            patch("sys.stderr", io.StringIO()),
        ):
            self.assertEqual(prompt("q", "p"), "q")

    def test_legacy_grades_are_not_used(self):
        current = dict(self.data, history=None, legacy_qrels={"card": {"proof": 2}})
        review = Review(current, "short")
        self.assertEqual(review.grades, {})
        with self.assertRaises(AuditError):
            Review(dict(current, min_rel=3), "short")

    def test_terminal_session(self):
        import pty
        import select

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        env = dict(os.environ)
        for key in ("GITHUB_ACTIONS", "CI"):
            env.pop(key, None)

        def terminal(answer, **extra):
            with subprocess.Popen(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "groundtruth",
                    "audit",
                    "--demo",
                    "--interactive",
                    "--session",
                    self.folder,
                ],
                stdin=slave,
                stdout=slave,
                stderr=slave,
                env=dict(env, **extra),
            ) as child:
                try:
                    for key in answer.splitlines():
                        output = b""
                        while b" > " not in output:
                            self.assertTrue(select.select([master], [], [], 8)[0])
                            output += os.read(master, 4096)
                        self.assertIn(b"Question", output)
                        self.assertIn(b"Passage", output)
                        self.assertNotIn(b"hold-v2", output)
                        os.write(master, key + b"\n")
                    return child.wait(timeout=8)
                finally:
                    if child.poll() is None:
                        child.kill()

        self.assertEqual(terminal(b"", CI="true"), 2)
        self.assertFalse(self.folder.exists())
        self.assertEqual(terminal(b"2\nq\n"), 3)
        self.assertEqual(terminal(b"2\n"), 1)
        self.assertEqual(self.cli().returncode, 1)
