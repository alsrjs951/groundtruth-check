"""고정한 질문의 Success@k 하락 여부를 판정한다. 동률은 허용한다."""

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Optional

from .case_comparison import case_inputs
from .comparison import ReviewRequest, _compare
from .diagnosis import Depths, Diagnosis
from .protection import Protection, decision, normalize, summarize
from .sensitivity import Sensitivity, analyze
from .session import answer_log, prepare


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
    next_reviews: tuple = field(repr=False)
    sensitivity: Optional[Sensitivity] = None
    protection: Optional[Protection] = None
    diagnosis: Optional[Diagnosis] = field(default=None, repr=False)

    @property
    def status(self):
        return decision(self.delta_hits, self.protection)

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
        if self.protection is not None:
            result["protection"] = self.protection.to_dict()
        if self.sensitivity is not None:
            result["sensitivity"] = self.sensitivity.to_dict()
        if self.diagnosis is not None:
            result["diagnosis"] = self.diagnosis.to_dict()
        return result


def _lower_bound(bounds, details, at_risk):
    """Cheapest certificate of either decision, assuming favorable answers."""
    low, high = bounds
    # Passing requires every protected lower bound to reach at least zero.
    # Pay for these first units once, then fill any remaining overall gap.
    required = sum(details[q].raise_low[0] for q in at_risk)
    up = sorted(
        cost
        for q, info in details.items()
        for cost in info.raise_low[int(q in at_risk) :]
    )
    costs = [required + sum(up[: max(0, -low - len(at_risk))])]
    # Failing requires either one protected upper bound or the total below 0.
    costs.extend(sum(details[q].lower_high) for q in at_risk)
    if low < 0:
        down = sorted(cost for d in details.values() for cost in d.lower_high)
        costs.append(sum(down[: high + 1]))
    return min(costs)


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
    protected_queries=None,
    diagnose=False,
):
    """Check the actual order. Set diagnose=True to analyze its reranking windows."""
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("검수 예산은 0 이상의 정수여야 합니다.")
    if strategy not in ("round", "short"):
        raise ValueError("검수 순서는 round 또는 short입니다.")
    if not isinstance(sensitivity, bool):
        raise ValueError("sensitivity must be a boolean.")
    if not isinstance(diagnose, bool):
        raise ValueError("diagnose must be a boolean.")
    spans = dict.fromkeys(normalize(protected_queries))
    rows = [] if sensitivity else None
    depths = Depths(k, min_rel, spans) if diagnose else None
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
        protected_spans=spans,
        depths=depths,
    )
    protection = summarize(state.delta_hits, spans)
    at_risk = {q for q, (lo, hi) in spans.items() if lo < 0 <= hi}

    def priority(request):
        info = details[request.qid]
        later = request.qid not in at_risk
        if strategy == "short":
            return later, info.remaining, info.rank, request.qid
        return later, info.seen, request.qid

    requests = ()
    minimum = 0
    if decision(state.delta_hits, protection) == "REVIEW":
        candidates = state.next_reviews
        # If every protected query keeps its hit, each at-risk lower
        # bound rises from -1 to at least 0. When this alone covers the
        # total, no other query can change the combined decision.
        if state.delta_hits[0] + len(at_risk) >= 0:
            candidates = (r for r in candidates if r.qid in at_risk)
        requests = tuple(sorted(candidates, key=priority)[:budget])
        minimum = _lower_bound(state.delta_hits, details, at_risk)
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
        review_lower_bound=minimum,
        next_reviews=requests,
        protection=protection,
        sensitivity=analyze(rows, state, spans, protection) if sensitivity else None,
        diagnosis=depths.finish() if depths is not None else None,
    )


def _check_sessions(
    sessions, budget, strategy, sensitivity=False, protected_queries=None
):
    a, b, judgments, k, counts, tasks = case_inputs(sessions)
    result = check(
        a,
        b,
        judgments,
        k=k,
        budget=budget,
        strategy=strategy,
        sensitivity=sensitivity,
        protected_queries=protected_queries,
    )
    requests = []
    for request in result.next_reviews:
        task = tasks[request.qid]
        if not task or task["sid"] != request.sid:
            raise ValueError("질문별 요청과 회귀 검사 요청이 일치하지 않습니다.")
        requests.append(ReviewRequest(**task))
    return replace(result, next_reviews=tuple(requests), reviewed=sum(counts.values()))


def check_cases(
    cases,
    answers=None,
    *,
    budget=None,
    strategy="round",
    sensitivity=False,
    protected_queries=None,
):
    """기존 질문·이력 파일을 수정하지 않고 회귀 여부를 확인한다."""
    sessions = prepare(Path(cases), Path(answers) if answers is not None else None)
    return _check_sessions(sessions, budget, strategy, sensitivity, protected_queries)


def review_regression(
    sessions, path, budget, strategy, sensitivity=False, protected_queries=None
):
    """한 건마다 재검사한다. 예산은 이번 실행에서 추가한 판정만 센다."""
    result = _check_sessions(sessions, budget, strategy, sensitivity, protected_queries)
    if not result.next_reviews:
        return result
    by_id = {case.review.result()["qid"]: case for case in sessions}
    with answer_log(path) as record:
        while result.next_reviews:
            if record(by_id[result.next_reviews[0].qid]) in ("?", "q"):
                break
            if budget is not None:
                budget -= 1
            result = _check_sessions(
                sessions, budget, strategy, sensitivity, protected_queries
            )
    return result
