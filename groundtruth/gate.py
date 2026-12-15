"""Evaluate one proposed ranking under two sets of Success@k rules."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .formats import read_judgments, read_run
from .protection import read_protected
from .regression import Regression, check
from .rerank import RerankError, RerankVerification, verify_rerank
from .session import unique_keys
from .sqlite_search import ReplayError, verify


RULE_FILES = ("baseline.jsonl", "known.jsonl", "critical.jsonl", "policy.json")
CANDIDATE = "candidate.jsonl"


class GateError(ValueError):
    """Diagnostics omit paths and input values."""


@dataclass(frozen=True, repr=False)
class Gate:
    """A missing base decision means the query sets differ. Only PASS exits 0."""

    base: Optional[Regression]
    proposed: Regression
    changes: tuple
    replay: Optional[str] = None
    rerank: Optional[RerankVerification] = None

    @property
    def status(self):
        if self.base is None:
            return "REVIEW"
        if self.base.status == "FAIL":
            return "FAIL"
        if self.changes:
            return "REVIEW"
        return self.base.status

    @property
    def exit_code(self):
        return {"PASS": 0, "FAIL": 1, "REVIEW": 3}[self.status]

    def to_dict(self):
        data = {
            **({"replay": self.replay} if self.replay else {}),
            "status": self.status,
            "changes": list(self.changes),
            "base": self.base.to_dict() if self.base else {"status": "NOT_COMPARABLE"},
            "proposed": self.proposed.to_dict(),
        }
        if self.rerank is not None:
            # The new order under the trusted rules is already in "base".
            data["rerank"] = {
                "window": self.rerank.window,
                "window_action": self.rerank.window_action,
                "changed_queries": self.rerank.changed_queries,
                "last_changed_rank": self.rerank.last_changed_rank,
                "before": self.rerank.before.to_dict(),
            }
        return data


def _file(folder, name):
    path = folder / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular file.")
    return path


@dataclass(frozen=True, repr=False)
class _Rules:
    baseline: dict
    grades: dict
    protection: tuple
    k: int
    min_rel: int

    @classmethod
    def load(cls, folder):
        ranked, known, critical, policy = (_file(folder, f) for f in RULE_FILES)
        settings = json.loads(
            policy.read_text(encoding="utf-8"), object_pairs_hook=unique_keys
        )
        if (
            not isinstance(settings, dict)
            or set(settings) != {"k", "min_rel"}
            or any(type(x) is not int or x < 1 for x in settings.values())
        ):
            raise ValueError("Invalid policy.")
        return cls(
            read_run(ranked, "rank")[0],
            read_judgments(known),
            read_protected(critical),
            **settings,
        )

    def compare(self, candidate, *, diagnose=False):
        return check(
            self.baseline,
            candidate,
            self.grades,
            k=self.k,
            min_rel=self.min_rel,
            protected_queries=self.protection,
            diagnose=diagnose,
        )

    def changes(self, other):
        """File row order is irrelevant. Rank arrays retain their order and tails."""
        left, right = self.baseline, other.baseline
        if left.keys() != right.keys():
            yield "queries"
        if any(left[q] != right[q] for q in left.keys() & right.keys()):
            yield "baseline"
        for field in ("grades", "protection", "k", "min_rel"):
            if getattr(self, field) != getattr(other, field):
                yield field


def check_gate(base, proposal, *, replay=None, diagnose=False, rerank_window=None):
    """Read separate folders. The candidate always comes from the proposal.

    Only compare across identical query sets. Even when the base is not
    comparable, validate it before returning a review instead of an error.
    With replay="sqlite", require fixed inputs and freshly matched rankings.
    With diagnose=True, analyze only the comparable base rules.
    With rerank_window, require a pure rerank of the base candidate and
    diagnose both orders under the base rules. Incompatible with replay.
    """
    if not isinstance(diagnose, bool):
        raise GateError("diagnose must be a boolean.")
    if rerank_window is not None and (
        type(rerank_window) is not int or rerank_window < 1 or replay is not None
    ):
        raise GateError("Use a positive reranking window without replay.")
    message = "Check the two distinct evaluation directories."
    try:
        base, proposal = Path(base), Path(proposal)
        if any(
            p.is_symlink() or not p.is_dir() for p in (base, proposal)
        ) or base.samefile(proposal):
            raise ValueError
        if replay is not None:
            message = "Use sqlite for replay."
            if replay != "sqlite":
                raise ValueError
            message = "Check the evaluation files and the 16 MiB size limit."
            for folder, names in (
                (base, RULE_FILES),
                (proposal, (*RULE_FILES, CANDIDATE)),
            ):
                if any(
                    _file(folder, name).stat().st_size > 16 * 1024 * 1024
                    for name in names
                ):
                    raise ValueError
        message = "Check the base evaluation files."
        old = _Rules.load(base)
        message = "Check the proposed evaluation files and candidate."
        new = _Rules.load(proposal)
        candidate, _ = read_run(_file(proposal, CANDIDATE), "rank")
        if replay:
            verify(base, proposal, old, new, candidate)
        proposed = new.compare(candidate)

        message = "Check the base evaluation files."
        rerank = None
        if rerank_window is not None:
            message = "Check the original candidate in the base directory."
            rerank = verify_rerank(
                old.baseline,
                _file(base, CANDIDATE),
                candidate,
                old.grades,
                k=old.k,
                min_rel=old.min_rel,
                window=rerank_window,
                protected_queries=old.protection,
            )
            original = rerank.after
        elif old.baseline.keys() == new.baseline.keys():
            original = old.compare(candidate, diagnose=diagnose)
        else:
            old.compare(old.baseline)
            original = None
        return Gate(original, proposed, tuple(old.changes(new)), replay, rerank)
    except (ReplayError, RerankError) as exc:
        raise GateError(str(exc)) from None
    except (OSError, TypeError, ValueError, OverflowError, RecursionError):
        raise GateError(message) from None
