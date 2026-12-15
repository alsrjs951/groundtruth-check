"""가상 문서를 실제로 검색하고 순위·판정표를 분리해 재생한다."""

import tempfile
import unittest
from pathlib import Path

from groundtruth import compare
from groundtruth.demo_search import inputs, write_example


class DemoTests(unittest.TestCase):
    def test_rankings_and_single_review(self):
        base, pending, start = inputs("pending")
        self.assertEqual([base[q][0] for q in base], ["d2", "d3", "d5"])
        a, b, end = inputs("reviewed")
        self.assertEqual((base, pending), (a, b))
        self.assertEqual(b["recover"][0], "d1")
        self.assertEqual(sum(map(len, end.values())), sum(map(len, start.values())) + 1)
        self.assertNotIn("d1", start["recover"])
        self.assertEqual(end["recover"]["d1"], 1)

    def test_files_replay_identically(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "trial"
            write_example(target)
            with self.assertRaises(FileExistsError):
                write_example(target)
            for name, expected in (
                ("improved", (1, 1)),
                ("regressed", (-2, -1)),
                ("pending", (-1, 0)),
                ("reviewed", (0, 0)),
            ):
                variant = "pending" if name == "reviewed" else name
                qrels = "reviewed" if name == "reviewed" else "known"
                result = compare(
                    target / "baseline.jsonl",
                    target / (variant + ".jsonl"),
                    target / (qrels + ".jsonl"),
                    k=1,
                )
                self.assertEqual(result, compare(*inputs(name), k=1))
                self.assertEqual(result.delta_hits, expected, name)
