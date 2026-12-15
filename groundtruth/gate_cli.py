"""Check one pull request candidate under the base and proposed evaluation rules."""

import argparse
import json
from pathlib import Path

from .cli_files import example_dir
from .diagnosis_cli import (
    DetailError,
    add_diagnosis,
    diagnosis_json,
    diagnosis_lines,
    validate_details,
    write_details,
)
from .gate import CANDIDATE, RULE_FILES, GateError, check_gate
from .rerank_cli import window_advice


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise GateError("Check the gate options. See gate --help.")


def _parse(argv):
    cli = _Parser(
        prog="groundtruth-lab gate",
        allow_abbrev=False,
        description=__doc__,
        epilog="PASS 0 · FAIL 1 · ERROR 2 · REVIEW 3. Only PASS succeeds.",
    )
    cli.add_argument(
        "--init-example",
        type=Path,
        metavar="DIR",
        help="Create a new fictional library exercise.",
    )
    cli.add_argument(
        "--base",
        type=Path,
        metavar="DIR",
        help="Trusted baseline, grades, protected queries and policy.",
    )
    cli.add_argument(
        "--proposal",
        type=Path,
        metavar="DIR",
        help="Proposed rules plus candidate.jsonl.",
    )
    cli.add_argument(
        "--replay",
        choices=("sqlite",),
        help="Rebuild both searches and verify the full rankings before evaluating.",
    )
    cli.add_argument("--format", choices=("text", "json", "markdown"))
    cli.add_argument(
        "--rerank-window",
        type=int,
        metavar="N",
        help="Only reorder the first N entries of the base candidate. Includes diagnostics. Use without --replay.",
    )
    add_diagnosis(cli)
    args = cli.parse_args(argv)
    flags = [s.split("=", 1)[0] for s in argv if s.startswith("--")]
    if len(set(flags)) != len(flags):
        cli.error("Repeated argument.")
    if args.init_example:
        if len(flags) != 1:
            cli.error("Use --init-example alone.")
    elif not (args.base and args.proposal):
        cli.error("Missing directory.")
    return args


def _init(target):
    source = example_dir().joinpath("gate")
    trusted = source.joinpath("eval")
    target.mkdir(mode=0o700)
    for name in ("base", "proposal"):
        folder = target / name
        folder.mkdir()
        for f in RULE_FILES:
            (folder / f).write_bytes(trusted.joinpath(f).read_bytes())
        ranking = (
            trusted.joinpath(CANDIDATE)
            if name == "base"
            else source.joinpath("lost.jsonl")
        )
        (folder / CANDIDATE).write_bytes(ranking.read_bytes())
    for f in ("fixed.jsonl", "unknown.jsonl", "lost.jsonl", "replacement.jsonl"):
        (target / f).write_bytes(source.joinpath(f).read_bytes())


def _advice(result):
    if result.base is None:
        return "The query sets differ. Review the evaluation update separately."
    if result.status == "FAIL":
        return "The candidate loses under the base rules. Check the ranking and the original grades."
    if result.changes:
        return (
            "Review the rule changes separately, then rerun against the accepted base."
        )
    if result.status == "REVIEW":
        return "More judgments are needed. Review the missing evidence locally."
    return "The rules match and no checked loss is possible on this sample."


def _row(label, result):
    if result is None:
        return [label, "NOT_COMPARABLE"] + ["-"] * 8

    def span(bounds):
        a, b = bounds
        return str(a) if a == b else f"{a}–{b}"

    protected = result.protection
    return [
        label,
        result.status,
        str(result.questions),
        str(result.k),
        str(result.min_rel),
        span(result.a_hits),
        span(result.b_hits),
        str(protected.queries),
        str(protected.confirmed_losses),
        str(protected.unresolved),
    ]


def render(result, fmt):
    if fmt == "json":
        return json.dumps(result.to_dict(), sort_keys=True)
    header = [
        "Rules",
        "Result",
        "Queries",
        "k",
        "Min grade",
        "A hits",
        "B hits",
        "Protected",
        "Lost",
        "At risk",
    ]
    heading = f"{result.status} · Retrieval gate"
    if result.replay:
        heading += " · SQLite rankings matched"
    changes = "Rule changes: " + (", ".join(result.changes) or "none")
    if result.rerank is not None:
        trial = result.rerank
        changes += (
            f"\n\nReranking window {trial.window} · original {trial.before.status} → "
            f"reranked {trial.status} under base rules · changed rankings {trial.changed_queries} · "
            f"last changed rank {trial.last_changed_rank or 'none'}"
            f"\n\nMinimum original window · some completion {trial.before.diagnosis.possible_depth or 'none'} · "
            f"all completions {trial.before.diagnosis.guaranteed_depth or 'none'}"
            f"\n\nBase rules only · {window_advice(trial)}"
        )
    rows = [_row("Base", result.base), _row("Proposed", result.proposed)]
    if fmt == "markdown":
        table = "\n".join(
            "| " + " | ".join(r) + " |" for r in [header, ["---"] * len(header), *rows]
        )
        summary = f"### {heading}\n\n{changes}\n\n{table}\n\n{_advice(result)}"
        if result.rerank is not None:
            return summary
        return "\n".join(
            [summary, *diagnosis_lines(result.base, markdown=True, base=True)]
        )
    lines = [heading, changes]
    for row in rows:
        details = ", ".join(
            f"{key} {value}" for key, value in zip(header[2:], row[2:]) if value != "-"
        )
        lines.append(f"{row[0]} · {row[1]}" + (f" · {details}" if details else ""))
    details = (
        [] if result.rerank is not None else diagnosis_lines(result.base, base=True)
    )
    return "\n".join([*lines, _advice(result), *details])


def gate_main(argv):
    fmt = "json" if diagnosis_json(argv) else None
    try:
        args = _parse(argv)
        fmt = args.format
        validate_details(args)
        if args.init_example:
            _init(args.init_example)
            print("Saved the fictional base and proposal.")
            return 0
        result = check_gate(
            args.base,
            args.proposal,
            replay=args.replay,
            diagnose=args.diagnose,
            rerank_window=args.rerank_window,
        )
        if args.details:
            write_details(args.details, result.base, gate=result)
        print(render(result, fmt))
        return result.exit_code
    except (OSError, ValueError, OverflowError) as err:
        message = (
            str(err)
            if isinstance(err, (GateError, DetailError))
            else "Use a new writable folder for the example."
        )
        if fmt == "json":
            print(json.dumps({"status": "ERROR", "message": message}))
        else:
            print(
                ("### " if fmt == "markdown" else "")
                + "ERROR · Retrieval gate\n\n"
                + message
                + " No decision."
            )
        return 2
