"""Repeat a fictional retrieval comparison without editing the original grades."""

import json
import os
import stat
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from groundtruth import AuditError, audit, snapshot
from groundtruth.audit_cli import _demo
from groundtruth.audit_session import _locked, run


@unittest.skipUnless(os.name == "posix", "Local sessions use POSIX permissions")
class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "private-review"
        self.progress = self.folder / "progress.json"
        self.target = self.root / "private-history.json"
        self.data = _demo("stale")

    def play(self, keys, **kwargs):
        keys = iter(keys)
        return run(
            self.data, "round", self.folder, None, lambda *_: next(keys), **kwargs
        )

    def cli(self, *args, env=None):
        local = {
            k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS")
        }
        result = subprocess.run(
            [sys.executable, "-B", "-m", "groundtruth", "audit", *args],
            input="",
            text=True,
            capture_output=True,
            env=dict(local, **(env or {})),
        )
        for private in (
            "private-review",
            "private-history",
            "utility bill",
            "hold-v2",
            "direct-v1",
            "Traceback",
            "proof",
            str(self.root),
        ):
            self.assertNotIn(private, result.stdout + result.stderr)
        return result

    def save(self, *extra, **kwargs):
        return self.cli(
            "--demo",
            "--session",
            self.folder,
            "--save-snapshot",
            self.target,
            *extra,
            **kwargs,
        )

    def test_correction_survives_a_new_ranking_without_editing_progress(self):
        first = self.play("0")
        self.assertEqual(first.result.status, "PASS")
        self.play("2", recheck="sensitive", resolve=lambda *_: "y")
        last = self.play("2")
        before = self.progress.read_bytes()
        saved = self.save("--format", "json", "--sensitivity")
        self.assertEqual(saved.returncode, 1, saved.stderr)
        counts = json.loads(saved.stdout)["session"]
        self.assertEqual((counts["snapshot_pairs"], counts["corrected"]), (9, 1))
        self.assertEqual(self.progress.read_bytes(), before)
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        self.assertEqual(self.target.read_bytes(), _demo("reviewed")["history"])
        self.assertEqual(self.play("").events, last.events)
        rows = [json.loads(x) for x in self.data["candidate"].read_text().splitlines()]
        rows[0]["passages"][:2] = reversed(rows[0]["passages"][:2])
        changed = dict(self.data, candidate=rows)
        self.assertEqual(audit(**changed).status, "REVIEW")
        result = audit(**dict(changed, history=self.target))
        self.assertEqual(result.to_dict()["audit"]["reused"], 9)
        self.assertEqual(
            (result.status, result.decision.delta_hits), ("FAIL", (-1, -1))
        )

    def test_incomplete_and_early_decisions_keep_unknown_pairs_unknown(self):
        self.play("2?")
        partial = self.save()
        self.assertEqual(partial.returncode, 3, partial.stderr)
        self.assertIn("8", partial.stdout)
        old = self.target.read_bytes()
        self.assertEqual(audit(**dict(self.data, history=old)).status, "REVIEW")
        self.play("2")
        self.assertEqual(self.target.read_bytes(), old)
        self.folder = self.root / "another"
        self.target = self.root / "early.json"
        self.play("0")
        self.play("2q", recheck="sensitive", resolve=lambda *_: "n")
        early = self.save("--format", "json")
        self.assertEqual(early.returncode, 0, early.stderr)
        self.assertEqual(json.loads(early.stdout)["session"]["snapshot_pairs"], 8)
        current = audit(**dict(self.data, history=self.target))
        self.assertEqual(current.status, "PASS")
        self.assertEqual(current.to_dict()["audit"]["unresolved"], 1)

    def test_both_lists_and_arbitrary_question_order(self):
        rows = [json.loads(x) for x in self.data["baseline"].read_text().splitlines()]
        a = [dict(r, passages=r["passages"][:2]) for r in rows]
        b = [dict(r, passages=r["passages"][1:]) for r in reversed(rows)]
        self.data = dict(_demo("reviewed"), baseline=iter(a), candidate=iter(b))
        self.play("")
        self.data.update(baseline=iter(a), candidate=iter(b))
        result = run(self.data, "round", self.folder, None, save_snapshot=self.target)
        self.assertEqual(
            self.target.read_bytes(), snapshot(rows, result.grades, policy="direct-v1")
        )
        self.assertEqual(self.target.read_bytes(), _demo("reviewed")["history"])

    def test_refuse_ambiguous_or_nonlocal_writes(self):
        self.assertEqual(self.save().returncode, 2)
        self.assertFalse(self.folder.exists())
        self.play("2?")
        original = self.progress.read_bytes()
        for extra in (
            ("--interactive",),
            ("--format", "markdown"),
            ("--budget", "0"),
            ("--recheck",),
            ("--export", self.root / "export"),
            ("--save-snapshot", self.target),
        ):
            with self.subTest(extra=extra):
                result = self.save(*extra)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
        for name in ("CI", "GITHUB_ACTIONS"):
            self.assertEqual(self.save(env={name: "true"}).returncode, 2)
        self.assertEqual(
            self.cli("--demo", "--save-snapshot", self.target).returncode, 2
        )
        self.assertEqual(self.progress.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [self.folder])

    def test_existing_names_links_and_missing_parent(self):
        self.play("2?")
        original = self.progress.read_bytes()
        self.target.write_bytes(b"existing")
        self.assertEqual(self.save().returncode, 2)
        self.assertEqual(self.target.read_bytes(), b"existing")
        self.target.unlink()
        self.target.symlink_to(self.root / "absent")
        self.assertEqual(self.save().returncode, 2)
        self.assertTrue(self.target.is_symlink())
        self.assertFalse(self.target.exists())
        self.target.unlink()
        for target in (self.folder, self.progress, self.root / "absent" / "file"):
            self.target = target
            self.assertEqual(self.save().returncode, 2)
        self.assertEqual(self.progress.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [self.folder])

    def test_lock_damage_and_permissions_block_publication(self):
        self.play("2?")
        raw = self.progress.read_bytes()
        with _locked(self.folder, False):
            self.assertEqual(self.save().returncode, 2)
        self.progress.chmod(0o644)
        self.assertEqual(self.save().returncode, 2)
        self.progress.chmod(0o600)
        self.progress.write_bytes(raw[:-3])
        self.assertEqual(self.save().returncode, 2)
        self.assertFalse(self.target.exists())
        self.assertEqual(self.progress.read_bytes(), raw[:-3])

    def test_interruption_and_name_race_never_publish_partial_data(self):
        self.play("2?")
        original = self.progress.read_bytes()

        def publish():
            return run(self.data, "round", self.folder, None, save_snapshot=self.target)

        for action, error in (("os.fsync", OSError), ("os.link", KeyboardInterrupt)):
            with patch(action, side_effect=error), self.assertRaises(error):
                publish()
            self.assertEqual(list(self.root.iterdir()), [self.folder])
        link = os.link

        def race(temp, target):
            with self.assertRaises(AuditError), _locked(self.folder, False):
                self.fail("Snapshot published without the session lock")
            self.target.write_bytes(b"another writer")
            link(temp, target)

        with patch("os.link", side_effect=race), self.assertRaises(AuditError):
            publish()
        self.assertEqual(self.target.read_bytes(), b"another writer")
        self.assertEqual(self.progress.read_bytes(), original)

    def test_reject_changed_source_but_revalidate_a_new_comparison(self):
        self.play("22")
        self.assertEqual(self.save().returncode, 1)
        old = self.target.read_bytes()
        for field, count in (
            ("question", 3),
            ("query", 3),
            ("text", 1),
            ("boundary", 1),
            ("policy", 9),
        ):
            data = dict(self.data)
            if field == "policy":
                data["policy"] += "-changed"
            else:
                for side in ("baseline", "candidate"):
                    rows = [json.loads(x) for x in data[side].read_text().splitlines()]
                    item = (
                        rows[0]
                        if field in ("question", "query")
                        else next(p for p in rows[0]["passages"] if p["sid"] == "proof")
                    )
                    item[field] += " "
                    data[side] = rows
            dest = self.root / field
            with self.subTest(field=field):
                with self.assertRaises(AuditError):
                    run(data, "round", self.folder, None, save_snapshot=dest)
                self.assertFalse(dest.exists())
                checked = audit(**dict(data, history=old))
                self.assertEqual(
                    checked.to_dict()["audit"]["reasons"], {field + "_changed": count}
                )
        self.assertEqual(self.target.read_bytes(), old)
        self.assertEqual(
            audit(**dict(self.data, history=old, k=1, min_rel=1)).to_dict()["audit"][
                "reused"
            ],
            6,
        )

    def test_do_not_copy_legacy_or_out_of_scope_grades(self):
        before = self.data["baseline"]
        for name, known in (("no-evidence", 0), ("legacy", 0), ("reviewed", 6)):
            data = dict(_demo("reviewed"), k=1)
            if name != "reviewed":
                del data["history"]
            if name == "legacy":
                data["legacy_qrels"] = {"card": {"proof": 2}}
            folder = self.root / name
            run(data, "round", folder, 0, lambda *_: self.fail())
            target = self.root / (name + ".json")
            run(data, "round", folder, None, save_snapshot=target)
            result = audit(**dict(self.data, history=target))
            self.assertEqual(result.to_dict()["audit"]["reused"], known)
            self.assertEqual(result.out_of_scope, 0)
            if not known:
                self.assertEqual(
                    target.read_bytes(), snapshot(before, {}, policy="direct-v1")
                )

    def test_recheck_a_reused_grade_and_discard_abandoned_edits(self):
        self.data = _demo("reviewed")
        original = self.data["history"]
        current = self.play("")
        pair = current.next_recheck("all", 1)
        qid, sid = pair
        grades = deepcopy(current.grades)
        updated = 0 if grades[qid][sid] == 2 else 2
        for key in ("?", "q", "y"):
            self.play(str(updated) + "q", recheck="all", resolve=lambda *_: key)
            dest = self.root / ("snapshot" + str(ord(key)))
            run(self.data, "round", self.folder, None, save_snapshot=dest)
            if key == "y":
                grades[qid][sid] = updated
                self.assertNotEqual(dest.read_bytes(), original)
            self.assertEqual(
                dest.read_bytes(),
                snapshot(self.data["baseline"], grades, policy="direct-v1"),
            )
            self.assertEqual(self.data["history"], original)

    def test_two_comparisons_from_copied_example(self):
        sample = self.root / "copy"
        self.assertEqual(self.cli("--init-example", sample).returncode, 0)
        self.play("22")
        self.assertEqual(self.save().returncode, 1)
        report = self.cli(
            "--baseline",
            sample / "before.jsonl",
            "--candidate",
            sample / "reranked.jsonl",
            "--history",
            self.target,
            "--k",
            "2",
            "--policy",
            "direct-v1",
            "--min-rel",
            "2",
            "--format",
            "json",
        )
        self.assertEqual(report.returncode, 0, report.stderr)
        data = json.loads(report.stdout)
        self.assertEqual(data["audit"]["reused"], 9)
        self.assertEqual(data["audit"]["unresolved"], 0)
        self.assertEqual(data["delta_hits"], [0, 0])
        self.assertEqual(data["request_count"], 0)
