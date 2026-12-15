"""회귀 판단·응답 예산·파일·자동화 계약을 별도로 확인한다."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path

from groundtruth import check, check_cases, compare, compare_cases

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
RUNS = EXAMPLES / "compare"


def cli(*args, keys=""):
    return subprocess.run(
        [sys.executable, "-B", "-m", "groundtruth", "check", *args],
        cwd=ROOT,
        input=keys,
        capture_output=True,
        text=True,
    )


class RuleTests(unittest.TestCase):
    def test_exhaustive_two_questions_with_shared_candidates(self):
        # 두 질문의 동일한 구절 이름도 서로 다른 판정을 받을 수 있다.
        for left, right in (
            (["a", "x"], ["b", "x"]),
            (["x"], ["x"]),
            ([], ["b"]),
            (["a"], []),
        ):
            a = {"1": left, "2": ["a"]}
            b = {"1": right, "2": ["b"]}
            pairs = [(q, sid) for q in a for sid in sorted(set(a[q] + b[q]))]
            for grades in product((-1, 0, 1), repeat=len(pairs)):
                labels = {"1": {}, "2": {}}
                hidden = []
                for (q, s), v in zip(pairs, grades):
                    labels[q][s] = v
                    if v == -1:
                        hidden.append((q, s))
                outcomes = set()
                for values in product((0, 1), repeat=len(hidden)):
                    filled = {**dict(zip(pairs, grades)), **dict(zip(hidden, values))}
                    hits = [
                        sum(any(filled[q, s] for s in run[q]) for q in run)
                        for run in (a, b)
                    ]
                    outcomes.add(hits[1] - hits[0])
                result = check(a, b, labels, k=2)
                expected = {frozenset({True}): "PASS", frozenset({False}): "FAIL"}.get(
                    frozenset(x >= 0 for x in outcomes), "REVIEW"
                )
                self.assertEqual(result.status, expected)
                self.assertEqual(result.delta_hits, (min(outcomes), max(outcomes)))
                self.assertEqual(bool(result.next_reviews), expected == "REVIEW")
                self.assertEqual(result.review_lower_bound > 0, expected == "REVIEW")
                for request in result.next_reviews:
                    self.assertIn((request.qid, request.sid), hidden)

    def test_existing_rank_policy_is_distinct(self):
        a, b = RUNS / "baseline.txt", RUNS / "candidate.txt"
        start = RUNS / "qrels-start.txt"
        self.assertEqual(compare(a, b, start, k=2).winner, "undecided")
        passing = check(a, b, start, k=2)
        self.assertEqual(
            (passing.status, passing.delta_hits, passing.next_reviews),
            ("PASS", (0, 3), ()),
        )
        pending = check(b, a, start, k=2)
        self.assertEqual((pending.status, pending.delta_hits), ("REVIEW", (-3, 0)))
        self.assertEqual(pending.review_lower_bound, 1)
        self.assertEqual(check(b, a, RUNS / "qrels.txt", k=2).exit_code, 1)

    def test_budget_is_separate_from_decision(self):
        a = {q: ["x"] for q in "dcba"}
        b = {q: ["y"] for q in a}
        prior = {q: {"x": int(q in "ab")} for q in a}
        for limit in (0, 1, 2, 4, 8, None):
            result = check(a, b, prior, k=1, budget=limit)
            self.assertEqual((result.status, result.review_lower_bound), ("REVIEW", 2))
            self.assertEqual([r.qid for r in result.next_reviews], list("abcd"[:limit]))
        for invalid in (True, False, 1.5, -1, "5"):
            with self.assertRaises(ValueError):
                check(a, b, prior, k=1, budget=invalid)
        with self.assertRaises(ValueError):
            check(a, {}, prior, k=1)

    def test_strategy_changes_only_the_queue_and_replays_one_at_a_time(self):
        a = {q: ["x"] for q in "abcd"}
        b = {"a": ["long1", "long2"], "b": ["x", "short2"], "c": ["short1"], "d": ["v"]}
        labels = {q: {"x": int(q in "ad")} for q in a}
        original = check(a, b, labels, k=2)
        first = check(a, b, labels, k=2, strategy="short")
        self.assertEqual([r.qid for r in original.next_reviews], list("abcd"))
        self.assertEqual([r.qid for r in first.next_reviews], list("cdba"))
        self.assertEqual(
            (first.status, first.delta_hits), (original.status, original.delta_hits)
        )
        labels["a"]["long1"] = 0
        self.assertEqual(check(a, b, labels, k=2, budget=1).next_reviews[0].qid, "b")
        with self.assertRaises(ValueError):
            check(a, b, labels, k=2, strategy="guess")

    def test_tighter_review_bound_counts_all_remaining_negatives(self):
        a = {q: ["a"] for q in "abc"}
        b = {q: ["b", "c"] for q in a}
        prior = {q: {"a": 1} for q in a}
        initial = check(a, b, prior, k=2)
        self.assertEqual(initial.delta_hits, (-3, 0))
        self.assertEqual(initial.review_lower_bound, 2)
        prior["a"]["b"] = 0
        self.assertEqual(check(a, b, prior, k=2).review_lower_bound, 1)
        prior["a"]["c"] = 0
        self.assertEqual(check(a, b, prior, k=2).status, "FAIL")
        self.assertEqual(check(a, b, prior, k=2).review_lower_bound, 0)

    def test_unknown_baseline_with_two_shared_pairs_requires_two_answers(self):
        # 각 질문에서 A만 성공하려면 전용 구절이 양성이고 공통 구절은 음성이어야 한다.
        # 통과에는 질문마다 한 건, 하락에는 한 질문의 두 건이 필요하다.
        a = {q: ["only", "shared"] for q in ("left", "right")}
        b = {q: ["shared"] for q in a}
        result = check(a, b, {}, k=2)
        self.assertEqual(result.delta_hits, (-2, 0))
        self.assertEqual(result.review_lower_bound, 2)
        partial = {"left": {"only": 1}}
        self.assertEqual(check(a, b, partial, k=2).review_lower_bound, 1)
        partial["left"]["shared"] = 0
        self.assertEqual(check(a, b, partial, k=2).status, "FAIL")

    def test_one_favorable_answer_can_cancel_a_possible_loss_elsewhere(self):
        a = {"left": ["x", "y"], "right": []}
        b = {"left": [], "right": ["p", "q"]}
        result = check(a, b, {}, k=2)
        self.assertEqual(result.delta_hits, (-1, 1))
        self.assertEqual(result.review_lower_bound, 1)
        self.assertEqual(check(a, b, {"right": {"q": 1}}, k=2).status, "PASS")

    def test_legacy_history_is_read_only(self):
        cases, answers = EXAMPLES / "cases.jsonl", EXAMPLES / "answers.jsonl"
        result = check_cases(cases, answers)
        self.assertEqual((result.status, result.reviewed), ("PASS", 5))
        self.assertEqual(result.delta_hits, compare_cases(cases, answers).delta_hits)
        self.assertTrue(check_cases(cases, budget=1).next_reviews[0].task)


class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.history = self.root / "local.jsonl"
        self.interactive = (
            "--cases",
            EXAMPLES / "cases.jsonl",
            "--interactive",
            "--answers",
            self.history,
            "--format",
            "json",
        )

    def test_three_status_codes_and_invalid_inputs(self):
        for example, status, code in (
            ("improved", "PASS", 0),
            ("regressed", "FAIL", 1),
            ("pending", "REVIEW", 3),
            ("reviewed", "PASS", 0),
        ):
            run = cli("--demo", example, "--format", "json")
            self.assertEqual(run.returncode, code, run.stderr)
            self.assertEqual(json.loads(run.stdout)["status"], status)
            self.assertEqual(run.stderr, "")
        for bad in (
            [],
            ["--demo", "--k", "1"],
            ["--demo", "--answers", "x"],
            ["--demo", "--budget", "-1"],
            ["--baseline", "x"],
            ["--cases", "x", "--interactive"],
            ["--init-example", self.root, "--budget", "0"],
            ["--demo", "--interactive"],
            ["--demo", "--order", "rank"],
            ["--demo", "--require-decided"],
            [*self.interactive, "--requests", self.history],
        ):
            self.assertEqual(cli(*bad).returncode, 2, bad)

    def test_explicit_rank_and_minimum_grade_in_trec(self):
        a, b, labels = [self.root / name for name in ("a", "b", "qrels")]
        a.write_text("q Q0 x 1 1 A\n")
        b.write_text("q Q0 y 2 5 B\nq Q0 z 1 0 B\n")
        labels.write_text("q 0 x 2\nq 0 y 1\nq 0 z -1\n")
        args = ("--baseline", a, "--candidate", b, "--qrels", labels, "--k", "1")
        self.assertEqual(cli(*args).returncode, 0)
        self.assertEqual(cli(*args, "--min-rel", "2").returncode, 1)
        self.assertEqual(cli(*args, "--min-rel", "2", "--order", "rank").returncode, 3)
        self.assertEqual(cli(*args, "--min-rel", "0").returncode, 2)
        labels.write_text("q 0 x 1\nq 0 x 1\n")
        self.assertEqual(cli(*args).returncode, 2)

    def test_exclusive_output_and_aggregate_logs(self):
        files = self.root / "private-path"
        self.assertEqual(cli("--init-example", files).returncode, 0)
        args = (
            "--baseline",
            files / "baseline.jsonl",
            "--candidate",
            files / "pending.jsonl",
            "--qrels",
            files / "known.jsonl",
            "--k",
            "1",
        )
        result = cli(
            *args, "--requests", self.history, "--budget", "1", "--format", "json"
        )
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(json.loads(result.stdout)["request_count"], 1)
        self.assertEqual(
            json.loads(self.history.read_text()), {"qid": "recover", "sid": "d1"}
        )
        if os.name == "posix":
            self.assertEqual(self.history.stat().st_mode & 0o077, 0)
        link = self.root / "link"
        link.symlink_to(self.history)
        before = self.history.read_bytes()
        refused = cli(*args, "--requests", self.history)
        self.assertEqual(refused.returncode, 2)
        self.assertEqual(cli(*args, "--requests", link).returncode, 2)
        self.assertEqual(self.history.read_bytes(), before)
        self.assertEqual(cli("--init-example", files).returncode, 2)
        (files / "known.jsonl").write_text("invalid-marker\n")
        error = cli(*args)
        self.assertEqual(error.returncode, 2)
        for command in (result, refused, error):
            for sensitive in (
                "recover",
                "d1",
                "private-path",
                "invalid-marker",
                str(self.root),
            ):
                self.assertNotIn(sensitive, command.stdout + command.stderr)

    def test_markdown_uses_counts_only_and_preserves_exit_status(self):
        files = self.root / "PRIVATE-path"
        self.assertEqual(cli("--init-example", files).returncode, 0)
        for source in files.glob("*.jsonl"):
            value = (
                source.read_text()
                .replace("recover", "PRIVATE-query")
                .replace("d1", "PRIVATE-article")
            )
            source.write_text(value)
        for candidate, status, code, bounds in (
            ("improved", "PASS", 0, "[+1, +1]"),
            ("regressed", "FAIL", 1, "[-2, -1]"),
            ("pending", "REVIEW", 3, "[-1, +0]"),
            ("absent", "ERROR", 2, None),
        ):
            run = cli(
                "--baseline",
                files / "baseline.jsonl",
                "--candidate",
                files / (candidate + ".jsonl"),
                "--qrels",
                files / "known.jsonl",
                "--k",
                "1",
                "--format",
                "markdown",
            )
            with self.subTest(candidate=candidate):
                self.assertEqual(run.returncode, code)
                self.assertEqual(run.stderr, "")
                self.assertTrue(run.stdout.startswith(f"### {status} · "))
                self.assertNotIn("PRIVATE", run.stdout)
                self.assertNotIn(str(self.root), run.stdout)
                if bounds:
                    self.assertIn(bounds, run.stdout)
                self.assertEqual("best case" in run.stdout, status == "REVIEW")

    def test_markdown_suppresses_invalid_values_and_local_review(self):
        cases = self.root / "PRIVATE.jsonl"
        cases.write_text(
            (EXAMPLES / "cases.jsonl")
            .read_text(encoding="utf-8")
            .replace("보관함", "PRIVATE")
            .replace("shared", "PRIVATE-ID"),
            encoding="utf-8",
        )
        run = cli("--cases", cases, "--format=markdown")
        self.assertEqual(run.returncode, 3)
        self.assertNotIn("PRIVATE", run.stdout + run.stderr)
        self.assertNotIn("30일", run.stdout + run.stderr)
        for args in (
            ["--demo", "PRIVATE-value"],
            ["--demo", "--budget", "PRIVATE-budget"],
            ["--demo", "--PRIVATE-flag"],
            ["--demo", "--requests", cases],
            ["--cases", cases, "--answers", self.history, "--interactive"],
            ["--cases", self.root / "PRIVATE-missing"],
        ):
            error = cli(*args, "--format", "markdown")
            self.assertEqual(error.returncode, 2)
            self.assertTrue(error.stdout.startswith("### ERROR · "))
            self.assertEqual(error.stderr, "")
            self.assertNotIn("PRIVATE", error.stdout)
        self.assertFalse(self.history.exists())
        cases.write_text("[" * 3000 + "PRIVATE-invalid")
        nested = cli("--format=markdown", "--cases", cases)
        self.assertEqual(nested.returncode, 2)
        self.assertTrue(nested.stdout.startswith("### ERROR · "))
        self.assertEqual(nested.stderr, "")

    def test_interactive_budget_resume_and_stop_inside_first_batch(self):
        zero = cli(*self.interactive, "--budget", "0", keys="1\n")
        self.assertEqual(zero.returncode, 3)
        self.assertFalse(self.history.exists())
        one = cli(*self.interactive, "--budget", "1", keys="1\n1\n1\n")
        self.assertEqual(one.returncode, 3, one.stderr)
        self.assertEqual(json.loads(one.stdout)["reviewed"], 1)
        self.assertEqual(len(self.history.read_bytes().splitlines()), 1)
        two = cli(*self.interactive, "--budget", "5", keys="1\n1\n1\n")
        self.assertEqual(two.returncode, 0, two.stderr)
        self.assertEqual(json.loads(two.stdout)["reviewed"], 2)
        self.assertEqual(len(self.history.read_bytes().splitlines()), 2)
        self.assertEqual(
            check_cases(EXAMPLES / "cases.jsonl", self.history).status, "PASS"
        )
        self.assertEqual(
            compare_cases(EXAMPLES / "cases.jsonl", self.history).winner, "undecided"
        )
        self.assertEqual(cli(*self.interactive, keys="1\n").stderr, "")

    def test_bound_warning_and_remaining_budget(self):
        warning = cli(
            "--cases", EXAMPLES / "cases.jsonl", "--budget", "1", "--strategy", "short"
        )
        self.assertEqual(warning.returncode, 3)
        self.assertIn("예산만으로 확정할 수 없습니다", warning.stdout)
        outcome = cli(
            *self.interactive, "--strategy", "short", "--budget", "2", keys="0\n?\n"
        )
        result = json.loads(outcome.stdout)
        self.assertEqual(result["strategy"], "short")
        self.assertEqual(result["budget_remaining"], 1)
        self.assertEqual(result["reviewed"], 1)

    def test_defer_or_quit_does_not_guess_a_label(self):
        for key in ("?", "q", ""):
            run = cli(*self.interactive, keys=key)
            self.assertEqual(run.returncode, 3)
            self.assertEqual(json.loads(run.stdout)["reviewed"], 0)
            self.assertEqual(self.history.read_bytes(), b"")
