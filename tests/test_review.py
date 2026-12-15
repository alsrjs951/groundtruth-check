"""전체 정답표는 이 테스트의 모의 검수자와 사후 대조에만 사용한다."""

import itertools
import unittest

from groundtruth.review import Review


def case():
    return {
        "qid": "q",
        "snapshot": "v1",
        "k": 3,
        "a": ["a", "x", "y"],
        "b": ["x", "z", "b"],
        "prior": {
            "qid": "q",
            "snapshot": "v1",
            "source": "fixture",
            "labels": {"a": 1, "x": 0, "y": 0},
        },
    }


def respond(review, label):
    answer = dict(review.next_task, label=label, source="fixture")
    review.accept(answer)
    return answer


class ReviewTests(unittest.TestCase):
    def test_partial_and_resume(self):
        review = Review(**case())
        self.assertEqual(review.next_task["sid"], "z")
        self.assertIsNone(review.result()["b_hit"])
        event = respond(review, 0)
        copy = Review(**case())
        copy.accept(event)
        self.assertEqual(copy.next_task, review.next_task)
        self.assertEqual(copy.next_task["sid"], "b")
        self.assertEqual(copy.result()["unjudged"], ["b"])
        self.assertIsNone(copy.result()["b_hit"])
        respond(copy, 1)
        self.assertEqual(copy.result()["b_hit"], 1)
        self.assertEqual(copy.result()["reason"], "new_positive")
        self.assertIsNone(copy.next_task)

    def test_result_mutation_cannot_rewrite_history(self):
        review = Review(**case())
        original = respond(review, 0)
        original["label"] = 1
        review.result()["reviewed"][0]["label"] = 1
        self.assertEqual(review.result()["reviewed"][0]["label"], 0)

    def test_shared_even_if_late(self):
        review = Review(**{**case(), "b": ["b", "z", "a"]})
        self.assertEqual(review.result()["reason"], "shared_positive")
        self.assertEqual(review.result()["unjudged"], ["b", "z"])
        with self.assertRaises(ValueError):
            review.accept({})

    def test_invalid_prior(self):
        for patch in [
            {"qid": "q2"},
            {"snapshot": "v2"},
            {"source": ""},
            {"labels": {"a": 1}},
            {"labels": {"a": 1, "x": 0, "y": 0, "z": 1}},
            {"labels": {"a": 1, "x": 0, "y": False}},
        ]:
            data = case()
            data["prior"].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                Review(**data)

    def test_invalid_inputs(self):
        for patch in [
            {"b": ["a", "a"]},
            {"b": [" "]},
            {"a": "abc"},
            {"b": [1]},
            {"k": 2},
            {"k": 0},
            {"k": True},
            {"qid": ""},
            {"prior": None},
        ]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                Review(**{**case(), **patch})

    def test_invalid_answers_leave_next_request_intact(self):
        review = Review(**case())
        task = review.next_task
        valid = dict(task, label=0, source="fixture")
        for patch in [
            {"label": -1},
            {"label": True},
            {"label": 1.0},
            {"label": None},
            {"sid": "b"},
            {"qid": "wrong"},
            {"task": ""},
            {"source": ""},
            {"seconds": -1},
            {"seconds": float("nan")},
            {"seconds": float("inf")},
            {"seconds": True},
            {"unknown": 1},
        ]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                review.accept({**valid, **patch})
            self.assertEqual(review.next_task, task)
        review.accept(valid)
        with self.assertRaises(ValueError):
            review.accept(valid)

    def test_version_order_and_history_bound_to_request(self):
        review = Review(**case())
        first = respond(review, 0)
        second = respond(review, 1)
        data = case()
        data["prior"]["snapshot"] = data["snapshot"] = "v2"
        for altered in [data, {**case(), "k": 4}, {**case(), "b": ["z", "x", "b"]}]:
            with self.assertRaises(ValueError):
                Review(**altered).accept(first)
        other = Review(**case())
        other.accept(dict(first, source="other"))
        with self.assertRaises(ValueError):
            other.accept(second)

    def test_exhaustive_against_union(self):
        # 3개 ID의 길이 0~3인 모든 순위 16개씩, 이진 판정 8가지.
        ids = ("a", "b", "c")
        rankings = [p for n in range(4) for p in itertools.permutations(ids, n)]
        count = 0
        for a, b, bits in itertools.product(rankings, rankings, range(8)):
            truth = {sid: (bits >> i) & 1 for i, sid in enumerate(ids)}
            prior = dict(
                qid="q",
                snapshot="v1",
                source="fixture",
                labels={sid: truth[sid] for sid in a},
            )
            review = Review(qid="q", snapshot="v1", k=3, a=a, b=b, prior=prior)
            while (task := review.next_task) is not None:
                self.assertIsNone(review.result()["b_hit"])
                self.assertNotIn(task["sid"], a)
                respond(review, truth[task["sid"]])
            out = review.result()
            self.assertEqual(out["a_hit"], int(any(truth[sid] for sid in a)))
            self.assertEqual(out["b_hit"], int(any(truth[sid] for sid in b)))
            seen = [e["sid"] for e in out["reviewed"]]
            self.assertEqual(seen + out["unjudged"], [x for x in b if x not in a])
            if out["unjudged"]:
                self.assertEqual(out["b_hit"], 1)
            if any(truth[x] for x in set(a) & set(b)):
                self.assertFalse(seen)
            self.assertFalse(any(truth[x] for x in seen[:-1]))
            count += 1
        self.assertEqual(count, 2048)


if __name__ == "__main__":
    unittest.main()
