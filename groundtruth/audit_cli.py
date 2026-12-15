"""Local snapshot and audit commands. Only aggregate results go to the terminal."""

import argparse
import json
import os
import sys
from contextlib import suppress
from pathlib import Path

from .check_cli import _markdown, _summary
from .provenance import AuditError, audit, snapshot


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse may include a path, a policy or an unexpected user argument.
        self.exit(2, f"ERROR · Invalid options. See {self.prog} --help.\n")


def _parse(command, argv):
    save = command == "snapshot"
    parser = _Parser(
        prog="groundtruth-lab " + command,
        description=(
            "Bind grades to the actual inputs used at judgment time."
            if save
            else "Check grade reuse and Success@k. PASS 0, FAIL 1, ERROR 2, REVIEW 3."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--policy", required=True, help="Grading rule version")
    if save:
        parser.add_argument(
            "--context", required=True, type=Path, help="Original context JSONL"
        )
        parser.add_argument(
            "--qrels", required=True, type=Path, help="Original qrels or grade JSONL"
        )
        parser.add_argument(
            "--out", required=True, type=Path, help="New private snapshot file"
        )
    else:
        parser.add_argument(
            "--baseline", type=Path, required=True, help="Current A context JSONL"
        )
        parser.add_argument(
            "--candidate", type=Path, required=True, help="Current B context JSONL"
        )
        evidence = parser.add_mutually_exclusive_group()
        evidence.add_argument(
            "--history", type=Path, help="Snapshot saved at judgment time"
        )
        evidence.add_argument(
            "--legacy-qrels",
            type=Path,
            help="Count old matches without trusting grades",
        )
        parser.add_argument(
            "--k", required=True, type=int, help="Top k passages in the supplied order"
        )
        parser.add_argument(
            "--min-rel",
            type=int,
            default=1,
            help="Minimum grade for success (default 1)",
        )
        parser.add_argument(
            "--budget", type=int, help="Cap the next batch, not the audit"
        )
        parser.add_argument("--strategy", choices=("round", "short"), default="round")
        parser.add_argument(
            "--format", choices=("text", "markdown", "json"), default="text"
        )
        parser.add_argument(
            "--export",
            type=Path,
            metavar="DIR",
            help="New private directory for accepted.jsonl and review.jsonl",
        )
    seen = set()
    for option in argv:
        if option.startswith("--"):
            name = option.split("=", 1)[0]
            if name in seen:
                parser.error("Repeated option")
            seen.add(name)
    args = parser.parse_args(argv)
    if not save and args.format == "markdown" and args.export:
        parser.error("Cannot export in CI mode")
    return args


def _write(path, content):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
    except OSError:
        with suppress(OSError):
            path.unlink()
        raise


def _lines(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()


def _export(target, result):
    requests = {
        (r.qid, r.sid): n for n, r in enumerate(result.decision.next_reviews, 1)
    }
    accepted, review = [], []
    for pair in result.pairs:
        row = {"qid": pair.qid, "sid": pair.sid}
        if pair.label is not None:
            accepted.append(dict(row, label=pair.label))
        else:
            review.append(
                dict(
                    row, reason=pair.reason, request=requests.get((pair.qid, pair.sid))
                )
            )
    target.mkdir(mode=0o700)
    created = []
    try:
        for name, rows in (("accepted.jsonl", accepted), ("review.jsonl", review)):
            _write(target / name, _lines(rows))
            created.append(target / name)
    except OSError:
        for path in created:
            with suppress(OSError):
                path.unlink()
        with suppress(OSError):
            target.rmdir()
        raise


def _format(result, style):
    if style == "json":
        return json.dumps(result.to_dict())
    counts = result.to_dict()["audit"]
    kept, total = counts["reused"], counts["pairs"]
    missing, outside = counts["unresolved"], counts["out_of_scope"]
    if style == "markdown":
        lines = [
            _markdown(result.decision),
            "",
            f"Reused {kept}/{total} grades. Unresolved pairs {missing}. "
            f"Prior grades outside this sample {outside}.",
        ]
    else:
        lines = [
            _summary(result.decision),
            f"상위 합집합 {total}쌍 · 재사용 {kept}건 · 미판정 {missing}건 · 범위 밖 과거 등급 {outside}건",
        ]
    if counts["reasons"]:
        lines.append(" · ".join(f"{name} {n}" for name, n in counts["reasons"].items()))
    return "\n".join(lines)


def audit_main(command, argv):
    args = _parse(command, argv)
    try:
        if command == "snapshot":
            data = snapshot(args.context, args.qrels, policy=args.policy)
            _write(args.out, data)
            print("Saved a local snapshot. Keep it private.")
            return 0
        result = audit(
            args.baseline,
            args.candidate,
            policy=args.policy,
            k=args.k,
            history=args.history,
            legacy_qrels=args.legacy_qrels,
            min_rel=args.min_rel,
            budget=args.budget,
            strategy=args.strategy,
        )
        if args.export:
            _export(args.export, result)
        print(_format(result, args.format))
        return result.exit_code
    except AuditError as exc:
        print(f"ERROR · {exc} No decision.", file=sys.stderr)
    except OSError:
        print(
            "ERROR · Check permissions and use a new output path. No decision.",
            file=sys.stderr,
        )
    except (ValueError, OverflowError, RecursionError):
        print("ERROR · Check input and option ranges. No decision.", file=sys.stderr)
    return 2
