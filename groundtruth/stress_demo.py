"""The fictional library, with the exact same reference, grades and protected query."""

import json

from .cli_files import example_dir
from .stress import stress_test
from .stress_replay import write_new


def _cases():
    source = example_dir()
    gate = source.joinpath("gate")
    ref = gate.joinpath("eval")
    starter = source.joinpath("diagnose").joinpath("starter")
    catalog = json.loads(starter.joinpath("catalog.json").read_bytes())

    def lines(path):
        return [json.loads(line) for line in path.read_bytes().splitlines()]

    baseline = {r["qid"]: r["ids"] for r in lines(ref.joinpath("baseline.jsonl"))}
    protected = {r["qid"] for r in lines(ref.joinpath("critical.jsonl"))}
    grades = lines(ref.joinpath("known.jsonl"))
    rows = []
    for row in lines(gate.joinpath("lost.jsonl")):
        q = row["qid"]
        rows.append(
            dict(
                qid=q,
                query=catalog["queries"][q],
                baseline=baseline[q],
                hits=[dict(id=s, **catalog["passages"][s]) for s in row["ids"]],
                grades={r["sid"]: r["label"] for r in grades if r["qid"] == q},
                protected=q in protected,
            )
        )
    return rows


def starter(target):
    data = "".join(json.dumps(r) + "\n" for r in _cases())
    sample = example_dir().joinpath("stress")
    write_new(
        target,
        {
            "cases.jsonl": data.encode(),
            "ranker.py": sample.joinpath("ranker.py").read_bytes(),
            "test_search.py": sample.joinpath("acceptance.py").read_bytes(),
        },
    )


def _last(query, hits, window):
    front = hits[:window]
    return [h["id"] for h in front[-1:] + front[:-1] + hits[window:]]


def _memory(query, hits, window):
    ids = [h["id"] for h in hits]
    return sorted(ids[:window], key=lambda s: s != "hold-v2") + ids[window:]


def _title(query, hits, window):
    terms = set(query.casefold().split())

    def key(hit):
        return -len(terms & set(hit["title"].casefold().split()))

    return [h["id"] for h in sorted(hits[:window], key=key) + hits[window:]]


def demo(fmt):
    rows = _cases()
    results = {}
    for name, fn in (
        ("Move last first", _last),
        ("Remember one ID", _memory),
        ("Match title", _title),
    ):
        result = stress_test(
            fn,
            rows,
            k=2,
            window=3,
            min_rel=2,
            strategy="exhaustive",
            order="require",
            ids="require",
            max_trials=217,
        )
        results[name] = result
    if fmt == "json":
        return json.dumps(
            {"demo": "stress", "results": {k: r.to_dict() for k, r in results.items()}},
            sort_keys=True,
        )
    lines = [
        ("### " if fmt == "markdown" else "")
        + "One passing test can hide a ranking regression.",
        "Fictional library · Success@2 · 3 questions · 1 protected · all 216 orders + one ID change",
        "",
        "| Reranker | Original | Failed orders | Renamed IDs | Required checks |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, result in results.items():
        failed = result.order.failed + (result.original == "FAIL")
        ids = "FAIL" if result.ids.failed else "REVIEW" if result.ids.review else "PASS"
        lines.append(
            f"| {name} | {result.original} | {failed}/{result.order.count + 1} | {ids} | {result.status} |"
        )
    lines.extend(
        [
            "",
            "Try the repair · groundtruth-lab stress --init-example library",
            "Demo exits 0. For your own data, require only changes that should preserve quality.",
        ]
    )
    return "\n".join(lines)
