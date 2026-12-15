"""A local unittest for a fictional retriever. Run this file directly for JSON."""

import json
from pathlib import Path
import sys
import unittest

from groundtruth import RerankError, verify_rerank
from ranker import rerank


ROOT = Path(__file__).resolve().parent
WINDOW = 3


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def evaluate():
    catalog = json.loads(read("catalog.json"))
    candidate = {}
    for line in read("candidate.jsonl").splitlines():
        row = json.loads(line)
        hits = [{"id": s, **catalog["passages"][s]} for s in row["ids"]]
        qid = row["qid"]
        candidate[qid] = rerank(catalog["queries"][qid], hits, WINDOW)

    return verify_rerank(
        ROOT / "baseline.jsonl",
        ROOT / "candidate.jsonl",
        candidate,
        ROOT / "known.jsonl",
        window=WINDOW,
        protected_queries=[
            json.loads(row)["qid"] for row in read("critical.jsonl").splitlines()
        ],
        **json.loads(read("policy.json")),
    )


class SearchTest(unittest.TestCase):
    def test_reranking_preserves_success(self):
        result = evaluate()
        report = result.after.diagnosis
        self.assertEqual(
            result.status,
            "PASS",
            f"{report.action} · confirmed losses {report.confirmed_losses} · "
            f"guaranteed window {report.guaranteed_depth}",
        )


if __name__ == "__main__":
    try:
        result = evaluate()
    except RerankError as error:
        print(json.dumps({"status": "ERROR", "reason": error.reason}))
        sys.exit(2)
    print(json.dumps(result.to_dict(), sort_keys=True))
    sys.exit(result.exit_code)
