"""고정된 질문 표본의 Success@k와 B−A 차이의 가능한 양 끝을 계산한다."""

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import product
from typing import NamedTuple, Optional

from .formats import read_judgments, read_run


def _winner(low, high):
    if low > 0:
        return "B"
    if high < 0:
        return "A"
    if low == high == 0:
        return "tie"
    return "undecided"


@dataclass(frozen=True)
class ReviewRequest:
    qid: str
    sid: str
    task: Optional[str] = None

    def to_dict(self):
        row = {"qid": self.qid, "sid": self.sid}
        if self.task is not None:
            row["task"] = self.task
        return row


@dataclass(frozen=True)
class Comparison:
    """성공 수와 차이의 경계는 정수다. 비율은 표시용으로만 계산한다."""

    questions: int
    k: int
    min_rel: int
    goal: str
    a_hits: tuple
    b_hits: tuple
    delta_hits: tuple
    known_pairs: int
    missing_pairs: int
    pending_questions: int
    next_reviews: tuple
    reviewed: Optional[int] = None
    order: str = "provided"

    @property
    def winner(self):
        return _winner(*self.delta_hits)

    @property
    def safe_errors(self):
        """알려진 질문·구절 판정 중 이만큼 바뀌어도 엄격한 우세가 유지된다."""
        low, high = self.delta_hits
        gap = max(low, -high)
        return gap - 1 if gap > 0 else None

    @property
    def scores_complete(self):
        return self.pending_questions == 0

    @property
    def success_range(self):
        return {
            "A": tuple(hit / self.questions for hit in self.a_hits),
            "B": tuple(hit / self.questions for hit in self.b_hits),
        }

    @property
    def delta_range(self):
        return tuple(hit / self.questions for hit in self.delta_hits)

    def to_dict(self):
        """JSON 직렬화 가능한 새 사전. 검수용 ID는 다음 묶음에만 포함한다."""
        return {
            "questions": self.questions,
            "k": self.k,
            "min_rel": self.min_rel,
            "goal": self.goal,
            "order": self.order,
            "winner": self.winner,
            "scores_complete": self.scores_complete,
            "a_hits": list(self.a_hits),
            "b_hits": list(self.b_hits),
            "delta_hits": list(self.delta_hits),
            "success_range": {s: list(r) for s, r in self.success_range.items()},
            "delta_range": list(self.delta_range),
            "known_pairs": self.known_pairs,
            "missing_pairs": self.missing_pairs,
            "pending_questions": self.pending_questions,
            "safe_errors": self.safe_errors,
            "reviewed": self.reviewed,
            "next_reviews": [request.to_dict() for request in self.next_reviews],
        }


def _valid_id(value):
    return (
        isinstance(value, str)
        and bool(value)
        and value.isprintable()
        and value.strip() == value
    )


def _validate(baseline, candidate, judgments):
    if not all(isinstance(x, Mapping) for x in (baseline, candidate, judgments)):
        raise ValueError("순위 두 개와 판정표를 사전으로 전달하세요.")
    if not baseline or baseline.keys() != candidate.keys():
        raise ValueError("순위의 질문 집합은 같고 비어 있지 않아야 합니다.")
    if not judgments.keys() <= baseline.keys():
        raise ValueError("순위에 없는 질문의 판정입니다.")
    for qid, a in baseline.items():
        if not _valid_id(qid):
            raise ValueError("잘못된 질문 ID입니다.")
        for ids in (a, candidate[qid]):
            if (
                not isinstance(ids, (tuple, list))
                or not all(map(_valid_id, ids))
                or len(ids) != len(set(ids))
            ):
                raise ValueError("구절 ID는 중복 없는 문자열 목록이어야 합니다.")
        labels = judgments.get(qid, {})
        if not isinstance(labels, Mapping) or not all(
            _valid_id(sid) and type(grade) is int and grade >= -1
            for sid, grade in labels.items()
        ):
            raise ValueError("구절별 판정은 −1 또는 0 이상의 정수여야 합니다.")


def _bounds(a, b, known):
    """세 독립 집합에서 성공 여부만 조합한다. 공통 판정은 하나의 변수다."""

    def choices(group):
        if any(known.get(sid) for sid in group):
            return (1,)
        return (0,) if group <= known.keys() else (0, 1)

    values = product(choices(a & b), choices(a - b), choices(b - a))
    outcomes = [(both or x, both or y) for both, x, y in values]
    a_hits, b_hits = zip(*outcomes)
    deltas = [y - x for x, y in outcomes]
    return tuple((min(items), max(items)) for items in (a_hits, b_hits, deltas))


class _ReviewInfo(NamedTuple):
    remaining: int
    rank: int
    seen: int
    raise_low: tuple
    lower_high: tuple


def _unit_costs(low, high, missing_a, missing_b, b_hit):
    """한 질문에서 B−A 하한을 한 칸씩 올리는 최소 추가 비용. 답은 가장 유리하다고 가정한다."""
    if low == high:
        return ()
    costs = []
    if low == -1:
        # −1 → 0. B의 정답 한 건 또는 A의 실패가 필요하다.
        costs.append(1 if missing_b else missing_a)
    if high == 1:
        # +1을 보장하려면 A의 남은 구절은 전부 음성이고 B는 하나 이상 양성이어야 한다.
        # −1 → +1이면 첫 단위는 1건, 두 번째는 적어도 1건이다.
        costs.append(missing_a + int(not b_hit) - sum(costs))
    return tuple(costs)


def compare(
    baseline, candidate, judgments, *, k, min_rel=1, goal="rank", order="score"
):
    """두 순위와 구절 등급을 경로나 매핑으로 받는다. 누락과 −1은 미판정이다."""
    state, _ = _compare(
        baseline,
        candidate,
        judgments,
        k=k,
        min_rel=min_rel,
        goal=goal,
        order=order,
        collect=False,
    )
    return state


def _compare(
    baseline,
    candidate,
    judgments,
    *,
    k,
    min_rel,
    goal,
    order,
    collect,
    sensitivity_rows=None,
    protected_spans=None,
):
    """회귀 검사에서만 순서와 비용 계산용 정보를 보관한다. 입력은 한 번 읽는다."""
    if type(k) is not int or k < 1 or type(min_rel) is not int or min_rel < 1:
        raise ValueError("k와 min_rel은 양의 정수여야 합니다.")
    if goal not in ("rank", "scores"):
        raise ValueError("검수 목표는 rank 또는 scores입니다.")
    if order not in ("score", "rank"):
        raise ValueError("TREC 정렬 기준은 score 또는 rank입니다.")
    baseline, a_trec = read_run(baseline, order)
    candidate, b_trec = read_run(candidate, order)
    judgments = read_judgments(judgments)
    _validate(baseline, candidate, judgments)
    if protected_spans and not protected_spans.keys() <= baseline.keys():
        raise ValueError("Every protected query must be present in both runs.")
    totals = [[0, 0] for _ in range(3)]
    pending = known_count = missing = 0
    requests = []
    details = {}
    for qid in baseline:
        a, b = baseline[qid][:k], candidate[qid][:k]
        union = set(a) | set(b)
        grades = judgments.get(qid, {})
        known = {
            sid: int(grades[sid] >= min_rel)
            for sid in union
            if grades.get(sid, -1) != -1
        }
        known_count += len(known)
        missing += len(union) - len(known)
        a_span, b_span, delta = _bounds(set(a), set(b), known)
        if protected_spans and qid in protected_spans:
            protected_spans[qid] = delta
        if sensitivity_rows is not None:
            sensitivity_rows.append((qid, a, b, known, delta))
        for total, (low, high) in zip(totals, (a_span, b_span, delta)):
            total[0] += low
            total[1] += high
        if a_span[0] == a_span[1] and b_span[0] == b_span[1]:
            continue
        pending += 1
        if goal == "scores" or delta[0] != delta[1]:
            a_pending = a_span[0] != a_span[1]
            ids = a if a_pending else b
            position, sid = next((i, s) for i, s in enumerate(ids, 1) if s not in known)
            requests.append(ReviewRequest(qid, sid))
            if collect:
                # A와 B가 모두 미결이면 두 목록의 공통 미판정은 한 번만 센다.
                both = a_pending and b_span[0] != b_span[1]
                remaining = len((union if both else set(ids)) - known.keys())
                seen = (
                    len(set(a) & known.keys())
                    if a_pending
                    else len(known.keys() - set(a))
                )
                x = len(set(a) - known.keys())
                y = len(set(b) - known.keys())
                lo, hi = delta
                details[qid] = _ReviewInfo(
                    remaining,
                    position,
                    seen,
                    _unit_costs(lo, hi, x, y, b_span[0]),
                    _unit_costs(-hi, -lo, y, x, a_span[0]),
                )

    # A decided winner can still leave a protected loss unresolved.
    if not protected_spans and goal == "rank" and _winner(*totals[2]) != "undecided":
        requests.clear()
    result = Comparison(
        len(baseline),
        k,
        min_rel,
        goal,
        *map(tuple, totals),
        known_count,
        missing,
        pending,
        tuple(requests),
        order=order if a_trec or b_trec else "provided",
    )
    return result, details
