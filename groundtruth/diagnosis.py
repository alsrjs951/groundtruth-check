"""Minimum reranking windows for a fixed Success@k check with partial grades."""

from dataclasses import dataclass, field
from typing import Optional


def _action(k, possible, guaranteed, window=None):
    if guaranteed == k:
        return "NONE"
    if possible is None:
        return "EXPAND_POOL"
    if window is not None and possible > window:
        return "EXPAND_WINDOW"
    if guaranteed is None or (window is not None and guaranteed > window):
        return "CHECK_LABELS"
    return "TRY_RERANK"


@dataclass(frozen=True)
class QueryDiagnosis:
    """Local evidence. Both depths here target no loss on just this query."""

    qid: str = field(repr=False)
    protected: bool
    delta_hits: tuple
    candidates: int
    baseline_hit_rank: Optional[int]
    candidate_hit_rank: Optional[int]
    first_unknown_rank: Optional[int]
    possible_depth: Optional[int]
    guaranteed_depth: Optional[int]
    action: str

    def to_local_dict(self):
        """Includes the query ID. Keep this out of CI, logs and prompts."""
        return {
            "qid": self.qid,
            "protected": self.protected,
            "delta_hits": list(self.delta_hits),
            "candidates": self.candidates,
            "baseline_hit_rank": self.baseline_hit_rank,
            "candidate_hit_rank": self.candidate_hit_rank,
            "first_unknown_rank": self.first_unknown_rank,
            "possible_depth": self.possible_depth,
            "guaranteed_depth": self.guaranteed_depth,
            "action": self.action,
        }


@dataclass(frozen=True)
class Diagnosis:
    """Smallest windows admitting a passing order, never a changed verdict."""

    possible_depth: Optional[int]
    guaranteed_depth: Optional[int]
    action: str
    max_candidates: int
    confirmed_losses: int
    at_risk: int
    queries: tuple = field(repr=False)
    k: int

    def action_at(self, window):
        """Next investigation for this window. Never change the policy or order."""
        if type(window) is not int or window < self.k:
            raise ValueError("Use an integer window at least as large as k.")
        return _action(self.k, self.possible_depth, self.guaranteed_depth, window)

    def to_dict(self):
        """Aggregate only. At-risk counts exclude confirmed losses."""
        return {
            "version": 1,
            "possible_depth": self.possible_depth,
            "guaranteed_depth": self.guaranteed_depth,
            "action": self.action,
            "max_candidates": self.max_candidates,
            "confirmed_losses": self.confirmed_losses,
            "at_risk": self.at_risk,
        }


class _Target:
    """For one quantifier, each query can improve the total by at most one."""

    def __init__(self, k):
        self.k = k
        self.required = 0
        self.ranks = []
        self.mandatory = k

    def add(self, starts_behind, rank, protected):
        # From an empty candidate, a query starts at -1 or 0. A gain
        # from 0 can also offset a loss on a different, unprotected query.
        if rank is not None:
            self.ranks.append(rank)
        if not starts_behind:
            return self.k
        self.required += 1
        if protected and self.mandatory is not None:
            self.mandatory = None if rank is None else max(self.mandatory, rank)
        return None if rank is None else max(self.k, rank)

    def minimum(self):
        if self.mandatory is None or self.required > len(self.ranks):
            return None
        if not self.required:
            return self.k
        return max(self.mandatory, sorted(self.ranks)[self.required - 1])


class Depths:
    """Collect exact per-query events while the validated inputs are in memory."""

    def __init__(self, k, min_rel, protected):
        self.k, self.min_rel = k, min_rel
        self.protected = protected
        self.possible, self.guaranteed = _Target(k), _Target(k)
        self.queries = []

    def add(self, qid, baseline_top, candidate, grades, delta):
        protected = qid in self.protected
        left_hit = next(
            (
                i
                for i, s in enumerate(baseline_top, 1)
                if grades.get(s, -1) >= self.min_rel
            ),
            None,
        )
        missing = {s for s in baseline_top if grades.get(s, -1) == -1}
        can_hit = left_hit is not None or bool(missing)
        right_hit = first_unknown = optimistic = robust = None
        for i, sid in enumerate(candidate, 1):
            grade = grades.get(sid, -1)
            if grade >= self.min_rel:
                right_hit = right_hit or i
                optimistic = optimistic or i
                robust = robust or i
            if grade != -1:
                continue
            first_unknown = first_unknown or i
            # Without a known A hit, a gain requires a B-only unknown.
            # Each ID occurs at most once in the candidate.
            if left_hit is not None or sid not in missing:
                optimistic = optimistic or i
            else:
                missing.remove(sid)
                # All A unknowns fit in k slots. Keeping all of them
                # prevents a loss for every completion, even with no hit.
                if not missing:
                    robust = robust or i

        possible = self.possible.add(left_hit is not None, optimistic, protected)
        guaranteed = self.guaranteed.add(can_hit, robust, protected)
        self.queries.append(
            QueryDiagnosis(
                qid,
                protected,
                delta,
                len(candidate),
                left_hit,
                right_hit,
                first_unknown,
                possible,
                guaranteed,
                _action(self.k, possible, guaranteed),
            )
        )

    def finish(self):
        possible, guaranteed = self.possible.minimum(), self.guaranteed.minimum()
        return Diagnosis(
            possible,
            guaranteed,
            _action(self.k, possible, guaranteed),
            max(q.candidates for q in self.queries),
            sum(q.delta_hits[1] < 0 for q in self.queries),
            sum(lo < 0 <= hi for lo, hi in (q.delta_hits for q in self.queries)),
            tuple(sorted(self.queries, key=lambda q: q.qid)),
            self.k,
        )
