"""Write one ordered, ID-only ranking from the paired fictional RAG format."""

import json
import os
import sys
from pathlib import Path

from examples.rag.convert import convert, unique


def export(source, side, target):
    if side not in ("before", "after"):
        raise ValueError("Choose before or after.")
    rows = json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=unique)
    before, after = convert(rows)
    run = before if side == "before" else after
    fd = os.open(target, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        for row in run:
            data = {"qid": row["qid"], "ids": [p["sid"] for p in row["passages"]]}
            print(json.dumps(data), file=output)
    return len(run)


def main(args):
    if len(args) != 3:
        print("Use INPUT.json before|after NEW.jsonl.", file=sys.stderr)
        return 2
    try:
        count = export(Path(args[0]), args[1], Path(args[2]))
    except (KeyError, OSError, ValueError, TypeError, OverflowError, RecursionError):
        print("Check both rankings, the side and the new file.", file=sys.stderr)
        return 2
    print(f"Saved {count} query ranking(s). Keep the IDs private.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
