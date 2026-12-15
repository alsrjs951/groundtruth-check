"""Directly enumerate the orders and grades that do or do not fix a loss."""

from itertools import combinations, permutations, product
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from groundtruth import Diagnosis, GateError, check, check_gate


def brute(a, b, grades, k, protected=()):
    """No bounds formulas. Choose one ordering before testing all completions."""
    keys = [(q, s) for q in a for s in sorted(set(a[q][:k]) | set(b[q]))]
    missing = [(q, s) for q, s in keys if grades[q].get(s, -1) == -1]
    possible = None

    def passes(chosen, bits):
        labels = dict(zip(missing, bits))

        def hit(q, ids):
            return int(any(labels.get((q, s), grades[q].get(s)) for s in ids))

        deltas = {q: hit(q, ids) - hit(q, a[q][:k]) for q, ids in zip(a, chosen)}
        return sum(deltas.values()) >= 0 and all(deltas[q] >= 0 for q in protected)

    for depth in range(k, max(k, *map(len, b.values())) + 1):
        choices = [combinations(b[q][:depth], min(k, len(b[q]))) for q in a]
        for chosen in product(*choices):
            results = [
                passes(chosen, bits) for bits in product((0, 1), repeat=len(missing))
            ]
            if any(results) and possible is None:
                possible = depth
            if all(results):
                return possible, depth
    return possible, None


class DiagnosisTests(unittest.TestCase):
    def verify(self, a, b, labels, k, protected=()):
        result = check(
            a, b, labels, k=k, protected_queries=protected or None, diagnose=True
        )
        data = result.diagnosis
        self.assertIsInstance(data, Diagnosis)
        pair = data.possible_depth, data.guaranteed_depth
        self.assertEqual(
            pair, brute(a, b, labels, k, protected), (a, b, labels, k, protected)
        )
        self.assertEqual(result.status == "PASS", data.guaranteed_depth == k)
        self.assertEqual(result.status == "FAIL", data.possible_depth != k)
        return result

    def test_all_one_query_runs_through_three_passages(self):
        ranks = [r for n in range(4) for r in permutations("abc", n)]
        for a, b, k in product(ranks, ranks, [1, 2]):
            for values in product((-1, 0, 1), repeat=3):
                self.verify({"q": a}, {"q": b}, {"q": dict(zip("abc", values))}, k)

    def test_compensation_and_all_protection_subsets(self):
        a = {"q": ["a"], "p": ["b"]}
        b = {"q": ["c", "b", "a"], "p": ["c", "b"]}
        for values in product((-1, 0, 1), repeat=5):
            labels = {"q": dict(zip("abc", values)), "p": dict(zip("bc", values[3:]))}
            for protected in ((), ("q",), ("p",), ("q", "p")):
                self.verify(a, b, labels, 1, protected)

    def test_same_failure_three_different_actions_and_two_distinct_depths(self):
        cases = (
            (["a"], 2, 2, "TRY_RERANK"),
            (["y"], None, None, "EXPAND_POOL"),
            (["u"], 2, None, "CHECK_LABELS"),
            (["u", "a"], 2, 3, "TRY_RERANK"),
        )
        for tail, possible, guaranteed, action in cases:
            r = self.verify(
                {"q": ["a"]}, {"q": ["x", *tail]}, {"q": {"a": 1, "x": 0, "y": 0}}, 1
            )
            self.assertEqual((r.status, r.exit_code), ("FAIL", 1))
            d = r.diagnosis
            self.assertEqual(
                (d.possible_depth, d.guaranteed_depth, d.action),
                (possible, guaranteed, action),
            )
            self.assertEqual(d.confirmed_losses, 1)
            self.assertEqual(d.at_risk, 0)
            self.assertEqual(
                d.queries[0].first_unknown_rank, 2 if "u" in tail else None
            )

    def test_advice_for_the_permitted_window_keeps_the_original_result(self):
        a = {"q": ["guide"]}
        labels = {"q": {"ad": 0, "guide": 1, "second": 0}}
        result = self.verify(a, {"q": ["ad", "new", "guide"]}, labels, 1)
        d = result.diagnosis
        self.assertEqual(d.action_at(1), "EXPAND_WINDOW")
        self.assertEqual(d.action_at(2), "CHECK_LABELS")
        self.assertEqual(d.action_at(3), "TRY_RERANK")
        self.assertEqual(d.action_at(10**20), d.action)
        self.assertEqual(result.status, "FAIL")
        for value in (0, -1, 1.0, "1", None, True):
            with self.assertRaises(ValueError):
                d.action_at(value)
        for ids, decision, action in (
            ([], "FAIL", "EXPAND_POOL"),
            (["ad", "second"], "FAIL", "EXPAND_POOL"),
            (["ad", "second", "new"], "FAIL", "EXPAND_WINDOW"),
            (["ad", "new"], "REVIEW", "CHECK_LABELS"),
            (["guide"], "PASS", "NONE"),
        ):
            result = self.verify(a, {"q": ids}, labels, 2)
            self.assertEqual(result.status, decision)
            self.assertEqual(result.diagnosis.action_at(2), action)
            with self.assertRaises(ValueError):
                result.diagnosis.action_at(1)

    def test_shared_unknowns_must_all_fit_and_do_not_count_as_a_gain(self):
        a, b = {"q": ["b", "c"]}, {"q": ["bad", "c", "b", "good"]}
        known = {"q": {"good": 1, "bad": 0}}
        result = self.verify(a, b, known, 2)
        self.assertEqual(result.status, "REVIEW")
        data = result.diagnosis
        self.assertEqual((data.possible_depth, data.guaranteed_depth), (2, 3))
        self.assertEqual(data.at_risk, 1)
        self.assertEqual(data.queries[0].candidate_hit_rank, 4)
        b["q"].pop()
        a["other"], b["other"], known["other"] = ["x"], [], {"x": 1}
        self.assertIsNone(self.verify(a, b, known, 2).diagnosis.possible_depth)
        b["q"].append("new")
        self.assertEqual(self.verify(a, b, known, 2).diagnosis.possible_depth, 4)

    def test_total_can_pass_while_one_query_cannot_recover(self):
        a = {"lost": ["x"], "gain": []}
        b = {"lost": [], "gain": ["y"]}
        labels = {"lost": {"x": 1}, "gain": {"y": 1}}
        total = self.verify(a, b, labels, 1)
        self.assertEqual(total.diagnosis.action, "NONE")
        self.assertEqual(total.diagnosis.confirmed_losses, 1)
        self.assertEqual(total.diagnosis.queries[1].action, "EXPAND_POOL")
        selected = self.verify(a, b, labels, 1, ("lost",))
        self.assertEqual(selected.diagnosis.action, "EXPAND_POOL")
        self.assertTrue(selected.diagnosis.queries[1].protected)

    def test_threshold_oversized_cutoff_and_empty_results(self):
        q = {"q": ["unrated", "a"]}
        r = check(
            q, q, {"q": {"unrated": -1, "a": 1}}, k=10**12, min_rel=2, diagnose=True
        )
        self.assertEqual(r.diagnosis.guaranteed_depth, 10**12)
        self.assertEqual(r.diagnosis.max_candidates, 2)
        self.assertIsNone(r.diagnosis.queries[0].baseline_hit_rank)
        self.assertEqual(r.diagnosis.queries[0].first_unknown_rank, 1)
        self.assertEqual(
            self.verify({"q": []}, {"q": []}, {"q": {}}, 3).diagnosis.guaranteed_depth,
            3,
        )
        for wrong in [None, 0, 1, "true", [], {}]:
            with self.assertRaises(ValueError):
                check(q, q, {}, k=1, diagnose=wrong)
            with self.assertRaises(GateError):
                check_gate("", "", diagnose=wrong)

    def test_optional_does_not_change_review_order_or_sensitivity(self):
        q, s = "private-question", "private-passage"
        data = dict(
            baseline={q: ["x"]},
            candidate={q: [s, "x"]},
            judgments={q: {"x": 1}},
            k=1,
            min_rel=1,
            budget=1,
            sensitivity=True,
            protected_queries=[q],
        )
        plain, extra = check(**data), check(**data, diagnose=True)
        self.assertIsNone(plain.diagnosis)
        self.assertEqual(extra.next_reviews, plain.next_reviews)
        self.assertEqual(extra.next_reviews[0].sid, s)
        self.assertEqual(extra.sensitivity, plain.sensitivity)
        report = extra.to_dict()
        self.assertEqual(report.pop("diagnosis"), extra.diagnosis.to_dict())
        self.assertEqual(report, plain.to_dict())
        (row,) = extra.diagnosis.queries
        for marker in (q, s):
            self.assertNotIn(
                marker,
                repr(extra)
                + repr(extra.diagnosis)
                + repr(row)
                + json.dumps(extra.to_dict()),
            )
        self.assertEqual(row.to_local_dict()["qid"], q)
        self.assertNotIn(s, json.dumps(row.to_local_dict()))

    def test_trec_order_and_tail_validation_use_a_single_read(self):
        with TemporaryDirectory() as tmp:
            a, b, g = (Path(tmp) / name for name in ("a", "b", "qrels"))
            a.write_text("q Q0 a 1 1 run\n")
            b.write_text("q Q0 a 1 1 run\nq Q0 b 2 1 run\n")
            g.write_text("q 0 a 2\nq 0 b 1\n")
            reads = []
            old = Path.open

            def opened(path, *args, **kwargs):
                reads.append(path)
                return old(path, *args, **kwargs)

            with patch.object(Path, "open", opened):
                r = check(a, b, g, k=1, min_rel=2, diagnose=True)
            self.assertCountEqual(reads, [a, b, g])
            self.assertEqual(r.diagnosis.guaranteed_depth, 2)
            self.assertEqual(
                check(
                    a, b, g, k=1, min_rel=2, order="rank", diagnose=True
                ).diagnosis.guaranteed_depth,
                1,
            )
            b.write_text(b.read_text() + "q Q0 b 3 0 run\n")
            with self.assertRaises(ValueError):
                check(a, b, g, k=1, diagnose=True)

    def test_gate_uses_base_rules_and_keeps_the_final_decision(self):
        example = Path(__file__).resolve().parents[1] / "examples/gate"
        with TemporaryDirectory() as tmp:
            base = shutil.copytree(example / "eval", Path(tmp) / "base")
            pr = shutil.copytree(base, Path(tmp) / "pr")
            shutil.copyfile(example / "lost.jsonl", pr / "candidate.jsonl")
            shutil.copyfile(example / "replacement.jsonl", pr / "critical.jsonl")
            r = check_gate(base, pr, diagnose=True)
            self.assertEqual((r.status, r.proposed.status), ("FAIL", "PASS"))
            self.assertEqual(
                (r.base.diagnosis.possible_depth, r.base.diagnosis.guaranteed_depth),
                (3, 3),
            )
            self.assertIsNone(r.proposed.diagnosis)
            raw = r.to_dict()
            raw["base"].pop("diagnosis")
            self.assertEqual(raw, check_gate(base, pr).to_dict())
            shutil.copyfile(example / "fixed.jsonl", pr / "candidate.jsonl")
            r = check_gate(base, pr, diagnose=True)
            self.assertEqual((r.status, r.base.diagnosis.action), ("REVIEW", "NONE"))
            for name in ("baseline.jsonl", "candidate.jsonl"):
                with (pr / name).open("a") as stream:
                    stream.write('{"qid":"new","ids":[]}\n')
            r = check_gate(base, pr, diagnose=True)
            self.assertEqual(r.status, "REVIEW")
            self.assertIsNone(r.base)
            self.assertIsNone(r.proposed.diagnosis)
