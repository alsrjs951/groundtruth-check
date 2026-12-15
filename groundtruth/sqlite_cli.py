"""Generate a local ranking or try a fictional, offline retrieval regression."""

import argparse
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .cli_files import example_dir
from .gate import GateError, check_gate
from .gate_cli import render
from .sqlite_search import ReplayError, Search


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ReplayError(f"Check the options. See {self.prog} --help.")


def _parse(command, argv):
    cli = _Parser(
        prog=f"groundtruth-lab {command}",
        allow_abbrev=False,
        description=__doc__,
        epilog="For the reranking exercise, run groundtruth-lab demo rerank."
        if command == "demo"
        else None,
    )
    cli.add_argument(
        "engine", choices=("sqlite",), help="Requires Python with SQLite FTS5."
    )
    if command == "retrieve":
        cli.add_argument(
            "--input",
            type=Path,
            required=True,
            metavar="DIR",
            help="Folder with corpus.jsonl, queries.jsonl and retrieval.json.",
        )
        cli.add_argument(
            "--out",
            type=Path,
            required=True,
            metavar="NEW.jsonl",
            help="Save ordered IDs to a new local file.",
        )
    else:
        group = cli.add_mutually_exclusive_group()
        group.add_argument(
            "--init-example",
            type=Path,
            metavar="NEW",
            help="Save an exercise for local edits.",
        )
        group.add_argument(
            "--format",
            choices=("text", "json", "markdown"),
            help="The example intentionally fails with exit 1.",
        )
    args = cli.parse_args(argv)
    flags = [s.split("=", 1)[0] for s in argv if s.startswith("--")]
    if len(set(flags)) != len(flags):
        cli.error("Repeated argument.")
    return args


def _write(path, rows):
    def private(name, flags):
        return os.open(name, flags, 0o600)

    with open(path, "x", encoding="utf-8", newline="\n", opener=private) as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")


def _retrieve(folder, path):
    if path.suffix.lower() != ".jsonl":
        raise ReplayError("Choose a new .jsonl output file.")
    ranks = Search.load(folder).run()
    _write(path, (dict(qid=q, ids=ids) for q, ids in ranks.items()))
    return len(ranks)


def _example(target):
    # Reuse the same six fictional documents as the file-only regression demo.
    data = json.loads(
        example_dir().joinpath("regression").joinpath("manual.json").read_bytes()
    )
    grades = [
        dict(qid=q, sid=s, label=value)
        for q, known in data["known"].items()
        for s, value in {**known, **data["review"].get(q, {})}.items()
    ]
    target.mkdir(mode=0o700)
    base, pr = target / "base", target / "proposal"
    rewrite = {"remove": "delete"}
    for folder, field, rules in ((base, "title", {}), (pr, "body", rewrite)):
        folder.mkdir(mode=0o700)
        _write(
            folder / "corpus.jsonl",
            (
                dict(sid=s, title=title, body=body)
                for s, (title, body) in data["documents"].items()
            ),
        )
        _write(
            folder / "queries.jsonl",
            (dict(qid=q, text=t) for q, t in data["queries"].items()),
        )
        _write(folder / "retrieval.json", [dict(field=field, rewrite=rules, limit=6)])
        _write(folder / "known.jsonl", grades)
        _write(folder / "critical.jsonl", [dict(qid="schedule")])
        _write(folder / "policy.json", [dict(k=1, min_rel=1)])
    _write(target / "repair.json", [dict(field="title", rewrite=rewrite, limit=6)])
    _retrieve(base, base / "baseline.jsonl")
    (pr / "baseline.jsonl").write_bytes((base / "baseline.jsonl").read_bytes())
    _retrieve(pr, pr / "candidate.jsonl")


def _demo(fmt):
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "example"
        _example(root)
        result = check_gate(root / "base", root / "proposal", replay="sqlite")
    if fmt in ("markdown", "json"):
        print(render(result, fmt))
    else:
        row = result.base
        print("SQLite FTS5 · title → body · Success@1")
        print(f"Baseline search   {row.a_hits[0]}/{row.questions}")
        print(f"Candidate search  {row.b_hits[0]}/{row.questions}")
        print(f"Protected queries {row.protection.queries}")
        print(f"Confirmed losses  {row.protection.confirmed_losses}")
        print(f"Result            {result.status}")
        print("Try the repair with groundtruth-lab demo sqlite --init-example trial")
    return result.exit_code


def sqlite_main(command, argv):
    fmt = None
    try:
        args = _parse(command, argv)
        if command == "retrieve":
            total = _retrieve(args.input, args.out)
            print(f"Saved SQLite rankings for {total} queries.")
        elif args.init_example:
            with TemporaryDirectory() as tmp:
                source = Path(tmp) / "example"
                _example(source)
                shutil.copytree(source, args.init_example)
            print("Saved the SQLite exercise and repair settings.")
        else:
            fmt = args.format
            return _demo(fmt)
        return 0
    except (OSError, ValueError, OverflowError) as err:
        message = (
            str(err)
            if isinstance(err, (ReplayError, GateError))
            else "Check the input and use a new writable output."
        )
        if fmt == "json":
            print(json.dumps({"status": "ERROR", "message": message}))
        else:
            print(
                ("### " if fmt == "markdown" else "")
                + "ERROR · SQLite search\n\n"
                + message
            )
        return 2
