"""작은 표본의 가능한 모든 정답표와 비교 결과를 대조한다."""

import json
import unittest
from itertools import combinations, product

from groundtruth.comparison import ReviewRequest, compare


class ComparisonTests(unittest.TestCase):
    def test_all_completions_of_three_passages(self):
        passages = ("a", "b", "c")
        lists = [s for n in range(4) for s in combinations(passages, n)]
        for a, b in product(lists, repeat=2):
            for labels in product((-1, 0, 1), repeat=3):
                known = dict(zip(passages, labels))
                missing = [s for s in passages if known[s] == -1]
                outcomes = []
                for values in product((0, 1), repeat=len(missing)):
                    full = {**known, **dict(zip(missing, values))}
                    left = int(any(full[s] for s in a))
                    right = int(any(full[s] for s in b))
                    outcomes.append((left, right, right - left))
                bounds = tuple((min(x), max(x)) for x in zip(*outcomes))
                result = compare({"q": a}, {"q": b}, {"q": known}, k=3)
                self.assertEqual(
                    (result.a_hits, result.b_hits, result.delta_hits), bounds
                )
                self.assertEqual(
                    bool(result.next_reviews), result.winner == "undecided"
                )
                self.assertEqual(
                    result.missing_pairs, len((set(a) | set(b)) & set(missing))
                )

    def test_tied_unknown_scores_require_one_shared_judgment(self):
        run = {"q": ["x"]}
        result = compare(run, run, {}, k=3)
        self.assertEqual((result.winner, result.delta_hits), ("tie", (0, 0)))
        self.assertEqual(result.success_range, {"A": (0, 1), "B": (0, 1)})
        self.assertIsNone(result.safe_errors)
        self.assertFalse(result.scores_complete)
        self.assertEqual(result.next_reviews, ())
        state = compare(run, run, {}, k=3, goal="scores")
        self.assertEqual(state.next_reviews, (ReviewRequest("q", "x"),))
        self.assertEqual(state.missing_pairs, 1)

    def test_pending_with_tie_at_boundary(self):
        a, b = {"q": ["a"]}, {"q": ["b"]}
        for left, right, bounds in ((a, b, (-1, 0)), (b, a, (0, 1))):
            result = compare(left, right, {"q": {"a": 2}}, k=1, min_rel=2)
            self.assertEqual(result.delta_hits, bounds)
            self.assertEqual(result.winner, "undecided")
            self.assertIsNone(result.safe_errors)
            self.assertEqual(result.next_reviews[0].sid, "b")

    def test_prioritize_a_skip_when_positive_and_only_count_union(self):
        a = {"q": ["x", "y", "a"]}
        b = {"q": ["z", "x", "b"]}
        qrels = {"q": {"y": 1, "x": -1, "b": 3, "u": 0}}
        # A가 성공하려면 공통 x가 양성이어야 하므로 A 단독 성공은 불가능하다.
        result = compare(a, b, qrels, k=2, min_rel=2)
        self.assertEqual(result.delta_hits, (0, 1))
        self.assertEqual((result.known_pairs, result.missing_pairs), (1, 2))
        self.assertEqual(result.next_reviews[0].sid, "x")
        qrels["q"]["x"] = 2
        final = compare(a, b, qrels, k=2, min_rel=2, goal="scores")
        self.assertTrue(final.scores_complete)
        self.assertEqual((final.winner, final.missing_pairs), ("tie", 1))
        self.assertFalse(final.next_reviews)
        self.assertEqual(result.delta_hits, (0, 1))

    def test_strict_margin_with_multiple_questions(self):
        hit = {q: ["d"] for q in "abcd"}
        empty = {q: [] for q in hit}
        labels = {q: {"d": 1} for q in "abc"}
        for a, b, winner in ((hit, empty, "A"), (empty, hit, "B")):
            result = compare(a, b, labels, k=1)
            self.assertEqual(result.winner, winner)
            self.assertEqual(result.safe_errors, 2)
            self.assertEqual(result.pending_questions, 1)
            self.assertFalse(result.next_reviews)
            self.assertEqual(result.success_range[winner], (0.75, 1.0))

    def test_p9_library_after_first_batch(self):
        a = {str(i): [f"a{i}"] for i in range(1, 5)}
        b = {"1": ["a1", "b1"], "2": ["b2", "c2"], "3": ["a3", "b3"], "4": ["b4", "c4"]}
        labels = {
            "1": {"a1": 1},
            "2": {"a2": 0, "b2": 1},
            "3": {"a3": 0, "b3": 0},
            "4": {"a4": 0, "b4": 0},
        }
        result = compare(a, b, labels, k=2)
        self.assertEqual((result.a_hits, result.b_hits), ((1, 1), (2, 3)))
        self.assertEqual((result.winner, result.safe_errors), ("B", 0))
        self.assertEqual(result.delta_range, (0.25, 0.5))
        self.assertFalse(result.next_reviews)
        remaining = compare(a, b, labels, k=2, goal="scores")
        data = remaining.to_dict()
        self.assertEqual(data["next_reviews"], [{"qid": "4", "sid": "c4"}])
        self.assertEqual(data, json.loads(json.dumps(data)))
        data["next_reviews"].clear()
        self.assertEqual(len(remaining.next_reviews), 1)

    def test_rank_goal_ignores_unresolved_questions_with_fixed_delta(self):
        a = {"tie": ["x"], "other": ["x", "y"]}
        b = {"tie": ["x"], "other": ["z"]}
        known = {"other": {"y": 1}}
        result = compare(a, b, known, k=2)
        self.assertEqual(result.pending_questions, 2)
        self.assertEqual(result.next_reviews, (ReviewRequest("other", "z"),))

    def test_validation_includes_rows_outside_top_k(self):
        a = {"q": ["s"]}
        invalid = [
            ({}, {}, {}),
            (a, {"p": []}, {}),
            (a, a, []),
            (a, a, {"p": {}}),
            (a, a, {"q": []}),
            (a, {"q": "s"}, {}),
            (a, {"q": ["s", "t", "s"]}, {}),
            (a, {"q": [["s"]]}, {}),
        ]
        for value in (True, -2, "1", None, 0.0):
            invalid.append((a, a, {"q": {"out": value}}))
        for sid in (0, "", " ", "x ", "\tx", "t\ns", "\ud800"):
            invalid.extend(
                [
                    ({sid: []}, {sid: []}, {}),
                    (a, {"q": ["s", sid]}, {}),
                    (a, a, {"q": {sid: 1}}),
                ]
            )
        for args in invalid:
            with self.subTest(args=args), self.assertRaises(ValueError):
                compare(*args, k=1)
        for opts in (
            {"k": True},
            {"k": 0},
            {"k": 1.5},
            {"min_rel": False},
            {"min_rel": 0},
            {"goal": "score"},
        ):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                compare(a, a, {}, **{"k": 1, **opts})


if __name__ == "__main__":
    unittest.main()
