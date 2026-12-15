"""Run three fictional retrieval regressions and a grade-blind reranker."""

import argparse
import json

from .regression import check


def _rerank(query, ids, titles):
    terms = set(query.lower().split())
    return sorted(ids, key=lambda s: -len(terms & set(titles[s].lower().split())))


def scenarios():
    titles = {
        "returns": "Returning a book",
        "map": "Pickup desk map",
        "answer": "Pickup deadline for holds",
        "other": "Printing fees",
        "new": "New pickup deadline policy",
    }
    baseline = {"pickup": ["answer", "map", "returns"]}
    grades = {"pickup": {"returns": 0, "map": 1, "answer": 2, "other": 0}}

    def evaluate(ids):
        return check(
            baseline,
            {"pickup": ids},
            grades,
            k=2,
            min_rel=2,
            protected_queries=["pickup"],
            diagnose=True,
        )

    for name, third in (
        ("Known answer", "answer"),
        ("Known miss", "other"),
        ("Unjudged", "new"),
    ):
        ids = ["returns", "map", third]
        before = evaluate(ids)
        after = evaluate(_rerank("pickup deadline", ids, titles))
        yield dict(
            third=name,
            before=before.status,
            after=after.status,
            **before.diagnosis.to_dict(),
        )


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "ERROR · Check the options for demo rerank.\n")


def main(argv):
    parser = _Parser(
        prog="groundtruth-lab demo rerank",
        description=__doc__,
        allow_abbrev=False,
        epilog="This illustration exits 0. Use check or gate to enforce a decision.",
    )
    parser.add_argument("--format", choices=("text", "json", "markdown"))
    if sum(x.split("=", 1)[0] == "--format" for x in argv) > 1:
        parser.error("Repeated format.")
    fmt = parser.parse_args(argv).format
    data = list(scenarios())
    if fmt == "json":
        print(json.dumps({"demo": "rerank", "k": 2, "cases": data}, sort_keys=True))
        return 0
    rows = [
        ["Rank 3", "Before", "Possible", "Guaranteed", "Try next", "After"],
        *[
            [
                r["third"],
                r["before"],
                str(r["possible_depth"] or "none"),
                str(r["guaranteed_depth"] or "none"),
                r["action"],
                r["after"],
            ]
            for r in data
        ],
    ]
    if fmt == "markdown":
        print("### Can reranking recover a lost answer?\n")
        rows.insert(1, ["---"] * 6)
    print("Fictional library · Success@2 · Same two misses, different third result.\n")
    if fmt == "markdown":
        for row in rows:
            print("| " + " | ".join(row) + " |")
    else:
        widths = [max(map(len, values)) for values in zip(*rows)]
        for row in rows:
            print("  ".join(x.ljust(n) for x, n in zip(row, widths)).rstrip())
    print(
        "\nPossible and Guaranteed are minimum window sizes. 'none' means no such window."
    )
    print("Possible allows favorable grades. Guaranteed works for all missing grades.")
    print("After shows a fresh check. The reranker uses title overlap only.")
    print("For your own rankings, use check --diagnose or gate --diagnose.")
    return 0
