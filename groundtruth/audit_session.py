"""Private, replay-checked local sessions for the audit command."""

import json
import os
import stat
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from .formats import read_judgments
from .provenance import AuditError, _key, _rows, audit
from .regression import check
from .review import digest

_INVALID = "Cannot verify this session. Check the inputs, settings and saved file."


class Review:
    """Freeze the validated inputs once. Replay only the expected next pair."""

    def __init__(self, inputs, strategy):
        data = dict(inputs)
        a, b = (list(_rows(data[name])) for name in ("baseline", "candidate"))
        data.update(baseline=a, candidate=b)
        history = data.get("history")
        if history is not None and not isinstance(history, bytes):
            data["history"] = Path(history).read_bytes()
        if data.get("legacy_qrels") is not None:
            data["legacy_qrels"] = read_judgments(data["legacy_qrels"])
        if data["min_rel"] not in (1, 2):
            raise AuditError("For 0/1/2 review, choose --min-rel 1 or 2.")
        self.settings = dict(k=data["k"], min_rel=data["min_rel"], strategy=strategy)
        self.initial = audit(**data, budget=1, strategy=strategy)
        self.result = self.initial.decision
        if data.get("history") is not None:
            data["history"] = sha256(data["history"]).hexdigest()
        self.identity = digest(["groundtruth.review.v1", data, strategy])
        self.events = []
        self.grades = {}
        for pair in self.initial.pairs:
            if pair.label is not None:
                self.grades.setdefault(pair.qid, {})[pair.sid] = pair.label
        self.runs = [
            {r["qid"]: [p["sid"] for p in r["passages"]] for r in rows}
            for rows in (a, b)
        ]
        self.questions = {r["qid"]: r["question"] for r in a}
        self.passages = {
            p["sid"]: p["text"] for rows in (a, b) for r in rows for p in r["passages"]
        }

    def calculate(self, *, sensitivity=False):
        return check(
            *self.runs, self.grades, **self.settings, budget=1, sensitivity=sensitivity
        )

    def add(self, grade):
        if (
            type(grade) is not int
            or grade not in (0, 1, 2)
            or not self.result.next_reviews
        ):
            raise AuditError(_INVALID)
        request = self.result.next_reviews[0]
        self.events.append([_key(request.qid, request.sid), grade])
        self.grades.setdefault(request.qid, {})[request.sid] = grade
        self.result = self.calculate()

    def encode(self):
        payload = [self.identity, self.events]
        return (json.dumps([payload, digest(payload)]) + "\n").encode()

    def restore(self, raw):
        try:
            (identity, events), checksum = json.loads(raw.decode("utf-8"))
            if (
                identity != self.identity
                or not isinstance(events, list)
                or checksum != digest([identity, events])
            ):
                raise ValueError
            for key, grade in events:
                self.add(grade)
                if self.events[-1][0] != key:
                    raise ValueError
            if self.encode() != raw:
                raise ValueError
        except (TypeError, ValueError, RecursionError, OverflowError):
            raise AuditError(_INVALID) from None


def _private(info, kind):
    if not kind(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise AuditError("Use a private session directory and file that you own.")


@contextmanager
def _locked(folder, create):
    if os.name != "posix":
        raise AuditError("Local sessions require macOS or Linux.")
    import fcntl

    new = False
    if create:
        try:
            folder.mkdir(mode=0o700)
            new = True
        except FileExistsError:
            pass
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _private(os.fstat(fd), stat.S_ISDIR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AuditError("This session is already open.") from None
        yield new
    finally:
        os.close(fd)


def _read(path):
    info = path.lstat()
    _private(info, stat.S_ISREG)
    if info.st_nlink != 1:
        raise AuditError(_INVALID)
    return path.read_bytes()


def _save(path, raw, previous):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            if previous is None:
                os.link(temp, path)
            else:
                if _read(path) != previous:
                    raise AuditError(_INVALID)
                os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    return raw


def _display(value):
    # Keep terminal controls, bidi overrides and embedded newlines inert.
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def prompt(question, passage):
    print(
        f"\nQuestion · 질문  {_display(question)}\nPassage · 구절  {_display(passage)}",
        file=sys.stderr,
    )
    while True:
        print(
            "2 / 1 / 0 · ? defer 보류 · q stop 중단 > ",
            end="",
            flush=True,
            file=sys.stderr,
        )
        try:
            line = sys.stdin.readline()
            if not line:
                raise EOFError
            value = line.strip()
        except (KeyboardInterrupt, EOFError):
            print(file=sys.stderr)
            return "q"
        if value in ("2", "1", "0", "?", "q"):
            return value


def run(inputs, strategy, folder, budget, ask=None):
    if budget is not None and budget < 0:
        raise AuditError("Choose a nonnegative budget.")
    review = Review(inputs, strategy)
    path = folder / "progress.json"
    with _locked(folder, ask is not None) as new:
        if new:
            raw = _save(path, review.encode(), None)
        else:
            raw = _read(path)
            review.restore(raw)
        while ask and review.result.next_reviews and budget != 0:
            req = review.result.next_reviews[0]
            if ask is prompt:
                print(
                    f"REVIEW · saved / 저장 {len(review.events)} · "
                    f"B−A {review.result.delta_hits}",
                    file=sys.stderr,
                )
            answer = ask(review.questions[req.qid], review.passages[req.sid])
            if answer in ("?", "q"):
                break
            if answer not in ("0", "1", "2"):
                raise AuditError("Invalid grade.")
            review.add(int(answer))
            raw = _save(path, review.encode(), raw)
            if budget is not None:
                budget -= 1
    review.result = replace(
        review.result,
        budget_remaining=budget,
        next_reviews=review.result.next_reviews if budget != 0 else (),
    )
    return review
