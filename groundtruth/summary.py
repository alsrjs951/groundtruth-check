"""판본과 검색 깊이별로 검수량과 확정된 성공 여부만 집계한다."""

from . import __version__

REASONS = {
    "shared_positive": "A와 B에 공통으로 정답이 있음",
    "new_positive": "B에서 추가 검수로 정답을 찾음",
    "exhausted": "B 상위 결과에 정답이 없음",
    "pending": "추가 판정 필요",
}
SUCCESS = "성공은 상위 결과에 단독으로 답할 수 있는 문장이 하나 이상 있다는 뜻입니다."
METHOD = (
    "합동 검수는 두 설정의 상위 결과를 모두 확인합니다. "
    "선택적 검수는 B의 성공 여부가 정해지면 멈춥니다."
)
LIMIT = "미판정 문장에도 정답이 있을 수 있습니다. 다른 지표나 검색기에 쓰기 전에 다시 확인하세요."
UNIT = "검수량은 질문과 문장의 쌍으로 셉니다. 절감률은 사람의 소요 시간을 나타내지 않습니다."


def _group(snapshot, k, rows):
    reasons = dict.fromkeys(REASONS, 0)
    prior = reviewed = skipped = unresolved = 0
    for result, prior_count in rows:
        reasons[result["reason"]] += 1
        prior += prior_count
        reviewed += len(result["reviewed"])
        if result["reason"] == "pending":
            unresolved += len(result["unjudged"])
        else:
            skipped += len(result["unjudged"])

    candidates = reviewed + skipped + unresolved
    joint = prior + candidates
    final = None
    if not reasons["pending"]:
        a = sum(r["a_hit"] for r, _ in rows)
        b = sum(r["b_hit"] for r, _ in rows)
        both = sum(r["a_hit"] * r["b_hit"] for r, _ in rows)
        final = {
            "a_hits": a,
            "b_hits": b,
            "a_success": a / len(rows),
            "b_success": b / len(rows),
            "a_only_hits": a - both,
            "b_only_hits": b - both,
            "additional_reduction": skipped / candidates if candidates else None,
            "total_reduction": skipped / joint if joint else None,
        }
    return {
        "snapshot": snapshot,
        "k": k,
        "questions": len(rows),
        "reasons": reasons,
        "pairs": {
            "prior": prior,
            "candidates": candidates,
            "reviewed": reviewed,
            "skipped": skipped,
            "unresolved": unresolved,
            "joint": joint,
            "judged": prior + reviewed,
        },
        "final": final,
    }


def summarize(results, *, demo=False):
    """(질문별 결과, A의 판정 수)를 받아 입력 순서대로 묶는다."""
    buckets = {}
    for result, prior_count in results:
        key = result["snapshot"], result["k"]
        buckets.setdefault(key, []).append((result, prior_count))
    groups = [_group(*key, rows) for key, rows in buckets.items()]
    return {
        "schema_version": 1,
        "tool_version": __version__,
        "demo": demo,
        "complete": all(g["final"] is not None for g in groups),
        "groups": groups,
    }


def percentage(ratio):
    if ratio is None:
        return "해당 없음"
    return f"{ratio * 100:.2f}".rstrip("0").rstrip(".") + "%"


def display_name(value):
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def render_text(summary):
    lines = ["GroundTruth Lab" + ("  /  가상 예제" if summary["demo"] else "")]
    for group in summary["groups"]:
        n, k = group["questions"], group["k"]
        pending = group["reasons"]["pending"]
        pairs, final = group["pairs"], group["final"]
        lines.extend(
            [
                "",
                f"판본 {display_name(group['snapshot'])}  /  상위 {k}개",
                f"질문 {n}개 중 {n - pending}개 완료 · {pending}개 미결",
            ]
        )
        if final:
            lines.extend(
                [
                    f"Success@{k}  A {final['a_hits']}/{n} ({percentage(final['a_success'])})"
                    f"  B {final['b_hits']}/{n} ({percentage(final['b_success'])})",
                    f"A만 성공 {final['a_only_hits']}개 · B만 성공 {final['b_only_hits']}개",
                    f"추가 검수 {pairs['candidates']} → {pairs['reviewed']}건"
                    f"  절감률 {percentage(final['additional_reduction'])}",
                    f"기존 포함 {pairs['joint']} → {pairs['judged']}건"
                    f"  절감률 {percentage(final['total_reduction'])}",
                ]
            )
        else:
            lines.extend(
                [
                    "성공률과 절감률은 보류합니다. 같은 입력과 판정 이력으로 검수를 이어가세요.",
                    f"B 전용 후보 {pairs['candidates']}건 · 미결 질문에 남은 후보 최대 {pairs['unresolved']}건",
                ]
            )
        lines.append(
            f"기존 판정 {pairs['prior']}건 · 추가 판정 {pairs['reviewed']}건"
            f" · 완료한 질문에서 생략 {pairs['skipped']}건"
        )
    return "\n".join([*lines, "", SUCCESS, METHOD, LIMIT, UNIT])
