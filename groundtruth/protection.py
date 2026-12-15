"""Optional per-query constraints for a non-decreasing count of hits."""

from dataclasses import dataclass

from .comparison import _valid_id
from .session import read_rows


class ProtectionError(ValueError):
    """Static, input-free diagnostics suitable for the CLI."""


def normalize(ids):
    """Canonical order for replay. Only None disables the extra constraint."""
    if ids is None:
        return ()
    if (
        not isinstance(ids, (list, tuple, set, frozenset))
        or not ids
        or not all(_valid_id(q) for q in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ProtectionError("Supply a nonempty collection of unique query IDs.")
    return tuple(sorted(ids))


def read_protected(path):
    if path is None:
        return None
    ids = []

    def add(row):
        if set(row) != {"qid"}:
            raise ValueError("Expected qid only.")
        ids.append(row["qid"])

    try:
        read_rows(path, add)
        return normalize(ids)
    except (OSError, ValueError):
        raise ProtectionError(
            "Check --protect-queries. Supply a readable, nonempty UTF-8 JSONL file "
            "with one unique qid field per line."
        ) from None


def verdict(bounds, losses=0, unresolved=0):
    """Query-wise extrema are attainable together, across distinct queries."""
    low, high = bounds
    if high < 0 or losses:
        return "FAIL"
    if low < 0 or unresolved:
        return "REVIEW"
    return "PASS"


@dataclass(frozen=True)
class Protection:
    """Aggregate counts. Unresolved excludes confirmed losses."""

    overall: str
    queries: int
    confirmed_losses: int
    unresolved: int

    @property
    def status(self):
        if self.confirmed_losses:
            return "FAIL"
        return "REVIEW" if self.unresolved else "PASS"

    def to_dict(self):
        return {
            "overall": self.overall,
            "status": self.status,
            "queries": self.queries,
            "confirmed_losses": self.confirmed_losses,
            "unresolved": self.unresolved,
        }


def summarize(bounds, spans):
    if not spans:
        return None
    if None in spans.values():
        raise ProtectionError("Every protected query must be present in both runs.")
    return Protection(
        verdict(bounds),
        len(spans),
        sum(hi < 0 for _, hi in spans.values()),
        sum(lo < 0 <= hi for lo, hi in spans.values()),
    )


def decision(bounds, protection):
    if protection is None:
        return verdict(bounds)
    return verdict(bounds, protection.confirmed_losses, protection.unresolved)
