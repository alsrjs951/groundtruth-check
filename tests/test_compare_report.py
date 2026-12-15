"""가상 예제, HTML의 정보 경계, 기존 파일 보존을 검사한다."""

import json
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from groundtruth import compare, compare_cases
from groundtruth.compare_report import render_comparison_report

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples"


class OfflinePage(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.resources = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.resources.extend(
            k
            for k, v in attrs
            if k in ("href", "src", "action", "srcset") or k.startswith("on")
        )


class ComparisonReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.report = self.root / "compare.html"

    def invoke(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "groundtruth", "compare", *args],
            cwd=ROOT,
            text=True,
            input="",
            capture_output=True,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_demo_and_score_request(self):
        out = self.invoke(
            "--demo", "--report", self.report, "--format", "json", "--require-decided"
        )
        self.assertEqual(json.loads(out.stdout)["next_reviews"], [])
        html = self.report.read_text(encoding="utf-8")
        page = OfflinePage(html)
        self.assertFalse(page.resources)
        for tag in ("script", "iframe", "img", "form", "object", "link"):
            self.assertNotIn(tag, page.tags)
        for marker in (
            "default-src 'none'",
            "가상 예제",
            "B 우세",
            "점수 미결",
            "50.00 ~ 75.00%",
            "판정 오류 여유 0건",
            "--goal scores",
            "성공 수 차이 +1~+2개",
        ):
            self.assertIn(marker, html)
        for marker in (
            "http:",
            "https:",
            "url(",
            "@import",
            "opening",
            "loans",
            "room",
            str(self.root),
        ):
            self.assertNotIn(marker, html)
        another = self.root / "scores.html"
        out = self.invoke(
            "--demo",
            "--goal",
            "scores",
            "--format",
            "json",
            "--report",
            another,
            "--require-complete",
            status=3,
        )
        self.assertEqual(
            json.loads(out.stdout)["next_reviews"], [{"qid": "room", "sid": "c4"}]
        )
        self.assertNotIn("room", another.read_text(encoding="utf-8"))

    def test_replacing_every_id_preserves_exact_report(self):
        def make(prefix):
            q = prefix + "question"
            a, b = prefix + "left", prefix + "right"
            state = compare({q: [a]}, {q: [b]}, {q: {a: 0}}, k=1)
            self.assertEqual(state.next_reviews[0].sid, b)
            return render_comparison_report(state).encode("utf-8")

        self.assertEqual(make("ordinary-"), make('sensitive-</style><script>"&'))

    def test_undecided_tie_and_complete(self):
        run = {"secret-qid": ["hidden-passage<script>"]}
        empty = {"secret-qid": []}
        unknown = render_comparison_report(compare(run, empty, {}, k=1))
        self.assertIn("미정", unknown)
        self.assertIn("next_reviews", unknown)
        self.assertNotIn("secret-qid", unknown)
        self.assertNotIn("hidden-passage", unknown)
        tied = render_comparison_report(compare(run, run, {}, k=1))
        self.assertIn("동률", tied)
        self.assertIn("점수 미결", tied)
        self.assertIn("성공 수 차이 0개", tied)
        done = render_comparison_report(
            compare_cases(DATA / "cases.jsonl", DATA / "answers.jsonl")
        )
        self.assertIn("점수 확정", done)
        self.assertIn("이력으로 추가한 5건", done)
        for private in ("notes-v1", "보관함", "shared", "s4", "a7a79b6b", "fixture"):
            self.assertNotIn(private, done)
        win = render_comparison_report(
            compare(
                {"q": ["x"], "r": ["x"]},
                {"q": [], "r": []},
                {"q": {"x": 1}, "r": {"x": 1}},
                k=1,
            )
        )
        self.assertIn("A 우세", win)
        self.assertIn("판정 오류 여유 1건", win)

    def test_copy_and_run_example(self):
        out = self.root / "예제"
        self.invoke("--init-example", out)
        self.assertEqual(
            {f.name for f in out.iterdir()},
            {
                "baseline.txt",
                "candidate.txt",
                "qrels.txt",
                "qrels-start.txt",
                "README.md",
            },
        )
        for path in out.iterdir():
            self.assertEqual(
                path.read_bytes(), (DATA / "compare" / path.name).read_bytes()
            )
        run = (out / "baseline.txt", out / "candidate.txt")
        start = compare(*run, out / "qrels-start.txt", k=2)
        self.assertEqual((start.winner, len(start.next_reviews)), ("undecided", 3))
        labels = out / "qrels.txt"
        self.assertEqual(
            compare(*run, labels, k=2).to_dict(),
            json.loads(self.invoke("--demo", "--format", "json").stdout),
        )
        with labels.open("a", encoding="utf-8") as f:
            f.write("room 0 c4 1\n")
        self.invoke("--init-example", out, status=2)
        self.assertEqual(compare(*run, labels, k=2).b_hits, (3, 3))

    def test_conflicts_fail_before_interaction(self):
        cases = DATA / "cases.jsonl"
        history = self.root / "log.html"
        self.report.write_bytes(b"keep")
        link = self.root / "link.html"
        link.symlink_to(self.root / "missing")
        for path in (
            self.report,
            link,
            self.root / "report.txt",
            history,
            self.root / "LOG.html",
        ):
            self.invoke(
                "--cases",
                cases,
                "--answers",
                history,
                "--interactive",
                "--report",
                path,
                status=2,
            )
            self.assertFalse(history.exists())
        self.assertEqual(self.report.read_bytes(), b"keep")
        self.assertTrue(link.is_symlink())
        for args in (
            ("--demo", "--cases", cases),
            ("--demo", "--k", "2"),
            ("--init-example", self.root / "x", "--format", "text"),
            ("--demo", "--init-example", self.root / "y"),
            ("--init-example", self.root / "x", "--k", "0"),
        ):
            self.invoke(*args, status=2)
        self.assertFalse((self.root / "x").exists())


if __name__ == "__main__":
    unittest.main()
