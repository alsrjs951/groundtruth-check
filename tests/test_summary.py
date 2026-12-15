import json
import unittest
from pathlib import Path

from groundtruth.session import prepare
from groundtruth.summary import render_text, summarize

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def fixture(replay):
    answers = EXAMPLES / "answers.jsonl" if replay else None
    cases = prepare(EXAMPLES / "cases.jsonl", answers)
    return [(case.review.result(), case.prior_count) for case in cases]


class SummaryTests(unittest.TestCase):
    def test_demo_totals(self):
        summary = summarize(fixture(True), demo=True)
        self.assertTrue(summary["complete"])
        self.assertTrue(summary["demo"])
        (group,) = summary["groups"]
        self.assertEqual(group["questions"], 4)
        self.assertEqual(
            group["reasons"],
            {
                "shared_positive": 1,
                "new_positive": 2,
                "exhausted": 1,
                "pending": 0,
            },
        )
        self.assertEqual(
            group["pairs"],
            {
                "prior": 12,
                "candidates": 8,
                "reviewed": 5,
                "skipped": 3,
                "unresolved": 0,
                "joint": 20,
                "judged": 17,
            },
        )
        self.assertEqual(
            group["final"],
            {
                "a_hits": 3,
                "b_hits": 3,
                "a_success": 0.75,
                "b_success": 0.75,
                "a_only_hits": 0,
                "b_only_hits": 0,
                "additional_reduction": 3 / 8,
                "total_reduction": 3 / 20,
            },
        )
        text = render_text(summary)
        for fragment in (
            "가상 예제",
            "A 3/4 (75%)",
            "B 3/4 (75%)",
            "37.5%",
            "15%",
            "미판정",
        ):
            self.assertIn(fragment, text)
        for key in ("qid", "sid", "task", "source", "label", "seconds"):
            self.assertNotIn(f'"{key}"', json.dumps(summary))

    def test_pending_is_not_a_negative_or_a_saving(self):
        summary = summarize(fixture(False))
        self.assertFalse(summary["complete"])
        (group,) = summary["groups"]
        self.assertIsNone(group["final"])
        self.assertEqual(group["reasons"]["pending"], 3)
        self.assertEqual(group["pairs"]["skipped"], 2)
        self.assertEqual(group["pairs"]["unresolved"], 6)
        self.assertNotIn("%", render_text(summary))

    def test_snapshot_and_depth_are_separate_even_when_interleaved(self):
        first, second, third, fourth = fixture(False)
        second[0]["snapshot"] = "v2"
        third[0]["k"] = 5
        fourth[0]["snapshot"] = "v2"
        summary = summarize([second, first, third, fourth])
        self.assertFalse(summary["complete"])
        groups = summary["groups"]
        self.assertEqual(
            [(g["snapshot"], g["k"], g["questions"]) for g in groups],
            [("v2", 3, 2), ("notes-v1", 3, 1), ("notes-v1", 5, 1)],
        )
        self.assertIsNone(groups[0]["final"])
        self.assertEqual(groups[1]["final"]["additional_reduction"], 1)
        self.assertIsNone(groups[2]["final"])

    def test_equal_rates_can_hide_different_successes(self):
        rows = fixture(True)
        rows[1][0]["a_hit"] = 0
        rows[2][0]["a_hit"] = 1
        final = summarize(rows)["groups"][0]["final"]
        self.assertEqual(final["a_success"], final["b_success"])
        self.assertEqual(final["a_only_hits"], 1)
        self.assertEqual(final["b_only_hits"], 1)


if __name__ == "__main__":
    unittest.main()
