"""Opt-in private reproducer. The data file never selects executable code."""

from contextlib import redirect_stderr, redirect_stdout, suppress
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import islice
import json
import os
from pathlib import Path
import runpy

from .session import unique_keys
from .stress import StressError, _Policy, _aliases, _load, _run
from .stress_orders import trials


_TEST = '''"""Private failing input. Run with an explicit, trusted GROUNDTRUTH_RANKER path."""

from pathlib import Path
import unittest

from groundtruth import StressError
from groundtruth.stress_replay import test_local as _local


class TestReranking(unittest.TestCase):
    def test_original_and_saved_input(self):
        try:
            result = _local(Path(__file__).parent, "DIGEST")
        except StressError as error:
            self.fail(error.reason)
        self.assertEqual(result.status, "PASS", "Recheck the reranker and the fixed policy.")


if __name__ == "__main__":
    unittest.main()
'''

_README = """# Private reranker regression

Keep this folder outside the repository. It contains queries, text, IDs and grades.
The test pins the data file and runs only the Python file you supply.
Review the code first. Use the same installed checker that saved the case.

From the parent of this directory, substitute the two paths below.

```sh
export GROUNDTRUTH_RANKER=/absolute/path/to/ranker.py
python -IB -m unittest discover -s PRIVATE_DIR
groundtruth-lab stress --replay PRIVATE_DIR --ranker "$GROUNDTRUTH_RANKER"
```

Expect a failure until the fix works. Keep the test and data unchanged.
After both checks pass, rerun the full stress command against the original cases.
The digest helps catch accidental edits. Anyone able to replace the whole directory
can change the test too. Never run tests from an untrusted source.

## 로컬 재실행

질문, 원문, ID, 판정이 들어 있습니다. 공유하거나 커밋하지 마세요.
검토한 함수 파일의 절대 경로와 이 폴더를 지정하세요. 함수만 고치고 위 명령을
다시 실행하세요. 통과하면 원래 전체 검사를 다시 실행하세요.
""".encode("utf-8")


@dataclass(frozen=True)
class ReplayResult:
    status: str
    original: str
    saved: str
    signal: str
    saved_trial: int
    questions: int
    calls: int

    @property
    def exit_code(self):
        return {"PASS": 0, "FAIL": 1, "REVIEW": 3}[self.status]

    def to_dict(self):
        return {"version": 1, "replay": True, **asdict(self)}


def export_path(target):
    try:
        if any(os.environ.get(name) for name in ("CI", "GITHUB_ACTIONS")):
            raise ValueError
        path = Path(target).absolute()
        if path.exists() or path.is_symlink() or not path.parent.is_dir():
            raise ValueError
        return path
    except (OSError, ValueError, TypeError):
        raise StressError("EXPORT_BLOCKED") from None


def _test_for(data):
    return _TEST.replace("DIGEST", sha256(data).hexdigest()).encode()


def write_new(target, files):
    """Require a new directory. Remove a partial copy only if we created it."""
    try:
        target.mkdir(mode=0o700)
        created = []
        try:
            for name, content in files.items():
                fd = os.open(target / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                created.append(target / name)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(content)
        except BaseException:
            for path in created:
                with suppress(OSError):
                    path.unlink()
            with suppress(OSError):
                target.rmdir()
            raise
    except (OSError, ValueError):
        raise StressError("EXPORT_BLOCKED") from None


def _repeat(reranker, rows, inputs, policy, index, kind, positions):
    start = tuple(tuple(range(len(p))) for p in positions)
    original, a = _run(reranker, rows, inputs, policy.window, start, {})
    saved, b = original, a
    calls = len(rows)
    if kind != "original":
        names = _aliases(rows, policy.seed) if kind == "ids" else {}
        saved, b = _run(reranker, rows, inputs, policy.window, positions, names)
        calls += len(rows)
    status = max((original, saved), key=("PASS", "REVIEW", "FAIL").index)
    return ReplayResult(status, original, saved, kind, index, len(rows), calls), a, b


def save(target, reranker, rows, inputs, policy, reference, witness):
    index, kind, positions, failure = witness
    replay, a, b = _repeat(reranker, rows, inputs, policy, index, kind, positions)
    if a != reference or b != failure or replay.saved != "FAIL":
        raise StressError("UNSTABLE")
    # Keep the entire question set. Removing a gain can fabricate an aggregate loss.
    payload = dict(
        schema=1,
        cases=rows,
        policy=asdict(policy),
        signal=kind,
        trial=index,
        positions=positions,
    )
    data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    write_new(
        export_path(target),
        {
            "failing_case.json": data,
            "test_regression.py": _test_for(data),
            "README.md": _README,
        },
    )
    return replay.calls


def _read(directory, digest):
    try:
        folder = Path(directory)
        case, test = folder / "failing_case.json", folder / "test_regression.py"
        if folder.is_symlink() or any(
            p.is_symlink() or not p.is_file() for p in (case, test)
        ):
            raise ValueError
        data = case.read_bytes()
        if test.read_bytes() != _test_for(data) or (
            digest is not None and sha256(data).hexdigest() != digest
        ):
            raise ValueError
        record = json.loads(data.decode(), object_pairs_hook=unique_keys)
        if set(record) != {"schema", "cases", "policy", "signal", "trial", "positions"}:
            raise ValueError
        policy = _Policy(**record["policy"])
        index = record["trial"]
        if not (
            type(record["schema"]) is int
            and record["schema"] == 1
            and type(index) is int
            and 1 <= index <= policy.max_trials
            and type(record["cases"]) is list
        ):
            raise ValueError
        rows, inputs = _load(record["cases"], policy)
        schedule = trials(
            [min(len(r["hits"]), policy.window) for r in rows],
            k=policy.k,
            order=policy.order,
            ids=policy.ids,
            max_trials=policy.max_trials,
            seed=policy.seed,
            strategy=policy.strategy,
        )
        kind, positions = next(islice(schedule, index - 1, None))
        if (
            kind != record["signal"]
            or json.dumps(positions) != json.dumps(record["positions"])
            or (kind != "original" and getattr(policy, kind) != "require")
        ):
            raise ValueError
        return rows, inputs, policy, index, kind, positions
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        StopIteration,
        OverflowError,
        RecursionError,
    ):
        raise StressError("INVALID_REPLAY") from None


def replay_failure(reranker, directory, *, expected_sha256=None):
    """Rerun only the original and saved inputs with a trusted callable."""
    return _repeat(reranker, *_read(directory, expected_sha256))[0]


def local_ranker(path):
    """Load only an explicitly supplied, trusted file, after validating inputs."""
    fn = None

    def invoke(query, hits, window):
        nonlocal fn
        if fn is None:
            source = Path(path)
            if source.suffix != ".py" or not source.is_file():
                raise ValueError
            fn = runpy.run_path(str(source))["rerank"]
        return fn(query, hits, window)

    return invoke


def test_local(directory, digest):
    ranker = local_ranker(os.environ.get("GROUNDTRUTH_RANKER"))
    with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
        return replay_failure(ranker, directory, expected_sha256=digest)
