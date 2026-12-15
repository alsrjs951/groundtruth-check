"""Exact effects of crossing the relevance threshold on a fixed sample."""

from dataclasses import dataclass, field
from typing import Optional

from .comparison import _bounds
from .protection import decision, verdict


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


def _effects(row, a, b, total, protected, protection, status, reverse, reopen):
    # Membership and binary grade determine the exact effect within a query.
    # At most six representative flips, even for a deep ranking.
    qid, _, _, known, span = row
    losses = protection.confirmed_losses if protection else 0
    pending = protection.unresolved if protection else 0
    if protected:
        losses -= span[1] < 0
        pending -= span[0] < 0 <= span[1]
    effects = {}
    for sid, grade in known.items():
        key = (sid in a, sid in b, grade)
        if key not in effects:
            flipped = {**known, sid: 1 - grade}
            lo, hi = _bounds(a, b, flipped)[2]
            bounds = (total[0] - span[0] + lo, total[1] - span[1] + hi)
            after = verdict(
                bounds,
                losses + int(protected and hi < 0),
                pending + int(protected and lo < 0 <= hi),
            )
            effects[key] = after
        if effects[key] == "REVIEW":
            reopen.append((qid, sid))
        elif effects[key] != status:
            reverse.append((qid, sid))


def analyze(rows, state, spans, protection):
    """Fewest observed flips allowing an opposite combined decision."""
    status = decision(state.delta_hits, protection)
    if status == "REVIEW":
        return Sensitivity(state.known_pairs, True, None, (), ())
    low, high = state.delta_hits
    passing = status == "PASS"
    need = low + 1 if passing else -high
    reverse, reopen, costs, alternatives = [], [], [], []
    mandatory = 0
    for row in rows:
        qid, left, right, known, span = row
        a, b = set(left), set(right)
        if a == b:
            continue
        protected = qid in spans
        if passing:
            # Either a single protected loss or a negative total is enough.
            units = _costs(b, a, known, -span[0])
            if protected and len(units) > span[0]:
                alternatives.append(sum(units))
        else:
            units = _costs(a, b, known, span[1])
            # Every confirmed protected loss must at least reach a tie.
            # Its gain also counts towards the overall target.
            if protected and span[1] < 0:
                mandatory += units[0]
                need -= 1
                units = units[1:]
        costs.extend(units)
        if protected or (low == 0 if passing else high >= -1):
            _effects(
                row,
                a,
                b,
                state.delta_hits,
                protected,
                protection,
                status,
                reverse,
                reopen,
            )
    need = max(0, need)
    if len(costs) >= need:
        alternatives.append(mandatory + sum(sorted(costs)[:need]))
    return Sensitivity(
        state.known_pairs,
        False,
        min(alternatives, default=None),
        tuple(sorted(reverse)),
        tuple(sorted(reopen)),
    )
