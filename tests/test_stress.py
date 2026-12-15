"""Fictional inputs only. Distinguish observing a change from requiring a pass."""

from copy import deepcopy
from itertools import permutations, product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from groundtruth import StressError, stress_test
from groundtruth.stress_orders import trials


def sample(qid="private-question"):
    return dict(
        qid=qid,
        query="private-query",
        baseline=["private-key"],
        hits=[
            {"id": "private-key", "text": "private-answer"},
            {"id": "miss"},
            {"id": "tail"},
        ],
        grades={"private-key": 2, "miss": 1, "tail": 0},
    )


def identity(query, hits, window):
    return [h["id"] for h in hits]


def evaluate(rows=None, fn=identity, **opts):
    args = dict(k=1, window=2, min_rel=2)
    return stress_test(fn, [sample()] if rows is None else rows, **{**args, **opts})


class StressTests(unittest.TestCase):
    def rejected(self, reason, *a, **kw):
        with self.assertRaises(StressError) as caught:
            evaluate(*a, **kw)
        self.assertEqual(caught.exception.reason, reason)
        self.assertNotIn("private", str(caught.exception))
        self.assertTrue(
            caught.exception.__suppress_context__ or not caught.exception.__context__
        )

    def test_modes_keep_observed_and_required_losses_separate(self):
        r = evaluate()
        self.assertEqual((r.original, r.status, r.exit_code), ("PASS", "REVIEW", 3))
        self.assertEqual((r.calls, r.ids.passed, r.order.failed), (3, 1, 1))
        self.assertEqual(r.order.changed_top_k, 1)
        self.assertEqual(r.order.first_failure, 3)
        self.assertIsNone(r.first_failure)
        self.assertNotIn("private", repr(r) + json.dumps(r.to_dict()))
        self.assertEqual(r.to_dict()["calls"], 3)
        strict = evaluate(order="require")
        self.assertEqual(
            (strict.status, strict.exit_code, strict.first_failure), ("FAIL", 1, 3)
        )
        off = evaluate(order="off", ids="off")
        self.assertEqual(
            (off.status, off.exit_code, off.calls, off.order.coverage),
            ("PASS", 0, 1, "off"),
        )
        self.assertEqual(evaluate(order="require", ids="off").first_failure, 2)
        self.assertEqual(evaluate(min_rel=1, order="require").status, "PASS")
        self.assertEqual(evaluate(k=2, order="require").order.changed_top_k, 0)

    def test_unknown_is_shared_and_protected_loss_cannot_be_offset(self):
        lost = sample()
        gained = dict(sample("gain"), baseline=["miss"])
        lost["hits"][:2] = reversed(lost["hits"][:2])
        self.assertEqual(evaluate([lost, gained], max_trials=1).original, "PASS")
        lost["protected"] = True
        r = evaluate([lost, gained])
        self.assertEqual(
            (r.protected, r.original, r.first_failure, r.calls), (1, "FAIL", 1, 10)
        )
        lost["grades"]["private-key"] = -1
        self.assertEqual(evaluate([lost], order="require").status, "REVIEW")
        lost["baseline"] = ["miss"]
        lost["grades"] = {}
        self.assertEqual(evaluate([lost], order="off").status, "PASS")
        self.assertEqual(evaluate([lost]).order.review, 1)
        no_candidates = dict(sample(), hits=[], grades={"private-key": 2})
        empty = evaluate([no_candidates], order="require", ids="require")
        self.assertEqual(
            (empty.status, empty.trials, empty.ids.coverage),
            ("FAIL", 1, "inapplicable"),
        )

    def test_aliases_are_shared_across_rows_and_never_sent_as_grades(self):
        seen = []
        rows = [sample(), sample("other")]
        initial = deepcopy(rows)

        def capture(query, hits, window):
            self.assertEqual((query, window), ("private-query", 2))
            seen.append(identity(query, hits, window))
            self.assertEqual(
                [sorted(h) for h in hits], [["id", "text"], ["id"], ["id"]]
            )
            hits[0]["text"] = "changed"
            hits.clear()
            return seen[-1]

        outcome = evaluate(rows, fn=capture, order="off", ids="require")
        self.assertEqual((outcome.status, outcome.calls), ("PASS", 4))
        self.assertEqual(rows, initial)
        self.assertEqual(seen[2], seen[3])
        self.assertTrue(set(seen[0]).isdisjoint(seen[2]))

        def memorize(query, hits, window):
            return sorted(
                identity(query, hits, window), key=lambda s: s != "private-key"
            )

        reverse = sample()
        reverse["hits"][:2] = reversed(reverse["hits"][:2])
        r = evaluate([reverse], fn=memorize, ids="require")
        self.assertEqual(
            (r.status, r.original, r.first_failure, r.ids.failed),
            ("FAIL", "PASS", 2, 1),
        )
        self.assertEqual(evaluate([reverse], fn=memorize).status, "REVIEW")

    def test_retrieval_scores_travel_with_hits_and_grades_stay_out(self):
        case = sample()
        for hit, score in zip(case["hits"], (0.75, 0, -0.25)):
            hit["score"] = score
        seen = []

        def by_score(query, hits, window):
            seen.extend((h.get("text"), h["score"]) for h in hits)
            ranked = sorted(hits[:window], key=lambda h: -h["score"])
            return [h["id"] for h in ranked + hits[window:]]

        result = evaluate([case], fn=by_score, ids="require", order="require")
        self.assertEqual(result.status, "PASS")
        self.assertEqual(seen.count(("private-answer", 0.75)), result.calls)
        self.assertNotIn("0.75", json.dumps(result.to_dict()))
        for score in (False, "2", float("inf"), float("nan"), None, {"label": 2}):
            case["hits"][0]["score"] = score
            self.rejected("INVALID_CASES", [case])

    def test_reject_outputs_even_after_a_confirmed_loss(self):
        for result in (
            None,
            "abc",
            ["private-key"],
            [1, 2, 3],
            ["tail"] * 3,
            ["replacement", "miss", "tail"],
            [{"id": "private-key"}, "miss", "tail"],
        ):
            self.rejected("POOL_CHANGED", fn=lambda *_: result)
        self.rejected("OUTSIDE_WINDOW", fn=lambda *_: ["tail", "miss", "private-key"])
        self.rejected("RANKER_ERROR", fn=None)

        def bad(*args):
            raise RuntimeError("private")

        self.rejected("RANKER_ERROR", fn=bad)
        results = iter([["miss", "private-key", "tail"], []])
        self.rejected("POOL_CHANGED", fn=lambda *_: next(results))

    def test_preflight_rejects_all_bad_data_before_callback(self):
        called = []

        def never(*args):
            called.append(True)

        for key, value in (
            ("order", "warn"),
            ("ids", None),
            ("strategy", "all"),
            ("max_trials", 0),
            ("max_trials", 10001),
            ("max_trials", True),
            ("k", 3),
            ("window", 0),
            ("k", 1.0),
            ("window", True),
            ("min_rel", False),
            ("seed", -1),
            ("seed", 2**32),
        ):
            self.rejected("INVALID_OPTIONS", fn=never, **{key: value})
        for bad in (
            {},
            {"qid": " "},
            {"protected": 1},
            {"query": ""},
            {"query": "\ud800"},
            {"hits": [{"id": "miss", "grade": 1}]},
            {"baseline": ["x", "x"]},
            {"hits": [{"id": "miss"}] * 2},
            {"grades": {"miss": True}},
            {"grades": {"private-other": 2}},
            {"new": "private"},
        ):
            self.rejected("INVALID_CASES", [sample(), {**sample(), **bad}], fn=never)
            if bad:
                self.rejected("INVALID_CASES", [{**sample(), **bad}], fn=never)
        self.rejected("INVALID_CASES", [], fn=never)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "private.jsonl"
            self.rejected("INVALID_CASES", path, fn=never)
            path.write_text(json.dumps(sample()), encoding="utf8")
            self.assertEqual(evaluate(path), evaluate())
            for payload in (b"\xff", b"{}", b'{"qid":"a","qid":"b"}'):
                path.write_bytes(payload)
                self.rejected("INVALID_CASES", path, fn=never)
        self.assertEqual(called, [])

    def test_too_small_a_budget_and_no_possible_change(self):
        r = evaluate(order="require", max_trials=2)
        self.assertEqual(
            (r.status, r.order.coverage, r.ids.coverage),
            ("REVIEW", "untested", "complete"),
        )
        self.assertEqual(evaluate(ids="require", max_trials=1).status, "REVIEW")
        r = evaluate(window=1, order="require", ids="off")
        self.assertEqual(
            (r.status, r.order.coverage, r.trials), ("PASS", "inapplicable", 1)
        )
        self.assertEqual(evaluate(max_trials=3, window=3).order.coverage, "partial")

    def test_sampler_matches_cartesian_product_on_small_unequal_windows(self):
        for widths in ([0], [2, 1, 0], [2, 3, 4], [3, 3, 3]):
            oracle = list(product(*(permutations(range(n)) for n in widths)))
            for strategy in ("mixed", "random", "exhaustive"):

                def plan(limit):
                    return list(
                        trials(
                            widths,
                            k=1,
                            order="require",
                            ids="off",
                            max_trials=limit,
                            seed=17,
                            strategy=strategy,
                        )
                    )

                full = plan(10000)
                self.assertEqual(len(full), len(oracle))
                self.assertEqual(full[0], ("original", oracle[0]))
                self.assertEqual(set(r for _, r in full), set(oracle))
                if strategy == "exhaustive":
                    self.assertEqual([r for _, r in full], oracle)
                for n in (1, 5, 10, 20):
                    self.assertEqual(plan(n), full[:n])

    def test_large_space_is_lazy_and_bounded(self):
        for strategy in ("mixed", "random", "exhaustive"):
            plan = list(
                trials(
                    [1200] + [1] * 1100,
                    k=2,
                    order="require",
                    ids="off",
                    max_trials=5,
                    seed=0,
                    strategy=strategy,
                )
            )
            self.assertEqual(len({rows for _, rows in plan}), 5)
