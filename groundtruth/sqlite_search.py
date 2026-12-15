"""Rebuild small, declarative SQLite searches without reading grades or running caller code."""

from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import re

from .session import unique_keys


SEARCH_FILES = ("corpus.jsonl", "queries.jsonl", "retrieval.json")
MAX_BYTES = 4 * 1024 * 1024
WORD = re.compile(r"[^\W_]+")
FIELDS = {"title": "title:", "body": "body:", "all": ""}


class ReplayError(ValueError):
    """All messages are fixed strings that are safe to show in a check summary."""


def _require(valid):
    if not valid:
        raise ValueError


def _read(folder, name):
    path = folder / name
    _require(not path.is_symlink() and path.is_file())
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    _require(len(data) <= MAX_BYTES)
    return data.decode("utf-8")


def _text(value):
    _require(isinstance(value, str) and "\0" not in value)
    value.encode("utf-8")
    return value


def _records(folder, name, key, fields, maximum):
    result = {}
    for line in _read(folder, name).removesuffix("\n").split("\n"):
        row = json.loads(line, object_pairs_hook=unique_keys)
        _require(isinstance(row, dict) and row.keys() == {key, *fields})
        ident = _text(row[key])
        _require(
            ident.isprintable() and ident == ident.strip() and 1 <= len(ident) <= 128
        )
        _require(ident not in result and len(result) < maximum)
        values = tuple(_text(row[f]) for f in fields)
        _require(any(v.strip() for v in values))
        result[ident] = values
    _require(result)
    return result


def _recipe(folder):
    data = json.loads(_read(folder, "retrieval.json"), object_pairs_hook=unique_keys)
    _require(isinstance(data, dict) and data.keys() == {"field", "rewrite", "limit"})
    _require(data["field"] in FIELDS)
    _require(type(data["limit"]) is int and 1 <= data["limit"] <= 50)
    rules = data["rewrite"]
    _require(isinstance(rules, dict) and len(rules) <= 64)
    for old, new in rules.items():
        for term in (old, new):
            _require(isinstance(term, str) and len(term) <= 128)
            _require(term == term.lower() and WORD.fullmatch(term))
    return data


def _expression(text, field, rewrite):
    # Treat even FTS operators and column names as ordinary search words.
    terms = []
    for match in WORD.finditer(text.lower()):
        word = match.group()
        _require(len(terms) < 16 and len(word) <= 128)
        terms.append('"' + rewrite.get(word, word) + '"')
    _require(terms)
    return FIELDS[field] + "(" + " OR ".join(terms) + ")"


@dataclass(frozen=True, repr=False)
class Search:
    documents: dict
    queries: dict
    expressions: dict
    limit: int

    @classmethod
    def load(cls, folder):
        message = "Use a directory of regular SQLite input files."
        try:
            folder = Path(folder)
            _require(folder.is_dir() and not folder.is_symlink())
            message = "Check corpus.jsonl and its size."
            documents = _records(folder, "corpus.jsonl", "sid", ("title", "body"), 2000)
            message = "Check retrieval.json and its search settings."
            settings = _recipe(folder)
            message = "Check queries.jsonl and its search terms."
            queries = _records(folder, "queries.jsonl", "qid", ("text",), 256)
            expressions = {
                q: _expression(text, settings["field"], settings["rewrite"])
                for q, (text,) in queries.items()
            }
            return cls(documents, queries, expressions, settings["limit"])
        except (OSError, TypeError, ValueError, OverflowError, RecursionError):
            raise ReplayError(message) from None

    def run(self):
        # The rest of the CLI also works on Python builds without sqlite3.
        try:
            import sqlite3
        except ImportError:
            raise ReplayError("Use a Python build with SQLite FTS5.") from None

        try:
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute("PRAGMA temp_store=MEMORY")
                db.execute(
                    "CREATE VIRTUAL TABLE docs USING fts5(sid UNINDEXED, title, body)"
                )
                db.executemany(
                    "INSERT INTO docs VALUES (?, ?, ?)",
                    ((s, *self.documents[s]) for s in sorted(self.documents)),
                )
                return {
                    q: [
                        row[0]
                        for row in db.execute(
                            "SELECT sid FROM docs WHERE docs MATCH ? ORDER BY rank, sid LIMIT ?",
                            (expr, self.limit),
                        )
                    ]
                    for q, expr in sorted(self.expressions.items())
                }
        except sqlite3.Error:
            raise ReplayError(
                "SQLite search failed. Check FTS5 support and the search inputs."
            ) from None


def verify(base, proposal, old, new, candidate):
    """Check the same in-memory rankings the gate will evaluate."""
    before, after = Search.load(base), Search.load(proposal)
    if before.documents != after.documents or before.queries != after.queries:
        raise ReplayError(
            "Corpus or queries changed. Review a new evaluation separately."
        )
    if before.limit != after.limit or max(old.k, new.k) > before.limit:
        raise ReplayError("Use one retrieval limit at least as large as both k values.")
    baseline = before.run()
    if baseline != old.baseline or baseline != new.baseline:
        raise ReplayError(
            "SQLite rankings differ from baseline.jsonl. Check the approved baseline."
        )
    if after.run() != candidate:
        raise ReplayError(
            "SQLite rankings differ from candidate.jsonl. Regenerate it with retrieve sqlite."
        )
