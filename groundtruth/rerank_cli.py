"""Check an actual reranking without accepting new candidates or changes outside the window."""

import argparse
import json
from pathlib import Path

from .protection import read_protected
from .rerank import RerankError, verify_rerank


def window_advice(result):
    """Advice about ranking only. A gate can still require a policy review."""
    tips = {
        "NONE": "This order passes the ranking check.",
        "TRY_RERANK": "Another order within the window can pass for every missing grade.",
        "CHECK_LABELS": "A pass within the window depends on missing judgments.",
        "EXPAND_WINDOW": "No order in this window can pass. Review the limit before retrying.",
        "EXPAND_POOL": "No order in the entire submitted list can pass. Check retrieval.",
    }
    action = result.window_action
    return f"Within the agreed window · {action} · {tips[action]}"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RerankError("INVALID_INPUT")


def _parse(argv):
    cli = _Parser(
        prog="groundtruth-lab verify-rerank",
        description=__doc__,
        allow_abbrev=False,
        epilog="The reranked result decides. PASS 0 · FAIL 1 · ERROR 2 · REVIEW 3.",
    )
    cli.add_argument(
        "--baseline", type=Path, required=True, help="Trusted reference ranking A."
    )
    cli.add_argument(
        "--candidate", type=Path, required=True, help="Original candidate ranking B."
    )
    cli.add_argument(
        "--reranked",
        type=Path,
        required=True,
        help="Full reordered ranking B', including its unchanged tail.",
    )
    cli.add_argument(
        "--qrels", type=Path, required=True, help="Shared TREC or JSONL judgments."
    )
    cli.add_argument("--k", type=int, required=True, help="Fixed Success@k cutoff.")
    cli.add_argument(
        "--window",
        type=int,
        required=True,
        help="Allow reordering in the first N positions, N >= k.",
    )
    cli.add_argument(
        "--min-rel", type=int, default=1, help="Minimum positive grade (default 1)."
    )
    cli.add_argument(
        "--order",
        choices=("score", "rank"),
        default="score",
        help="TREC order (default score).",
    )
    cli.add_argument(
        "--protect-queries", type=Path, help="JSONL of protected query IDs."
    )
    cli.add_argument("--format", choices=("text", "json", "markdown"))
    flags = [s.split("=", 1)[0] for s in argv if s.startswith("--")]
    if len(flags) != len(set(flags)):
        cli.error("Repeated option.")
    return cli.parse_args(argv)


def render(result, fmt):
    if fmt == "json":
        return json.dumps(result.to_dict(), sort_keys=True)
    before, after = result.before, result.after
    d = before.diagnosis
    heading = f"{result.status} · Reranking check at Success@{before.k}"
    detail = (
        f"Window {result.window} · changed rankings {result.changed_queries}/{before.questions} · "
        f"last changed rank {result.last_changed_rank or 'none'}"
    )
    lines = [
        ("### " if fmt == "markdown" else "") + heading,
        "",
        detail,
        "",
        f"Original {before.status} → Reranked {after.status} · "
        f"confirmed losses {d.confirmed_losses} → {after.diagnosis.confirmed_losses}",
        "",
        f"Minimum original window · some completion {d.possible_depth or 'none'} · "
        f"all completions {d.guaranteed_depth or 'none'}",
        "",
        window_advice(result),
        "",
        "Only the submitted ID order was verified. Both checks use the same baseline.",
    ]
    return "\n".join(lines)


def main(argv):
    def wants(fmt):
        return "--format=" + fmt in argv or any(
            a == "--format" and b == fmt for a, b in zip(argv, argv[1:])
        )

    try:
        args = _parse(argv)
        result = verify_rerank(
            args.baseline,
            args.candidate,
            args.reranked,
            args.qrels,
            k=args.k,
            window=args.window,
            min_rel=args.min_rel,
            order=args.order,
            protected_queries=read_protected(args.protect_queries),
        )
        print(render(result, args.format))
        return result.exit_code
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        error = exc if isinstance(exc, RerankError) else RerankError("INVALID_INPUT")
        if wants("markdown"):
            print(f"### ERROR · Reranking check\n\n{error} No decision.")
        elif wants("json"):
            print(
                json.dumps(
                    {"status": "ERROR", "reason": error.reason, "message": str(error)},
                    sort_keys=True,
                )
            )
        else:
            print(f"ERROR · {error} No decision.")
        return 2
