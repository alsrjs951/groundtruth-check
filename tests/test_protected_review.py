"""Selective review and replay with an extra per-query requirement."""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from groundtruth import AuditError, audit, check, snapshot
from groundtruth.audit_cli import audit_main
from groundtruth.audit_session import Review, run

LIB = Path(__file__).resolve().parents[1] / "examples/audit"


def library(*ids):
    inputs = dict(
        baseline=LIB / "before.jsonl",
        candidate=LIB / "reranked.jsonl",
        policy="direct-v1",
        k=2,
        min_rel=2,
        legacy_qrels=None,
        history=snapshot(
            LIB / "past.jsonl", LIB / "past-grades.jsonl", policy="direct-v1"
        ),
    )
    if ids:
        inputs["protected_queries"] = ids
    return inputs


class Costs(unittest.TestCase):
    def test_combined_sensitivity_sees_a_loss_despite_a_large_margin(self):
        a = {"z": ["a"], "gain1": [], "gain2": []}
        b = {"z": [], "gain1": ["y"], "gain2": ["z"]}
        truth = {"z": {"a": 0}, "gain1": {"y": 2}, "gain2": {"z": 2}}
        normal = check(a, b, truth, k=1, sensitivity=True)
        self.assertEqual(normal.sensitivity.minimum_changes, 3)
        r = check(a, b, truth, k=1, sensitivity=True, protected_queries=["z"])
        self.assertEqual((r.status, r.sensitivity.minimum_changes), ("PASS", 1))
        self.assertEqual(r.sensitivity.reverse, (("z", "a"),))
        self.assertEqual(r.sensitivity.reopen, ())

    def test_one_edit_can_reopen_a_protected_loss(self):
        a = {"q": ["x"], "gain": []}
        b = {"q": ["y"], "gain": ["z"]}
        truth = {"q": {"x": 0}, "gain": {"z": 1}}
        result = check(a, b, truth, k=1, protected_queries=["q"], sensitivity=True)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(result.sensitivity.reopen, (("q", "x"),))
        self.assertEqual(result.sensitivity.reverse, ())

    def test_fixing_several_losses_is_mandatory_and_counts_toward_total(self):
        a = {"a": ["x", "y"], "b": ["m"], "c": ["n"]}
        b = {q: [] for q in a}
        truth = {q: dict.fromkeys(s, 1) for q, s in a.items()}
        for gains, cost in ((0, 4), (1, 3), (2, 3), (3, 3)):
            r = check(a, b, truth, k=2, protected_queries=["a", "b"], sensitivity=True)
            self.assertEqual(r.status, "FAIL")
            self.assertEqual(r.protection.confirmed_losses, 2)
            self.assertEqual(r.sensitivity.minimum_changes, cost)
            self.assertEqual(r.sensitivity.reverse + r.sensitivity.reopen, ())
            key = str(gains)
            a[key], b[key], truth[key] = [], ["p"], {"p": 1}

    def test_only_the_protected_loss_matters_even_with_an_unsettled_total(self):
        # The second query can gain a hit. It can never make up for losing
        # the first, and its answer is immaterial if the first stays tied.
        a = {"p": ["x"], "other": []}
        b = {"p": [], "other": ["y"]}
        for strategy in ("round", "short"):
            r = check(a, b, {}, k=1, protected_queries=["p"], strategy=strategy)
            self.assertEqual(r.delta_hits, (-1, 1))
            self.assertEqual(r.status, "REVIEW")
            self.assertEqual([req.qid for req in r.next_reviews], ["p"])

    def test_request_filtering_priority_budget_and_cheapest_certificate(self):
        a = {"a": ["a"], "last": ["b", "c"]}
        b = {"a": ["d"], "last": []}
        for strategy in ("short", "round"):
            kwargs = dict(k=2, protected_queries=["last"], strategy=strategy)
            r = check(a, b, {}, **kwargs)
            self.assertEqual([p.qid for p in r.next_reviews], ["last", "a"])
            zero = check(a, b, {}, budget=0, **kwargs)
            self.assertEqual((zero.status, zero.next_reviews), ("REVIEW", ()))
            self.assertEqual(zero.review_lower_bound, 1)
            # A certain gain offsets the possible loss, not its protection.
            r = check(
                dict(a, gain=[]),
                dict(b, gain=["y"]),
                {"a": {"a": 0}, "gain": {"y": 1}},
                **kwargs,
            )
            self.assertEqual(r.protection.overall, "PASS")
            self.assertEqual([p.qid for p in r.next_reviews], ["last"])
        r = check(
            {"q": ["a"], "g": []},
            {"q": ["x", "y"], "g": ["z"]},
            {"q": {"a": 1}, "g": {"z": 1}},
            k=2,
            protected_queries=["q"],
        )
        self.assertEqual(r.review_lower_bound, 1)
        # Two protected questions, each requiring two negatives to fail.
        r = check(
            {"q": ["a"], "r": ["a"]},
            {"q": ["x", "y"], "r": ["x", "y"]},
            {"q": {"a": 1}, "r": {"a": 1}},
            k=2,
            protected_queries=["q", "r"],
        )
        self.assertEqual(r.review_lower_bound, 2)


class ProtectedSession(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_abort_defer_resume_and_stop_after_one(self):
        for answer, expected in (("0", "PASS"), ("1", "PASS"), ("2", "FAIL")):
            path = self.root / answer
            inputs = library("pickup")
            for pause in ("?", "q"):
                paused = run(inputs, "round", path, None, lambda *_: pause)
                self.assertEqual((paused.result.status, paused.saved), ("REVIEW", 0))
            replies = iter([answer])
            final = run(inputs, "round", path, None, lambda *_: next(replies))
            self.assertEqual((final.result.status, final.saved), (expected, 1))
            self.assertEqual(final.result.protection.overall, "PASS")
            self.assertEqual(final.result.next_reviews, ())
            again = run(
                inputs, "round", path, None, lambda *_: self.fail("extra prompt")
            )
            self.assertEqual(again.encode(), final.encode())

    def test_freeze_membership_accept_permutation_and_reject_drift(self):
        ids = ["pickup", "card"]
        args = library()
        review = Review(dict(args, protected_queries=ids), "round")
        ids.clear()
        self.assertEqual(review.calculate().protection.queries, 2)
        review.add(2)
        raw = review.encode()
        reordered = Review(library("card", "pickup"), "round")
        reordered.restore(raw)
        self.assertEqual(reordered.result.status, "FAIL")
        for changed in (
            library(),
            library("pickup"),
            library("card", "renew"),
            library("card", "renew", "pickup"),
        ):
            with self.assertRaises(AuditError):
                Review(changed, "round").restore(raw)
        old = Review(args, "round")
        same = Review(dict(args, protected_queries=None), "round")
        self.assertEqual(old.encode(), same.encode())
        with self.assertRaises(AuditError):
            Review(library("pickup"), "round").restore(old.encode())

    def test_recheck_replay_and_new_snapshot(self):
        inputs = library("pickup")
        path = self.root / "history"
        r = run(inputs, "round", path, 1, lambda *_: "2")
        self.assertEqual(r.next_recheck("sensitive", 1), ("pickup", "hold-v2"))
        patched = run(
            inputs,
            "round",
            path,
            1,
            lambda *_: "0",
            recheck="sensitive",
            resolve=lambda *_: "y",
        )
        self.assertEqual((patched.result.status, patched.corrected), ("PASS", 1))
        target = self.root / "next.json"
        repeated = run(inputs, "round", path, None, save_snapshot=target)
        self.assertEqual(repeated.encode(), patched.encode())
        for ids in (["pickup"], ["renew"], None):
            next_result = audit(**dict(inputs, history=target, protected_queries=ids))
            self.assertEqual(next_result.status, "PASS")
            self.assertEqual(next_result.to_dict()["audit"]["reused"], 8)
        self.assertIsNotNone(repeated.next_recheck("all", 2))

    def test_cli_uses_saved_membership_and_redacts_mismatch(self):
        path = self.root / "session"
        run(library("pickup"), "round", path, 1, lambda *_: "2")
        record = path / "progress.json"
        raw = record.read_bytes()
        history = self.root / "context"
        history.write_bytes(library()["history"])
        listing = self.root / "protected"
        args = [
            "--baseline",
            str(LIB / "before.jsonl"),
            "--candidate",
            str(LIB / "reranked.jsonl"),
            "--policy",
            "direct-v1",
            "--k",
            "2",
            "--min-rel",
            "2",
            "--history",
            str(history),
            "--session",
            str(path),
            "--format",
            "json",
            "--sensitivity",
        ]
        for qid, code in (("pickup", 1), ("renew", 2), (None, 2)):
            out, err = io.StringIO(), io.StringIO()
            extra = []
            if qid:
                listing.write_text(json.dumps({"qid": qid}) + "\n", encoding="utf8")
                extra = ["--protect-queries", str(listing)]
            with (
                patch.dict(os.environ, {}, clear=True),
                redirect_stdout(out),
                redirect_stderr(err),
            ):
                self.assertEqual(audit_main("audit", args + extra), code)
            if code == 1:
                d = json.loads(out.getvalue())
                self.assertEqual(d["protection"]["overall"], "PASS")
                self.assertEqual(d["sensitivity"]["minimum_changes"], 1)
            for private in ("pickup", "renew", str(path)):
                self.assertNotIn(private, out.getvalue() + err.getvalue())
            self.assertEqual(record.read_bytes(), raw)
