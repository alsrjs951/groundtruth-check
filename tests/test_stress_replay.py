"""The test contains a digest and no case data. The private JSON stays local."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from groundtruth import StressError, replay_failure, stress_test


def preserve(query, hits, window):
    return [h["id"] for h in hits]


def row(q="one"):
    return {
        "qid": q,
        "query": "private\nquery",
        "baseline": ["private-first"],
        "hits": [{"id": "private-first", "text": "secret-txt"}, {"id": "second"}],
        "grades": {"private-first": 1, "second": 0},
    }


@contextmanager
def simulated_local():
    # No real cases, credentials or project paths in this exercise.
    with patch.dict(os.environ, {"CI": "", "GITHUB_ACTIONS": ""}):
        yield


def command(*args, code=0, ci=False, module=True, env=None):
    variables = {
        **os.environ,
        "CI": "true" if ci else "",
        "GITHUB_ACTIONS": "",
        **(env or {}),
    }
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            *(["groundtruth", "stress"] if module else []),
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env=variables,
    )
    if result.returncode != code:
        raise AssertionError(
            f"Unexpected exit code {result.returncode} instead of {code}."
        )
    if any(
        secret in (result.stdout + result.stderr)
        for secret in (
            "private-first",
            "secret-txt",
            "private-import",
            "private-call",
            "secret-path",
        )
    ):
        raise AssertionError("Unexpected input in a command response.")
    return result


class ReplayTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.saved = self.root / "loss"
        local = simulated_local()
        local.__enter__()
        self.addCleanup(local.__exit__, None, None, None)

    def run_check(self, fn=preserve, rows=None, **kwargs):
        opts = dict(k=1, window=2, ids="off", order="require", save_failure=self.saved)
        return stress_test(fn, [row()] if rows is None else rows, **{**opts, **kwargs})

    def test_original_failure_preserves_gains_losses_and_protected_list(self):
        lost = dict(row(), protected=True)
        lost["hits"].reverse()
        gained = dict(row("two"), baseline=["second"])
        self.assertEqual(
            self.run_check(
                rows=[dict(lost, protected=False), gained], order="off"
            ).status,
            "PASS",
        )
        self.assertFalse(self.saved.exists())
        r = self.run_check(rows=[lost, gained], order="off")
        self.assertEqual(
            (r.status, r.first_failure, r.calls, r.replay_calls), ("FAIL", 1, 4, 2)
        )
        result = replay_failure(preserve, self.saved)
        self.assertEqual(
            (result.signal, result.status, result.questions, result.calls),
            ("original", "FAIL", 2, 2),
        )
        self.assertNotIn("private", repr(result))
        self.assertEqual(
            json.loads((self.saved / "failing_case.json").read_bytes())["cases"],
            [lost, gained],
        )

    def test_keep_a_loss_that_only_appears_when_two_questions_change(self):
        a, b = row(), dict(row("two"), baseline=["second"])
        r = self.run_check(rows=[a, b], strategy="exhaustive")
        self.assertEqual((r.first_failure, r.trials, r.calls), (4, 4, 12))
        replay = replay_failure(preserve, self.saved)
        self.assertEqual(
            (replay.original, replay.saved, replay.status), ("PASS", "FAIL", "FAIL")
        )

    def test_alias_error_replays_and_a_repair_must_still_pass_original(self):
        r = row()
        r["hits"].reverse()

        def memory(query, hits, window):
            return sorted(
                preserve(query, hits, window), key=lambda s: s != "private-first"
            )

        self.assertEqual(self.run_check(memory, [r], ids="require").first_failure, 2)
        self.assertEqual(replay_failure(memory, self.saved).status, "FAIL")

        def inverse(query, hits, window):
            ids = preserve(query, hits, window)
            return ids if "private-first" in ids else list(reversed(ids))

        replay = replay_failure(inverse, self.saved)
        self.assertEqual(
            (replay.original, replay.saved, replay.status), ("FAIL", "PASS", "FAIL")
        )

    def test_no_write_on_warning_or_when_ranking_is_unstable(self):
        self.assertEqual(self.run_check(order="observe").status, "REVIEW")
        self.assertFalse(self.saved.exists())
        n = 0

        def changing(query, hits, window):
            nonlocal n
            n += 1
            return preserve(query, hits if n <= 2 else hits[::-1], window)

        with self.assertRaises(StressError) as caught:
            self.run_check(changing)
        self.assertEqual(caught.exception.reason, "UNSTABLE")
        self.assertFalse(self.saved.exists())

    def test_no_overwrite_no_partial_output_and_owner_only(self):
        for flag in ("CI", "GITHUB_ACTIONS"):
            with patch.dict(os.environ, {flag: "true"}), self.assertRaises(StressError):
                self.run_check()
            self.assertFalse(self.saved.exists())
        if os.name == "posix":
            self.saved.symlink_to(self.root / "missing")
            with self.assertRaises(StressError):
                self.run_check()
            self.saved.unlink()
        real_open = os.open

        def abort(path, *args, **kwargs):
            if Path(path).name == "test_regression.py":
                raise OSError("private")
            return real_open(path, *args, **kwargs)

        with patch("os.open", side_effect=abort), self.assertRaises(StressError):
            self.run_check()
        self.assertFalse(self.saved.exists())
        self.run_check()
        entries = {p.name: p.read_bytes() for p in self.saved.iterdir()}
        self.assertEqual(
            set(entries), {"README.md", "test_regression.py", "failing_case.json"}
        )
        if os.name == "posix":
            for path in [self.saved, *self.saved.iterdir()]:
                self.assertEqual(path.stat().st_mode & 0o077, 0)
        with self.assertRaises(StressError):
            self.run_check()
        self.assertEqual(
            entries, {p.name: p.read_bytes() for p in self.saved.iterdir()}
        )

    def test_edits_fail_before_ranker_and_no_input_in_test(self):
        self.run_check()
        case = self.saved / "failing_case.json"
        test = self.saved / "test_regression.py"
        self.assertNotIn(
            "private", test.read_text().lower().replace("private failing input", "")
        )
        self.assertNotIn("secret-txt", test.read_text())
        data = case.read_bytes()
        for old, new in (
            (b'"k": 1', b'"k": 2'),
            (b'"second": 0', b'"second": 1'),
            (b'"trial": 2', b'"trial": 1'),
            (b'"order"', b'"ids"'),
        ):
            case.write_bytes(data.replace(old, new))
            self.assertNotEqual(data, case.read_bytes())
            with self.assertRaisesRegex(StressError, "intact"):
                replay_failure(None, self.saved)
        case.write_bytes(data)
        test.write_bytes(test.read_bytes() + b"\n")
        with self.assertRaisesRegex(StressError, "intact"):
            replay_failure(preserve, self.saved)


class StressCliTests(unittest.TestCase):
    def test_starter_demo_and_real_discovery_before_and_after_repair(self):
        d = json.loads(command("--demo", "--format=json").stdout)
        self.assertEqual(
            [
                d["results"][name]["order"]["failed"]
                for name in ("Move last first", "Remember one ID", "Match title")
            ],
            [88, 24, 0],
        )
        self.assertIn("88/216", command("--demo", "--format", "markdown").stdout)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            app, loss = root / "app", root / "loss"
            command("--init-example", app)
            command("--init-example", app, code=2)
            script = app / "ranker.py"
            args = [
                "--ranker",
                script,
                "--cases",
                app / "cases.jsonl",
                "--k",
                "2",
                "--min-rel",
                "2",
                "--window",
                "3",
                "--order",
                "require",
            ]
            self.assertIn("Original PASS", command(*args, code=1).stdout)
            data = json.loads(
                command(
                    *args, "--save-failure", loss, "--format", "json", code=1
                ).stdout
            )
            self.assertEqual((data["first_failure"], data["replay_calls"]), (4, 6))
            for code in (1, 0):
                env = {"GROUNDTRUTH_RANKER": str(script)}
                command("unittest", "discover", "-s", app, module=False, code=code)
                command(
                    "unittest", "discover", "-s", loss, module=False, env=env, code=code
                )
                command("--replay", loss, "--ranker", script, code=code)
                command(
                    *args, "--strategy", "exhaustive", "--max-trials", "217", code=code
                )
                if code:
                    script.write_text(
                        script.read_text().replace(
                            "USE_TITLE = False", "USE_TITLE = True"
                        )
                    )

    def test_cli_errors_are_static_and_import_runs_only_after_data_validation(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            code, data = root / "secret-path.py", root / "test.jsonl"
            stamp = root / "imported"
            code.write_text(
                "import sys, pathlib\nprint('private-import')\n"
                f"pathlib.Path({str(stamp)!r}).touch()\n"
                "def rerank(q, h, w):\n    print('private-call', file=sys.stderr)\n"
                "    return [s['id'] for s in h]\n",
                encoding="utf8",
            )
            args = ["--cases", data, "--ranker", code, "--k", "1", "--window", "2"]
            command(*args, code=2)
            data.write_text(json.dumps(row()))
            for extra in (
                ["--max-trials", "0"],
                ["--k=1"],
                ["--demo"],
                ["--private-first"],
                ["--save-failure", root / "out", "--format=markdown"],
            ):
                command(*args, *extra, code=2)
            command(*args, "--save-failure", root / "out", ci=True, code=2)
            self.assertFalse(stamp.exists())
            warning = command(*args, "--format=markdown", ci=True, code=3)
            self.assertTrue(stamp.exists())
            self.assertIn("### REVIEW", warning.stdout)
            self.assertEqual(warning.stderr, "")
            for line in (
                "raise RuntimeError('private-import')",
                "raise SystemExit(0)",
                "def rerank(*a): raise ValueError('secret-txt')",
            ):
                code.write_text(line)
                error = command(*args, "--format=json", code=2)
                self.assertEqual(json.loads(error.stdout)["reason"], "RANKER_ERROR")
                self.assertEqual(error.stderr, "")
