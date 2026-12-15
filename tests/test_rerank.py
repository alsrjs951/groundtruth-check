"""Check a fictional rerank, including what the old identifiers cannot tell us."""

import json
import subprocess
import sys
import unittest
from itertools import product
from pathlib import Path

from groundtruth import check

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "rerank"
BEFORE = EXAMPLE / "before.jsonl"
AFTER = EXAMPLE / "after.jsonl"


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def grades(name):
    labels = {}
    for row in rows(EXAMPLE / name):
        labels.setdefault(row["qid"], {})[row["sid"]] = row["label"]
    return labels


def evaluate(labels, budget=None):
    return check(BEFORE, AFTER, labels, k=2, min_rel=2, budget=budget)


class RerankTest(unittest.TestCase):
    def test_same_candidates_different_order(self):
        before = {row["qid"]: row["ids"] for row in rows(BEFORE)}
        after = {row["qid"]: row["ids"] for row in rows(AFTER)}
        self.assertEqual(before.keys(), after.keys())
        for qid, ranking in before.items():
            self.assertCountEqual(ranking, after[qid])
            self.assertNotEqual(set(ranking[:2]), set(after[qid][:2]))
        known = grades("known.jsonl")
        result = evaluate(known)
        self.assertEqual(result.delta_hits, (-1, 1))
        self.assertEqual(result.missing_pairs, 2)
        self.assertEqual(result.review_lower_bound, 1)
        self.assertEqual(
            {(r.qid, r.sid) for r in result.next_reviews},
            {("card", "proof"), ("pickup", "hold-v2")},
        )

    def test_changed_id_and_changed_content(self):
        labels = grades("known.jsonl")
        # An obsolete ID supplies no evidence about the new passage.
        self.assertEqual(labels["pickup"].pop("hold-v1"), 0)
        self.assertEqual(evaluate(labels), evaluate(EXAMPLE / "known.jsonl"))
        # If we silently reuse a stale grade on an edited passage, the tool
        # cannot inspect the underlying text and will trust the provided value.
        labels["card"]["proof"] = 0
        stale = evaluate(labels)
        self.assertEqual((stale.status, stale.delta_hits), ("PASS", (0, 1)))

    def test_ask_one_at_a_time_and_enumerate_all_answers(self):
        observed = set()
        for a, b in product((0, 2), repeat=2):
            labels = grades("known.jsonl")
            (request,) = evaluate(labels, budget=1).next_reviews
            self.assertEqual((request.qid, request.sid), ("card", "proof"))
            labels[request.qid][request.sid] = a
            after_one = evaluate(labels, budget=1)
            self.assertEqual(after_one.status, "PASS" if a == 0 else "REVIEW")
            self.assertEqual(after_one.delta_hits, (0, 1) if a == 0 else (-1, 0))
            if a == 2:
                (second,) = after_one.next_reviews
                self.assertEqual((second.qid, second.sid), ("pickup", "hold-v2"))
            labels["pickup"]["hold-v2"] = b
            delta = 1 - (a == 2) - (b == 2)
            self.assertEqual(evaluate(labels).delta_hits, (delta, delta))
            observed.add(delta)
            if a == b:
                self.assertEqual(
                    labels, grades("zero.jsonl" if a == 0 else "reviewed.jsonl")
                )
        self.assertEqual(observed, {-1, 0, 1})

    def test_documented_cli_status_and_aggregate_output(self):
        for name, status, code, delta in (
            ("known", "REVIEW", 3, "[-1, +1]"),
            ("zero", "PASS", 0, "[+1, +1]"),
            ("reviewed", "FAIL", 1, "[-1, -1]"),
        ):
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "groundtruth",
                    "check",
                    "--baseline",
                    str(BEFORE),
                    "--candidate",
                    str(AFTER),
                    "--qrels",
                    str(EXAMPLE / (name + ".jsonl")),
                    "--k",
                    "2",
                    "--min-rel",
                    "2",
                    "--format",
                    "markdown",
                ],
                cwd=ROOT,
                capture_output=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, code, proc.stderr)
            self.assertIn("### " + status + " · Success@2", proc.stdout)
            self.assertIn(delta, proc.stdout)
            for private in ("pickup", "proof", "hold-v1", "hold-v2", str(EXAMPLE)):
                self.assertNotIn(private, proc.stdout + proc.stderr)
