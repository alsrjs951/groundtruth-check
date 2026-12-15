"""A proposed fix must rerank the same IDs, then pass the original check."""

from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from groundtruth import GateError, RerankError, check, check_gate, verify_rerank


BASE = {"q": ["known"]}
ORIGINAL = {"q": ["miss", "known", "open", "tail"]}
GRADES = {"q": {"known": 2, "miss": 1, "tail": 0}}


def trial(order, window=3):
    return verify_rerank(
        BASE,
        ORIGINAL,
        {"q": order},
        GRADES,
        k=1,
        window=window,
        min_rel=2,
        protected_queries=["q"],
    )


class RerankTests(unittest.TestCase):
    def test_window_action_describes_the_actual_submission(self):
        candidate = {"q": ["miss", "open", "known", "tail"]}
        for window, action in (
            (1, "EXPAND_WINDOW"),
            (2, "CHECK_LABELS"),
            (3, "TRY_RERANK"),
        ):
            r = verify_rerank(
                BASE, candidate, candidate, GRADES, k=1, window=window, min_rel=2
            )
            self.assertEqual(r.status, "FAIL")
            self.assertEqual(r.after.diagnosis.action, "TRY_RERANK")
            self.assertEqual(r.window_action, action)
            self.assertEqual(r.to_dict()["window_action"], action)
        # A successful repair must stop the retry loop even if the old order failed.
        fixed = trial(["known", "miss", "open", "tail"])
        self.assertEqual(fixed.window_action, "NONE")
        worse = verify_rerank(
            BASE,
            {"q": ["known", "miss"]},
            {"q": ["miss", "known"]},
            GRADES,
            k=1,
            window=2,
            min_rel=2,
        )
        self.assertEqual(worse.window_action, "TRY_RERANK")

    def test_exactly_the_permitted_permutations_of_all_short_lists(self):
        orders = [ids for n in range(5) for ids in permutations("abcd", n)]
        labels = {"q": {"a": 1, "b": 0, "d": -1}}
        baseline = {"q": ["a"]}
        for old in orders:
            for window in range(1, 5):
                valid = {front + old[window:] for front in permutations(old[:window])}
                for new in orders:
                    try:
                        outcome = verify_rerank(
                            baseline, {"q": old}, {"q": new}, labels, k=1, window=window
                        )
                    except RerankError as error:
                        self.assertIn(error.reason, ("OUTSIDE_WINDOW", "POOL_CHANGED"))
                        self.assertNotIn(new, valid)
                        continue
                    self.assertIn(new, valid)
                    expected = check(baseline, {"q": new}, labels, k=1)
                    self.assertEqual(outcome.status, expected.status)
                    self.assertEqual(outcome.exit_code, expected.exit_code)
                    self.assertEqual(outcome.changed_queries, int(old != new))
                    last = max(
                        [0]
                        + [
                            i
                            for i, pair in enumerate(zip(old, new), 1)
                            if pair[0] != pair[1]
                        ]
                    )
                    self.assertEqual(outcome.last_changed_rank, last)

    def test_actual_order_decides_even_when_a_pass_is_possible(self):
        for new, status, code in (
            (["miss", "known", "open", "tail"], "FAIL", 1),
            (["open", "known", "miss", "tail"], "REVIEW", 3),
            (["known", "miss", "open", "tail"], "PASS", 0),
        ):
            r = trial(new)
            self.assertEqual(r.before.diagnosis.guaranteed_depth, 2)
            self.assertEqual(r.before.status, "FAIL")
            self.assertEqual(
                (r.after.status, r.status, r.exit_code), (status, status, code)
            )
            data = r.to_dict()
            self.assertEqual(data["before"], r.before.to_dict())
            self.assertEqual(data["after"], r.after.to_dict())
            self.assertNotIn('"known"', json.dumps(data) + repr(r))
            self.assertEqual(data["version"], 1)

    def test_tail_substitution_duplication_and_pool_size_are_checked_even_on_pass(self):
        for ids, reason in (
            (["known"], "POOL_CHANGED"),
            (["known", "miss", "open", "tail", "extra"], "POOL_CHANGED"),
            (["known", "miss", "open", "new"], "POOL_CHANGED"),
            (["known", "miss", "tail", "open"], "OUTSIDE_WINDOW"),
            (["known", "miss", "tail", "tail"], "INVALID_INPUT"),
        ):
            with self.assertRaises(RerankError) as err:
                trial(ids)
            self.assertEqual(err.exception.reason, reason)
        self.assertEqual(
            trial(("known", "miss", "open", "tail"), window=20).status, "PASS"
        )
        self.assertEqual(trial(tuple(ORIGINAL["q"]), window=1).last_changed_rank, 0)

    def test_protected_loss_cannot_be_cancelled_by_another_gain(self):
        a, b, c = (
            {"q": ["a"], "p": []},
            {"q": ["a", "b"], "p": ["x", "a"]},
            {"p": ["a", "x"], "q": ["b", "a"]},
        )
        g = {"q": {"a": 1, "b": 0}, "p": {"a": 1, "x": 0}}
        r = verify_rerank(a, b, c, g, k=1, window=2)
        self.assertEqual((r.status, r.changed_queries), ("PASS", 2))
        self.assertEqual(r.after.diagnosis.confirmed_losses, 1)
        r = verify_rerank(a, b, c, g, k=1, window=2, protected_queries=["q"])
        self.assertEqual((r.before.status, r.after.status), ("PASS", "FAIL"))

    def test_invalid_contract_is_not_a_decision(self):
        for value in (True, False, 0, -1, "3", 2.0):
            with self.assertRaisesRegex(GateError, "window"):
                check_gate("", "", rerank_window=value)
        for k, window in [
            (2, 1),
            (1, 0),
            (1, -1),
            (True, 1),
            (1, True),
            (1, 1.5),
            ("1", 3),
        ]:
            with self.assertRaises(RerankError) as err:
                verify_rerank(BASE, ORIGINAL, ORIGINAL, GRADES, k=k, window=window)
            self.assertEqual(err.exception.reason, "INVALID_WINDOW")
        for extra in (
            {"reranked": {"other": []}},
            {"min_rel": 0},
            {"order": "other"},
            {"protected_queries": ["missing"]},
            {"judgments": {"q": {"known": True}}},
            {"reranked": {"q": [{}]}},
            {"candidate": {"q": None}},
            {"baseline": {}},
        ):
            args = dict(
                baseline=BASE,
                candidate=ORIGINAL,
                reranked=ORIGINAL,
                judgments=GRADES,
                k=1,
                window=2,
            )
            with self.assertRaises(RerankError) as err:
                verify_rerank(**{**args, **extra})
            self.assertEqual(err.exception.reason, "INVALID_INPUT")

    def test_trec_rank_or_score_order_read_once(self):
        with TemporaryDirectory() as root:
            a, b, c, g = (Path(root) / s for s in ("a", "b", "c", "grades"))
            a.write_text("q Q0 a 1 1 run\n")
            b.write_text("q Q0 a 2 1 run\nq Q0 z 1 1 run\n")
            c.write_text("q Q0 a 1 1 run\nq Q0 z 2 1 run\n")
            g.write_text("q 0 a 2\nq 0 z 1\n")
            opened = []
            original = Path.open

            def record(path, *args, **kwargs):
                opened.append(path)
                return original(path, *args, **kwargs)

            with patch.object(Path, "open", record):
                r = verify_rerank(a, b, c, g, k=1, window=2, min_rel=2)
            self.assertCountEqual(opened, [a, b, c, g])
            self.assertEqual(
                (r.status, r.changed_queries, r.before.order), ("FAIL", 0, "score")
            )
            r = verify_rerank(a, b, c, g, k=1, window=2, min_rel=2, order="rank")
            self.assertEqual(
                (r.status, r.changed_queries, r.after.order), ("PASS", 1, "rank")
            )

    def test_cli_json_diagnostics_and_static_errors(self):
        fixture = Path(__file__).resolve().parents[1] / "examples/gate"
        rules = fixture / "eval"

        def run(source, new, window, code, *extra, fmt="json"):
            p = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "groundtruth",
                    "verify-rerank",
                    "--baseline",
                    rules / "baseline.jsonl",
                    "--candidate",
                    fixture / source,
                    "--reranked",
                    fixture / new,
                    "--qrels",
                    rules / "known.jsonl",
                    "--min-rel",
                    "2",
                    "--k",
                    "2",
                    "--window",
                    window,
                    "--protect-queries",
                    rules / "critical.jsonl",
                    "--format",
                    fmt,
                    *extra,
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(p.returncode, code, p.stdout + p.stderr)
            self.assertFalse(p.stderr)
            for token in (
                "pickup",
                "hold-v2",
                "new-guide",
                "marker",
                "Traceback",
                str(fixture),
            ):
                self.assertNotIn(token, p.stdout)
            return json.loads(p.stdout) if fmt == "json" else p.stdout

        good = run("lost.jsonl", "fixed.jsonl", "3", 0)
        self.assertEqual((good["before"]["status"], good["status"]), ("FAIL", "PASS"))
        self.assertEqual(good["last_changed_rank"], 3)
        self.assertEqual(good["window_action"], "NONE")
        self.assertEqual(
            run("lost.jsonl", "lost.jsonl", "2", 1)["window_action"], "EXPAND_WINDOW"
        )
        for style in ("text", "markdown"):
            self.assertIn(
                "EXPAND_WINDOW", run("lost.jsonl", "lost.jsonl", "2", 1, fmt=style)
            )
        self.assertEqual(run("fixed.jsonl", "lost.jsonl", "3", 1)["status"], "FAIL")
        self.assertEqual(
            run("unknown.jsonl", "unknown.jsonl", "3", 3)["status"], "REVIEW"
        )
        for name, window, reason in (
            ("fixed.jsonl", "2", "OUTSIDE_WINDOW"),
            ("unknown.jsonl", "3", "POOL_CHANGED"),
            ("fixed.jsonl", "1", "INVALID_WINDOW"),
            ("marker", "3", "INVALID_INPUT"),
        ):
            bad = run("lost.jsonl", name, window, 2)
            self.assertEqual((bad["status"], bad["reason"]), ("ERROR", reason))
            self.assertNotIn("after", bad)
        for opts in (("--k=1",), ("--details", "marker"), ("--order", "marker")):
            self.assertEqual(
                run("lost.jsonl", "fixed.jsonl", "3", 2, *opts)["reason"],
                "INVALID_INPUT",
            )
        self.assertIn(
            "Original FAIL", run("lost.jsonl", "fixed.jsonl", "3", 0, fmt="text")
        )
        self.assertIn(
            "### FAIL", run("fixed.jsonl", "lost.jsonl", "3", 1, fmt="markdown")
        )
        self.assertIn(
            "### ERROR", run("lost.jsonl", "fixed.jsonl", "2", 2, fmt="markdown")
        )
