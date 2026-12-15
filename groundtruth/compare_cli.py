"""두 검색기의 Success@k 차이와 다음 검수 대상을 확인한다."""

import argparse
import json
import sys
from pathlib import Path

from .case_comparison import compare_sessions, review_batches
from .cli_files import check_report, copy_example, example_dir
from .comparison import compare
from .compare_text import render_comparison
from .compare_report import render_comparison_report
from .session import history_path, prepare


def _parse(argv):
    parser = argparse.ArgumentParser(
        prog="groundtruth-lab compare",
        description=__doc__,
        allow_abbrev=False,
        epilog="TREC run·qrels 또는 .jsonl을 사용합니다. 입력에 없는 판정과 −1은 미판정입니다.",
    )
    parser.add_argument(
        "--demo", action="store_true", help="가상 도서관 질문 네 개 비교"
    )
    parser.add_argument(
        "--init-example", type=Path, metavar="DIR", help="새 폴더에 TREC 예제 복사"
    )
    parser.add_argument(
        "--report",
        type=Path,
        metavar="FILE.html",
        help="새 HTML 파일에 식별자를 제외한 집계 저장",
    )
    files = parser.add_argument_group("순위 두 개와 판정표")
    files.add_argument("--baseline", type=Path, help="기존 검색기 A의 순위")
    files.add_argument("--candidate", type=Path, help="비교 검색기 B의 순위")
    files.add_argument("--qrels", type=Path, help="질문·구절별 등급 파일")
    files.add_argument("--k", type=int, help="상위 몇 개까지 비교할지 지정")
    files.add_argument("--min-rel", type=int, help="성공으로 볼 최소 등급 (기본 1)")
    files.add_argument(
        "--order", choices=("score", "rank"), help="TREC 점수순(기본) 또는 명시 순위순"
    )
    original = parser.add_argument_group("질문별 검수 입력과 이력")
    original.add_argument("--cases", type=Path, help="원문과 A 판정이 있는 JSONL")
    original.add_argument("--answers", type=Path, help="검수 이력 JSONL")
    original.add_argument(
        "--interactive", action="store_true", help="판정하고 이력에 추가"
    )
    parser.add_argument(
        "--goal",
        choices=("rank", "scores"),
        help="표본 순위(기본) 또는 양쪽 점수까지 검수",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        help="한국어 요약(기본) 또는 검수 요청이 포함된 JSON",
    )
    parser.add_argument(
        "--require-decided", action="store_true", help="순위가 미정이면 종료 코드 3"
    )
    parser.add_argument(
        "--require-complete", action="store_true", help="점수가 미결이면 종료 코드 3"
    )
    args = parser.parse_args(argv)
    inputs = (args.baseline, args.candidate, args.qrels, args.k)
    if args.init_example:
        if any(
            value is not None and value is not False
            for key, value in vars(args).items()
            if key != "init_example"
        ):
            parser.error("--init-example은 다른 옵션 없이 사용하세요.")
    elif args.demo:
        if (
            args.cases
            or args.answers
            or args.interactive
            or any(x is not None for x in (*inputs, args.min_rel, args.order))
        ):
            parser.error("--demo에는 별도 입력과 정렬 옵션을 지정할 수 없습니다.")
    elif args.cases:
        if any(x is not None for x in (*inputs, args.min_rel, args.order)):
            parser.error("--cases에는 같은 파일의 k와 이진 판정을 사용하세요.")
        if args.interactive and not args.answers:
            parser.error("--interactive에는 --answers가 필요합니다.")
    else:
        if args.answers or args.interactive:
            parser.error("--answers와 --interactive에는 --cases가 필요합니다.")
        if None in inputs:
            parser.error("--baseline, --candidate, --qrels, --k가 모두 필요합니다.")
    args.goal = args.goal or "rank"
    args.format = args.format or "text"
    return parser, args


def _run(args):
    if args.demo:
        data = example_dir().joinpath("compare")
        return compare(
            data.joinpath("baseline.txt"),
            data.joinpath("candidate.txt"),
            data.joinpath("qrels.txt"),
            k=2,
            goal=args.goal,
        )
    if args.cases:
        answers = (
            history_path(args.cases, args.answers) if args.interactive else args.answers
        )
        sessions = prepare(args.cases, answers)
        if args.interactive:
            return review_batches(sessions, args.answers, args.goal)
        return compare_sessions(sessions, args.goal)
    return compare(
        args.baseline,
        args.candidate,
        args.qrels,
        k=args.k,
        min_rel=1 if args.min_rel is None else args.min_rel,
        order=args.order or "score",
        goal=args.goal,
    )


def compare_main(argv):
    parser, args = _parse(argv)
    try:
        if args.init_example:
            copy_example(args.init_example, comparison=True)
            print(f"비교 예제 복사 완료 — {args.init_example}")
            return
        if args.report:
            check_report(args.report, args.answers)
        state = _run(args)
        if args.report:
            html = render_comparison_report(state, demo=args.demo)
            with args.report.open("x", encoding="utf-8", newline="\n") as out:
                out.write(html)
            print(f"보고서 저장 완료 — {args.report}", file=sys.stderr)
        if args.format == "json":
            print(json.dumps(state.to_dict(), ensure_ascii=False))
        else:
            print(render_comparison(state))
        if (args.require_complete and not state.scores_complete) or (
            args.require_decided and state.winner == "undecided"
        ):
            return 3
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
