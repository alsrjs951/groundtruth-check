"""명령줄과 HTML에서 공통으로 쓰는 비교 결과 설명."""

WINNERS = {"A": "A 우세", "B": "B 우세", "tie": "동률", "undecided": "미정"}
ORDERS = {"score": "TREC 점수순", "rank": "TREC 순위순", "provided": "입력 목록순"}


def span(bounds, *, signed=False):
    low, high = bounds

    def display(n):
        return f"{n:+d}" if signed and n else str(n)

    if low == high:
        return display(low)
    return f"{display(low)}~{display(high)}"


def rate(bounds, *, delta=False):
    low, high = bounds

    def display(value):
        return format(value * 100, "+.2f" if delta and value else ".2f")

    result = display(low)
    if low != high:
        result += " ~ " + display(high)
    return result + ("%p" if delta else "%")


def margin(state):
    if state.safe_errors is None:
        return "엄격한 우세가 없어 판정 오류 여유를 계산하지 않습니다."
    if state.safe_errors == 0:
        return "판정 오류 여유 0건 · 한 건만 바뀌어도 우세를 보장할 수 없습니다."
    return f"판정 오류 여유 {state.safe_errors}건 · 이만큼 바뀌어도 우세가 유지됩니다."


def action(state):
    if state.scores_complete:
        return "두 점수가 확정됐습니다. 미판정이 남아도 추가 검수는 필요 없습니다."
    if not state.next_reviews:
        return "표본 순위가 확정됐습니다. 점수까지 필요하면 --goal scores로 계속하세요."
    if state.reviewed is not None:
        return "다음 묶음을 검수하려면 --interactive와 --answers를 함께 사용하세요."
    return "--format json의 next_reviews를 확인하고 판정표에 반영한 뒤 다시 실행하세요."


def render_comparison(state):
    goal = "순위" if state.goal == "rank" else "점수"
    verdict = "확정" if state.scores_complete else "미결"
    lines = [
        f"Success@{state.k} · 질문 {state.questions}개 · 등급 {state.min_rel} 이상 · {ORDERS[state.order]}",
        f"표본 순위  {WINNERS[state.winner]}    점수 {verdict} · 미결 질문 {state.pending_questions}개",
        f"A 성공  {span(state.a_hits)}개  {rate(state.success_range['A'])}",
        f"B 성공  {span(state.b_hits)}개  {rate(state.success_range['B'])}",
        f"B−A 차이  {span(state.delta_hits, signed=True)}개  {rate(state.delta_range, delta=True)}",
        margin(state),
        f"판정 {state.known_pairs}건 · 미판정 {state.missing_pairs}건 (공통 구절은 한 번만 계산)",
    ]
    if state.reviewed is not None:
        lines.append(f"이력의 추가 판정 {state.reviewed}건")
    lines.extend(
        [
            f"검수 목표  {goal} · 다음 묶음 {len(state.next_reviews)}건",
            action(state),
            "현재 표본과 판정 기준에 한정한 결과입니다.",
        ]
    )
    return "\n".join(lines)
