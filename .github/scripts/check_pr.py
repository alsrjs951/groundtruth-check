"""Fetch only fixed data files from the caller's Git objects on GitHub.com."""

from base64 import b64decode
from hashlib import sha1
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

# Run with python -IB from the pinned checker's checkout, never the caller's.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from groundtruth.gate import CANDIDATE, RULE_FILES, GateError, check_gate
from groundtruth.gate_cli import render
from groundtruth.sqlite_search import SEARCH_FILES, MAX_BYTES as SEARCH_BYTES


MAX_BYTES = 16 * 1024 * 1024


def require(ok):
    if not ok:
        raise ValueError("Unexpected Git object or event.")


def fetch(endpoint):
    # gh is provided by the hosted Ubuntu runner. Do not emit API diagnostics.
    raw = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "--method", "GET", endpoint],
        check=True,
        capture_output=True,
        timeout=25,
    ).stdout
    return json.loads(raw)


class Objects:
    def __init__(self, repo, read):
        require(re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo))
        self.root = f"repos/{repo}/git"
        self.read = read
        self.files = {}

    def get(self, kind, sha):
        require(re.fullmatch("[0-9a-f]{40}", sha))
        result = self.read(f"{self.root}/{kind}/{sha}")
        require(result["sha"] == sha)
        return result

    def listing(self, sha):
        tree = self.get("trees", sha)
        require(tree["truncated"] is False)
        entries = {e["path"]: e for e in tree["tree"]}
        require(len(entries) == len(tree["tree"]))
        return entries

    def content(self, item):
        require(item["mode"] in ("100644", "100755") and item["type"] == "blob")
        require(0 <= item["size"] <= MAX_BYTES)
        sha = item["sha"]
        if sha not in self.files:
            obj = self.get("blobs", sha)
            require(obj["encoding"] == "base64" and obj["size"] == item["size"])
            raw = b64decode("".join(obj["content"].split()), validate=True)
            require(len(raw) == item["size"])
            require(sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == sha)
            self.files[sha] = raw
        data = self.files[sha]
        require(len(data) == item["size"])
        return data

    def copy(self, commit, parts, folder, names):
        entries = self.listing(commit["tree"]["sha"])
        for part in parts:
            directory = entries[part]
            require(directory["type"] == "tree" and directory["mode"] == "040000")
            entries = self.listing(directory["sha"])
        folder.mkdir(mode=0o700)
        for name in names:
            if name in SEARCH_FILES:
                require(entries[name]["size"] <= SEARCH_BYTES)
            (folder / name).write_bytes(self.content(entries[name]))


def run(env, read):
    mode = env.get("REPLAY", "files")
    require(mode in ("files", "sqlite"))
    diagnose = env.get("DIAGNOSE", "false")
    require(diagnose in ("true", "false"))
    raw = env.get("RERANK_WINDOW", "off")
    window = None
    if raw != "off":
        require(mode == "files" and re.fullmatch("[1-9][0-9]*", raw))
        window = int(raw)
    names = RULE_FILES + SEARCH_FILES if mode == "sqlite" else RULE_FILES
    require(
        env["GITHUB_EVENT_NAME"] == "pull_request"
        and env["GITHUB_SERVER_URL"] == "https://github.com"
    )
    parts = env["EVALUATION_DIR"].split("/")
    require(
        all(
            re.fullmatch("[A-Za-z0-9_.-]+", s) and s.lower() not in (".", "..", ".git")
            for s in parts
        )
    )
    require(re.fullmatch("[0-9a-f]{40}", env["HEAD_SHA"]))
    repo = Objects(env["GITHUB_REPOSITORY"], read)
    base = repo.get("commits", env["BASE_SHA"])
    merge = repo.get("commits", env["MERGE_SHA"])
    require([p["sha"] for p in merge["parents"]] == [env["BASE_SHA"], env["HEAD_SHA"]])
    with TemporaryDirectory() as tmp:
        old, new = Path(tmp) / "base", Path(tmp) / "merge"
        repo.copy(base, parts, old, (*names, CANDIDATE) if window else names)
        repo.copy(merge, parts, new, (*names, CANDIDATE))
        return check_gate(
            old,
            new,
            replay="sqlite" if mode == "sqlite" else None,
            diagnose=diagnose == "true",
            rerank_window=window,
        )


def main(env, read=fetch):
    try:
        result = run(env, read)
        print(render(result, "markdown"))
        return result.exit_code
    except GateError as exc:
        message = str(exc)
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OverflowError,
        RecursionError,
        OSError,
        subprocess.SubprocessError,
    ):
        message = (
            "Check the PR revisions, read access and required files in both revisions."
        )
    print(f"### ERROR · Retrieval gate\n\n{message} No decision.")
    return 2


if __name__ == "__main__":
    sys.exit(main(os.environ))
