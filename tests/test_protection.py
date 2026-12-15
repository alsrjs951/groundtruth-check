"""The total may hide a lost hit. Expose only aggregate evidence."""

from itertools import product
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from groundtruth import audit, check, check_cases, snapshot

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "examples" / "audit"
A = {"private-id": ["x"], "gain": [], "bonus": []}
B = {"private-id": [], "gain": ["y"], "bonus": ["z"]}
GOLD = {"private-id": {"x": 2}, "gain": {"y": 2}, "bonus": {"z": 2}}


class Decisions(unittest.TestCase):
    def test_loss_despite_gain_or_tie(self):
        for grade in (0, 2):
            truth = dict(GOLD, bonus={"z": grade})
            normal = check(A, B, truth, k=1)
            self.assertEqual(normal.status, "PASS")
            self.assertNotIn("protection", normal.to_dict())
            result = check(A, B, truth, k=1, protected_queries=["private-id"])
            self.assertEqual(result.delta_hits, (grade // 2, grade // 2))
            self.assertEqual((result.status, result.exit_code), ("FAIL", 1))
            self.assertEqual(result.protection.overall, "PASS")
            self.assertEqual(result.protection.status, "FAIL")
            self.assertEqual(result.protection.confirmed_losses, 1)
            self.assertEqual(result.next_reviews, ())
            self.assertNotIn("private-id", json.dumps(result.to_dict()))

    def test_no_loss_when_both_miss_or_share_an_unknown(self):
        for b, known in ((A, {}), (B, {"private-id": {"x": 1}})):
            r = check(A, b, known, k=1, min_rel=2, protected_queries=set(A))
            self.assertEqual((r.status, r.protection.status), ("PASS", "PASS"))
            self.assertEqual(r.next_reviews, ())

    def test_either_condition_can_decide_early(self):
        loss = {"private-id": GOLD["private-id"]}
        r = check(A, B, loss, k=1, protected_queries=tuple(A))
        self.assertEqual((r.status, r.protection.overall), ("FAIL", "REVIEW"))
        self.assertEqual((r.review_lower_bound, r.next_reviews), (0, ()))
        r = check(B, A, GOLD, k=1, protected_queries={"private-id"})
        self.assertEqual((r.status, r.protection.status), ("FAIL", "PASS"))
        r = check(A, B, loss, k=1, protected_queries={"bonus"})
        self.assertEqual((r.status, r.protection.status), ("REVIEW", "PASS"))
        self.assertEqual(len(r.next_reviews), 2)

    def test_all_completions_with_shared_and_exclusive_passages(self):
        a = {"first": ["x", "both"], "second": ["a"]}
        b = {"first": ["y", "both"], "second": ["b"]}
        keys = [(q, s) for q in a for s in sorted(set(a[q] + b[q]))]
        for grades in product((None, 0, 1), repeat=len(keys)):
            known = {q: {} for q in a}
            for (q, s), label in zip(keys, grades):
                if label is not None:
                    known[q][s] = label
            for protected in (["first"], ["second"], list(a)):
                choices = set()
                for values in product(*[(0, 1) if g is None else (g,) for g in grades]):
                    labels = dict(zip(keys, values))
                    left = {q for q in a if any(labels[q, s] for s in a[q])}
                    right = {q for q in b if any(labels[q, s] for s in b[q])}
                    choices.add(
                        len(right) >= len(left) and (left - right).isdisjoint(protected)
                    )
                expected = (
                    "REVIEW"
                    if len(choices) > 1
                    else "PASS"
                    if True in choices
                    else "FAIL"
                )
                r = check(a, b, known, k=2, protected_queries=protected)
                self.assertEqual(r.status, expected)
                self.assertEqual(bool(r.next_reviews), expected == "REVIEW")

    def test_input_validation(self):
        for ids in (
            [],
            (),
            {},
            {"gain": True},
            "gain",
            ["gain", "gain"],
            ["gone"],
            [None],
            [1],
            [["gain"]],
            [" gain"],
            ["gain\x00"],
            [""],
        ):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                check(A, B, GOLD, k=1, protected_queries=ids)
        with self.assertRaises(ValueError):
            check(
                A, {"gain": [], "bonus": []}, {}, k=1, protected_queries=["private-id"]
            )
        with self.assertRaises(ValueError):
            audit(
                LIB / "before.jsonl",
                LIB / "reranked.jsonl",
                policy="direct-v1",
                k=2,
                protected_queries=["gone"],
            )
        case = check_cases(ROOT / "examples/cases.jsonl", protected_queries=["shared"])
        self.assertEqual(case.protection.queries, 1)

    def test_fictional_library_audit_uses_only_verified_grades(self):
        for context, grades, expected in (
            ("before", "reviewed", "FAIL"),
            ("past", "past-grades", "REVIEW"),
        ):
            history = snapshot(
                LIB / (context + ".jsonl"),
                LIB / (grades + ".jsonl"),
                policy="direct-v1",
            )
            args = dict(policy="direct-v1", k=2, min_rel=2, history=history)
            a, b = LIB / "before.jsonl", LIB / "reranked.jsonl"
            normal = audit(a, b, **args)
            result = audit(a, b, **args, protected_queries=["pickup"])
            self.assertEqual(normal.status, "PASS")
            self.assertEqual(result.status, expected)
            self.assertEqual(result.pairs, normal.pairs)
            self.assertNotIn("pickup", json.dumps(result.to_dict()))
            if expected == "REVIEW":
                self.assertEqual(
                    [(r.qid, r.sid) for r in result.decision.next_reviews],
                    [("pickup", "hold-v2")],
                )


class Command(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.path = d / "private-filename"
        self.path.write_text('{"qid":"private-id"}\n', encoding="utf8")
        a, b, grades = (d / name for name in ("a.txt", "b.txt", "grades.txt"))
        a.write_text("private-id Q0 x 1 5 r\ngain Q0 y 1 4 r\n", encoding="utf8")
        b.write_text("private-id Q0 u 1 3 s\ngain Q0 v 1 2 s\n", encoding="utf8")
        grades.write_text(
            "private-id 0 x 2\nprivate-id 0 u 0\ngain 0 y 0\ngain 0 v 2\n",
            encoding="utf8",
        )
        self.check = [
            "check",
            "--baseline",
            a,
            "--candidate",
            b,
            "--qrels",
            grades,
            "--k",
            "1",
        ]
        self.audit = ["audit", "--demo"]

    def invoke(self, args, code):
        p = subprocess.run(
            [sys.executable, "-B", "-m", "groundtruth", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf8",
        )
        self.assertEqual(p.returncode, code, p.stderr)
        for marker in ("private-id", "private-filename", "pickup", "Traceback"):
            self.assertNotIn(marker, p.stdout + p.stderr)
        return p.stdout

    def test_all_formats_with_trec_and_demo(self):
        for command, qid, code in (
            (self.check, "private-id", 1),
            (self.audit, "pickup", 3),
        ):
            self.path.write_text(json.dumps({"qid": qid}) + "\n", encoding="utf8")
            args = [*command, "--protect-queries", self.path, "--format"]
            data = json.loads(self.invoke([*args, "json"], code))
            self.assertIn("protection", data)
            md = self.invoke([*args, "markdown"], code)
            self.assertIn("Protected queries", md)
            text = self.invoke([*args, "text"], code)
            self.assertIn("지정 질문", text)
            if code == 1:
                self.assertIn("| PASS | FAIL | 1 | 1 | 0 |", md)
                self.assertNotIn("Fewer successful", md)
                self.assertNotIn("이 표본에서 성공 수가 감소합니다", text)

    def test_helpful_diagnostics_do_not_echo_the_selection(self):
        for state, marker in (
            ("{}", "one unique qid"),
            ('{"qid":"absent"}', "both runs"),
        ):
            self.path.write_text(state + "\n", encoding="utf8")
            result = self.invoke(
                [*self.check, "--protect-queries", self.path, "--format", "markdown"], 2
            )
            self.assertIn(marker, result)
            self.assertNotIn("absent", result)

    def test_bad_input_never_discloses_ids_or_paths(self):
        row = b'{"qid":"private-id"}\n'
        for raw in (
            b"",
            b"\n",
            b"\xff",
            row * 2,
            b'{"qid":"private-id","qid":"private-id"}',
            b'{"qid":"private-id","label":2}',
            b'{"qid":"not-here"}',
            b'{"qid":null}',
            b'{"qid":[]}',
            b'{"qid":"\\ud800"}',
        ):
            self.path.write_bytes(raw)
            self.invoke(
                [*self.check, "--protect-queries", self.path, "--format", "markdown"], 2
            )
        self.path.unlink()
        for command in (self.audit, self.check):
            self.invoke([*command, "--protect-queries", self.path], 2)
            self.invoke(
                [
                    *command,
                    "--protect-queries",
                    self.path,
                    "--protect-queries",
                    self.path,
                ],
                2,
            )
