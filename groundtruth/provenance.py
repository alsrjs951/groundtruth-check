"""Bind grades to their inputs, then check two current rankings before reusing them."""

import json
import os
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Optional

from .comparison import _valid_id
from .formats import read_judgments
from .regression import Regression, check
from .review import digest
from .session import unique_keys

_SCHEMA = "groundtruth.snapshot.v1"
_FIELDS = ("question", "query", "boundary", "text")
_HEX = re.compile("[0-9a-f]{64}")


class AuditError(ValueError):
    """A fixed diagnostic safe to show without paths, identifiers or input values."""


def _fingerprint(name, value):
    if not isinstance(value, str) or not value.strip():
        raise AuditError(f"Expected a nonblank string for {name}.")
    try:
        return sha256(name.encode("ascii") + b"\0" + value.encode("utf-8")).hexdigest()
    except UnicodeError:
        raise AuditError(f"Invalid UTF-8 in {name}.") from None


def _key(qid, sid):
    return digest(["pair", qid, sid])


def _rows(source):
    try:
        if isinstance(source, (str, os.PathLike)):
            with Path(source).open("rb") as lines:
                for line in lines:
                    yield json.loads(
                        line.decode("utf-8"), object_pairs_hook=unique_keys
                    )
        else:
            yield from source
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        raise AuditError("Cannot read context rows. Check UTF-8 and JSONL.") from None


def _run(source, questions, passages):
    # Share the registries across A and B, including rows and ranks outside k.
    ranks = {}
    for row in _rows(source):
        if not isinstance(row, Mapping) or set(row) != {
            "qid",
            "question",
            "query",
            "passages",
        }:
            raise AuditError("Expected qid, question, query and passages.")
        qid = row["qid"]
        if not _valid_id(qid) or qid in ranks:
            raise AuditError("Invalid or duplicate question ID in a run.")
        inputs = tuple(_fingerprint(f, row[f]) for f in ("question", "query"))
        if questions.setdefault(qid, inputs) != inputs:
            raise AuditError("Current runs disagree on the question or query.")
        if not isinstance(row["passages"], list):
            raise AuditError("Expected an ordered list of passages.")
        ordered = {}
        for item in row["passages"]:
            if not isinstance(item, Mapping) or set(item) != {
                "sid",
                "boundary",
                "text",
            }:
                raise AuditError("Expected sid, boundary and text in each passage.")
            sid = item["sid"]
            if not _valid_id(sid) or sid in ordered:
                raise AuditError("Invalid or duplicate passage ID in a ranking.")
            content = tuple(_fingerprint(f, item[f]) for f in ("boundary", "text"))
            if passages.setdefault(sid, content) != content:
                raise AuditError("One passage ID has conflicting text or boundaries.")
            ordered[sid] = None
        ranks[qid] = tuple(ordered)
    if not ranks:
        raise AuditError("Expected at least one question.")
    return ranks


def _grades(source):
    try:
        groups = read_judgments(source)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        raise AuditError("Cannot read grades. Check qrels or JSONL.") from None
    for qid, group in groups.items():
        if not _valid_id(qid) or not isinstance(group, Mapping):
            raise AuditError("Invalid question ID or grade mapping.")
        for sid, grade in group.items():
            if not _valid_id(sid) or type(grade) is not int or grade < -1:
                raise AuditError("Expected a passage ID and an integer grade >= -1.")
            if grade != -1:
                yield qid, sid, grade


def snapshot(context, judgments, *, policy):
    """Return local snapshot bytes. Supply the actual inputs used for grading."""
    questions, passages = {}, {}
    ranks = _run(context, questions, passages)
    membership = {qid: set(sids) for qid, sids in ranks.items()}
    grades = {}
    for qid, sid, grade in _grades(judgments):
        if sid not in membership.get(qid, ()):
            raise AuditError("A grade has no matching pair in the supplied context.")
        values = questions[qid] + passages[sid]
        grades[_key(qid, sid)] = dict(zip(_FIELDS, values), label=grade)
    record = {
        "schema": _SCHEMA,
        "policy": _fingerprint("policy", policy),
        "grades": grades,
    }
    try:
        record["checksum"] = digest(record)
        return (
            json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
    except (ValueError, OverflowError):
        raise AuditError("Cannot encode grades in a snapshot.") from None


def _hex(value):
    return isinstance(value, str) and _HEX.fullmatch(value) is not None


def _load(history):
    try:
        data = history if isinstance(history, bytes) else Path(history).read_bytes()
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=unique_keys)
        if not isinstance(obj, dict) or set(obj) != {
            "schema",
            "policy",
            "grades",
            "checksum",
        }:
            raise ValueError
        checksum = obj.pop("checksum")
        if (
            obj["schema"] != _SCHEMA
            or not _hex(obj["policy"])
            or not isinstance(obj["grades"], dict)
            or checksum != digest(obj)
        ):
            raise ValueError
        for key, row in obj["grades"].items():
            if (
                not _hex(key)
                or not isinstance(row, dict)
                or set(row) != {*_FIELDS, "label"}
                or not all(_hex(row[f]) for f in _FIELDS)
                or type(row["label"]) is not int
                or row["label"] < 0
            ):
                raise ValueError
        return obj
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        raise AuditError("Cannot verify snapshot format or checksum.") from None


@dataclass(frozen=True, repr=False)
class AuditedPair:
    """Local details for one current pair. Excluded grades have no numeric value."""

    qid: str
    sid: str
    label: Optional[int]
    reason: str


@dataclass(frozen=True, repr=False)
class Audit:
    """Use to_dict() for sharing. Pairs and decision.next_reviews contain IDs."""

    decision: Regression
    pairs: tuple
    out_of_scope: int

    @property
    def status(self):
        return self.decision.status

    @property
    def exit_code(self):
        return self.decision.exit_code

    def to_dict(self):
        counts = Counter(p.reason for p in self.pairs)
        reused = counts.pop("reused", 0)
        return dict(
            self.decision.to_dict(),
            audit={
                "pairs": len(self.pairs),
                "reused": reused,
                "unresolved": len(self.pairs) - reused,
                "reasons": dict(sorted(counts.items())),
                "out_of_scope": self.out_of_scope,
            },
        )


def _reason(stored, policy_matches, values):
    if not policy_matches:
        return "policy_changed"
    for name, value in zip(_FIELDS, values):
        if stored[name] != value:
            return name + "_changed"
    return "reused"


def audit(
    baseline,
    candidate,
    *,
    policy,
    k,
    history=None,
    legacy_qrels=None,
    min_rel=1,
    budget=None,
    strategy="round",
    sensitivity=False,
    protected_queries=None,
):
    """Check Success@k with verified grades only. Legacy grades are diagnostic."""
    if history is not None and legacy_qrels is not None:
        raise AuditError("Choose either a snapshot or unverified qrels.")
    if type(k) is not int or k < 1:
        raise AuditError("Expected a positive integer k.")
    current = _fingerprint("policy", policy)
    questions, passages = {}, {}
    a = _run(baseline, questions, passages)
    b = _run(candidate, questions, passages)
    if a.keys() != b.keys():
        raise AuditError("Current runs have different sets of question IDs.")

    stored = {}
    policy_matches = False
    if history is not None:
        record = _load(history)
        policy_matches = record["policy"] == current
        stored = record["grades"]
    elif legacy_qrels is not None:
        stored = {_key(qid, sid): None for qid, sid, _ in _grades(legacy_qrels)}

    accepted, pairs = {}, []
    for qid in sorted(a):
        for sid in sorted(set(a[qid][:k]) | set(b[qid][:k])):
            key = _key(qid, sid)
            label = None
            if key not in stored:
                reason = "missing"
            elif legacy_qrels is not None:
                stored.pop(key)
                reason = "unverified"
            else:
                evidence = stored.pop(key)
                values = questions[qid] + passages[sid]
                reason = _reason(evidence, policy_matches, values)
                if reason == "reused":
                    label = evidence["label"]
                    accepted.setdefault(qid, {})[sid] = label
            pairs.append(AuditedPair(qid, sid, label, reason))

    decision = check(
        a,
        b,
        accepted,
        k=k,
        min_rel=min_rel,
        budget=budget,
        strategy=strategy,
        sensitivity=sensitivity,
        protected_queries=protected_queries,
    )
    return Audit(decision, tuple(pairs), len(stored))
