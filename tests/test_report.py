import json
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from groundtruth.report import render_report
from groundtruth.session import interact, prepare
from groundtruth.summary import summarize

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.text = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if any(k in ("src", "href") or k.startswith("on") for k, _ in attrs):
            raise AssertionError(f"unexpected attribute on {tag}")

    def handle_data(self, data):
        self.text.append(data.strip())


class ReportTests(unittest.TestCase):
    def test_only_aggregates_and_no_remote_content(self):
        cases = prepare(EXAMPLES / "cases.jsonl", EXAMPLES / "answers.jsonl")
        results = [(c.review.result(), c.prior_count) for c in cases]
        results[0][0]["snapshot"] = "한글 </bdi><script>alert(0)</script> & '\n\x1b"
        html = render_report(summarize(results))
        page = Page(html)
        self.assertEqual(page.tags.count("section"), 2)
        for tag in ("script", "iframe", "img", "link", "form"):
            self.assertNotIn(tag, page.tags)
        self.assertNotIn("\x1b", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("default-src 'none'", html)
        for case in cases:
            self.assertNotIn(case.question, html)
            for passage in case.passages.values():
                self.assertNotIn(passage, html)
        for result, _ in results:
            for answer in result["reviewed"]:
                for key in ("task", "source", "qid"):
                    self.assertNotIn(answer[key], html)

    def test_pending_group_has_no_partial_scores(self):
        cases = prepare(EXAMPLES / "cases.jsonl", None)
        report = render_report(
            summarize((c.review.result(), c.prior_count) for c in cases)
        )
        page = Page(report)
        self.assertIn("1개 완료 · 3개 미결", page.text)
        self.assertIn("6건", page.text)
        self.assertIn("2건", page.text)
        self.assertNotIn("table", page.tags)
        self.assertNotIn("Success@", report)

    def test_ctrl_c_records_only_prior_responses(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "answers.jsonl"
            cases = prepare(EXAMPLES / "cases.jsonl", None)
            with (
                patch(
                    "groundtruth.session.ask", side_effect=[(0, 0.5), KeyboardInterrupt]
                ),
                patch("sys.stderr"),
            ):
                interact(cases, path)
            self.assertEqual(json.loads(path.read_text())["label"], 0)
            resumed = list(prepare(EXAMPLES / "cases.jsonl", path))
            self.assertEqual(resumed[1].review.next_task["sid"], "s5")


if __name__ == "__main__":
    unittest.main()
