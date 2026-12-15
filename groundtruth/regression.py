"""고정한 질문의 Success@k 하락 여부를 판정한다. 동률은 허용한다."""

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional

from .case_comparison import case_inputs
from .comparison import ReviewRequest, _compare
from .sensitivity import Sensitivity, analyze
from .session import answer_log, prepare


def _status(low, high):
    if low >= 0:
        return "PASS"
    if high < 0:
        return "FAIL"
    return "REVIEW"


@dataclass(frozen=True)
class Regression:
    """검수 요청과 민감도 쌍에는 로컬 식별자가 있다. to_dict()에는 집계만 넣는다."""

    questions: int
    k: int
    min_rel: int
    order: str
    a_hits: tuple
    b_hits: tuple
    delta_hits: tuple
    missing_pairs: int
    reviewed: Optional[int]
    strategy: str
    budget_remaining: Optional[int]
    review_lower_bound: int
    next_reviews: tuple
    sensitivity: Optional[Sensitivity] = None

    @property
    def status(self):
        return _status(*self.delta_hits)

    @property
    def exit_code(self):
        return {"PASS": 0, "FAIL": 1, "REVIEW": 3}[self.status]

    def to_dict(self):
        result = {
            "status": self.status,
            "questions": self.questions,
            "k": self.k,
            "min_rel": self.min_rel,
            "order": self.order,
            "a_hits": list(self.a_hits),
            "b_hits": list(self.b_hits),
            "delta_hits": list(self.delta_hits),
            "missing_pairs": self.missing_pairs,
            "reviewed": self.reviewed,
            "strategy": self.strategy,
            "budget_remaining": self.budget_remaining,
            "review_lower_bound": self.review_lower_bound,
            "request_count": len(self.next_reviews),
        }
        if self.sensitivity is not None:
            result["sensitivity"] = self.sensitivity.to_dict()
        return result


def _lower_bound(state, details):
    """통과에는 하한이 −L, 하락에는 상한이 U+1만큼 움직여야 한다."""
    low, high = state.delta_hits
    if low >= 0 or high < 0:
        return 0
    # 질문별 한계비용은 감소하지 않는다. 같은 질문의 두 단위가 동률이면
    # 먼저 필요한 단위를 먼저 선택할 수 있다. 두 방향은 별도의 완성본이다.
    up = sorted(cost for d in details.values() for cost in d.raise_low)
    down = sorted(cost for d in details.values() for cost in d.lower_high)
    return min(sum(up[:-low]), sum(down[: high + 1]))


def check(
    baseline,
    candidate,
    judgments,
    *,
    k,
    min_rel=1,
    order="score",
    budget=None,
    strategy="round",
    sensitivity=False,
):
    """다음 묶음에서 최대 budget건만 요청한다. 0건으로도 상태는 계산한다."""
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("검수 예산은 0 이상의 정수여야 합니다.")
    if strategy not in ("round", "short"):
        raise ValueError("검수 순서는 round 또는 short입니다.")
    if not isinstance(sensitivity, bool):
        raise ValueError("sensitivity must be a boolean.")
    rows = [] if sensitivity else None
    state, details = _compare(
        baseline,
        candidate,
        judgments,
        k=k,
        min_rel=min_rel,
        goal="rank",
        order=order,
        collect=True,
        sensitivity_rows=rows,
    )

    def priority(request):
        info = details[request.qid]
        if strategy == "short":
            return info.remaining, info.rank, request.qid
        return info.seen, request.qid

    requests = ()
    if _status(*state.delta_hits) == "REVIEW":
        requests = tuple(sorted(state.next_reviews, key=priority)[:budget])
    return Regression(
        questions=state.questions,
        k=state.k,
        min_rel=state.min_rel,
        order=state.order,
        a_hits=state.a_hits,
        b_hits=state.b_hits,
        delta_hits=state.delta_hits,
        missing_pairs=state.missing_pairs,
        reviewed=state.reviewed,
        strategy=strategy,
        budget_remaining=budget,
        review_lower_bound=_lower_bound(state, details),
        next_reviews=requests,
        sensitivity=analyze(rows, state) if sensitivity else None,
    )


def _check_sessions(sessions, budget, strategy, sensitivity=False):
    a, b, judgments, k, counts, tasks = case_inputs(sessions)
    result = check(
        a, b, judgments, k=k, budget=budget, strategy=strategy, sensitivity=sensitivity
    )
    requests = []
    for request in result.next_reviews:
        task = tasks[request.qid]
        if not task or task["sid"] != request.sid:
            raise ValueError("질문별 요청과 회귀 검사 요청이 일치하지 않습니다.")
        requests.append(ReviewRequest(**task))
    return replace(result, next_reviews=tuple(requests), reviewed=sum(counts.values()))


def check_cases(
    cases, answers=None, *, budget=None, strategy="round", sensitivity=False
):
    """기존 질문·이력 파일을 수정하지 않고 회귀 여부를 확인한다."""
    sessions = prepare(Path(cases), Path(answers) if answers is not None else None)
    return _check_sessions(sessions, budget, strategy, sensitivity)


def review_regression(sessions, path, budget, strategy, sensitivity=False):
    """한 건마다 재검사한다. 예산은 이번 실행에서 추가한 판정만 센다."""
    result = _check_sessions(sessions, budget, strategy, sensitivity)
    if not result.next_reviews:
        return result
    by_id = {case.review.result()["qid"]: case for case in sessions}
    with answer_log(path) as record:
        while result.next_reviews:
            if record(by_id[result.next_reviews[0].qid]) in ("?", "q"):
                break
            if budget is not None:
                budget -= 1
            result = _check_sessions(sessions, budget, strategy, sensitivity)
    return result
