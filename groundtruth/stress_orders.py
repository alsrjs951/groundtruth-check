"""Yield distinct changes to candidate positions without building a factorial pool."""

from hashlib import sha256
from itertools import islice, permutations
from random import Random


def order_count(widths, cap):
    """Include the original. Stop multiplying as soon as coverage is impossible."""
    count = 1
    for n in widths:
        for i in range(2, n + 1):
            count *= i
            if count > cap:
                return cap + 1
    return count


def _lexicographic(start):
    # itertools.product would first materialize each question's permutations.
    sources = [permutations(row) for row in start]
    current = [next(s) for s in sources]
    while True:
        for index in range(len(sources) - 1, -1, -1):
            item = next(sources[index], None)
            if item is not None:
                current[index] = item
                yield tuple(current)
                break
            sources[index] = permutations(start[index])
            current[index] = next(sources[index])
        else:
            return


def _boundary(start, k):
    for i, row in enumerate(start):
        if k < len(row):
            swap = row[: k - 1] + (k, k - 1) + row[k + 1 :]
            yield start[:i] + (swap,) + start[i + 1 :]


def _key(rows):
    # Integer positions only. Keep the memory used by previous trials bounded.
    return sha256(repr(rows).encode("ascii")).digest()


def _sample(start, k, seed, strategy):
    seen = {_key(start)}
    if strategy == "mixed":
        for rows in islice(_boundary(start, k), 3):
            seen.add(_key(rows))
            yield rows
    rng = Random(seed)
    while True:
        for _ in range(16):
            rows = tuple(tuple(rng.sample(row, len(row))) for row in start)
            key = _key(rows)
            if key not in seen:
                seen.add(key)
                yield rows
                break
        else:
            # Near saturation, finish in a fixed order with no more retries.
            for rows in _lexicographic(start):
                if _key(rows) not in seen:
                    yield rows
            return


def trials(widths, *, k, order, ids, max_trials, seed, strategy):
    """Change one signal at a time. A larger budget extends the same sequence."""
    start = tuple(tuple(range(n)) for n in widths)
    yield "original", start
    remaining = max_trials - 1
    if remaining and ids != "off" and any(widths):
        yield "ids", start
        remaining -= 1
    if remaining and order != "off":
        count = min(remaining, order_count(widths, remaining + 1) - 1)
        changes = (
            _lexicographic(start)
            if strategy == "exhaustive"
            else _sample(start, k, seed, strategy)
        )
        for rows in islice(changes, count):
            yield "order", rows
