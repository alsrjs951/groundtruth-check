"""경로 입력·명령줄·0.1.0 이력과 Python API의 일치 검사."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from groundtruth import compare, compare_cases

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "examples/cases.jsonl"
ANSWERS = ROOT / "examples/answers.jsonl"


def cli(*args, keys="", expected=0, legacy=False):
    prefix = [] if legacy else ["compare"]
    result = subprocess.run(
        [sys.executable, "-B", "-m", "groundtruth", *prefix, *args],
        cwd=ROOT,
        input=keys,
        text=True,
        capture_output=True,
    )
    if result.returncode != expected or "Traceback" in result.stderr:
        raise AssertionError((result.returncode, result.stderr))
    if expected == 2 and result.stdout:
        raise AssertionError(result.stdout)
    return result


class FileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a, self.b, self.labels = (self.root / name for name in ("A", "B", "qrels"))
        self.a.write_text("q Q0 a 1 0.5 a\nq Q0 z 2 5e-1 a\n")
        self.b.write_text("q Q0 c 2 1 b\nq Q0 b 1 -.3 b\n")
        self.labels.write_text("q 0 a 2\nq 0 b 0\nq 0 z 1\nq 0 c 3\n")
        self.args = (
            "--baseline",
            self.a,
            "--candidate",
            self.b,
            "--qrels",
            self.labels,
            "--k",
            "1",
        )

    def test_scores_break_ties_by_id_and_rank_uses_position(self):
        for order, winner in (("score", "B"), ("rank", "A")):
            state = compare(
                self.a, str(self.b), self.labels, k=1, min_rel=2, order=order
            )
            self.assertEqual(state.winner, winner)
            output = cli(
                *self.args, "--min-rel", "2", "--order", order, "--format", "json"
            )
            self.assertEqual(state.to_dict(), json.loads(output.stdout))
        self.assertEqual(compare(self.a, self.b, self.labels, k=1).winner, "tie")
        self.assertIn("동률", cli(*self.args).stdout)

    def test_missing_grade_and_unjudged_do_not_promote_lower_rows(self):
        self.labels.write_text("q 0 z -1\nq 0 a 2\n")
        state = compare(self.a, self.b, self.labels, k=1)
        self.assertEqual((state.known_pairs, state.missing_pairs), (0, 2))
        self.assertEqual(state.delta_hits, (-1, 1))
        result = cli(*self.args, "--require-decided", "--format", "json", expected=3)
        self.assertEqual(
            json.loads(result.stdout)["next_reviews"], [{"qid": "q", "sid": "z"}]
        )
        self.labels.write_text("q 0 z 0\nq 0 c 0\n")
        self.assertEqual(compare(self.a, self.b, self.labels, k=1).winner, "tie")
        self.labels.write_text("")
        self.assertEqual(compare(self.a, self.b, self.labels, k=1), state)

    def test_jsonl_order_and_explicit_empty(self):
        a, b, labels = (self.root / f"{x}.jsonl" for x in ("a", "b", "labels"))
        a.write_text('{"qid":"q","ids":["a","z"]}\n{"qid":"e","ids":[]}\n')
        b.write_text('{"qid":"e","ids":[]}\n{"qid":"q","ids":["b"]}\n')
        labels.write_text('{"qid":"q","sid":"a","label":1}\n')
        state = compare(a, b, labels, k=1)
        self.assertEqual(state.order, "provided")
        self.assertEqual((state.questions, state.delta_hits), (2, (-1, 0)))
        self.assertEqual(
            state, compare({"q": ["a", "z"], "e": []}, b, {"q": {"a": 1}}, k=1)
        )
        result = cli(
            "--baseline",
            a,
            "--candidate",
            b,
            "--qrels",
            labels,
            "--k",
            "1",
            "--format",
            "json",
        )
        self.assertEqual(json.loads(result.stdout), state.to_dict())
        for bad in (
            '{"qid":"q","sid":"a","label":true}',
            '{"qid":"q","sid":"a","label":0,"label":1}',
            '{"qid":"q","sid":[],"label":1}',
            '{"qid":"q","sid":"a","label":1,"source":"s"}',
            '{"qid":"q","sid":"a","label":1}\n{"qid":"q","sid":"a","label":1}',
        ):
            labels.write_text(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compare(a, b, labels, k=1)
        for bad in (
            '{"qid":"q","ids":[]}\n{"qid":"q","ids":[]}',
            '{"qid":"q","ids":[],"ids":[]}',
            '{"qid":"q","ids":"s"}',
            '{"qid":"q","ids":[],"extra":1}',
        ):
            a.write_text(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compare(a, b, {}, k=1)

    def test_invalid_trec_rows_are_never_silently_dropped(self):
        good = "q Q0 a 1 1.0 run\n"
        for row in (
            "q Q0 b 2 0",
            "q Q0 a 2 0 run",
            "q Q0 b 2 NaN run",
            "q Q0 b 2 1e999 run",
            "q Q0 b -1 1 run",
            "q Q0 b 2 0 other",
            "q Q0 b 2 1_0 run",
            "",
        ):
            self.a.write_text(good + row + "\n")
            with self.subTest(row=row), self.assertRaises(ValueError):
                compare(self.a, self.b, self.labels, k=1)
        self.a.write_bytes(b"q Q0 a 1 \xff name\n")
        cli(*self.args, expected=2)
        for pos in (0, 1, 3):
            self.a.write_text(good + f"q Q0 b {pos} 0 run\n")
            compare(self.a, self.b, self.labels, k=1)
            with self.assertRaises(ValueError):
                compare(self.a, self.b, self.labels, k=1, order="rank")
        for row in (
            "q 0 a 2\nq 0 a 2",
            "q 0 a -2",
            "other 0 a 1",
            "q 0 a 1.0",
            "q 0 a",
        ):
            self.labels.write_text(row)
            with self.subTest(row=row), self.assertRaises(ValueError):
                compare(self.a, self.b, self.labels, k=1)
        with self.assertRaises(ValueError):
            compare(self.a, self.b, {}, k=1, order="unknown")

    def test_conflicting_modes_fail_before_writing(self):
        for args in (
            (),
            ("--cases", CASES, "--k", "3"),
            ("--cases", CASES, "--interactive"),
            (*self.args, "--answers", self.root / "log"),
            (*self.args, "--min-rel", "0"),
            (*self.args, "--cases", CASES),
            ("--baseline", self.a, "--candidate", self.b),
        ):
            cli(*args, expected=2)
        self.assertFalse((self.root / "log").exists())


class LegacyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / "answers.jsonl"
        self.args = (
            "--cases",
            CASES,
            "--answers",
            self.log,
            "--interactive",
            "--format",
            "json",
        )

    def test_original_answers_and_privacy(self):
        state = compare_cases(CASES, ANSWERS)
        self.assertEqual(
            (state.winner, state.reviewed, state.missing_pairs), ("tie", 5, 3)
        )
        out = cli(
            "--cases",
            CASES,
            "--answers",
            ANSWERS,
            "--format",
            "json",
            "--require-complete",
        )
        self.assertEqual(json.loads(out.stdout), state.to_dict())
        text = cli("--cases", CASES).stdout
        for private in ("notes-v1", "shared", "later", "s4", "보관함", str(CASES)):
            self.assertNotIn(private, text)

    def test_partial_batch_and_replay_in_old_mode(self):
        first = cli(*self.args, keys="0\n?\n1\n")
        self.assertEqual(
            [r["qid"] for r in json.loads(first.stdout)["next_reviews"]], ["missing"]
        )
        self.log.write_bytes(self.log.read_bytes().rstrip())
        second = cli(*self.args, keys="0\nq\n")
        self.assertEqual(
            [r["qid"] for r in json.loads(second.stdout)["next_reviews"]],
            ["later", "missing"],
        )
        final = cli(*self.args, "--goal", "scores", "--require-complete", keys="1\n0\n")
        self.assertEqual(
            json.loads(final.stdout),
            compare_cases(CASES, ANSWERS, goal="scores").to_dict(),
        )
        replay = cli(
            CASES,
            "--answers",
            self.log,
            "--format",
            "json",
            "--require-complete",
            legacy=True,
        )
        self.assertTrue(json.loads(replay.stdout)["complete"])

    def test_rank_stops_then_scores_resume(self):
        initial = cli(*self.args, "--require-decided", keys="0\n0\n0\n0\n0\nq\n")
        self.assertEqual(json.loads(initial.stdout)["winner"], "A")
        self.assertFalse(json.loads(initial.stdout)["scores_complete"])
        cli(*self.args, "--require-complete", keys="1\n", expected=3)
        self.assertEqual(len(self.log.read_bytes().splitlines()), 5)
        final = cli(*self.args, "--goal", "scores", "--require-complete", keys="1\n")
        self.assertEqual(json.loads(final.stdout)["reviewed"], 6)
        # 이전 도구에서 저장한 단일 응답으로도 미결 깊이를 복구한다.
        self.log.unlink()
        cli(CASES, "--answers", self.log, "--interactive", keys="0\nq\n", legacy=True)
        resumed = compare_cases(CASES, self.log)
        self.assertEqual([r.qid for r in resumed.next_reviews], ["missing", "early"])
        self.assertTrue(all(len(r.task) == 64 for r in resumed.next_reviews))

    def test_reject_different_snapshot_k_and_tampered_log(self):
        rows = CASES.read_text(encoding="utf-8").splitlines()
        cases = self.root / "cases.jsonl"
        for field in ("snapshot", "k"):
            row = json.loads(rows[0])
            if field == "k":
                row["k"] += 1
            else:
                row["prior"][field] = row[field] = "v2"
            cases.write_text("\n".join([json.dumps(row), *rows[1:]]), encoding="utf-8")
            cli("--cases", cases, "--answers", self.log, "--interactive", expected=2)
            self.assertFalse(self.log.exists())
        item = json.loads(ANSWERS.read_text().splitlines()[0])
        item["task"] = "wrong"
        self.log.write_text(json.dumps(item))
        before = self.log.read_bytes()
        cli(*self.args, expected=2)
        self.assertEqual(self.log.read_bytes(), before)

    def test_refuse_writing_to_input_or_link(self):
        self.log.symlink_to(self.root / "missing")
        cli(*self.args, expected=2)
        self.assertFalse((self.root / "missing").exists())
        cli("--cases", CASES, "--answers", CASES, "--interactive", expected=2)


if __name__ == "__main__":
    unittest.main()
