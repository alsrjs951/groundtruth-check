"""가상 도움말을 검색해 작은 변경 세 가지와 재검사 입력을 만든다."""

import json
from pathlib import Path

from .cli_files import example_dir

VARIANTS = ("improved", "regressed", "pending", "reviewed")


def search(documents, queries, variant):
    """일치하는 단어 수로 정렬한다. 판정표는 검색기에 전달하지 않는다."""
    field = 1 if variant == "regressed" else 0
    index = {sid: set(doc[field].lower().split()) for sid, doc in documents.items()}
    results = {}
    for qid, text in queries.items():
        words = set(text.lower().split())
        if variant == "improved" and "remove" in words:
            words = (words - {"remove"}) | {"delete"}
        if variant == "pending":
            words.discard("restore")
        hits = [sid for sid in index if index[sid] & words]
        results[qid] = sorted(hits, key=lambda s: (-len(index[s] & words), s))
    return results


def inputs(variant):
    if variant not in VARIANTS:
        raise ValueError("알 수 없는 예제입니다.")
    path = example_dir().joinpath("regression").joinpath("manual.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    docs, queries = data["documents"], data["queries"]
    a = search(docs, queries, "baseline")
    b = search(docs, queries, "pending" if variant == "reviewed" else variant)
    labels = data["known"]
    if variant == "reviewed":
        for qid, extra in data["review"].items():
            labels[qid].update(extra)
    return a, b, labels


def write_example(target):
    """실제 CLI에서 읽을 수 있는 순위와 두 시점의 판정표를 분리한다."""
    target = Path(target)
    target.mkdir()

    def write(name, rows):
        with (target / (name + ".jsonl")).open(
            "x", encoding="utf-8", newline="\n"
        ) as f:
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), file=f)

    a, _, known = inputs("pending")
    runs = {"baseline": a}
    for variant in VARIANTS[:-1]:
        runs[variant] = inputs(variant)[1]
    for name, run in runs.items():
        write(name, ({"qid": q, "ids": ids} for q, ids in run.items()))
    for name, labels in (("known", known), ("reviewed", inputs("reviewed")[2])):
        write(
            name,
            (
                {"qid": q, "sid": s, "label": v}
                for q, group in labels.items()
                for s, v in group.items()
            ),
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    write_example(parser.parse_args().folder)
