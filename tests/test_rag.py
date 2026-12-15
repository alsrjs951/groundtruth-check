"""No external service or credentials. Use the fictional RAG example."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.rag.convert import convert, write
from groundtruth import audit, snapshot
from groundtruth.audit_session import run

FIXTURE = Path("examples/rag/results.json")


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads(FIXTURE.read_text())
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_protected_loan_period(self):
        source = FIXTURE.parent
        a, b = convert(json.loads((source / "two-queries.json").read_bytes()))
        history = snapshot(a, source / "grades.jsonl", policy="direct-v1")
        opts = dict(k=1, min_rel=2, history=history, policy="direct-v1")
        plain = audit(a, b, **opts)
        ids = [
            json.loads(line)["qid"]
            for line in (source / "critical.jsonl").read_bytes().splitlines()
        ]
        protected = audit(a, b, **opts, protected_queries=ids)
        self.assertEqual(plain.status, "PASS")
        self.assertEqual(protected.status, "FAIL")
        self.assertEqual(plain.decision.delta_hits, (0, 0))
        self.assertEqual(protected.to_dict()["audit"]["reused"], 4)
        self.assertNotIn("laptop", json.dumps(protected.to_dict()))

    def test_order_and_metadata(self):
        self.rows[0]["before"][1].update(score=5, debug="unneeded")
        self.rows[0]["question"] = "대여 시간은?"
        a, b = convert(self.rows)
        self.assertEqual(a[0]["question"], "대여 시간은?")
        self.assertEqual([p["sid"] for p in a[0]["passages"]], ["loans", "art"])
        self.assertEqual([p["sid"] for p in b[0]["passages"]], ["art", "loans"])
        self.assertNotIn("unneeded", json.dumps(a))
        self.assertNotIn("score", json.dumps(a))
        self.assertEqual(audit(a, b, k=1, policy="direct-v1").status, "REVIEW")
        self.assertEqual(audit(a, b, k=2, policy="direct-v1").status, "PASS")

    def test_reject_duplicate_chunks_and_inconsistent_sources(self):
        for field in ("text", "location", "chunk_id"):
            rows = json.loads(FIXTURE.read_text())
            rows[0]["after"][1][field] = "art"
            with self.assertRaises(ValueError):
                convert(rows)
        with self.assertRaises(ValueError):
            convert(self.rows * 2)

    def test_safe_errors_and_no_overwrite(self):
        folder = self.root / "output"
        write(FIXTURE, folder)
        with self.assertRaises(FileExistsError):
            write(FIXTURE, folder)
        src = self.root / "not-for-logs"
        for text in [
            '[{"question_id":"marker"}]',
            '[{"key":0,"key":"marker"}]',
            '{"marker":0}',
        ]:
            src.write_text(text)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "examples.rag.convert",
                    src,
                    self.root / "new",
                ],
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 2)
            for word in ("not-for-logs", "marker", "Traceback", str(self.root)):
                self.assertNotIn(word, proc.stdout + proc.stderr)
            self.assertFalse((self.root / "new").exists())

    @unittest.skipUnless(os.name == "posix", "Private sessions require POSIX")
    def test_files_and_local_judgments(self):
        folder = self.root / "example"
        write(FIXTURE, folder)
        self.assertEqual(folder.stat().st_mode & 0o077, 0)
        for path in folder.iterdir():
            self.assertEqual(path.stat().st_mode & 0o077, 0)
        data = dict(
            baseline=folder / "before.jsonl",
            candidate=folder / "after.jsonl",
            k=1,
            min_rel=2,
            policy="direct-v1",
        )
        answers = iter("20")
        review = run(data, "round", folder / "review", None, lambda *_: next(answers))
        self.assertEqual(review.result.status, "FAIL")
        self.assertEqual(
            review.calculate(sensitivity=True).sensitivity.to_dict(),
            dict(known_pairs=2, pending=False, reverse=2, reopen=0, minimum_changes=1),
        )

    @unittest.skipUnless(os.name == "posix", "Private sessions require POSIX")
    def test_one_new_passage_in_the_next_search(self):
        def inputs(rows):
            a, b = convert(rows)
            return dict(baseline=a, candidate=b, k=1, min_rel=2, policy="direct-v1")

        data = inputs(self.rows)
        first = self.root / "review"
        grades = iter("20")
        self.assertEqual(
            run(data, "round", first, None, lambda *_: next(grades)).result.status,
            "FAIL",
        )
        history = self.root / "history.json"
        run(data, "round", first, None, save_snapshot=history)
        other = inputs(json.loads(FIXTURE.with_name("next.json").read_text()))
        other["history"] = history
        checked = audit(**other)
        self.assertEqual(checked.status, "REVIEW")
        self.assertEqual(
            checked.to_dict()["audit"],
            {
                "pairs": 2,
                "reused": 1,
                "unresolved": 1,
                "out_of_scope": 1,
                "reasons": {"missing": 1},
            },
        )
        last = run(other, "round", self.root / "next", None, lambda *_: "2")
        self.assertEqual((last.saved, last.result.status), (1, "PASS"))
