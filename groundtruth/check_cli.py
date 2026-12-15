"""같은 질문에서 검색 성공 수가 감소했는지 검사한다."""

import argparse
import json
import os
from pathlib import Path

from .demo_search import VARIANTS, inputs, write_example
from .diagnosis_cli import (
    DetailError,
    add_diagnosis,
    diagnosis_json,
    diagnosis_lines,
    validate_details,
    write_details,
)
from .protection import ProtectionError, read_protected
from .regression import check, check_cases, review_regression
from .session import history_path, prepare


class _CheckParser(argparse.ArgumentParser):
    # argparse의 기본 진단에는 잘못된 인수나 값이 그대로 들어갈 수 있다.
    aggregate = False
    protected = False
    diagnosing = False
    diagnostic_json = False

    def error(self, message):
        if self.aggregate:
            print(
                "### ERROR · Retrieval check\n\nCheck the inputs and options locally. No decision."
            )
            self.exit(2)
        if self.diagnostic_json:
            print(
                json.dumps(
                    {
                        "status": "ERROR",
                        "message": "Check the diagnosis options and files locally.",
                    }
                )
            )
            self.exit(2)
        if self.diagnosing:
            self.exit(
                2,
                "ERROR · Check the diagnosis options and files locally. No decision.\n",
            )
        if self.protected:
            self.exit(
                2,
                "ERROR · Check inputs, options and protected query IDs locally. No decision.\n",
            )
        super().error(message)


def _parse(argv):
    parser = _CheckParser(
        prog="groundtruth-lab check",
        description=__doc__,
        allow_abbrev=False,
        epilog="PASS 0 · FAIL 1 · 입력 오류 2 · REVIEW 3. 기본 검사는 동률을 허용합니다.",
    )
    parser.aggregate = "--format=markdown" in argv or any(
        a == "--format" and b == "markdown" for a, b in zip(argv, argv[1:])
    )
    protected = sum(arg.split("=", 1)[0] == "--protect-queries" for arg in argv)
    parser.protected = bool(protected)
    flags = [s.split("=", 1)[0] for s in argv if s.startswith("--")]
    parser.diagnosing = "--diagnose" in flags or "--details" in flags
    parser.diagnostic_json = diagnosis_json(argv)
    if parser.diagnosing and len(set(flags)) != len(flags):
        parser.error("Repeated option")
    if protected > 1:
        parser.error("Repeated protected query option")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--demo", nargs="?", choices=VARIANTS, const="improved", help="가상 도움말 검색"
    )
    source.add_argument(
        "--init-example",
        type=Path,
        metavar="DIR",
        help="새 폴더에 가상 순위와 판정표 생성",
    )
    source.add_argument("--baseline", type=Path, help="기존 검색기 A의 순위")
    source.add_argument("--cases", type=Path, help="원문과 A의 판정이 있는 기존 JSONL")
    runs = parser.add_argument_group("순위 파일 검사")
    runs.add_argument("--candidate", type=Path, help="변경한 검색기 B의 순위")
    runs.add_argument("--qrels", type=Path, help="구절 등급 파일")
    runs.add_argument("--k", type=int, help="상위 몇 개까지 볼지 지정")
    runs.add_argument("--min-rel", type=int, help="성공으로 볼 최소 등급 (기본 1)")
    runs.add_argument(
        "--order",
        choices=("score", "rank"),
        help="TREC의 점수순(기본) 또는 명시 순위순",
    )
    parser.add_argument(
        "--protect-queries",
        type=Path,
        metavar="FILE",
        help="성공을 잃으면 안 되는 질문의 qid만 한 줄씩 담은 JSONL",
    )
    local = parser.add_argument_group("로컬 검수")
    local.add_argument("--answers", type=Path, help="--cases에서 재생할 검수 이력")
    local.add_argument(
        "--interactive",
        action="store_true",
        help="--cases 원문을 보고 한 건씩 이력에 추가",
    )
    local.add_argument(
        "--budget", type=int, help="이번 실행의 추가 검수 또는 요청 상한 (0 이상)"
    )
    local.add_argument(
        "--strategy",
        choices=("round", "short"),
        help="덜 검수한 질문 우선(기본) 또는 잔여 후보가 적은 질문 우선",
    )
    local.add_argument(
        "--requests", type=Path, help="새 로컬 JSONL 파일에 다음 묶음의 ID 저장"
    )
    parser.add_argument(
        "--format", choices=("text", "json", "markdown"), help="식별자를 제외한 집계"
    )
    parser.add_argument(
        "--sensitivity",
        action="store_true",
        help="관측 판정을 바꾸면 결론이 달라지는지 검사",
    )
    add_diagnosis(parser)
    args = parser.parse_args(argv)
    if args.diagnose and (args.cases or args.requests):
        parser.error("Use a ranking or demo without a separate request file.")
    if parser.aggregate and (
        args.interactive or args.requests or args.format != "markdown"
    ):
        parser.error(
            "Markdown 요약에는 로컬 검수나 다른 출력 형식을 함께 쓸 수 없습니다."
        )
    file_options = (args.candidate, args.qrels, args.k, args.min_rel, args.order)
    if args.init_example:
        if any(
            v is not None and v is not False
            for k, v in vars(args).items()
            if k != "init_example"
        ):
            parser.error("--init-example은 다른 옵션 없이 사용하세요.")
    if args.baseline:
        if None in (args.candidate, args.qrels, args.k):
            parser.error("--baseline, --candidate, --qrels, --k가 모두 필요합니다.")
    elif any(value is not None for value in file_options):
        parser.error("순위 파일 옵션에는 --baseline이 필요합니다.")
    if not args.cases and (args.answers or args.interactive):
        parser.error("검수 이력에는 --cases가 필요합니다.")
    if args.interactive and (not args.answers or args.requests):
        parser.error("직접 검수에는 --answers를 지정하고 --requests를 빼세요.")
    if args.budget is not None and args.budget < 0:
        parser.error("검수 예산은 0 이상이어야 합니다.")
    args.strategy = args.strategy or "round"
    return parser, args


def _run(args):
    protected = read_protected(args.protect_queries)
    if args.demo:
        return check(
            *inputs(args.demo),
            k=1,
            budget=args.budget,
            strategy=args.strategy,
            sensitivity=args.sensitivity,
            protected_queries=protected,
            diagnose=args.diagnose,
        )
    if args.interactive:
        answers = history_path(args.cases, args.answers)
        return review_regression(
            prepare(args.cases, answers),
            args.answers,
            args.budget,
            args.strategy,
            args.sensitivity,
            protected_queries=protected,
        )
    if args.cases:
        return check_cases(
            args.cases,
            args.answers,
            budget=args.budget,
            strategy=args.strategy,
            sensitivity=args.sensitivity,
            protected_queries=protected,
        )
    return check(
        args.baseline,
        args.candidate,
        args.qrels,
        k=args.k,
        min_rel=1 if args.min_rel is None else args.min_rel,
        order=args.order or "score",
        budget=args.budget,
        strategy=args.strategy,
        sensitivity=args.sensitivity,
        protected_queries=protected,
        diagnose=args.diagnose,
    )


def _requests(path, requests):
    # 새 파일에만 쓴다. 기존 경로나 링크를 덮어쓰지 않는다.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as out:
        for request in requests:
            print(json.dumps(request.to_dict(), ensure_ascii=False), file=out)


def _sensitivity_lines(result, markdown=False):
    analysis = result.sensitivity
    if analysis is None:
        return []
    if analysis.pending:
        return [
            "",
            "Sensitivity pending until the decision is fixed."
            if markdown
            else "결론이 정해진 뒤 판정 민감도를 계산합니다.",
        ]
    cost = analysis.minimum_changes
    if markdown:
        value = "impossible" if cost is None else str(cost)
        return [
            "",
            "#### Judgment sensitivity",
            "",
            "| Known pairs | Reverse with one edit | Reopen with one edit | Minimum edits for a possible opposite outcome |",
            "| ---: | ---: | ---: | ---: |",
            f"| {analysis.known_pairs} | {len(analysis.reverse)} | {len(analysis.reopen)} | {value} |",
            "",
            "An edit crosses the relevance threshold. Unknown grades may take either value. "
            "An influential grade can be correct.",
        ]
    value = "불가능" if cost is None else f"{cost}건"
    return [
        "",
        f"판정 {analysis.known_pairs}건 · 한 건 수정 시 반전 {len(analysis.reverse)}건 "
        f"· 보류 복귀 {len(analysis.reopen)}건",
        f"미판정을 자유롭게 채울 때 반대 결과에 필요한 최소 수정 수 {value}",
        "결론에 영향을 주는 판정도 올바른 답일 수 있습니다.",
    ]


def _summary(result):
    budget = result.budget_remaining
    low, high = result.delta_hits
    message = {
        "PASS": "이 표본에서 성공 수가 감소하지 않습니다. 동률도 통과합니다.",
        "FAIL": "이 표본에서 성공 수가 감소합니다. 변경을 검토하세요.",
        "REVIEW": "아직 감소 여부를 알 수 없습니다. 판정을 추가한 뒤 다시 검사하세요.",
    }
    protection = result.protection
    if protection:
        message["PASS"] = "전체 성공 수가 줄지 않고 지정 질문의 성공도 유지됩니다."
        if protection.confirmed_losses:
            message["FAIL"] = "기존에 성공한 지정 질문에서 정답을 찾지 못합니다."
        if protection.unresolved:
            message["REVIEW"] = "지정 질문의 하락 여부를 확인할 판정이 더 필요합니다."
    span = f"{low:+d}" if low == high else f"{low:+d}~{high:+d}"
    lines = [
        f"{result.status}  Success@{result.k} · {result.questions}개 질문 · B−A {span}개",
        message[result.status],
    ]
    if protection:
        lines.append(
            f"전체 {protection.overall} · 지정 {protection.status} · 지정 질문 {protection.queries}개 "
            f"· 하락 확정 {protection.confirmed_losses}개 · 하락 미확정 {protection.unresolved}개"
        )
    if result.status == "REVIEW":
        lines.append(
            f"필요한 추가 검수 하한 {result.review_lower_bound}건 · 다음 요청 {len(result.next_reviews)}건"
        )
        if budget is not None and result.review_lower_bound > budget:
            lines.append(
                "남은 예산만으로 확정할 수 없습니다. 보류해도 판정은 유지됩니다."
            )
    return "\n".join(lines + _sensitivity_lines(result) + diagnosis_lines(result))


def _markdown(result):
    """정수와 고정 문구만 쓴다. 경로, 질문, 구절, 판정 ID는 제외한다."""
    message = {
        "PASS": "No drop on this sample. Ties pass.",
        "FAIL": "Fewer successful queries on this sample. Inspect the change.",
        "REVIEW": "A drop is still possible. Review locally and rerun.",
    }
    protection = result.protection
    if protection:
        message["PASS"] = "No drop in total hits or loss on a protected query."
        if protection.confirmed_losses:
            message["FAIL"] = "A protected query lost its last qualifying hit."
        if protection.unresolved:
            message["REVIEW"] = "A protected query could lose its hit. Review locally."
    low, high = result.delta_hits
    lines = [
        f"### {result.status} · Success@{result.k}",
        "",
        message[result.status],
        "",
        "| Queries | A hits | B hits | B − A hits |",
        "| ---: | ---: | ---: | ---: |",
        f"| {result.questions} | [{result.a_hits[0]}, {result.a_hits[1]}] "
        f"| [{result.b_hits[0]}, {result.b_hits[1]}] | [{low:+d}, {high:+d}] |",
    ]
    if protection:
        lines += [
            "",
            "| Overall | Protection | Protected queries | Confirmed losses | Possible losses (unconfirmed) |",
            "| --- | --- | ---: | ---: | ---: |",
            f"| {protection.overall} | {protection.status} | {protection.queries} "
            f"| {protection.confirmed_losses} | {protection.unresolved} |",
        ]
    if result.status == "REVIEW":
        lines += [
            "",
            f"At least {result.review_lower_bound} more judgment(s) needed in the best case.",
        ]
    return "\n".join(
        lines
        + _sensitivity_lines(result, True)
        + diagnosis_lines(result, markdown=True)
    )


def check_main(argv):
    parser, args = _parse(argv)
    try:
        validate_details(args)
        if args.init_example:
            write_example(args.init_example)
            print("새 폴더에 예제 순위와 판정표를 저장했습니다.")
            return 0
        result = _run(args)
        if args.details:
            write_details(args.details, result)
        if args.requests:
            _requests(args.requests, result.next_reviews)
        if args.format == "json":
            print(json.dumps(result.to_dict(), ensure_ascii=False))
        elif args.format == "markdown":
            print(_markdown(result))
        else:
            print(_summary(result))
        return result.exit_code
    except (ProtectionError, DetailError) as exc:
        if parser.diagnostic_json:
            print(json.dumps({"status": "ERROR", "message": str(exc)}))
            return 2
        if parser.aggregate:
            print(f"### ERROR · Retrieval check\n\n{exc} No decision.")
            return 2
        parser.exit(2, f"ERROR · {exc} No decision.\n")
    except (OSError, ValueError, OverflowError, RecursionError):
        # 파일 경로와 판정 ID를 CI 로그에 기록하지 않는다.
        parser.error(
            "입력 형식, 질문 집합, 검수 이력과 경로를 확인하세요. 출력에는 새 경로가 필요합니다."
        )
