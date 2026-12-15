"""Local snapshot and audit commands. Only aggregates go to stdout."""

import argparse
import json
import os
import sys
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from . import audit_session
from .check_cli import _markdown, _summary
from .cli_files import example_dir
from .protection import ProtectionError, read_protected
from .provenance import AuditError, audit, snapshot

_INPUTS = "For files, supply --baseline, --candidate, --policy and --k."
_EXAMPLE_FILES = (
    "past.jsonl",
    "past-grades.jsonl",
    "before.jsonl",
    "after.jsonl",
    "reranked.jsonl",
    "fixed.jsonl",
    "critical.jsonl",
    "reviewed.jsonl",
    "README.md",
)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse may include a path, a policy or an unexpected user argument.
        if message.startswith("Interactive review") or message.startswith(
            "Incompatible session"
        ):
            self.exit(
                2,
                "ERROR · Use --session DIR with --interactive in text mode. "
                "Omit --export and omit --budget for read-only sessions.\n",
            )
        suggestion = (
            "Use --context, --qrels, --policy and a new --out path."
            if self.prog.endswith(" snapshot")
            else _INPUTS
        )
        self.exit(2, f"ERROR · Invalid options. {suggestion} See {self.prog} --help.\n")


def _parse(command, argv):
    save = command == "snapshot"
    parser = _Parser(
        prog="groundtruth-lab " + command,
        description=(
            "Bind grades to the actual inputs used at judgment time."
            if save
            else "Check grade reuse and Success@k. PASS 0, FAIL 1, ERROR 2, REVIEW 3."
        ),
        epilog=(
            "Use the actual context shown during grading. Keep the file private."
            if save
            else _INPUTS + " Use --history for reuse or --legacy-qrels to count "
            "overlap only. Omit both to start without grades."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--policy", required=save, help="Grading rule version")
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
        source = parser.add_mutually_exclusive_group(required=True)
        source.add_argument(
            "--demo",
            nargs="?",
            const="stale",
            choices=("stale", "reviewed", "unchanged", "conflict", "reranked", "fixed"),
            help="Run the fictional library example",
        )
        source.add_argument(
            "--init-example",
            type=Path,
            metavar="DIR",
            help="Copy the library example to a new directory",
        )
        source.add_argument("--baseline", type=Path, help="Current A context JSONL")
        parser.add_argument("--candidate", type=Path, help="Current B context JSONL")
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
            "--k", type=int, help="Top k passages in the supplied order"
        )
        parser.add_argument(
            "--min-rel",
            type=int,
            help="Minimum grade for success (default 1)",
        )
        parser.add_argument(
            "--budget",
            type=int,
            help="Cap requests, or cap repeated judgments with --recheck",
        )
        parser.add_argument(
            "--protect-queries",
            type=Path,
            metavar="FILE",
            help="Require no lost hit for each listed query (one qid per JSONL object)",
        )
        parser.add_argument("--strategy", choices=("round", "short"), default="round")
        parser.add_argument(
            "--format", choices=("text", "markdown", "json"), default="text"
        )
        parser.add_argument(
            "--recheck",
            nargs="?",
            const="sensitive",
            choices=("sensitive", "all"),
            help="Blindly grade influential or all known pairs in this session. Requires --interactive",
        )
        parser.add_argument(
            "--recheck-round",
            type=int,
            metavar="N",
            help="Resume the current round (default) or begin the next numbered round",
        )
        parser.add_argument(
            "--sensitivity",
            action="store_true",
            help="Count grade changes that could reverse or reopen the decision",
        )
        parser.add_argument(
            "--session",
            type=Path,
            metavar="DIR",
            help="Read private progress, or create/resume with --interactive (macOS/Linux)",
        )
        parser.add_argument(
            "--interactive",
            action="store_true",
            help="Grade one passage at a time on a private terminal. Requires --session DIR",
        )
        parser.add_argument(
            "--save-snapshot",
            type=Path,
            metavar="NEW_FILE",
            help="Save verified grades from a read-only --session for the next --history (local only)",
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
    if save:
        return args
    if args.init_example:
        if seen != {"--init-example"}:
            parser.error("Copy only")
        return args
    if args.demo:
        if seen - {
            "--demo",
            "--format",
            "--export",
            "--strategy",
            "--budget",
            "--session",
            "--save-snapshot",
            "--interactive",
            "--recheck",
            "--recheck-round",
            "--sensitivity",
            "--protect-queries",
        }:
            parser.error("Use the bundled runs, judgments and settings together")
    elif None in (args.policy, args.candidate, args.k):
        parser.error("Missing files or options")
    if args.save_snapshot and (
        not args.session
        or args.interactive
        or args.export
        or args.budget is not None
        or args.format == "markdown"
        or os.environ.get("CI")
        or os.environ.get("GITHUB_ACTIONS")
    ):
        parser.exit(
            2,
            "ERROR · Save locally with --session DIR --save-snapshot NEW_FILE "
            "in text or JSON mode. Omit --interactive, --export and --budget.\n",
        )
    if (args.recheck and not args.interactive) or (
        args.recheck_round is not None and not args.recheck
    ):
        parser.exit(2, "ERROR · Use --recheck with --interactive and --session DIR.\n")
    if args.interactive and (not args.session or args.format != "text"):
        parser.error("Interactive review requires a text session")
    if args.session and (
        args.export or (not args.interactive and args.budget is not None)
    ):
        parser.error("Incompatible session options")
    if args.format == "markdown" and args.export:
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
    _directory(
        target, {"accepted.jsonl": _lines(accepted), "review.jsonl": _lines(review)}
    )


def _directory(target, files):
    target.mkdir(mode=0o700)
    created = []
    try:
        for name, content in files.items():
            _write(target / name, content)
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


def _demo(name):
    folder = example_dir().joinpath("audit")
    past = folder.joinpath("past.jsonl")
    before = folder.joinpath("before.jsonl")
    after = folder.joinpath("after.jsonl")
    policy = "direct-v1"
    if name in ("reranked", "fixed"):
        after = folder.joinpath(name + ".jsonl")
    if name in ("reviewed", "unchanged", "reranked", "fixed"):
        history = snapshot(before, folder.joinpath("reviewed.jsonl"), policy=policy)
    else:
        history = snapshot(past, folder.joinpath("past-grades.jsonl"), policy=policy)
    return dict(
        baseline=past if name == "conflict" else before,
        candidate=before if name == "unchanged" else after,
        history=history,
        k=2,
        min_rel=2,
        policy=policy,
    )


def _session(args, inputs):
    if args.interactive and (
        os.environ.get("CI")
        or os.environ.get("GITHUB_ACTIONS")
        or not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr))
    ):
        raise AuditError("Use a private local terminal without redirection or CI.")
    review = audit_session.run(
        inputs,
        args.strategy,
        args.session,
        args.budget,
        audit_session.prompt if args.interactive else None,
        recheck=args.recheck,
        number=args.recheck_round,
        save_snapshot=args.save_snapshot,
    )
    decision = review.result
    if args.sensitivity:
        decision = replace(
            decision, sensitivity=review.calculate(sensitivity=True).sensitivity
        )
    reused = review.initial.to_dict()["audit"]["reused"]
    counts = dict(reused=reused, saved=review.saved)
    if args.save_snapshot:
        counts["snapshot_pairs"] = sum(map(len, review.grades.values()))
    if review.rechecked:
        counts.update(
            rechecked=review.rechecked,
            disagreements=review.disagreements,
            corrected=review.corrected,
            round=review.round,
        )
    if args.format == "json":
        print(json.dumps(dict(decision.to_dict(), session=counts)))
    elif args.format == "markdown":
        print(
            _markdown(decision), f"\nReused {reused} · Saved {review.saved}", sep="\n"
        )
        if review.rechecked:
            print(
                f"Rechecked {review.rechecked} · Disagreements {review.disagreements} · "
                f"Corrected {review.corrected} · Round {review.round}"
            )
    else:
        print(_summary(decision))
        print(f"Reused / 재사용 {reused} · Saved / 저장 {review.saved}")
        if args.save_snapshot:
            print(
                f"Snapshot saved / 판정 기록 저장 {counts['snapshot_pairs']} · "
                "Keep it private. 로컬에 보관하세요."
            )
        if review.rechecked or args.recheck:
            print(
                f"Rechecked / 재검수 {review.rechecked} · Disagreements / 불일치 {review.disagreements} · "
                f"Corrected / 수정 {review.corrected} · Round / 회차 {review.round}"
            )
        if args.recheck and review.corrected:
            print(
                "Other errors can remain. Consider --recheck all. "
                "남은 오류가 의심되면 전체를 다시 확인하세요."
            )
        if args.recheck and decision.status == "REVIEW":
            print(
                "Resume without --recheck to judge missing pairs. 미판정은 일반 검수로 이어 가세요."
            )
        elif (
            args.recheck
            and review.next_recheck(
                args.recheck, args.recheck_round or review.round or 1
            )
            is None
        ):
            print("No more pairs in this round. 이번 회차의 재검수 대상이 없습니다.")
    return decision.exit_code


def audit_main(command, argv):
    args = _parse(command, argv)
    try:
        if command == "snapshot":
            data = snapshot(args.context, args.qrels, policy=args.policy)
            _write(args.out, data)
            print("Saved a local snapshot. Keep it private.")
            return 0
        if args.init_example:
            folder = example_dir().joinpath("audit")
            _directory(
                args.init_example,
                {name: folder.joinpath(name).read_bytes() for name in _EXAMPLE_FILES},
            )
            print("Saved the fictional library example.")
            return 0
        inputs = (
            _demo(args.demo)
            if args.demo
            else dict(
                baseline=args.baseline,
                candidate=args.candidate,
                history=args.history,
                legacy_qrels=args.legacy_qrels,
                k=args.k,
                policy=args.policy,
                min_rel=1 if args.min_rel is None else args.min_rel,
            )
        )
        if args.protect_queries is not None:
            inputs["protected_queries"] = read_protected(args.protect_queries)
        if args.session:
            return _session(args, inputs)
        result = audit(
            **inputs,
            budget=args.budget,
            strategy=args.strategy,
            sensitivity=args.sensitivity,
        )
        if args.export:
            _export(args.export, result)
        print(_format(result, args.format))
        return result.exit_code
    except KeyboardInterrupt:
        print("Stopped. Reopen the session to check saved progress.", file=sys.stderr)
        return 3
    except (AuditError, ProtectionError) as exc:
        print(f"ERROR · {exc} No decision.", file=sys.stderr)
    except OSError:
        if getattr(args, "session", None):
            print(
                "ERROR · Check the session, input files and permissions. No decision.",
                file=sys.stderr,
            )
            return 2
        print(
            "ERROR · Check permissions and use a new output path. No decision.",
            file=sys.stderr,
        )
    except (ValueError, OverflowError, RecursionError):
        print("ERROR · Check input and option ranges. No decision.", file=sys.stderr)
    return 2
