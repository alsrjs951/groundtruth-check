"""Replay Git tree and blob responses without network access or caller code."""

import base64
from contextlib import redirect_stdout
from hashlib import sha1
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from groundtruth.sqlite_cli import _example, _retrieve

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/gate"
SPEC = spec_from_file_location("check_pr", ROOT / ".github/scripts/check_pr.py")
worker = module_from_spec(SPEC)
SPEC.loader.exec_module(worker)


class GitObjects:
    def __init__(self, candidate="lost", change=False, exercise=None, original=None):
        self.exercise = exercise
        self.responses = {}
        self.requested = []
        self.base_dir, self.base_files = self.revision("a", original, False)
        self.pr_dir, self.pr_files = self.revision("b", candidate, change)
        self.responses["commits/" + ("b" * 40)]["parents"] = [
            {"sha": "a" * 40},
            {"sha": "c" * 40},
        ]
        self.env = {
            "BASE_SHA": "a" * 40,
            "MERGE_SHA": "b" * 40,
            "HEAD_SHA": "c" * 40,
            "GITHUB_REPOSITORY": "demo/search",
            "EVALUATION_DIR": "eval",
            "GITHUB_SERVER_URL": "https://github.com",
            "GITHUB_EVENT_NAME": "pull_request",
        }

    def add(self, kind, sha, **fields):
        self.responses[kind + "/" + sha] = dict(sha=sha, **fields)

    def revision(self, key, candidate, change):
        tree = sha1(f"tree {key}".encode()).hexdigest()
        directory = sha1(f"directory {key}".encode()).hexdigest()
        self.add("commits", key * 40, tree={"sha": tree})
        folder = dict(path="eval", type="tree", mode="040000", sha=directory)
        self.add("trees", tree, tree=[folder], truncated=False)
        files = {}
        names = worker.RULE_FILES
        if self.exercise:
            names += worker.SEARCH_FILES
        for name in names + ((worker.CANDIDATE,) if candidate else ()):
            src = EXAMPLE / "eval" / name
            if name == worker.CANDIDATE:
                src = EXAMPLE / (candidate + ".jsonl")
            if change and name == "critical.jsonl":
                src = EXAMPLE / "replacement.jsonl"
            if self.exercise:
                src = self.exercise / ("proposal" if candidate else "base") / name
            data = src.read_bytes()
            sha = sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
            files[name] = dict(
                path=name, type="blob", mode="100644", sha=sha, size=len(data)
            )
            self.add(
                "blobs",
                sha,
                encoding="base64",
                content=base64.encodebytes(data).decode(),
                size=len(data),
            )
        files["ignored"] = dict(
            path="script.py", type="blob", mode="100755", sha="d" * 40, size=1
        )
        self.add("trees", directory, tree=list(files.values()), truncated=False)
        return folder, files

    def read(self, endpoint):
        key = endpoint.removeprefix("repos/demo/search/git/")
        self.requested.append(key)
        return self.responses[key]


class WorkflowTest(unittest.TestCase):
    def run_case(self, f, code, marker, reader=None):
        stream = StringIO()
        with redirect_stdout(stream):
            status = worker.main(f.env, reader or f.read)
        self.assertEqual(status, code, stream.getvalue())
        self.assertIn(marker, stream.getvalue())
        for token in (
            "pickup",
            "renew-limit",
            "hold-v2",
            "private-marker",
            "Traceback",
            "new-guide",
            "demo/search",
            "Sync interval",
            "schedule",
            "workspace",
            "restore snapshot",
        ):
            self.assertNotIn(token, stream.getvalue())
        return stream.getvalue()

    def test_status_and_aggregate(self):
        for name, code, expected in (
            ("lost", 1, "FAIL"),
            ("unknown", 3, "REVIEW"),
            ("fixed", 0, "PASS"),
        ):
            f = GitObjects(name)
            self.run_case(f, code, "### " + expected)
            self.assertEqual(sum(k.startswith("blobs/") for k in f.requested), 5)
            self.assertNotIn("blobs/" + "d" * 40, f.requested)

    def test_replacement_list_and_hold(self):
        f = GitObjects(change=True)
        summary = self.run_case(f, 1, "| Base | FAIL |")
        self.assertIn("| Proposed | PASS |", summary)
        self.run_case(GitObjects("fixed", True), 3, "Rule changes: protection")

    def test_only_pure_reranks_read_the_trusted_candidate(self):
        for before, after, change, window, code, marker in (
            ("lost", "fixed", False, "3", 0, "original FAIL → reranked PASS"),
            ("lost", "lost", True, "3", 1, "### FAIL"),
            ("lost", "fixed", True, "3", 3, "### REVIEW"),
            ("unknown", "unknown", False, "3", 3, "original REVIEW → reranked REVIEW"),
            ("lost", "fixed", False, "2", 2, "beyond the declared window"),
            ("lost", "unknown", False, "3", 2, "same candidate IDs"),
            (None, "fixed", False, "3", 2, "### ERROR"),
        ):
            f = GitObjects(after, change, original=before)
            f.env["RERANK_WINDOW"] = window
            self.run_case(f, code, marker)
            if before:
                self.assertIn(
                    "blobs/" + f.base_files["candidate.jsonl"]["sha"], f.requested
                )
        f = GitObjects("fixed", original="lost")
        f.env["RERANK_WINDOW"] = "off"
        self.run_case(f, 0, "### PASS")
        self.assertNotIn("blobs/" + f.base_files["candidate.jsonl"]["sha"], f.requested)

    def test_invalid_window_settings_do_not_silently_fall_back(self):
        for raw in ("", "true", "-1", "0", " 5", "01", "1e1", "private-marker"):
            f = GitObjects()
            f.env["RERANK_WINDOW"] = raw
            self.run_case(f, 2, "### ERROR")
            self.assertFalse(f.requested)
        f = GitObjects()
        f.env.update(RERANK_WINDOW="3", REPLAY="sqlite")
        self.run_case(f, 2, "### ERROR")
        self.assertFalse(f.requested)

    def test_diagnosis_is_optional_and_uses_only_base_rules(self):
        plain = self.run_case(GitObjects("lost"), 1, "### FAIL")
        self.assertNotIn("Reranking at", plain)
        for variant, changed, code in (
            ("lost", True, 1),
            ("unknown", False, 3),
            ("fixed", False, 0),
            ("fixed", True, 3),
        ):
            f = GitObjects(variant, changed)
            f.env["DIAGNOSE"] = "true"
            body = self.run_case(
                f, code, "Reranking at fixed Success@2 (base rules only)"
            )
            self.assertEqual(body.count("Reranking at"), 1)
            self.assertIn("all completions", body)
            if variant == "lost":
                self.assertIn("| 3 | 3 | 3 | 1 | 0 |", body)
        f = GitObjects("lost")
        f.env["DIAGNOSE"] = "private-marker"
        self.run_case(f, 2, "### ERROR")
        self.assertFalse(f.requested)

    def sqlite_objects(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "example"
        _example(root)
        return root

    def test_sqlite_reads_fixed_data_and_runs_search_before_scoring(self):
        root = self.sqlite_objects()
        folder = root / "proposal"
        for name, status, text in (
            ("original", 1, "### FAIL"),
            ("changed", 2, "Regenerate"),
            ("fresh", 0, "### PASS"),
            ("policy", 3, "### REVIEW"),
        ):
            if name == "changed":
                (folder / "retrieval.json").write_bytes(
                    (root / "repair.json").read_bytes()
                )
            if name == "fresh":
                _retrieve(folder, root / "new.jsonl")
                (root / "new.jsonl").replace(folder / "candidate.jsonl")
            if name == "policy":
                (folder / "policy.json").write_bytes(b'{"k": 1, "min_rel": 2}')
            f = GitObjects(exercise=root)
            f.env["REPLAY"] = "sqlite"
            f.env["DIAGNOSE"] = "true"
            out = self.run_case(f, status, text)
            self.assertEqual("SQLite rankings matched" in out, status != 2)
            self.assertEqual("Reranking at" in out, status != 2)
            self.assertEqual(
                sum(k.startswith("blobs/") for k in f.requested),
                9 + int(name == "policy"),
            )
            self.assertNotIn("blobs/" + "d" * 40, f.requested)

    def test_sqlite_refuses_invalid_and_missing_inputs(self):
        root = self.sqlite_objects()
        for case in ("missing", "link", "oversize", "invalid"):
            f = GitObjects(exercise=root)
            f.env["REPLAY"] = "sqlite"
            entry = f.base_files["corpus.jsonl"]
            if case == "missing":
                f.responses["trees/" + f.base_dir["sha"]]["tree"].remove(entry)
            if case == "link":
                entry["mode"] = "120000"
            if case == "oversize":
                entry["size"] = worker.SEARCH_BYTES + 1
            if case == "invalid":
                f.env["REPLAY"] = "private-marker"
            self.run_case(f, 2, "No decision")
            self.assertNotIn("blobs/" + entry["sha"], f.requested)
            self.assertNotIn("trees/" + f.pr_dir["sha"], f.requested)
        f = GitObjects(exercise=root)
        f.env["REPLAY"] = "files"
        self.run_case(f, 1, "### FAIL")
        self.assertEqual(sum(k.startswith("blobs/") for k in f.requested), 5)

    def test_missing_base_has_no_fallback(self):
        f = GitObjects("fixed")
        f.responses["trees/" + f.base_dir["sha"]]["tree"].remove(
            f.base_files["known.jsonl"]
        )
        self.run_case(f, 2, "No decision")
        self.assertNotIn("trees/" + f.pr_dir["sha"], f.requested)

    def test_invalid_event_and_directory(self):
        for name, value in (
            ("BASE_SHA", "main"),
            ("HEAD_SHA", "1" * 40),
            ("MERGE_SHA", "--help"),
            ("GITHUB_EVENT_NAME", "push"),
            ("GITHUB_SERVER_URL", "https://example.invalid"),
            ("GITHUB_REPOSITORY", "demo/project/other"),
            *(
                ("EVALUATION_DIR", s)
                for s in (
                    "",
                    "/eval",
                    "../eval",
                    "a//b",
                    "a/.git/b",
                    "eval\nprivate-marker",
                    "*",
                    "./eval",
                )
            ),
        ):
            f = GitObjects()
            f.env[name] = value
            self.run_case(f, 2, "ERROR")
            self.assertFalse(any(k.startswith("blobs/") for k in f.requested))

    def test_non_files_changed_commits_and_incomplete_trees(self):
        for case in (
            "directory",
            "link",
            "submodule",
            "oversized",
            "sha",
            "partial",
            "duplicate",
        ):
            f = GitObjects("fixed")
            tree = f.responses["trees/" + f.pr_dir["sha"]]
            candidate = f.pr_files[worker.CANDIDATE]
            if case == "directory":
                f.base_dir.update(mode="120000", type="blob")
            elif case == "link":
                candidate["mode"] = "120000"
            elif case == "submodule":
                candidate.update(mode="160000", type="commit")
            elif case == "oversized":
                candidate["size"] = worker.MAX_BYTES + 1
            elif case == "sha":
                f.responses["commits/" + "b" * 40]["sha"] = "a" * 40
            elif case == "partial":
                tree["truncated"] = True
            else:
                tree["tree"].append(tree["tree"][0])
            self.run_case(f, 2, "ERROR")

    def test_unexpected_content_and_failed_fetches(self):
        f = GitObjects()
        ref = f.pr_files[worker.CANDIDATE]
        f.responses["blobs/" + ref["sha"]]["content"] = base64.b64encode(
            b"x" * ref["size"]
        ).decode()
        self.run_case(f, 2, "ERROR")
        for exception in (
            OSError("private-marker"),
            subprocess.CalledProcessError(1, "private-marker"),
            subprocess.TimeoutExpired("private-marker", 1),
        ):
            self.run_case(f, 2, "ERROR", Mock(side_effect=exception))

    def test_read_only_workflow_with_pinned_actions(self):
        text = (ROOT / ".github/workflows/check.yml").read_text()
        self.assertNotIn("pull_request_target", text)
        self.assertNotIn("write", text)
        self.assertIn("contents: read", text)
        self.assertIn("ref: ${{ job.workflow_sha }}", text)
        self.assertIn("repository: ${{ job.workflow_repository }}", text)
        self.assertIn("persist-credentials: false", text)
        self.assertIn("set -euo pipefail", text)
        self.assertEqual(
            len(re.findall(r"uses: actions/[\w-]+@[0-9a-f]{40}\b", text)), 2
        )
