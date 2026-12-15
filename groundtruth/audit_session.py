"""Private, replay-checked local sessions for the audit command."""

import json
import os
import stat
import sys
import tempfile
from collections import deque
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from .formats import read_judgments
from .protection import normalize
from .provenance import AuditError, _key, _rows, audit, snapshot
from .regression import check
from .review import digest

_INVALID = "Cannot verify this session. Check the inputs, settings and saved file."


def _top_rows(a, b, k):
    # audit already checked both lists for conflicting shared IDs.
    candidates = {r["qid"]: r["passages"][:k] for r in b}
    for row in a:
        both = row["passages"][:k] + candidates[row["qid"]]
        unique = {p["sid"]: p for p in both}
        yield dict(row, passages=list(unique.values()))


class Review:
    """Freeze the validated inputs once. Replay only the expected next pair."""

    def __init__(self, inputs, strategy, *, for_snapshot=False):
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
        protected = normalize(data.pop("protected_queries", None))
        if protected:
            # Pin membership, independent of list order. Leave v1 identities
            # unchanged when no extra condition was supplied.
            data["protected_queries"] = protected
            self.settings["protected_queries"] = protected
        self.initial = audit(**data, budget=1, strategy=strategy)
        self.result = self.initial.decision
        if data.get("history") is not None:
            data["history"] = sha256(data["history"]).hexdigest()
        self.identity = digest(["groundtruth.review.v1", data, strategy])
        # Only a save needs to keep the original contexts through replay.
        if for_snapshot:
            self.context = _top_rows(a, b, data["k"])
            self.policy = data["policy"]
        self.events = []
        self.round = 0
        self.seen = set()
        self.rechecked = self.disagreements = self.corrected = 0
        self._queue = deque()
        self._queue_key = None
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
        self._queue_key = None

    @property
    def saved(self):
        return len(self.events) - self.rechecked

    def next_recheck(self, mode, number):
        if (
            mode not in ("sensitive", "all")
            or type(number) is not int
            or number < 1
            or number not in (self.round, self.round + 1)
        ):
            raise AuditError("Use the current or next recheck round, starting at 1.")
        if self._queue_key != (mode, number):
            if mode == "all":
                pairs = sorted(
                    (q, s) for q, group in self.grades.items() for s in group
                )
            else:
                info = self.calculate(sensitivity=True).sensitivity
                pairs = info.reverse + info.reopen
            self._queue = deque(pairs)
            self._queue_key = (mode, number)
        while self._queue and number == self.round and self._queue[0] in self.seen:
            self._queue.popleft()
        return self._queue[0] if self._queue else None

    def recheck(self, mode, number, grade, action):
        pair = self.next_recheck(mode, number)
        if pair is None or type(grade) is not int or grade not in (0, 1, 2):
            raise AuditError(_INVALID)
        q, s = pair
        prior = self.grades[q][s]
        allowed = ("agree",) if prior == grade else ("keep", "replace")
        if action not in allowed:
            raise AuditError(_INVALID)
        before = self.result.status
        if action == "replace":
            self.grades[q][s] = grade
            self.result = self.calculate()
            self._queue_key = None
            self.corrected += 1
        if number != self.round:
            self.round = number
            self.seen.clear()
        self.seen.add(pair)
        self.rechecked += 1
        self.disagreements += int(prior != grade)
        self.events.append(
            [
                "recheck-v1",
                mode,
                number,
                _key(q, s),
                prior,
                grade,
                action,
                before,
                self.result.status,
            ]
        )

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
            for event in events:
                if not isinstance(event, list):
                    raise ValueError
                if len(event) == 2:
                    # Original v0.5.0 judgments are kept byte-for-byte.
                    self.add(event[1])
                elif len(event) == 9 and event[0] == "recheck-v1":
                    _, mode, number, _, _, grade, action, _, _ = event
                    self.recheck(mode, number, grade, action)
                else:
                    raise ValueError
                if self.events[-1] != event:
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
    return _choice("2 / 1 / 0 · ? defer 보류 · q stop 중단", ("2", "1", "0", "?", "q"))


def confirm(prior, grade):
    return _choice(
        f"Previous / 이전 {prior} · New / 재판정 {grade} · "
        "y replace 수정 · n keep 유지 · q stop 중단",
        ("y", "n", "q", "?"),
    )


def _choice(message, options):
    while True:
        print(message + " > ", end="", flush=True, file=sys.stderr)
        try:
            line = sys.stdin.readline()
            if not line:
                raise EOFError
            value = line.strip()
        except (KeyboardInterrupt, EOFError):
            print(file=sys.stderr)
            return "q"
        if value in options:
            return value


def _ask_again(review, mode, number, ask, resolve):
    pair = review.next_recheck(mode, number)
    if pair is None:
        return False
    q, s = pair
    answer = ask(review.questions[q], review.passages[s])
    if answer in ("?", "q"):
        return False
    if answer not in ("0", "1", "2"):
        raise AuditError("Invalid grade.")
    grade = int(answer)
    prior = review.grades[q][s]
    action = "agree"
    if prior != grade:
        choice = resolve(prior, grade)
        if choice in ("q", "?"):
            return False
        if choice not in ("y", "n"):
            raise AuditError("Invalid correction.")
        action = "replace" if choice == "y" else "keep"
    review.recheck(mode, number, grade, action)
    return True


def run(
    inputs,
    strategy,
    folder,
    budget,
    ask=None,
    *,
    recheck=None,
    number=None,
    resolve=confirm,
    save_snapshot=None,
):
    if save_snapshot is not None and (ask is not None or budget is not None):
        raise AuditError("Save a snapshot from a read-only session.")
    if budget is not None and budget < 0:
        raise AuditError("Choose a nonnegative budget.")
    if recheck is not None and (not ask or recheck not in ("sensitive", "all")):
        raise AuditError("Rechecking requires interactive review.")
    if number is not None and (not recheck or type(number) is not int or number < 1):
        raise AuditError("Choose a positive round number with --recheck.")
    review = Review(inputs, strategy, for_snapshot=save_snapshot is not None)
    path = folder / "progress.json"
    with _locked(folder, ask is not None and number in (None, 1)) as new:
        if new:
            raw = _save(path, review.encode(), None)
        else:
            raw = _read(path)
            review.restore(raw)
        if save_snapshot is not None:
            # Keep the lock through publication. Never replace any existing name.
            try:
                raw_snapshot = snapshot(
                    review.context, review.grades, policy=review.policy
                )
                _save(save_snapshot, raw_snapshot, None)
            except FileExistsError:
                raise AuditError("Choose a new snapshot file.") from None
        if recheck:
            number = number or review.round or 1
            review.next_recheck(recheck, number)
        while ask and budget != 0:
            before = review.result.status
            if recheck:
                if not _ask_again(review, recheck, number, ask, resolve):
                    break
            else:
                if not review.result.next_reviews:
                    break
                req = review.result.next_reviews[0]
                if ask is prompt:
                    print(
                        f"REVIEW · saved / 저장 {review.saved} · "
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
            if recheck and ask is prompt:
                print(
                    f"Saved / 저장 · {before} → {review.result.status}", file=sys.stderr
                )
            if budget is not None:
                budget -= 1
    if recheck:
        # The cap applies to repeat judgments. There is no budget here for
        # new pairs requested by an ordinary review after a correction.
        review.result = replace(review.result, budget_remaining=None)
    else:
        review.result = replace(
            review.result,
            budget_remaining=budget,
            next_reviews=review.result.next_reviews if budget != 0 else (),
        )
    return review
