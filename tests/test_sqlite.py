"""The local demonstration and the gate must run real searches on the same data."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from groundtruth import GateError, check_gate
from groundtruth.sqlite_cli import _example
from groundtruth.sqlite_search import Search, ReplayError, MAX_BYTES


def write(path, *rows):
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


class SQLiteTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "private-marker"
        _example(self.root)
        self.base, self.pr = self.root / "base", self.root / "proposal"
        self.candidate = self.pr / "candidate.jsonl"
        self.config = self.pr / "retrieval.json"
        self.args = (
            "gate",
            "--base",
            self.base,
            "--proposal",
            self.pr,
            "--replay",
            "sqlite",
        )

    def gate(self):
        return check_gate(self.base, self.pr, replay="sqlite")

    def call(self, expected, *args):
        run = subprocess.run(
            [sys.executable, "-B", "-m", "groundtruth", *map(str, args)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(run.stderr, "")
        self.assertEqual(run.returncode, expected, run.stdout)
        for private in (
            "private-marker",
            "d4",
            "schedule",
            "sync interval",
            "workspace",
            "Traceback",
            "Snapshot",
        ):
            self.assertNotIn(private, run.stdout)
        return run.stdout

    def regenerate(self):
        new = self.root / "new.jsonl"
        self.call(0, "retrieve", "sqlite", "--input", self.pr, "--out", new)
        new.replace(self.candidate)

    def test_demo_directly_from_wheel_data_or_source(self):
        out = self.call(1, "demo", "sqlite")
        for marker in (
            "2/3",
            "1/3",
            "Protected queries 1",
            "Confirmed losses  1",
            "FAIL",
        ):
            self.assertIn(marker, out)
        self.assertEqual(
            json.loads(self.call(1, "demo", "sqlite", "--format", "json")),
            self.gate().to_dict(),
        )
        self.assertIn(
            "SQLite rankings matched",
            self.call(1, "demo", "sqlite", "--format", "markdown"),
        )
        target = self.root / "new"
        self.call(0, "demo", "sqlite", "--init-example", target)
        self.call(2, "demo", "sqlite", "--init-example", target)
        self.assertEqual(
            (target / "proposal/candidate.jsonl").read_bytes(),
            self.candidate.read_bytes(),
        )

    def test_stale_would_pass_without_replay(self):
        original = self.config.read_bytes()
        shutil.copyfile(self.root / "repair.json", self.config)
        self.regenerate()
        self.assertEqual(self.gate().base.b_hits, (3, 3))
        self.assertEqual(self.gate().exit_code, 0)
        self.config.write_bytes(original)
        previous = check_gate(self.base, self.pr)
        self.assertNotIn("replay", previous.to_dict())
        self.assertEqual(previous.status, "PASS")
        with self.assertRaisesRegex(GateError, "Regenerate"):
            self.gate()
        error = json.loads(self.call(2, *self.args, "--format", "json"))
        self.assertEqual(set(error), {"status", "message"})
        self.assertEqual(error["status"], "ERROR")
        self.assertIn("Regenerate", error["message"])
        self.regenerate()
        decision = self.gate()
        self.assertEqual((decision.status, decision.exit_code), ("FAIL", 1))
        self.assertEqual(decision.base.protection.confirmed_losses, 1)
        self.assertEqual((decision.base.a_hits, decision.base.b_hits), ((2, 2), (1, 1)))
        self.assertEqual(
            decision.to_dict(), json.loads(self.call(1, *self.args, "--format", "json"))
        )
        self.assertEqual(decision.to_dict()["replay"], "sqlite")

    def test_rule_change_and_missing_grade(self):
        # A different proposed threshold must not hide the base failure.
        write(self.pr / "policy.json", dict(k=1, min_rel=2))
        self.assertEqual(self.gate().status, "FAIL")
        shutil.copyfile(self.root / "repair.json", self.config)
        self.regenerate()
        self.assertEqual(self.gate().status, "REVIEW")
        self.call(3, *self.args)
        shutil.copyfile(self.base / "policy.json", self.pr / "policy.json")
        for folder in (self.base, self.pr):
            (folder / "known.jsonl").write_bytes(b"")
        # Without grades even a matching ranking can need human review.
        self.assertEqual(self.gate().status, "REVIEW")
        self.assertFalse(self.gate().changes)

    def test_both_baselines_are_required(self):
        for folder in (self.base, self.pr):
            path = folder / "baseline.jsonl"
            original = path.read_bytes()
            path.write_bytes(self.candidate.read_bytes())
            with self.assertRaisesRegex(GateError, "baseline.jsonl"):
                self.gate()
            path.write_bytes(original)
        shutil.copyfile(self.root / "repair.json", self.base / "retrieval.json")
        with self.assertRaisesRegex(GateError, "baseline.jsonl"):
            self.gate()

    def test_order_tail_and_empty_lists_matter(self):
        original = [json.loads(r) for r in self.candidate.read_bytes().splitlines()]
        for ids in (["d6", "d5"], ["d5"], ["d5", "d6", "d1"], ["d5", "d5"], []):
            write(self.candidate, dict(qid="close", ids=ids), *original[1:])
            with self.assertRaisesRegex(GateError, "Regenerate"):
                self.gate()
        write(self.candidate, *original[1:])
        with self.assertRaises(GateError):
            self.gate()

    def test_noop_recipe_and_row_order(self):
        for name in (
            "corpus.jsonl",
            "queries.jsonl",
            "candidate.jsonl",
            "baseline.jsonl",
        ):
            path = self.pr / name
            path.write_bytes(
                b"\n".join(reversed(path.read_bytes().splitlines())) + b"\n"
            )
        write(
            self.config,
            dict(field="body", rewrite={"remove": "delete", "unused": "abc"}, limit=6),
        )
        self.assertEqual(self.gate().status, "FAIL")
        self.assertFalse(self.gate().changes)

    def test_same_ids_different_text_or_depth(self):
        for name in ("corpus.jsonl", "queries.jsonl"):
            path = self.pr / name
            original = path.read_bytes()
            path.write_bytes(original.replace(b"snapshot", b"private-marker"))
            with self.assertRaisesRegex(GateError, "Corpus or queries"):
                self.gate()
            path.write_bytes(original)
        write(self.config, dict(field="body", rewrite={}, limit=1))
        with self.assertRaisesRegex(GateError, "retrieval limit"):
            self.gate()
        shutil.copyfile(self.base / "retrieval.json", self.config)
        for folder in (self.base, self.pr):
            write(folder / "policy.json", dict(k=7, min_rel=1))
            with self.assertRaisesRegex(GateError, "retrieval limit"):
                self.gate()
            write(folder / "policy.json", dict(k=1, min_rel=1))

    def test_disabled_engine_and_unavailable_module(self):
        with self.assertRaisesRegex(GateError, "sqlite"):
            check_gate(self.base, self.pr, replay="private-marker")
        with patch.dict(sys.modules, {"sqlite3": None}):
            with self.assertRaisesRegex(GateError, "FTS5"):
                self.gate()
            self.assertEqual(check_gate(self.base, self.pr).status, "FAIL")
        import sqlite3

        with patch.object(
            sqlite3, "connect", side_effect=sqlite3.OperationalError("private-marker")
        ):
            with self.assertRaises(GateError) as err:
                self.gate()
            self.assertIn("FTS5", str(err.exception))
            self.assertNotIn("private-marker", str(err.exception))

    def test_no_clobber_or_grade_dependency(self):
        (self.pr / "known.jsonl").unlink()
        fresh = self.pr / "new.jsonl"
        args = ("retrieve", "sqlite", "--input", self.pr, "--out")
        self.call(0, *args, fresh)
        self.assertEqual(fresh.read_bytes(), self.candidate.read_bytes())
        if os.name == "posix":
            self.assertEqual(fresh.stat().st_mode & 0o077, 0)
        fresh.write_bytes(b"private-marker")
        self.call(2, *args, fresh)
        alias = self.pr / "alias.jsonl"
        alias.symlink_to(fresh)
        self.call(2, *args, alias)
        self.assertEqual(fresh.read_bytes(), b"private-marker")
        self.call(2, *args, self.root / "new.txt")

    def test_arguments_and_hidden_input(self):
        for args in (
            ("retrieve", "sqlite", "--input", self.pr),
            ("demo", "private-marker"),
            ("demo", "sqlite", "--private-marker"),
            ("demo", "sqlite", "--format", "text", "--format=json"),
            ("demo", "sqlite", "--init-example", self.root, "--format=json"),
            (*self.args, "--replay", "sqlite"),
            (*self.args[:-1], "private-marker"),
        ):
            self.call(2, *args)
        self.config.write_text("private-marker", encoding="utf-8")
        for fmt in ("text", "json", "markdown"):
            self.assertIn("ERROR", self.call(2, *self.args, "--format", fmt))

    def test_literal_terms_ties_and_no_hit(self):
        corpus = self.pr / "corpus.jsonl"
        write(
            corpus,
            *(dict(sid=s, title="사과", body="OR") for s in ("나", "가")),
            dict(sid="z", title="other", body="body"),
        )
        write(
            self.pr / "queries.jsonl",
            dict(qid="z", text="사과???"),
            dict(qid="b", text='"OR"'),
            dict(qid="a", text="absent"),
            dict(qid="c", text="OTHER"),
            dict(qid="d", text="body:사과"),
        )
        write(
            self.config,
            dict(field="all", rewrite={"other": "사과", "사과": "사과"}, limit=2),
        )
        search = Search.load(self.pr)
        result = search.run()
        self.assertEqual(
            result,
            {
                "z": ["가", "나"],
                "b": ["가", "나"],
                "a": [],
                "c": ["가", "나"],
                "d": ["z", "가"],
            },
        )
        self.assertEqual(list(result), sorted(result))
        self.assertNotIn("사과", repr(search))
        write(
            self.config,
            dict(field="title", rewrite={"other": "사과", "사과": "other"}, limit=1),
        )
        self.assertEqual(
            Search.load(self.pr).run(),
            {"z": ["z"], "b": [], "a": [], "c": ["가"], "d": ["z"]},
        )
        # Explicit empty rows survive generation and comparison.
        self.regenerate()
        other = self.root / "same"
        shutil.copytree(self.pr, other)
        for folder in (self.pr, other):
            shutil.copyfile(self.candidate, folder / "baseline.jsonl")
            (folder / "known.jsonl").write_bytes(b"")
            write(folder / "critical.jsonl", dict(qid="a"))
        self.assertEqual(check_gate(other, self.pr, replay="sqlite").status, "PASS")
        write(
            self.candidate,
            dict(qid="z", ids=["z"]),
            dict(qid="c", ids=["가"]),
            dict(qid="d", ids=["z"]),
        )
        with self.assertRaises(GateError):
            check_gate(other, self.pr, replay="sqlite")

    def test_recipe_validation(self):
        valid = dict(field="title", limit=1, rewrite={})
        for change in (
            dict(limit=True),
            dict(limit=1.0),
            dict(limit=0),
            dict(limit=51),
            dict(field=["all"]),
            dict(field="title OR private-marker"),
            dict(extra="private-marker"),
            dict(rewrite=["word"]),
            dict(rewrite={"A": "ok"}),
            dict(rewrite={"ok": "two words"}),
            dict(rewrite={"ok": None}),
            dict(rewrite={"ok": "*"}),
            dict(rewrite={"ok": "x" * 129}),
            dict(rewrite={str(i): "a" for i in range(65)}),
        ):
            write(self.config, {**valid, **change})
            with self.assertRaisesRegex(GateError, "retrieval.json"):
                self.gate()
        self.config.write_bytes(
            b'{"field":"body","rewrite":{},"field":"title","limit":1}'
        )
        with self.assertRaises(GateError):
            self.gate()

    def test_bad_documents_and_queries(self):
        path = self.pr / "corpus.jsonl"
        original = path.read_bytes()
        for row in (
            b"",
            b"null",
            b"\n",
            b"\xff",
            original + original,
            b'{"sid":"ok","title":"a","body":"\\ud800"}',
            b'{"sid":"ok","title":"a","body":"\\u0000"}',
            b'{"sid":" a","title":"ok","body":""}',
            b'{"sid":"ok","title":" ","body":""}',
            b'{"sid":"ok","title":"ok","body":true}',
            b'{"sid":"ok","title":"ok","body":"","extra":3}',
        ):
            path.write_bytes(row)
            with self.assertRaisesRegex(GateError, "corpus.jsonl"):
                self.gate()
        path.write_bytes(original)
        path = self.pr / "queries.jsonl"
        for q, t in (
            ("", "a"),
            ("a" * 129, "a"),
            ("a", "!"),
            ("a", "x" * 129),
            ("a", "x " * 17),
            ("a", 3),
        ):
            write(path, dict(qid=q, text=t))
            with self.assertRaisesRegex(GateError, "queries.jsonl"):
                self.gate()
        write(path, *[dict(qid="a", text="x")] * 2)
        with self.assertRaises(GateError):
            self.gate()

    def test_limits_and_links(self):
        for name, key, size, values in (
            ("corpus.jsonl", "sid", 2000, dict(title="t", body="")),
            ("queries.jsonl", "qid", 256, dict(text="x " * 16)),
        ):
            path = self.pr / name
            original = path.read_bytes()
            rows = [dict(values, **{key: str(i)}) for i in range(size + 1)]
            write(path, *rows[:-1])
            Search.load(self.pr)
            write(path, *rows)
            with self.assertRaises(ReplayError):
                Search.load(self.pr)
            path.write_bytes(original)
        for name, size in (
            ("queries.jsonl", MAX_BYTES),
            ("candidate.jsonl", 16 * 1024 * 1024),
        ):
            path = self.pr / name
            original = path.read_bytes()
            with path.open("ab") as fout:
                fout.truncate(size + 1)
            with self.assertRaises(GateError):
                self.gate()
            path.write_bytes(original)
        for name in ("corpus.jsonl", "queries.jsonl", "retrieval.json"):
            path = self.pr / name
            original = path.read_bytes()
            path.unlink()
            with self.assertRaises(GateError):
                self.gate()
            path.symlink_to(self.base / name)
            with self.assertRaises(GateError):
                self.gate()
            path.unlink()
            path.write_bytes(original)
