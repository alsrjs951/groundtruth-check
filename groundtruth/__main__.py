"""질문별 다음 검수 요청을 출력하거나 로컬에서 판정한다."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .cli_files import check_report, copy_example, example_dir
from .report import render_report
from .session import history_path, interact, prepare
from .summary import render_text, summarize


def parse_args():
    parser = argparse.ArgumentParser(
        prog="groundtruth-lab",
        description=__doc__,
        allow_abbrev=False,
        epilog="재정렬 함수 검사는 groundtruth-lab stress --demo, 재정렬 진단은 groundtruth-lab demo rerank, SQLite 실습은 groundtruth-lab demo sqlite, 순위 생성은 groundtruth-lab retrieve --help, 기준 고정 검사는 groundtruth-lab gate --help, 판본 기록은 groundtruth-lab snapshot --help, 판정 재사용은 groundtruth-lab audit --help, 회귀 검사는 groundtruth-lab check --help, 표본 순위 비교는 groundtruth-lab compare --help, 질문별 예제는 groundtruth-lab --demo",
    )
    parser.add_argument(
        "--version", action="version", version=f"groundtruth-lab {__version__}"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("cases", nargs="?", type=Path, help="검수 입력 JSONL")
    source.add_argument("--demo", action="store_true", help="내장 예제의 판정 5건 재생")
    source.add_argument(
        "--init-example",
        type=Path,
        metavar="DIR",
        help="새 디렉터리에 예제와 안내 복사",
    )
    parser.add_argument("--answers", type=Path, help="판정 이력 JSONL")
    parser.add_argument(
        "--interactive", action="store_true", help="판정하고 이력에 추가"
    )
    parser.add_argument(
        "--format",
        choices=("jsonl", "text", "json"),
        help="질문별 JSONL(파일 기본), 한국어 요약(예제·보고서 기본), 집계 JSON",
    )
    parser.add_argument(
        "--report",
        type=Path,
        metavar="FILE.html",
        help="새 HTML 파일에 판본별 집계 저장 (원문과 판정 이력 제외)",
    )
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="미결 질문이 있으면 결과를 출력한 뒤 종료 코드 3 반환",
    )
    args = parser.parse_args()
    if not args.cases and (args.answers or args.interactive):
        parser.error("--answers와 --interactive는 입력 파일과 함께 사용하세요.")
    if args.interactive and not args.answers:
        parser.error("--interactive에는 --answers가 필요합니다.")
    if args.init_example and (args.format or args.report or args.require_complete):
        parser.error("--init-example은 다른 옵션 없이 사용하세요.")
    args.format = args.format or ("text" if args.demo or args.report else "jsonl")
    return parser, args


def load_sessions(args):
    cases, answers = args.cases, args.answers
    if args.demo:
        data = example_dir()
        cases, answers = data.joinpath("cases.jsonl"), data.joinpath("answers.jsonl")
    if args.interactive:
        answers = history_path(cases, answers)
    return prepare(cases, answers)


def main():
    if sys.argv[1:2] == ["stress"]:
        from .stress_cli import main as stress

        return stress(sys.argv[2:])
    if sys.argv[1:2] == ["verify-rerank"]:
        from .rerank_cli import main as verify

        return verify(sys.argv[2:])
    if sys.argv[1:3] == ["demo", "rerank"]:
        from .rerank_demo import main as demo

        return demo(sys.argv[3:])
    if sys.argv[1:2] in (["demo"], ["retrieve"]):
        from .sqlite_cli import sqlite_main

        return sqlite_main(sys.argv[1], sys.argv[2:])
    if sys.argv[1:2] in (["snapshot"], ["audit"]):
        from .audit_cli import audit_main

        return audit_main(sys.argv[1], sys.argv[2:])
    if sys.argv[1:2] == ["gate"]:
        from .gate_cli import gate_main

        return gate_main(sys.argv[2:])
    if sys.argv[1:2] == ["check"]:
        from .check_cli import check_main

        return check_main(sys.argv[2:])
    if sys.argv[1:2] == ["compare"]:
        from .compare_cli import compare_main

        return compare_main(sys.argv[2:])
    parser, args = parse_args()
    try:
        if args.init_example:
            copy_example(args.init_example)
            print(
                f"예제 복사 완료 — {args.init_example} (README.md, cases.jsonl, answers.jsonl)"
            )
            return
        if args.report:
            check_report(args.report, args.answers)
        sessions = load_sessions(args)
        if args.interactive:
            interact(sessions, args.answers)
        results = [(case.review.result(), case.prior_count) for case in sessions]
        summary = summarize(results, demo=args.demo)
        if args.report:
            html = render_report(summary)
            with args.report.open("x", encoding="utf-8", newline="\n") as out:
                out.write(html)
            print(f"보고서 저장 완료 — {args.report}", file=sys.stderr)
        if args.format == "jsonl":
            for result, _ in results:
                print(json.dumps(result, ensure_ascii=False))
        elif args.format == "json":
            print(json.dumps(summary, ensure_ascii=False))
        else:
            print(render_text(summary))
        if args.require_complete and not summary["complete"]:
            return 3
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
