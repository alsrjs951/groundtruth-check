"""Exact effects of crossing the relevance threshold on a fixed sample."""

from dataclasses import dataclass, field
from typing import Optional

from .comparison import _bounds


@dataclass(frozen=True)
class Sensitivity:
    """Local pair keys are excluded from repr and to_dict. Pending has no target."""

    known_pairs: int
    pending: bool
    minimum_changes: Optional[int]
    reverse: tuple = field(repr=False)
    reopen: tuple = field(repr=False)

    def to_dict(self):
        return {
            "known_pairs": self.known_pairs,
            "pending": self.pending,
            "minimum_changes": self.minimum_changes,
            "reverse": None if self.pending else len(self.reverse),
            "reopen": None if self.pending else len(self.reopen),
        }


def _costs(x, y, known, best):
    """Marginal edits to raise max(hit(Y) - hit(X)), with unknowns free."""
    if best == 1:
        return ()
    positives = sum(known.get(s, 0) for s in x)
    # If best == -1, X must hit and Y must miss. A tie needs either a
    # positive in Y or clearing every positive in X.
    tie = (1 if y else positives) if best == -1 else 0
    costs = [tie] if tie else []
    only_y = y - x
    if only_y:
        # To win, clear X and secure one Y-only hit. If both improvements
        # are needed, the first costs 1 and the second costs at least 1.
        win = positives + int(all(known.get(s) == 0 for s in only_y))
        costs.append(win - tie)
    return costs


def _effects(qid, a, b, known, span, total, passing, reverse, reopen):
    # Within a query, membership and binary grade determine the exact effect.
    # At most six representative flips, even for a deep ranking.
    effects = {}
    for sid, grade in known.items():
        key = (sid in a, sid in b, grade)
        if key not in effects:
            flipped = {**known, sid: 1 - grade}
            lo, hi = _bounds(a, b, flipped)[2]
            low = total[0] - span[0] + lo
            high = total[1] - span[1] + hi
            if (passing and high < 0) or (not passing and low >= 0):
                effects[key] = reverse
            elif low < 0 <= high:
                effects[key] = reopen
            else:
                effects[key] = None
        if effects[key] is not None:
            effects[key].append((qid, sid))


def analyze(rows, state):
    """Find the fewest observed flips allowing any opposite completion."""
    low, high = state.delta_hits
    if low < 0 <= high:
        return Sensitivity(state.known_pairs, True, None, (), ())
    passing = low >= 0
    # A tie passes. To overturn PASS we need A-B >= 1, for FAIL B-A >= 0.
    need = low + 1 if passing else -high
    reverse, reopen, costs = [], [], []
    for qid, left, right, known, span in rows:
        a, b = set(left), set(right)
        if a == b:
            continue
        if passing:
            costs.extend(_costs(b, a, known, -span[0]))
        else:
            costs.extend(_costs(a, b, known, span[1]))
        # One flip can move either bound by at most one hit.
        if need == 1:
            _effects(qid, a, b, known, span, state.delta_hits, passing, reverse, reopen)
    minimum = sum(sorted(costs)[:need]) if len(costs) >= need else None
    return Sensitivity(
        state.known_pairs, False, minimum, tuple(sorted(reverse)), tuple(sorted(reopen))
    )
