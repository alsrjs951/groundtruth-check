"""Exercise the documented files, aggregate summaries and two policy decisions."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/gate"


def cli(*args):
    return subprocess.run(
        [sys.executable, "-B", "-m", "groundtruth", "gate", *map(str, args)],
        capture_output=True,
        text=True,
        timeout=10,
    )


class GateTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = shutil.copytree(EXAMPLE / "eval", self.root / "private-base")
        self.pr = shutil.copytree(self.base, self.root / "private-proposal")
        self.args = ("--base", self.base, "--proposal", self.pr)

    def swap(self, name, target="candidate"):
        shutil.copyfile(EXAMPLE / (name + ".jsonl"), self.pr / (target + ".jsonl"))

    def check(self, status, base, proposed, changes=()):
        from groundtruth import check_gate

        result = check_gate(self.base, self.pr)
        self.assertEqual(result.status, status)
        self.assertEqual(result.exit_code, {"PASS": 0, "FAIL": 1, "REVIEW": 3}[status])
        self.assertEqual(set(result.changes), set(changes))
        data = result.to_dict()
        self.assertEqual(
            (data["base"]["status"], data["proposed"]["status"]), (base, proposed)
        )
        self.assertEqual(data["status"], status)
        self.assertEqual(data["changes"], list(result.changes))
        self.no_input(json.dumps(data) + repr(result))
        return result

    def no_input(self, raw):
        for marker in (
            "pickup",
            "renew-limit",
            "hold-v2",
            "new-guide",
            "private-base",
            "private-proposal",
            "private-token",
            "Traceback",
            str(self.root),
        ):
            self.assertNotIn(marker, raw)

    def test_loss_and_repair(self):
        self.check("PASS", "PASS", "PASS")
        self.swap("lost")
        self.check("FAIL", "FAIL", "FAIL")
        self.swap("fixed")
        self.check("PASS", "PASS", "PASS")
        (self.base / "candidate.jsonl").unlink()
        self.check("PASS", "PASS", "PASS")

    def test_a_new_selection_cannot_erase_a_loss(self):
        self.swap("lost")
        self.swap("replacement", "critical")
        got = self.check("FAIL", "FAIL", "PASS", ["protection"])
        self.assertEqual(got.base.protection.confirmed_losses, 1)
        self.assertEqual(got.proposed.protection.confirmed_losses, 0)
        self.swap("fixed")
        self.check("REVIEW", "PASS", "PASS", ["protection"])

    def test_proposed_loss_is_visible_even_when_base_passes(self):
        self.swap("lost")
        shutil.copyfile(EXAMPLE / "replacement.jsonl", self.base / "critical.jsonl")
        self.check("REVIEW", "PASS", "FAIL", ["protection"])

    def test_ranking_and_label_changes(self):
        self.swap("lost")
        self.swap("lost", "baseline")
        self.check("FAIL", "FAIL", "PASS", ["baseline"])
        shutil.copyfile(self.base / "baseline.jsonl", self.pr / "baseline.jsonl")
        f = self.pr / "known.jsonl"
        f.write_text(
            f.read_text().replace('"hold-v2","label":2', '"hold-v2","label":0')
        )
        self.check("FAIL", "FAIL", "PASS", ["grades"])
        with f.open("a") as out:
            print('{"qid":"pickup","sid":"private-token","label":-1}', file=out)
        self.swap("fixed")
        self.check("REVIEW", "PASS", "PASS", ["grades"])

    def test_rule_changes_and_incomplete_evidence(self):
        self.swap("lost")
        (self.pr / "policy.json").write_text('{"k":3,"min_rel":1}')
        self.check("FAIL", "FAIL", "PASS", ["k", "min_rel"])
        shutil.copyfile(self.base / "policy.json", self.pr / "policy.json")
        self.swap("unknown")
        self.check("REVIEW", "REVIEW", "REVIEW")
        with (self.pr / "known.jsonl").open("a") as f:
            print('{"qid":"pickup","sid":"new-guide","label":2}', file=f)
        self.check("REVIEW", "REVIEW", "PASS", ["grades"])

    def test_question_removal_and_addition_do_not_shrink_the_comparison(self):
        for name in ("candidate", "baseline", "known"):
            f = self.pr / (name + ".jsonl")
            f.write_text(
                "".join(
                    row for row in f.read_text().splitlines(True) if '"card"' not in row
                )
            )
        self.check("REVIEW", "NOT_COMPARABLE", "PASS", ["queries", "grades"])
        for name in ("candidate", "baseline"):
            with (self.pr / (name + ".jsonl")).open("a") as f:
                print('{"qid":"extra","ids":[]}', file=f)
        self.check("REVIEW", "NOT_COMPARABLE", "PASS", ["queries", "grades"])

    def test_row_order_object_order_and_whitespace(self):
        for folder in (self.pr, self.base):
            (folder / "critical.jsonl").write_text('{"qid":"card"}\n{"qid":"pickup"}\n')
        for f in self.pr.iterdir():
            rows = [
                json.dumps(dict(reversed(list(json.loads(line).items()))))
                for line in f.read_text().splitlines()
            ]
            f.write_text(" \r\n".join(reversed(rows)) + "\n")
        self.check("PASS", "PASS", "PASS")
        path = self.pr / "baseline.jsonl"
        path.write_text(path.read_text().replace('"fees"', '"other"'))
        self.check("REVIEW", "PASS", "PASS", ["baseline"])

    def test_no_judgments_and_empty_results(self):
        for folder in (self.base, self.pr):
            (folder / "known.jsonl").write_text("")
        self.check("PASS", "PASS", "PASS")
        path = self.pr / "candidate.jsonl"
        path.write_text(
            "".join(
                json.dumps(dict(qid=q, ids=[])) + "\n"
                for q in ("card", "pickup", "renew")
            )
        )
        self.check("REVIEW", "REVIEW", "REVIEW")

    def test_invalid_input_is_an_error_even_if_other_policy_can_pass(self):
        from groundtruth import GateError, check_gate

        for home in (self.base, self.pr):
            for name, raw in (
                ("policy.json", b'{"k":1,"k":2,"min_rel":2}'),
                ("policy.json", b'{"k":true,"min_rel":2}'),
                ("policy.json", b'{"k":0,"min_rel":1}'),
                ("policy.json", b'{"k":2,"min_rel":1.5}'),
                ("policy.json", b'{"k":2,"min_rel":1,"other":"private-token"}'),
                ("policy.json", b"[]"),
                ("baseline.jsonl", b'{"qid":"pickup","ids":["x","x"]}'),
                ("known.jsonl", b'{"qid":"pickup","sid":"s","label":true}'),
                ("known.jsonl", b'{"qid":"missing","sid":"s","label":2}'),
                (
                    "known.jsonl",
                    b'{"qid":"pickup","sid":"private-token","label":1}\n' * 2,
                ),
                ("critical.jsonl", b'{"qid":"pickup"}\n' * 2),
                ("critical.jsonl", b""),
                ("critical.jsonl", b'{"qid":"private-token"}'),
                ("critical.jsonl", b"\xff"),
            ):
                with self.subTest(folder=home.name, file=name, raw=raw):
                    f = home / name
                    original = f.read_bytes()
                    f.write_bytes(raw)
                    with self.assertRaises(GateError) as err:
                        check_gate(self.base, self.pr)
                    self.no_input(str(err.exception))
                    f.write_bytes(original)
        with self.assertRaises(GateError):
            check_gate(self.base, self.base)
        (self.pr / "candidate.jsonl").write_text('{"qid":"pickup","ids":[]}')
        with self.assertRaises(GateError):
            check_gate(self.base, self.pr)

    def test_files_must_exist_and_be_regular(self):
        from groundtruth import GateError, check_gate

        for folder in (self.base, self.pr):
            for f in list(folder.iterdir()):
                if folder == self.base and f.name == "candidate.jsonl":
                    continue
                saved = f.rename(self.root / "old")
                with self.assertRaises(GateError):
                    check_gate(self.base, self.pr)
                if sys.platform != "win32":
                    f.symlink_to(saved)
                    with self.assertRaises(GateError):
                        check_gate(self.base, self.pr)
                    f.unlink()
                saved.rename(f)
        for folder in (self.base, self.pr):
            (folder / "critical.jsonl").unlink()
        with self.assertRaises(GateError):
            check_gate(self.base, self.pr)

    def test_all_cli_codes_and_safe_output(self):
        for sample, expected, code in [
            ("fixed", "PASS", 0),
            ("lost", "FAIL", 1),
            ("unknown", "REVIEW", 3),
            (None, "ERROR", 2),
        ]:
            if sample:
                self.swap(sample)
            else:
                (self.pr / "policy.json").write_text("::error::private-token")
            for fmt in ("text", "json", "markdown"):
                with self.subTest(sample=sample, fmt=fmt):
                    got = cli(*self.args, "--format", fmt)
                    self.assertEqual(got.returncode, code, got.stderr)
                    self.assertFalse(got.stderr)
                    self.no_input(got.stdout)
                    if fmt == "json":
                        self.assertEqual(json.loads(got.stdout)["status"], expected)
                    else:
                        self.assertIn(expected, got.stdout)
        for flags in (
            ("--base", "private-token"),
            ("--proposal", "private-token"),
            ("--private-token",),
            ("--format", "private-token"),
            ("--init-example", "private-token"),
        ):
            got = cli(*self.args, *flags)
            self.assertEqual(got.returncode, 2)
            self.no_input(got.stdout + got.stderr)

    def test_markdown_distinguishes_results(self):
        self.swap("lost")
        self.swap("replacement", "critical")
        got = cli(*self.args, "--format=markdown")
        self.assertEqual(got.returncode, 1)
        for marker in (
            "### FAIL",
            "| Base | FAIL |",
            "| Proposed | PASS |",
            "protection",
        ):
            self.assertIn(marker, got.stdout)
        self.no_input(got.stdout)

    def test_example_is_writable_only_at_a_new_destination(self):
        path = self.root / "trial"
        result = cli("--init-example", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            cli("--base", path / "base", "--proposal", path / "proposal").returncode, 1
        )
        f = path / "proposal/candidate.jsonl"
        f.write_text("private-token")
        result = cli("--init-example", path)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(f.read_text(), "private-token")
        self.no_input(result.stdout + result.stderr)
