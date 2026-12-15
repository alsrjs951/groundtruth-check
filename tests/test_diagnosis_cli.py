"""Aggregate and explicitly local diagnosis paths. Only fictional data."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from groundtruth.gate_cli import _init, gate_main
from groundtruth.sqlite_cli import _example


ROOT = Path(__file__).resolve().parents[1]


class DiagnosisCLITests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "marker-local"
        _init(self.root)
        self.base, self.pr = self.root / "base", self.root / "proposal"
        self.out = self.root / "marker-report.json"
        self.gate = ("gate", "--base", self.base, "--proposal", self.pr)
        self.check = (
            "check",
            "--baseline",
            self.base / "baseline.jsonl",
            "--candidate",
            self.pr / "candidate.jsonl",
            "--qrels",
            self.base / "known.jsonl",
            "--protect-queries",
            self.base / "critical.jsonl",
            "--min-rel",
            "2",
            "--k",
            "2",
        )

    def run_cli(self, *args, code, env=None):
        local = {
            k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS")
        }
        task = subprocess.run(
            [sys.executable, "-B", "-m", "groundtruth", *map(str, args)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            env={**local, **(env or {})},
        )
        self.assertEqual(task.returncode, code, task.stdout + task.stderr)
        for token in (
            "marker-",
            "pickup",
            "hold-v2",
            "renew-limit",
            "Traceback",
            "schedule",
            "new-guide",
        ):
            self.assertNotIn(token, task.stdout + task.stderr)
        return task.stdout

    def test_demo_rechecks_a_real_ordering_under_all_three_tails(self):
        body = self.run_cli("demo", "rerank", "--format", "json", code=0)
        rows = json.loads(body)["cases"]
        self.assertEqual([r["before"] for r in rows], ["FAIL"] * 3)
        self.assertEqual([r["after"] for r in rows], ["PASS", "FAIL", "REVIEW"])
        self.assertEqual([r["possible_depth"] for r in rows], [3, None, 3])
        self.assertEqual([r["guaranteed_depth"] for r in rows], [3, None, None])
        self.assertIn("TRY_RERANK", self.run_cli("demo", "rerank", code=0))
        self.assertIn(
            "| EXPAND_POOL | FAIL |",
            self.run_cli("demo", "rerank", "--format=markdown", code=0),
        )
        self.run_cli("demo", "rerank", "--format=marker-bad", code=2)
        self.run_cli("demo", "rerank", "--format", "json", "--format=text", code=2)

    def test_all_statuses_match_without_the_extra_object(self):
        for source, code in (("lost", 1), ("unknown", 3), ("fixed", 0)):
            shutil.copyfile(
                self.root / (source + ".jsonl"), self.pr / "candidate.jsonl"
            )
            for command in (self.check, self.gate):
                old = self.run_cli(*command, "--format", "json", code=code)
                new = self.run_cli(*command, "--diagnose", "--format=json", code=code)
                result = json.loads(new)
                comparison = result.get("base", result)
                data = comparison.pop("diagnosis")
                self.assertEqual(data["version"], 1)
                self.assertEqual(data["guaranteed_depth"], 2 if code == 0 else 3)
                self.assertEqual(data["possible_depth"], 3 if code == 1 else 2)
                self.assertEqual(json.loads(old), result)

    def test_only_explicit_private_file_includes_query_ids(self):
        for command in (self.check, self.gate):
            body = self.run_cli(
                *command,
                "--diagnose",
                "--format",
                "json",
                "--details",
                self.out,
                code=1,
            )
            summary = json.loads(body)
            detail = json.loads(self.out.read_bytes())
            self.assertEqual(detail["version"], 1)
            self.assertEqual(
                detail["scope"], "check" if command == self.check else "base"
            )
            self.assertEqual(detail["status"], "FAIL")
            self.assertEqual(detail["comparison"], summary.get("base", summary))
            self.assertEqual(
                [q["qid"] for q in detail["queries"]], ["card", "pickup", "renew"]
            )
            q = detail["queries"][1]
            self.assertTrue(q["protected"])
            self.assertEqual((q["baseline_hit_rank"], q["candidate_hit_rank"]), (1, 3))
            self.assertEqual(q["delta_hits"], [-1, -1])
            self.assertEqual(q["action"], "TRY_RERANK")
            self.assertNotIn(b"hold-v2", self.out.read_bytes())
            if os.name == "posix":
                self.assertEqual(self.out.stat().st_mode & 0o077, 0)
            self.out.unlink()

    def test_changed_protection_and_new_query_do_not_use_proposed_rules(self):
        shutil.copyfile(self.root / "replacement.jsonl", self.pr / "critical.jsonl")
        self.run_cli(*self.gate, "--diagnose", "--details", self.out, code=1)
        data = json.loads(self.out.read_bytes())
        self.assertEqual(data["changes"], ["protection"])
        self.assertTrue(data["queries"][1]["protected"])
        self.out.unlink()
        for name in ("baseline.jsonl", "candidate.jsonl"):
            with (self.pr / name).open("a") as f:
                f.write('{"qid":"marker-extra","ids":[]}\n')
        self.run_cli(*self.gate, "--diagnose", "--details", self.out, code=3)
        data = json.loads(self.out.read_bytes())
        self.assertEqual(data["status"], "REVIEW")
        self.assertIsNone(data["comparison"])
        self.assertEqual(data["queries"], [])

    def test_outputs_for_people_and_non_sensitive_ci(self):
        for cmd, message in (
            (self.check, "가능 깊이 3"),
            (self.gate, "some completion 3"),
        ):
            self.assertIn(message, self.run_cli(*cmd, "--diagnose", code=1))
            text = self.run_cli(
                *cmd, "--diagnose", "--format", "markdown", code=1, env={"CI": "true"}
            )
            self.assertIn("| 3 | 3 | 3 | 1 | 0 |", text)
            self.assertIn("decision", text)
        self.assertFalse(self.out.exists())

    def test_private_exports_rejected_in_ci_and_markdown(self):
        for cmd in (self.check, self.gate):
            for flags, env in [
                ([], {"CI": ""}),
                ([], {"GITHUB_ACTIONS": "true"}),
                (["--format", "markdown"], {}),
            ]:
                self.run_cli(
                    *cmd, "--diagnose", "--details", self.out, *flags, env=env, code=2
                )
                self.assertFalse(self.out.exists())
            self.run_cli(*cmd, "--details", self.out, code=2)
            self.assertFalse(self.out.exists())

    def test_unsafe_and_repeated_options_return_static_errors(self):
        for cmd in (self.check, self.gate):
            for options in [
                ("--diagnose",),
                ("--details", self.out, "--details=marker-x.json"),
                ("--details=marker-wrong.txt",),
                (
                    "--details",
                    self.out,
                    "--marker-unknown",
                ),
            ]:
                raw = self.run_cli(
                    *cmd, "--diagnose", "--format=json", *options, code=2
                )
                self.assertEqual(json.loads(raw)["status"], "ERROR")
                self.assertFalse(self.out.exists())
        for opts in [
            ("--requests", self.out),
            ("--k", "1"),
            ("--strategy", "marker-bad"),
        ]:
            self.run_cli(*self.check, "--diagnose", *opts, code=2)
        self.run_cli("check", "--cases", "marker-bad", "--diagnose", code=2)
        self.assertFalse(self.out.exists())

    def test_invalid_tail_and_untrusted_ids_do_not_reach_logs(self):
        a, b, labels = [self.root / (s + ".jsonl") for s in ("a", "b", "labels")]
        q = "marker-한글 ::warning:: <tag> $(echo example)"
        a.write_text(json.dumps({"qid": q, "ids": ["a"]}) + "\n")
        labels.write_text(json.dumps({"qid": q, "sid": "a", "label": 1}) + "\n")
        command = (
            "check",
            "--baseline",
            a,
            "--candidate",
            b,
            "--qrels",
            labels,
            "--k",
            "1",
            "--diagnose",
            "--format=json",
            "--details",
            self.out,
        )
        b.write_text(json.dumps({"qid": q, "ids": ["x", "x"]}) + "\n")
        self.assertEqual(json.loads(self.run_cli(*command, code=2))["status"], "ERROR")
        self.assertFalse(self.out.exists())
        b.write_text(json.dumps({"qid": q, "ids": ["x", "a"]}) + "\n")
        self.run_cli(*command, code=3)
        self.assertEqual(json.loads(self.out.read_bytes())["queries"][0]["qid"], q)

    def test_no_replacement_even_for_links_and_existing_policy(self):
        self.out.write_text("untouched")
        policy = self.base / "policy.json"
        old = policy.read_bytes()
        for cmd in (self.check, self.gate):
            for target in (self.out, policy):
                self.run_cli(*cmd, "--diagnose", "--details", target, code=2)
        self.assertEqual(self.out.read_text(), "untouched")
        self.assertEqual(policy.read_bytes(), old)
        if os.name == "posix":
            link = self.root / "marker-link.json"
            target = self.root / "marker-new.json"
            link.symlink_to(target)
            parent = self.root / "marker-link"
            parent.symlink_to(self.base, target_is_directory=True)
            for filename in (link, parent / "marker-new.json"):
                self.run_cli(*self.gate, "--diagnose", "--details", filename, code=2)
            self.assertTrue(link.is_symlink())
            self.assertFalse(target.exists())
            self.assertFalse((self.base / target.name).exists())

    def test_partial_write_or_link_failure_leaves_no_report(self):
        old = set(self.root.iterdir())
        for name in ("json.dump", "os.link"):
            stream = StringIO()
            args = [*map(str, self.gate[1:]), "--diagnose", "--details", str(self.out)]
            with (
                patch.dict(os.environ, {}, clear=True),
                patch(
                    "groundtruth.diagnosis_cli." + name,
                    side_effect=OSError("marker-write"),
                ) as operation,
                redirect_stdout(stream),
            ):
                self.assertEqual(gate_main(args), 2)
            operation.assert_called_once()
            self.assertEqual(set(self.root.iterdir()), old)
            self.assertNotIn("marker-", stream.getvalue())
            self.assertNotIn("FAIL", stream.getvalue())

    def test_sqlite_replay_checks_freshness_before_saving_details(self):
        root = self.root / "sqlite"
        _example(root)
        args = (
            "gate",
            "--base",
            root / "base",
            "--proposal",
            root / "proposal",
            "--replay",
            "sqlite",
            "--diagnose",
            "--details",
            self.out,
            "--format",
            "json",
        )
        self.run_cli(*args, code=1)
        self.assertEqual(json.loads(self.out.read_bytes())["status"], "FAIL")
        self.out.unlink()
        shutil.copyfile(root / "repair.json", root / "proposal" / "retrieval.json")
        failed = json.loads(self.run_cli(*args, code=2))
        self.assertEqual(failed["status"], "ERROR")
        self.assertFalse(self.out.exists())

    def test_gate_can_lock_the_base_candidate_before_evaluating_a_repair(self):
        shutil.copyfile(self.root / "lost.jsonl", self.base / "candidate.jsonl")
        shutil.copyfile(self.root / "fixed.jsonl", self.pr / "candidate.jsonl")
        command = (*self.gate, "--format=json", "--rerank-window")
        for bad in ("1", "2", "0", "marker-invalid"):
            invalid = json.loads(self.run_cli(*command, bad, code=2))
            self.assertEqual(invalid["status"], "ERROR")
        good = json.loads(self.run_cli(*command, "3", code=0))
        self.assertEqual(good["rerank"]["before"]["status"], "FAIL")
        self.assertEqual(good["rerank"]["window_action"], "NONE")
        self.assertEqual(good["rerank"]["changed_queries"], 1)
        self.assertEqual(good["base"]["status"], "PASS")
        self.assertEqual(good["base"]["diagnosis"]["guaranteed_depth"], 2)
        self.assertEqual(good["rerank"]["before"]["diagnosis"]["guaranteed_depth"], 3)
        shutil.copyfile(self.root / "replacement.jsonl", self.pr / "critical.jsonl")
        changed = json.loads(self.run_cli(*command, "3", code=3))
        self.assertEqual(changed["status"], "REVIEW")
        self.assertEqual(changed["rerank"]["window_action"], "NONE")
        shutil.copyfile(self.root / "lost.jsonl", self.pr / "candidate.jsonl")
        blocked = json.loads(self.run_cli(*command, "2", code=1))
        self.assertEqual(blocked["rerank"]["window_action"], "EXPAND_WINDOW")
        self.assertEqual(blocked["base"]["diagnosis"]["action"], "TRY_RERANK")
        for style in ("text", "markdown"):
            summary = self.run_cli(
                *self.gate, "--format", style, "--rerank-window", "2", code=1
            )
            self.assertIn("EXPAND_WINDOW", summary)
        shutil.copyfile(self.root / "fixed.jsonl", self.pr / "candidate.jsonl")
        self.run_cli(*command, "3", "--replay", "sqlite", code=2)
        (self.base / "candidate.jsonl").unlink()
        self.run_cli(*command, "3", code=2)
        self.run_cli(*self.gate, code=3)
