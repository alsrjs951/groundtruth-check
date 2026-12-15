"""Run with unittest or pytest in a trusted, fictional exercise folder."""

from pathlib import Path
import unittest

from groundtruth import stress_test
from ranker import rerank


class TestSearch(unittest.TestCase):
    def test_original_and_changed_inputs(self):
        result = stress_test(
            reranker=rerank,
            cases=Path(__file__).with_name("cases.jsonl"),
            k=2,
            window=3,
            min_rel=2,
            order="require",
            ids="require",
            max_trials=20,
        )
        self.assertEqual(result.status, "PASS", result.to_dict())


if __name__ == "__main__":
    unittest.main()
