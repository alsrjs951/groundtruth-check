"""Exercise the public API with fictional, deliberately distinguishable inputs."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from groundtruth import AuditError, audit, check, snapshot
from groundtruth.review import digest

Q = "library-question"
S = "library-evidence"
T = "library-decoy"
POLICY = "direct-answer-v1"
GRADES = {Q: {S: 0, T: 1}}


def run(*ids, qid=Q):
    return [
        {
            "qid": qid,
            "question": "어떤 신분증이 필요한가요?",
            "query": "accepted photo ID",
            "passages": [
                {"sid": sid, "boundary": "guide@1:" + sid, "text": "excerpt " + sid}
                for sid in ids
            ],
        }
    ]


def saved():
    return snapshot(run(S, T), GRADES, policy=POLICY)


def result(a, b, **options):
    return audit(a, b, **dict(dict(history=saved(), k=1, policy=POLICY), **options))


def reseal(obj):
    obj.pop("checksum")
    obj["checksum"] = digest(obj)
    return json.dumps(obj).encode()


class TestHistory(unittest.TestCase):
    def test_snapshot_is_deterministic_and_has_no_plaintext(self):
        history = saved()
        self.assertEqual(
            history, snapshot(iter(run(T, S)), {Q: {T: 1, S: 0}}, policy=POLICY)
        )
        again = result(run(S), run(T))
        for text in (Q, S, T, POLICY, "guide@", "excerpt", "신분증", "photo ID"):
            for output in (
                history.decode(),
                json.dumps(again.to_dict()),
                repr(again),
                repr(again.pairs),
            ):
                self.assertNotIn(text, output)

    def test_hashes_are_scoped_to_a_pair(self):
        data = run(S) + run(S, qid="other")
        evidence = snapshot(data, {Q: {S: 0}, "other": {S: 2}}, policy=POLICY)
        actual = result(data, data, history=evidence, min_rel=2)
        self.assertEqual([p.label for p in actual.pairs], [0, 2])
        self.assertEqual(actual.decision.a_hits, (1, 1))
        self.assertEqual(result(run(S, qid="new"), run(S, qid="new")).out_of_scope, 2)

    def test_snapshot_requires_the_original_context(self):
        for bad in (
            {Q: {"orphan": 1}},
            {"new": {S: 1}},
            {Q: []},
            {" bad": {}},
            {Q: {"bad\t": 0}},
            {Q: {S: True}},
            {Q: {S: 1.5}},
            {Q: {S: -2}},
        ):
            with self.assertRaises(AuditError):
                snapshot(run(S), bad, policy=POLICY)
        for bad in (None, 1, "", "  ", "\udfff"):
            with self.assertRaises(AuditError):
                snapshot(run(S, T), GRADES, policy=bad)
        omitted = snapshot(run(S), {Q: {S: -1}}, policy=POLICY)
        self.assertEqual(
            result(run(S), run(S), history=omitted).pairs[0].reason, "missing"
        )

    def test_checksum_and_schema_are_both_required(self):
        data = saved()
        for bad in (
            b"",
            b"{}",
            b"[]",
            b"\xff",
            data[:-2],
            data + data,
            data.replace(b'"label":0', b'"label":2'),
            data.replace(b'"label":0', b'"label":0,"label":0'),
        ):
            with self.assertRaises(AuditError):
                result(run(S), run(T), history=bad)
        for changes in (
            {"schema": "other"},
            {"extra": 0},
            {"policy": None},
            {"grades": []},
        ):
            with self.assertRaises(AuditError):
                result(
                    run(S), run(T), history=reseal(dict(json.loads(data), **changes))
                )
        for changes in (
            {"label": True},
            {"label": -1},
            {"label": 1.0},
            {"text": "x"},
            {"query": "x" * 64},
            {"extra": "x"},
        ):
            invalid = json.loads(data)
            next(iter(invalid["grades"].values())).update(changes)
            with self.assertRaises(AuditError):
                result(run(S), run(T), history=reseal(invalid))
        invalid = json.loads(data)
        invalid["grades"]["bad"] = next(iter(invalid["grades"].values()))
        with self.assertRaises(AuditError):
            result(run(S), run(T), history=reseal(invalid))

    def test_file_inputs_and_duplicates(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path, labels, history = [
                root / s for s in ("rows.jsonl", "known.jsonl", "snapshot.json")
            ]
            row = json.dumps(run(S, T)[0])
            path.write_text(row, encoding="utf8")
            grades = "".join(
                json.dumps(dict(qid=Q, sid=sid, label=label)) + "\n"
                for sid, label in GRADES[Q].items()
            )
            labels.write_text(grades, encoding="utf8")
            history.write_bytes(snapshot(path, labels, policy=POLICY))
            self.assertEqual(saved(), history.read_bytes())
            self.assertEqual(result(path, path, history=history).status, "PASS")
            trec = root / "qrels.txt"
            trec.write_text(f"{Q} 0 {S} 0\n{Q} 0 {T} 1\n", encoding="utf8")
            self.assertEqual(saved(), snapshot(path, trec, policy=POLICY))
            labels.write_text(grades + grades, encoding="utf8")
            with self.assertRaises(AuditError):
                snapshot(path, labels, policy=POLICY)
            for bad in (
                b"\xff",
                b"{}\n\n",
                row.replace('"qid"', '"qid":"x","qid"').encode(),
                row.replace('"sid"', '"sid":NaN,"sid"').encode(),
                row.replace('"sid"', '"sid":"x","sid"').encode(),
            ):
                path.write_bytes(bad)
                with self.assertRaises(AuditError) as exception:
                    result(path, path, history=history)
                self.assertNotIn(directory, str(exception.exception))


class TestCurrentInputs(unittest.TestCase):
    def test_conflict_on_shared_unknown_is_never_a_tie(self):
        self.assertEqual(check({Q: [S]}, {Q: [S]}, {}, k=1).status, "PASS")
        for name in ("text", "boundary"):
            b = run(T, S)
            b[0]["passages"][1][name] += "!"
            with self.assertRaisesRegex(AuditError, "conflicting"):
                result(run(T, S), b, history=None)
            b[0]["qid"] = "other"
            with self.assertRaisesRegex(AuditError, "conflicting"):
                snapshot(run(S) + b, {}, policy=POLICY)

    def test_questions_must_match(self):
        with self.assertRaisesRegex(AuditError, "sets"):
            result(run(S), run(T, qid="other"))
        for name in ("question", "query"):
            b = run(T)
            b[0][name] += "!"
            with self.assertRaisesRegex(AuditError, "disagree"):
                result(run(S), b)
        self.assertEqual(result(run(), run(T)).decision.delta_hits, (1, 1))

    def test_reject_incomplete_or_duplicate_metadata(self):
        for bad in (
            [],
            [{}],
            [None],
            run(S, S),
            run(S) + run(T),
            run(S, qid=" bad"),
            run(""),
            run("bad\n"),
            "nonexistent-private-file",
        ):
            with self.assertRaises(AuditError):
                result(bad, run(T))
        for name in ("question", "query", "passages", "text", "boundary"):
            for value in (None, " ", "\udfff", 1, True, {}):
                a = run(S, T)
                target = a[0] if name in a[0] else a[0]["passages"][1]
                target[name] = value
                with self.assertRaises(AuditError):
                    result(a, run(T))
                del target[name]
                with self.assertRaises(AuditError):
                    result(a, run(T))

    def test_argument_contract(self):
        for options in (
            {"legacy_qrels": GRADES},
            {"policy": " "},
            {"k": False},
            {"k": 0},
            {"min_rel": True},
            {"budget": -1},
            {"strategy": "bogus"},
        ):
            with self.assertRaises(ValueError):
                result(run(S), run(T), **options)


class TestRecovery(unittest.TestCase):
    def test_reorder_and_cut_do_not_invalidate_a_grade(self):
        current = run(T, S)
        initial = deepcopy(current)
        actual = result(current, run(S, T))
        self.assertEqual(actual.decision.delta_hits, (-1, -1))
        self.assertEqual(actual.exit_code, 1)
        self.assertEqual([p.label for p in actual.pairs], [1, 0])
        self.assertEqual(current, initial)
        self.assertEqual(result(current, run(T), min_rel=2).out_of_scope, 1)
        self.assertEqual(result(current, run(S), min_rel=2).status, "PASS")

    def test_only_the_affected_grade_is_excluded(self):
        for name in ("text", "boundary"):
            for suffix in (" ", "\n", "!"):
                a = run(S)
                a[0]["passages"][0][name] += suffix
                actual = result(a, run(T), min_rel=2)
                self.assertEqual(actual.status, "REVIEW")
                self.assertEqual(
                    actual.to_dict()["audit"],
                    dict(
                        pairs=2,
                        reused=1,
                        unresolved=1,
                        reasons={name + "_changed": 1},
                        out_of_scope=0,
                    ),
                )
                self.assertEqual(actual.decision.delta_hits, (-1, 0))
                self.assertEqual(actual.decision.next_reviews[0].sid, S)
                self.assertIsNone(next(p.label for p in actual.pairs if p.sid == S))

    def test_exact_unicode_and_first_mismatch(self):
        old = run(S)
        old[0]["passages"][0]["text"] = "café"
        current = deepcopy(old)
        current[0]["passages"][0]["text"] = "cafe\u0301"
        history = snapshot(old, {Q: {S: 2}}, policy=POLICY)

        def reason(policy=POLICY):
            return (
                result(current, current, history=history, policy=policy).pairs[0].reason
            )

        self.assertEqual(reason(), "text_changed")
        current[0]["passages"][0]["boundary"] += "!"
        self.assertEqual(reason(), "boundary_changed")
        current[0]["query"] += "!"
        self.assertEqual(reason(), "query_changed")
        current[0]["question"] += "!"
        self.assertEqual(reason(), "question_changed")
        self.assertEqual(reason("new rubric"), "policy_changed")

    def test_query_and_policy_scope(self):
        for field in ("question", "query", "policy"):
            a, b = run(S), run(T)
            options = {}
            if field == "policy":
                options["policy"] = "direct-answer-v2"
            else:
                for inputs in (a, b):
                    inputs[0][field] += "!"
            report = result(a, b, **options)
            self.assertEqual(
                report.to_dict()["audit"]["reasons"], {field + "_changed": 2}
            )
            self.assertEqual(report.decision.delta_hits, (-1, 1))

    def test_id_change_does_not_inherit_identical_content(self):
        a = run(S)
        a[0]["passages"][0]["sid"] = "replacement"
        report = result(a, run(T))
        self.assertEqual(report.to_dict()["audit"]["reasons"], {"missing": 1})
        self.assertEqual(report.out_of_scope, 1)
        self.assertEqual(report.status, "PASS")
        self.assertEqual(report.decision.next_reviews, ())

    def test_legacy_grades_are_diagnostic_only(self):
        legacy = {Q: {S: 0, T: -1, "old": 2}}
        actual = result(run(S), run(T), history=None, legacy_qrels=legacy, budget=0)
        self.assertEqual(actual.decision.delta_hits, (-1, 1))
        self.assertEqual(actual.decision.next_reviews, ())
        self.assertEqual(
            actual.to_dict()["audit"],
            dict(
                pairs=2,
                reused=0,
                unresolved=2,
                reasons={"missing": 1, "unverified": 1},
                out_of_scope=1,
            ),
        )
        self.assertEqual(
            result(run(S), run(T), history=None).to_dict()["audit"]["reasons"],
            {"missing": 2},
        )
