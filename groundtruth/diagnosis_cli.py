"""Render public counts and optionally publish one private local result."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


class DetailError(ValueError):
    """A static message safe to display on failure."""


def diagnosis_json(argv):
    """Recognize an explicit diagnostic JSON request even on parse errors."""
    diagnostic = any(
        a.split("=", 1)[0] in ("--diagnose", "--details", "--rerank-window")
        for a in argv
    )
    return diagnostic and (
        "--format=json" in argv
        or any(a == "--format" and b == "json" for a, b in zip(argv, argv[1:]))
    )


def add_diagnosis(parser):
    parser.add_argument(
        "--diagnose",
        action="store_true",
        help="Find minimum reranking windows at fixed k. Keep the actual verdict.",
    )
    parser.add_argument(
        "--details",
        type=Path,
        metavar="NEW.json",
        help="With --diagnose, save private per-query evidence locally. Never use in CI.",
    )


def validate_details(args):
    if args.details is not None and (
        not args.diagnose
        or args.format == "markdown"
        or args.details.suffix.lower() != ".json"
        or "CI" in os.environ
        or "GITHUB_ACTIONS" in os.environ
    ):
        raise DetailError(
            "Use --details NEW.json only with --diagnose in a local text or JSON check."
        )


def write_details(path, result, *, gate=None):
    """Link a finished private file into place, without replacing any entry."""
    rows = result.diagnosis.queries if result is not None else ()
    record = {
        "version": 1,
        "scope": "base" if gate else "check",
        "status": gate.status if gate else result.status,
        "changes": list(gate.changes) if gate else [],
        "comparison": result.to_dict() if result is not None else None,
        "queries": [row.to_local_dict() for row in rows],
    }
    try:
        if path.parent.is_symlink():
            raise ValueError
        with TemporaryDirectory(dir=path.parent) as temp:
            pending = Path(temp) / "result"
            fd = os.open(pending, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w", encoding="ascii", newline="\n") as out:
                json.dump(record, out, ensure_ascii=True, sort_keys=True)
                out.write("\n")
            os.link(pending, path)
    except (OSError, ValueError, NotImplementedError):
        raise DetailError(
            "Use a new .json file inside a trusted local folder with hard link support."
        ) from None


def diagnosis_lines(result, *, markdown=False, base=False):
    if result is None or result.diagnosis is None:
        return []
    data = result.diagnosis
    if not (markdown or base):
        tips = {
            "NONE": "현재 순위가 통과합니다. 개별 질문의 손실도 확인하세요.",
            "TRY_RERANK": "후보 안에서 재정렬을 시도하고 실제 순위를 다시 검사하세요.",
            "CHECK_LABELS": "후보 목록의 미판정을 확인하세요. 통과를 보장할 수 없습니다.",
            "EXPAND_POOL": "이 목록에서는 불가능합니다. 검색과 내보낸 후보 범위를 확인하세요.",
        }
        return [
            "",
            f"재정렬 진단 · 상위 {result.k}개 고정 · 후보 최대 {data.max_candidates}개",
            f"모든 질문의 하락 확정 {data.confirmed_losses}개 · 하락 미확정 {data.at_risk}개",
            f"가능 깊이 {data.possible_depth or '없음'} · 보장 깊이 {data.guaranteed_depth or '없음'}",
            tips[data.action],
            "통과하는 순서가 존재하는지 계산한 값입니다. 현재 판정은 유지됩니다.",
        ]

    tips = {
        "NONE": "The current order passes. Check individual losses too.",
        "TRY_RERANK": "Try reranking the candidate pool and recheck the actual order.",
        "CHECK_LABELS": "Check the unjudged candidates. No fixed order guarantees a pass yet.",
        "EXPAND_POOL": "No order can pass. Check retrieval and the export limit.",
    }
    heading = f"Reranking at fixed Success@{result.k}"
    if base:
        heading += " (base rules only)"
    possible = data.possible_depth or "none"
    guaranteed = data.guaranteed_depth or "none"
    if markdown:
        return [
            "",
            "#### " + heading,
            "",
            "| Minimum window, some completion | Minimum window, all completions | Longest list | Confirmed losses | At risk |",
            "| ---: | ---: | ---: | ---: | ---: |",
            f"| {possible} | {guaranteed} | {data.max_candidates} | {data.confirmed_losses} | {data.at_risk} |",
            "",
            tips[data.action],
            "",
            "Loss counts cover all queries. Feasibility does not change the actual decision.",
        ]
    return [
        "",
        heading,
        "",
        f"Across all queries · confirmed losses {data.confirmed_losses} · at risk {data.at_risk}",
        f"Minimum window · some completion {possible} · "
        f"all completions {guaranteed} · longest list {data.max_candidates}",
        tips[data.action],
        "This tests whether an order exists. The actual decision is unchanged.",
    ]
