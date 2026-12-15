"""Exercise the source-only RAG adapter with two fictional queries."""

import contextlib
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from examples.gate.from_rag import export, main
from groundtruth import check_gate


class GateAdapterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rag = Path("examples/rag")
        self.source = self.rag / "two-queries.json"

    def test_two_questions_gate(self):
        old, new = self.root / "base", self.root / "proposal"
        old.mkdir()
        self.assertEqual(export(self.source, "before", old / "baseline.jsonl"), 2)
        shutil.copyfile(self.rag / "grades.jsonl", old / "known.jsonl")
        shutil.copyfile(self.rag / "critical.jsonl", old / "critical.jsonl")
        (old / "policy.json").write_text('{"k":1,"min_rel":2}')
        shutil.copytree(old, new)
        export(self.source, "after", new / "candidate.jsonl")
        rows = (new / "candidate.jsonl").read_text().splitlines()
        self.assertEqual(
            json.loads(rows[0]), {"qid": "laptop", "ids": ["art", "loans"]}
        )
        gate = check_gate(old, new)
        self.assertEqual((gate.changes, gate.status), ((), "FAIL"))
        self.assertEqual(gate.base.protection.confirmed_losses, 1)
        self.assertEqual(gate.base.delta_hits, (0, 0))

    def test_never_replace_existing_file_or_show_paths(self):
        target = self.root / "personal-marker"
        target.write_text("existing")
        stream = io.StringIO()
        with contextlib.redirect_stderr(stream), contextlib.redirect_stdout(stream):
            for side in ("before", "after", "unknown"):
                self.assertEqual(main([str(self.source), side, str(target)]), 2)
        self.assertNotIn("personal-marker", stream.getvalue())
        self.assertEqual(target.read_text(), "existing")

    def test_check_both_runs_before_writing(self):
        target = self.root / "new"
        rows = json.loads(self.source.read_bytes())
        rows[0]["after"][1]["text"] = "Changed under an existing ID"
        for raw in (json.dumps(rows), '[{"k":1,"k":2}]'):
            bad = self.root / "bad"
            bad.write_text(raw)
            with self.assertRaises(ValueError):
                export(bad, "before", target)
            self.assertFalse(target.exists())
