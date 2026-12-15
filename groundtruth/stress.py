"""Exercise a trusted local reranker against fixed judgments and explicit assumptions."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Optional

from .comparison import _valid_id
from .regression import check
from .rerank import RerankError, verify_rerank
from .session import read_rows
from .stress_orders import order_count, trials


class StressError(ValueError):
    """A stable error that contains no query, path, passage or callback output."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__(
            {
                "INVALID_OPTIONS": "Check k, window, min_rel, modes, strategy, seed and trial limit.",
                "INVALID_CASES": "Check the UTF-8 cases, unique IDs, grades and required fields.",
                "RANKER_ERROR": "The trusted reranker could not run. Check its signature and code locally.",
                "POOL_CHANGED": "Return each supplied ID exactly once, including the tail.",
                "OUTSIDE_WINDOW": "Leave every rank after the window in place.",
                "UNSTABLE": "The original verdict or ranking did not repeat. Use a deterministic reranker.",
                "EXPORT_BLOCKED": "Save only on a local machine, in a new private directory.",
                "INVALID_REPLAY": "Use an intact local failure directory with the original test and data.",
            }[reason]
        )


@dataclass(frozen=True)
class StressChecks:
    mode: str
    passed: int
    failed: int
    review: int
    changed_top_k: int
    first_failure: Optional[int]
    coverage: str

    @property
    def count(self):
        return self.passed + self.failed + self.review


@dataclass(frozen=True)
class StressResult:
    """Only input-free aggregates leave the runner."""

    status: str
    original: str
    questions: int
    protected: int
    k: int
    window: int
    min_rel: int
    strategy: str
    seed: int
    max_trials: int
    trials: int
    order: StressChecks
    ids: StressChecks
    first_failure: Optional[int]
    replay_calls: int = 0

    @property
    def calls(self):
        return self.trials * self.questions + self.replay_calls

    @property
    def exit_code(self):
        return {"PASS": 0, "FAIL": 1, "REVIEW": 3}[self.status]

    def to_dict(self):
        return {"version": 1, **asdict(self), "calls": self.calls}


@dataclass(frozen=True)
class _Policy:
    k: int
    window: int
    min_rel: int
    order: str
    ids: str
    strategy: str
    seed: int
    max_trials: int

    def __post_init__(self):
        modes = ("off", "observe", "require")
        if not (
            all(
                type(i) is int
                for i in (self.k, self.window, self.min_rel, self.seed, self.max_trials)
            )
            and 1 <= self.k <= self.window
            and self.min_rel >= 1
            and 0 <= self.seed <= 2**32 - 1
            and 1 <= self.max_trials <= 10_000
            and all(type(s) is str for s in (self.order, self.ids, self.strategy))
            and self.order in modes
            and self.ids in modes
            and self.strategy in ("mixed", "random", "exhaustive")
        ):
            raise StressError("INVALID_OPTIONS")


def _case(row):
    fields = {"qid", "query", "baseline", "hits", "grades"}
    if not (
        type(row) is dict
        and fields <= row.keys() <= fields | {"protected"}
        and _valid_id(row["qid"])
        and type(row.get("protected", False)) is bool
        and type(row["query"]) is str
        and row["query"].strip()
        and type(row["hits"]) is list
        and type(row["baseline"]) is list
        and type(row["grades"]) is dict
    ):
        raise ValueError
    row["query"].encode("utf-8")
    hits = []
    for hit in row["hits"]:
        if not (
            type(hit) is dict
            and {"id"} <= hit.keys() <= {"id", "text", "title", "snippet", "score"}
            and _valid_id(hit["id"])
        ):
            raise ValueError
        for key, value in hit.items():
            if key == "score":
                if type(value) not in (float, int) or not isfinite(value):
                    raise ValueError
            elif type(value) is str:
                value.encode("utf-8")
            else:
                raise ValueError
        hits.append(hit.copy())
    if row["grades"].keys() - set(row["baseline"]) - {h["id"] for h in hits}:
        raise ValueError
    return {
        **row,
        "baseline": row["baseline"].copy(),
        "hits": hits,
        "grades": row["grades"].copy(),
    }


def _load(cases, policy):
    try:
        if not isinstance(cases, (list, tuple)):
            rows = []
            read_rows(Path(cases), rows.append)
            cases = rows
        rows = [_case(c) for c in cases]
        baseline = {r["qid"]: r["baseline"] for r in rows}
        if len(baseline) != len(rows):
            raise ValueError
        candidate = {r["qid"]: [h["id"] for h in r["hits"]] for r in rows}
        inputs = dict(
            baseline=baseline,
            judgments={r["qid"]: r["grades"] for r in rows},
            k=policy.k,
            min_rel=policy.min_rel,
            protected_queries=[r["qid"] for r in rows if r.get("protected")] or None,
        )
        check(candidate=candidate, **inputs)
        return rows, inputs
    except (ValueError, TypeError, OSError, RecursionError, OverflowError):
        raise StressError("INVALID_CASES") from None


def _aliases(rows, seed):
    original = {h["id"] for r in rows for h in r["hits"]}
    taken = original | {sid for r in rows for sid in r["baseline"]}
    names = {}
    for sid in sorted(original):
        alias = "id-" + sha256(f"{seed}:{sid}".encode()).hexdigest()[:24]
        while alias in taken:
            alias += "_"
        names[sid] = alias
        taken.add(alias)
    return names


def _run(reranker, rows, inputs, window, positions, aliases):
    candidates = {}
    outputs = {}
    for row, front in zip(rows, positions):
        hits = row["hits"]
        ordered = [hits[i] for i in front] + hits[len(front) :]
        qid = row["qid"]
        ids = candidates[qid] = [h["id"] for h in ordered]
        back = {aliases.get(s, s): s for s in ids}
        visible = [dict(h, id=aliases.get(h["id"], h["id"])) for h in ordered]
        try:
            result = reranker(row["query"], visible, window)
        except (Exception, SystemExit):
            raise StressError("RANKER_ERROR") from None
        if not (
            type(result) in (list, tuple)
            and len(result) == len(back)
            and all(type(s) is str for s in result)
            and set(result) == back.keys()
        ):
            raise StressError("POOL_CHANGED")
        outputs[qid] = [back[s] for s in result]
    try:
        outcome = verify_rerank(
            candidate=candidates, reranked=outputs, window=window, **inputs
        )
    except RerankError as exc:
        raise StressError(exc.reason) from None
    return outcome.status, outputs


def _checks(mode, outcomes, target):
    counts = [status for _, status, _ in outcomes]
    if mode == "off":
        coverage = "off"
    elif not target:
        coverage = "inapplicable"
    elif not counts:
        coverage = "untested"
    else:
        coverage = "complete" if len(counts) == target else "partial"
    return StressChecks(
        mode,
        counts.count("PASS"),
        counts.count("FAIL"),
        counts.count("REVIEW"),
        sum(changed for _, _, changed in outcomes),
        next((n for n, s, _ in outcomes if s == "FAIL"), None),
        coverage,
    )


def _decision(original, order, ids):
    failures = [
        c.first_failure for c in (order, ids) if c.mode == "require" and c.failed
    ]
    if original == "FAIL":
        return "FAIL", 1
    if failures:
        return "FAIL", min(failures)
    if any(
        c.failed or c.review or (c.mode == "require" and c.coverage == "untested")
        for c in (order, ids)
    ):
        return "REVIEW", None
    return original, None


def stress_test(
    reranker,
    cases,
    *,
    k,
    window,
    min_rel=1,
    order="observe",
    ids="observe",
    strategy="mixed",
    seed=0,
    max_trials=20,
    save_failure=None,
):
    """Test a trusted reranker(query, hits, window) returning the full ID list.

    Each trial calls it once per query. The original input counts as trial 1.
    Observe reports a loss as REVIEW. Require makes it a failing example.
    """
    policy = _Policy(k, window, min_rel, order, ids, strategy, seed, max_trials)
    if save_failure is not None:
        from .stress_replay import export_path, save

        save_failure = export_path(save_failure)
    if not callable(reranker):
        raise StressError("RANKER_ERROR")
    rows, inputs = _load(cases, policy)
    widths = [min(window, len(r["hits"])) for r in rows]
    outcomes = {"order": [], "ids": []}
    witness = None
    plan = trials(
        widths,
        k=k,
        order=order,
        ids=ids,
        max_trials=max_trials,
        seed=seed,
        strategy=strategy,
    )
    for index, (kind, positions) in enumerate(plan, 1):
        names = _aliases(rows, seed) if kind == "ids" else {}
        status, result = _run(reranker, rows, inputs, window, positions, names)
        if (
            save_failure is not None
            and witness is None
            and status == "FAIL"
            and (kind == "original" or getattr(policy, kind) == "require")
        ):
            witness = (index, kind, positions, result)
        if kind == "original":
            original, reference = status, result
        else:
            changed = any(set(result[q][:k]) != set(reference[q][:k]) for q in result)
            outcomes[kind].append((index, status, changed))
    order_checks = _checks(
        order, outcomes["order"], order_count(widths, max_trials) - 1
    )
    id_checks = _checks(ids, outcomes["ids"], int(any(widths)))
    decision, first = _decision(original, order_checks, id_checks)
    replay_calls = 0
    if witness is not None:
        replay_calls = save(
            save_failure, reranker, rows, inputs, policy, reference, witness
        )
    return StressResult(
        decision,
        original,
        len(rows),
        len(inputs["protected_queries"] or ()),
        k,
        window,
        min_rel,
        strategy,
        seed,
        max_trials,
        index,
        order_checks,
        id_checks,
        first,
        replay_calls,
    )
