"""Turn ranked chunks into local audit inputs. Run from source with -m examples.rag.convert."""

import json
import os
import sys
from pathlib import Path

from groundtruth import audit


def context(row, side):
    """Adapt these field names to your retriever. Preserve rank order and exact text."""
    if not isinstance(row[side], list):
        raise ValueError("Expected ordered hits.")
    return {
        "qid": row["question_id"],
        "question": row["question"],
        "query": row["query"],
        "passages": [
            {"sid": hit["chunk_id"], "boundary": hit["location"], "text": hit["text"]}
            for hit in row[side]
        ],
    }


def convert(results):
    """Use from Python without writing anything. Both runs must use the same corpus."""
    if not isinstance(results, list):
        raise ValueError("Expected a list of questions.")
    before = [context(row, "before") for row in results]
    after = [context(row, "after") for row in results]
    # Validate all rows and passages, including ranks below the cutoff.
    audit(before, after, k=1, policy="validate-inputs")
    return before, after


def unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate JSON key.")
    return row


def write(source, folder):
    rows = json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=unique)
    runs = convert(rows)
    folder.mkdir(mode=0o700)
    for name, run in zip(("before.jsonl", "after.jsonl"), runs):
        fd = os.open(folder / name, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            for row in run:
                print(json.dumps(row, ensure_ascii=False), file=output)
    print(f"Converted {len(rows)} question(s). Keep both files private.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Use an input JSON file and a new private output folder.")
    try:
        write(Path(sys.argv[1]), Path(sys.argv[2]))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError):
        print(
            "Conversion failed. Check the input, permissions and output folder.",
            file=sys.stderr,
        )
        sys.exit(2)
