"""Exercise a trusted local Python reranker. Never run code from an untrusted PR."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
import json
import os
from pathlib import Path
import sys

from .stress import StressError, stress_test
from .stress_demo import demo, starter
from .stress_replay import local_ranker, replay_failure


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise StressError("INVALID_OPTIONS")


def _parse(argv):
    parser = _Parser(
        prog="groundtruth-lab stress",
        description=__doc__,
        allow_abbrev=False,
        epilog="PASS 0 · FAIL 1 · ERROR 2 · REVIEW 3. Demo and setup exit 0.",
    )
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--demo", action="store_true", help="Show the fictional counterexample."
    )
    modes.add_argument(
        "--init-example",
        type=Path,
        metavar="NEW_DIR",
        help="Create fictional cases and a ranker.",
    )
    modes.add_argument(
        "--cases", type=Path, help="Local JSONL with query, baseline, hits and grades."
    )
    modes.add_argument(
        "--replay",
        type=Path,
        metavar="DIR",
        help="Repeat the original and one saved failure.",
    )
    parser.add_argument(
        "--ranker",
        type=Path,
        metavar="TRUSTED.py",
        help="Runs rerank(query, hits, window) in this process.",
    )
    parser.add_argument("--format", choices=("text", "markdown", "json"))
    options = parser.add_argument_group(
        "for --cases only",
        "Observe warns on loss. Require fails. Off skips that change.",
    )
    options.add_argument("--k", type=int, help="Required Success@k cutoff.")
    options.add_argument(
        "--window", type=int, help="Required prefix length at least k."
    )
    options.add_argument(
        "--min-rel", type=int, help="Minimum positive grade (default 1)."
    )
    options.add_argument(
        "--max-trials", type=int, help="1 to 10000, including original (default 20)."
    )
    options.add_argument(
        "--order",
        choices=("off", "observe", "require"),
        help="Change input order (default observe).",
    )
    options.add_argument(
        "--ids",
        choices=("off", "observe", "require"),
        help="Rename opaque IDs once (default observe).",
    )
    options.add_argument(
        "--strategy",
        choices=("mixed", "random", "exhaustive"),
        help="Order changes only. Budget always applies.",
    )
    options.add_argument(
        "--seed", type=int, help="Repeatable integer, 0 to 4294967295."
    )
    options.add_argument(
        "--save-failure",
        type=Path,
        metavar="NEW_DIR",
        help="Local only. Includes private cases and grades.",
    )
    flags = [v.split("=", 1)[0] for v in argv if v.startswith("--")]
    if len(flags) != len(set(flags)):
        parser.error("Repeated option")
    args = parser.parse_args(argv)
    kwargs = {
        key: value
        for key, value in vars(args).items()
        if key not in {"demo", "init_example", "cases", "replay", "ranker", "format"}
        and value is not None
    }
    if (
        bool(args.cases or args.replay) != bool(args.ranker)
        or (not args.cases and kwargs)
        or (args.cases and (args.k is None or args.window is None))
        or (args.init_example and args.format)
        or (args.save_failure and args.format == "markdown")
    ):
        parser.error("Incompatible options")
    return args, kwargs


def _render(result, fmt, replay):
    if fmt == "json":
        return json.dumps(result.to_dict(), sort_keys=True)
    prefix = "### " if fmt == "markdown" else ""
    if replay:
        return "\n".join(
            [
                f"{prefix}{result.status} · Replay of {result.signal} trial {result.saved_trial}",
                "",
                f"Original {result.original} · saved input {result.saved} · {result.calls} calls",
                "Rerun the full stress check after this test passes.",
            ]
        )
    lines = [
        f"{prefix}{result.status} · Reranker stress at Success@{result.k}",
        "",
        f"Original {result.original} · {result.questions} questions · {result.protected} protected",
        f"{result.trials}/{result.max_trials} trials · {result.calls} calls · {result.strategy} · seed {result.seed}",
        "",
    ]
    for label, signal in (("Input order", result.order), ("Opaque IDs", result.ids)):
        detail = f"{label} ({signal.mode}) · {signal.coverage}"
        if signal.count:
            detail += f" · {signal.failed}/{signal.count} failed · {signal.review} need review"
            if signal.failed:
                detail += f" · first loss at trial {signal.first_failure}"
        lines.extend([detail, ""])
    if result.replay_calls:
        lines.append(
            "Saved one confirmed failure locally. Keep the test, text and grades private."
        )
    elif result.status == "FAIL":
        lines.append(
            "To reproduce locally, rerun with --save-failure NEW_DIR. Keep that folder private."
        )
    elif result.status == "REVIEW":
        lines.append(
            "Check missing grades, untested requirements and whether each observed change is appropriate."
        )
    lines.append("Only tested inputs count. ID and order changes are separate.")
    return "\n".join(lines)


def main(argv):
    try:
        args, kwargs = _parse(argv)
        if args.demo:
            print(demo(args.format))
            return 0
        if args.init_example:
            starter(args.init_example)
            print(
                "Created cases.jsonl, ranker.py and test_search.py. Run unittest discovery in that directory."
            )
            return 0
        # Convenience for ordinary print() output. Trusted code is not sandboxed.
        with (
            open(os.devnull, "w") as sink,
            redirect_stdout(sink),
            redirect_stderr(sink),
        ):
            ranker = local_ranker(args.ranker)
            if args.replay:
                result = replay_failure(ranker, args.replay)
            else:
                result = stress_test(ranker, args.cases, **kwargs)
        print(_render(result, args.format, bool(args.replay)))
        return result.exit_code
    except (ValueError, OSError, KeyError, OverflowError, RecursionError) as exc:
        error = exc if isinstance(exc, StressError) else StressError("INVALID_CASES")
        formats = [a.split("=", 1)[1] for a in argv if a.startswith("--format=")]
        formats += [b for a, b in zip(argv, argv[1:]) if a == "--format"]
        if "json" in formats:
            print(json.dumps({"version": 1, "status": "ERROR", "reason": error.reason}))
        elif "markdown" in formats:
            print(f"### ERROR · {error.reason}\n\n{error}")
        else:
            print(f"ERROR · {error.reason} · {error}", file=sys.stderr)
        return 2
