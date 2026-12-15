"""Verify an actual reordering of a fixed candidate pool at a fixed cutoff."""

from dataclasses import dataclass, replace

from .formats import read_judgments, read_run
from .regression import Regression, check


class RerankError(ValueError):
    """Stable reason and input-free message for an invalid comparison."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__(
            {
                "INVALID_WINDOW": "Use positive integers with window >= k.",
                "INVALID_INPUT": "Check rankings, query sets, grades, protected queries and options.",
                "POOL_CHANGED": "Each reranked list must contain exactly the same candidate IDs.",
                "OUTSIDE_WINDOW": "Keep every rank beyond the declared window unchanged.",
            }[reason]
        )


@dataclass(frozen=True, repr=False)
class RerankVerification:
    """Both comparisons use the same baseline. The actual new order decides."""

    before: Regression
    after: Regression
    window: int
    changed_queries: int
    last_changed_rank: int

    @property
    def status(self):
        return self.after.status

    @property
    def exit_code(self):
        return self.after.exit_code

    @property
    def window_action(self):
        """Use the new order under the agreed window, even if the whole pool is larger."""
        return self.after.diagnosis.action_at(self.window)

    def to_dict(self):
        return {
            "version": 1,
            "status": self.status,
            "window": self.window,
            "window_action": self.window_action,
            "changed_queries": self.changed_queries,
            "last_changed_rank": self.last_changed_rank,
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
        }


def verify_rerank(
    baseline,
    candidate,
    reranked,
    judgments,
    *,
    k,
    window,
    min_rel=1,
    order="score",
    protected_queries=None,
):
    """Allow a permutation of the first window IDs and require the full suffix.

    Inputs follow check(). A valid permutation can still fail or need review.
    Supply complete lists in both runs, even if the UI only displays k results.
    """
    if type(window) is not int or type(k) is not int or not window >= k >= 1:
        raise RerankError("INVALID_WINDOW")
    try:
        a, a_trec = read_run(baseline, order)
        b, b_trec = read_run(candidate, order)
        c, c_trec = read_run(reranked, order)
        grades = read_judgments(judgments)

        def evaluate(ids, trec):
            result = check(
                a,
                ids,
                grades,
                k=k,
                min_rel=min_rel,
                order=order,
                protected_queries=protected_queries,
                diagnose=True,
            )
            # The parsed mappings preserve the order of the original run files.
            return replace(result, order=order) if a_trec or trec else result

        before = evaluate(b, b_trec)
        after = evaluate(c, c_trec)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        raise RerankError("INVALID_INPUT") from None

    # Both checks already validated all IDs and rejected duplicates.
    changed = deepest = 0
    for q, old in b.items():
        new = c[q]
        if len(old) != len(new) or set(old) != set(new):
            raise RerankError("POOL_CHANGED")
        last = next((i for i in range(len(old), 0, -1) if old[i - 1] != new[i - 1]), 0)
        if last > window:
            raise RerankError("OUTSIDE_WINDOW")
        changed += last > 0
        deepest = max(last, deepest)
    return RerankVerification(before, after, window, changed, deepest)
