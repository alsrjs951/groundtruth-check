"""Check sensitivity with a separate, exhaustive completion oracle."""

import json
import subprocess
import sys
import unittest
from itertools import product

from groundtruth import audit, check, check_cases
from groundtruth.audit_cli import _demo


def oracle(a, b, labels):
    pairs = sorted((q, s) for q in a for s in set(a[q] + b[q]))
    known = {
        pair: labels[pair[0]][pair[1]] for pair in pairs if pair[1] in labels[pair[0]]
    }
    choices = {}
    for bits in product([0, 1], repeat=len(pairs)):
        grades = dict(zip(pairs, bits))

        def hits(side):
            return sum(any(grades[q, s] for s in side[q]) for q in side)

        changed = frozenset(p for p in known if grades[p] != known[p])
        choices.setdefault(changed, set()).add(hits(b) >= hits(a))
    original = choices[frozenset()]
    if len(original) == 2:
        return None, (), ()
    costs = [
        len(changes) for changes, outcomes in choices.items() if outcomes != original
    ]
    reverse, reopen = [], []
    for pair in known:
        result = choices[frozenset([pair])]
        if len(result) == 2:
            reopen.append(pair)
        elif result != original:
            reverse.append(pair)
    return min(costs, default=None), tuple(reverse), tuple(reopen)


class SensitivityTests(unittest.TestCase):
    def test_small_complete_and_partial_rankings(self):
        # Each query has one private or shared pair and one extra passage.
        def variants():
            for placement, left, right in product(
                [1, 2, 3], [None, 0, 1], [None, 0, 1]
            ):
                a = ["s"] if placement & 1 else []
                b = ["s"] if placement & 2 else []
                b.append("t")
                yield (
                    a,
                    b,
                    {s: r for s, r in (("s", left), ("t", right)) if r is not None},
                )

        for first, second in product(variants(), repeat=2):
            a, b, labels = [
                dict(zip(("p", "q"), entries)) for entries in zip(first, second)
            ]
            result = check(a, b, labels, k=2, sensitivity=True)
            info = result.sensitivity
            self.assertEqual(
                (info.minimum_changes, info.reverse, info.reopen), oracle(a, b, labels)
            )
            self.assertEqual(info.pending, result.status == "REVIEW")

    def test_reopen_is_not_reversal(self):
        result = check(
            {"q": ["x"]}, {"q": ["y"]}, {"q": {"x": 0}}, k=1, sensitivity=True
        )
        self.assertEqual(result.status, "PASS")
        self.assertEqual(result.sensitivity.reopen, (("q", "x"),))
        self.assertFalse(result.sensitivity.reverse)
        self.assertEqual(result.sensitivity.minimum_changes, 1)

    def test_two_units_and_identical_sets(self):
        for x, y, expected in [
            ([], ["s"], None),
            (["s"], ["s"], None),
            (["x"], ["y", "z"], 3),
        ]:
            info = check(
                {"q": x},
                {"q": y},
                {"q": {"x": 0, "y": 1, "z": 1}},
                k=2,
                sensitivity=True,
            ).sensitivity
            self.assertEqual(info.minimum_changes, expected)
            self.assertFalse(info.pending)
            self.assertEqual(info.reverse + info.reopen, ())

    def test_only_current_valid_grades_affect_results(self):
        for name in ("stale", "reviewed", "unchanged"):
            data = _demo(name)
            old = audit(**data).to_dict()
            new = audit(**data, sensitivity=True).to_dict()
            summary = new.pop("sensitivity")
            self.assertEqual(new, old)
            self.assertEqual(summary["known_pairs"], old["audit"]["reused"])
            if name == "stale":
                self.assertTrue(summary["pending"])
                self.assertIsNone(summary["reverse"])
            if name == "reviewed":
                self.assertEqual(summary["reverse"], 6)
                self.assertEqual(summary["reopen"], 0)
                self.assertEqual(summary["minimum_changes"], 1)

    def test_threshold_scope_and_private_keys(self):
        args = (
            {"secret": ["passage", "outside"]},
            {"secret": ["another"]},
            {"secret": {"passage": 1, "outside": 2, "another": -1}},
        )
        data = check(*args, k=1, min_rel=2, sensitivity=True)
        self.assertEqual(data.sensitivity.known_pairs, 1)
        self.assertEqual(data.sensitivity.reopen, (("secret", "passage"),))
        for word in ("secret", "passage"):
            self.assertNotIn(word, repr(data.sensitivity) + json.dumps(data.to_dict()))
        with self.assertRaises(ValueError):
            check(*args, k=1, sensitivity=1)

    def test_cases_and_read_only_cli(self):
        result = check_cases(
            "examples/cases.jsonl", "examples/answers.jsonl", sensitivity=True
        )
        self.assertIn("sensitivity", result.to_dict())
        for command, demo, code in (
            ("check", "improved", 0),
            ("audit", "reviewed", 1),
            ("audit", "conflict", 2),
            ("check", "pending", 3),
        ):
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "groundtruth",
                    command,
                    "--demo",
                    demo,
                    "--sensitivity",
                    "--format",
                    "markdown",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, code)
            for key in ("utility bill", "proof", "hold-v2", "Traceback"):
                self.assertNotIn(key, proc.stdout + proc.stderr)
            if code != 2:
                self.assertIn("sensitivity", proc.stdout.lower())
