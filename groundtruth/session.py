"""질문 파일과 판정 이력을 검증하고 로컬 검수를 진행한다."""

import json
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass

from .review import Review, digest


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("중복 JSON 키")
        result[key] = value
    return result


def read_rows(path, consume):
    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            try:
                row = json.loads(line.decode("utf-8"), object_pairs_hook=unique_keys)
                if not isinstance(row, dict) or not isinstance(row.get("qid"), str):
                    raise ValueError("qid가 있는 객체가 필요합니다.")
                # 출력할 수 없는 단독 서로게이트와 NaN/Infinity는 검수 전에 거부한다.
                json.dumps(row, ensure_ascii=False, allow_nan=False).encode("utf-8")
                consume(row)
            except (UnicodeError, RecursionError, OverflowError) as exc:
                raise ValueError(
                    f"{path}:{number} — UTF-8과 값의 범위를 확인하세요."
                ) from exc
            except ValueError as exc:
                raise ValueError(f"{path}:{number} — {exc}") from exc


@dataclass
class Case:
    review: Review
    question: str
    passages: dict
    a: tuple
    b: tuple
    prior: dict

    @property
    def prior_count(self):
        return len(self.prior)


def prepare(cases, answers):
    sessions = {}

    def add_case(row):
        qid = row["qid"]
        if qid in sessions:
            raise ValueError("중복 질문 ID")
        if set(row) != {
            "qid",
            "k",
            "a",
            "b",
            "snapshot",
            "prior",
            "question",
            "passages",
        }:
            raise ValueError("질문 파일의 필드가 예제와 다릅니다.")
        question, passages = row.pop("question"), row.pop("passages")
        review = Review(**row, context_hash=digest([question, passages]))
        if (
            not isinstance(question, str)
            or not question.strip()
            or not isinstance(passages, dict)
            or set(passages) != set(row["a"]) | set(row["b"])
            or not all(isinstance(s, str) and s.strip() for s in passages.values())
        ):
            raise ValueError("질문과 두 상위 목록의 문장 본문이 필요합니다.")
        sessions[qid] = Case(
            review,
            question,
            passages,
            tuple(row["a"]),
            tuple(row["b"]),
            row["prior"]["labels"],
        )

    def accept(row):
        if row["qid"] not in sessions:
            raise ValueError("판정 이력에 입력 밖의 질문이 있습니다.")
        sessions[row["qid"]].review.accept(row)

    read_rows(cases, add_case)
    if not sessions:
        raise ValueError(f"{cases} — 질문이 없습니다.")
    if answers:
        read_rows(answers, accept)
    return sessions.values()


def ask(question, passage):
    # 설정명·순위·기존 판정은 표시하지 않는다. 제어 문자는 화면에 직접 쓰지 않는다.
    for title, text in (("질문", question), ("문장", passage)):
        print(title, repr(text), file=sys.stderr)
    start = time.monotonic()
    while True:
        print(
            "이 문장만으로 충분합니까? [1] 예 [0] 아니요 [?] 보류 [q] 종료",
            file=sys.stderr,
            flush=True,
        )
        value = sys.stdin.readline()
        if not value or value.strip() in ("q", "?"):
            return ("q" if not value else value.strip()), None
        if value.strip() in ("0", "1"):
            return int(value.strip()), round(time.monotonic() - start, 3)


@contextmanager
def answer_log(path):
    with path.open("a+b") as out:
        # 개행 없이 끝난 이력은 첫 추가 판정을 쓸 때만 개행으로 구분한다.
        prefix = b""
        if out.tell():
            out.seek(-1, 2)
            if out.read(1) != b"\n":
                prefix = b"\n"

        def record(case):
            nonlocal prefix
            task = case.review.next_task
            try:
                label, seconds = ask(case.question, case.passages[task["sid"]])
            except KeyboardInterrupt:
                print(
                    "\n검수를 중단합니다. 입력한 판정은 저장했습니다.", file=sys.stderr
                )
                return "q"
            if label in ("q", "?"):
                return label
            answer = dict(task, label=label, seconds=seconds, source="human")
            case.review.accept(answer)
            line = json.dumps(answer, ensure_ascii=False).encode("utf-8")
            out.write(prefix + line + b"\n")
            out.flush()
            prefix = b""
            return label

        yield record


def interact(sessions, path):
    with answer_log(path) as record:
        for case in sessions:
            while case.review.next_task is not None:
                label = record(case)
                if label == "q":
                    return
                if label == "?":
                    break


def history_path(cases, answers):
    """추가 검수 전에 기존 이력을 읽을 수 있는지 확인한다."""
    if answers.is_symlink() or (answers.exists() and not answers.is_file()):
        raise ValueError("판정 추가에는 링크가 아닌 일반 파일 경로를 사용하세요.")
    if not answers.exists():
        return None
    if answers.samefile(cases):
        raise ValueError("입력과 판정 이력은 서로 다른 파일이어야 합니다.")
    return answers
