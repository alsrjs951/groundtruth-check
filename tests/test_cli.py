import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "examples" / "cases.jsonl"
ANSWERS = ROOT / "examples" / "answers.jsonl"


def run_cli(*args, keys=""):
    return subprocess.run(
        [sys.executable, "-B", "-m", "groundtruth", *args],
        cwd=ROOT,
        input=keys,
        text=True,
        capture_output=True,
    )


class ExampleTests(unittest.TestCase):
    def test_demo_replays_canonical_files(self):
        replay = run_cli(CASES, "--answers", ANSWERS)
        demo = run_cli("--demo", "--format", "jsonl")
        self.assertEqual(demo.returncode, 0, demo.stderr)
        self.assertEqual(demo.stdout, replay.stdout)
        self.assertIn("groundtruth-lab", run_cli("--version").stdout)
        self.assertIn("--init-example", run_cli("--help").stdout)

    def test_copy_once_preserves_user_files_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "새 자료"
            result = run_cli("--init-example", target)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                {p.name for p in target.iterdir()},
                {"cases.jsonl", "answers.jsonl", "README.md"},
            )
            for path in target.iterdir():
                self.assertEqual(
                    path.read_bytes(), (CASES.parent / path.name).read_bytes()
                )
            marker = target / CASES.name
            marker.write_bytes(b"keep")
            link = Path(tmp) / "link"
            link.symlink_to(target, target_is_directory=True)
            for path in (target, marker, link):
                self.assertEqual(run_cli("--init-example", path).returncode, 2)
                self.assertEqual(marker.read_bytes(), b"keep")

    def test_exclusive_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "example"
            for args in (
                [],
                ["--demo", CASES],
                ["--demo", "--answers", ANSWERS],
                ["--init-example", target, "--demo"],
                ["--init-example", target, "--answers", ANSWERS],
            ):
                result = run_cli(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
            self.assertFalse(target.exists())


class CliTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.log = Path(directory.name) / "answers.jsonl"

    def invoke(self, cases=CASES, answers=None, keys=None, ok=True):
        cmd = [cases]
        if answers:
            cmd.extend(["--answers", str(answers)])
        if keys is not None:
            cmd.append("--interactive")
        proc = run_cli(*cmd, keys=keys or "")
        if not ok:
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")
            self.assertNotIn("Traceback", proc.stderr)
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return [json.loads(line) for line in proc.stdout.splitlines()]

    def test_fixture(self):
        initial = self.invoke()
        self.assertEqual([r["b_hit"] for r in initial], [1, None, None, None])
        final = self.invoke(answers=ANSWERS)
        self.assertEqual([r["b_hit"] for r in final], [1, 1, 0, 1])
        self.assertEqual([len(r["reviewed"]) for r in final], [0, 2, 2, 1])
        self.assertEqual(final[-1]["unjudged"], ["s4"])

    def test_pause_defer_eof_and_restart(self):
        out = self.invoke(answers=self.log, keys="invalid\n0\n?\nq\n")
        self.assertEqual(out[1]["next"]["sid"], "s5")
        self.assertEqual(out[2]["reason"], "pending")
        self.assertEqual(out, self.invoke(answers=self.log, keys=""))
        self.log.write_text(self.log.read_text().rstrip())
        complete = self.invoke(answers=self.log, keys="1\n0\n0\n1\n")
        self.assertEqual(complete, self.invoke(answers=self.log))
        self.assertEqual([r["b_hit"] for r in complete], [1, 1, 0, 1])
        for line in self.log.read_text().splitlines():
            row = json.loads(line)
            self.assertEqual(row["source"], "human")
            self.assertGreaterEqual(row["seconds"], 0)

    def test_wrong_order_missing_or_duplicate(self):
        self.invoke(keys="1\n", ok=False)
        self.invoke(answers=self.log, ok=False)
        rows = ANSWERS.read_text().splitlines()
        for bad in (rows[1], rows[0] + "\n" + rows[0], "{", '{"qid":"absent"}'):
            self.log.write_text(bad)
            self.invoke(answers=self.log, keys="1\n", ok=False)
            self.assertEqual(self.log.read_text(), bad)

    def test_case_errors_and_changed_text(self):
        sample = CASES.read_text()
        for bad in ("", "{}", '{"qid":"q","qid":"x"}', sample + sample):
            self.log.write_text(bad)
            self.invoke(cases=self.log, ok=False)
        self.log.write_text(sample.replace("30일", "15일"))
        self.invoke(cases=self.log, answers=ANSWERS, ok=False)

    def test_summary_formats_and_exit_codes(self):
        pending = run_cli(CASES, "--require-complete", "--format", "json")
        self.assertEqual(pending.returncode, 3)
        self.assertIsNone(json.loads(pending.stdout)["groups"][0]["final"])
        replay = run_cli(
            CASES, "--answers", ANSWERS, "--require-complete", "--format", "json"
        )
        self.assertEqual(replay.returncode, 0)
        (group,) = json.loads(replay.stdout)["groups"]
        self.assertEqual(group["pairs"]["reviewed"], 5)
        self.assertIn("37.5%", run_cli("--demo").stdout)
        self.assertIn("3개 미결", run_cli(CASES, "--format", "text").stdout)
        self.assertEqual(run_cli("--demo", "--format", "bad").returncode, 2)

    def test_empty_results_and_zero_denominators(self):
        row = json.loads(CASES.read_text().splitlines()[0])
        row.update(a=[], b=[], passages={})
        row["prior"]["labels"] = {}
        self.log.write_text(json.dumps(row))
        out = run_cli(self.log, "--format", "json", "--require-complete")
        self.assertEqual(out.returncode, 0)
        final = json.loads(out.stdout)["groups"][0]["final"]
        self.assertEqual([final["a_hits"], final["b_hits"]], [0, 0])
        self.assertIsNone(final["additional_reduction"])
        self.assertIsNone(final["total_reduction"])
        self.assertIn("해당 없음", run_cli(self.log, "--format", "text").stdout)

    def test_replay_errors_report_the_file_and_line_before_any_writes(self):
        history = ANSWERS.read_bytes().splitlines()
        for bad in (
            history[0],
            b"\xff",
            b'{"qid":"later","label":NaN}',
            b'{"qid":"\\ud800"}',
        ):
            raw = history[0] + b"\n" + bad
            self.log.write_bytes(raw)
            out = run_cli(CASES, "--interactive", "--answers", self.log, keys="1\n")
            self.assertEqual(out.returncode, 2)
            self.assertIn(f"{self.log}:2", out.stderr)
            self.assertNotIn("Traceback", out.stderr)
            self.assertNotIn("질문 '", out.stderr)
            self.assertEqual(self.log.read_bytes(), raw)

    def test_interactive_rejects_links_and_case_aliases(self):
        self.log.symlink_to(CASES)
        self.invoke(answers=self.log, keys="1\n", ok=False)
        self.log.unlink()
        self.log.symlink_to(self.log.with_name("missing"))
        self.invoke(answers=self.log, keys="1\n", ok=False)
        self.assertFalse(self.log.exists())
        self.invoke(answers=CASES, keys="1\n", ok=False)

    def test_report_matches_summary_without_contaminating_output(self):
        target = self.log.with_suffix(".html")
        result = run_cli("--demo", "--format", "json", "--report", target)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(target), result.stderr)
        summary = json.loads(result.stdout)
        self.assertTrue(summary["demo"])
        page = target.read_text()
        self.assertIn("가상 예제", page)
        self.assertIn("37.5%", page)
        self.assertIn("15%", page)
        self.assertIn("3 / 4개 성공", page)
        self.assertEqual(run_cli("--demo", "--report", target).returncode, 2)
        self.assertEqual(page, target.read_text())

    def test_report_conflicts_fail_before_review_and_write_nothing(self):
        target = self.log.with_suffix(".html")
        target.write_bytes(b"keep")
        dangling = target.with_name("link.html")
        dangling.symlink_to(self.log)
        for bad in (target, dangling, self.log, target / "x.html"):
            result = run_cli(
                CASES,
                "--interactive",
                "--answers",
                self.log,
                "--report",
                bad,
                keys="1\n",
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("질문 '", result.stderr)
            self.assertFalse(self.log.exists())
        self.assertEqual(target.read_bytes(), b"keep")
        new = target.with_name("new.html")
        self.assertEqual(
            run_cli(
                CASES, "--interactive", "--answers", new, "--report", new
            ).returncode,
            2,
        )
        self.assertFalse(new.exists())
        self.assertEqual(
            run_cli("--init-example", self.log, "--report", new).returncode, 2
        )
        self.assertFalse(self.log.exists())

    def test_report_is_not_created_when_validation_fails(self):
        target = self.log.with_suffix(".html")
        self.log.write_bytes(b"{")
        out = run_cli(CASES, "--answers", self.log, "--report", target)
        self.assertEqual(out.returncode, 2)
        self.assertFalse(target.exists())

    def test_interactive_report_then_resume(self):
        target = self.log.with_suffix(".html")
        args = [CASES, "--answers", self.log, "--interactive", "--require-complete"]
        partial = run_cli(*args, "--report", target, keys="0\n?\nq\n")
        self.assertEqual(partial.returncode, 3)
        self.assertIn("3개 미결", partial.stdout)
        self.assertIn("최대 5건", partial.stdout)
        self.assertNotIn("Success@", target.read_text())
        history = self.log.read_bytes()
        result = run_cli(*args, "--report", target, keys="1\n")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.log.read_bytes(), history)
        final = target.with_name("final.html")
        done = run_cli(*args, "--report", final, keys="1\n0\n0\n1\n")
        self.assertEqual(done.returncode, 0)
        self.assertIn("37.5%", done.stdout)
        self.assertIn("37.5%", final.read_text())
        self.assertNotIn("Success@", target.read_text())
        self.assertEqual(len(self.log.read_bytes().splitlines()), 5)


if __name__ == "__main__":
    unittest.main()
