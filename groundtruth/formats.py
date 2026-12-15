"""검수 원문 없이 순위와 등급을 읽는다. 상위 k개로 자르기 전에 모든 행을 검사한다."""

import math
import re
from collections.abc import Mapping
from pathlib import Path

from .session import read_rows


def _columns(path, size):
    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            try:
                fields = line.decode("utf-8").split()
            except UnicodeError as exc:
                raise ValueError(f"{path}:{number} — UTF-8을 확인하세요.") from exc
            if len(fields) != size:
                raise ValueError(f"{path}:{number} — {size}개 열이 필요합니다.")
            yield number, fields


def _trec_run(path, order):
    groups = {}
    run_name = None
    for n, (qid, _, sid, position, score, name) in _columns(path, 6):
        if run_name is not None and name != run_name:
            raise ValueError(f"{path}:{n} — 한 검색기의 결과만 넣으세요.")
        run_name = name
        if not re.fullmatch(r"[0-9]+", position):
            raise ValueError(f"{path}:{n} — 순위 열은 0 이상의 정수여야 합니다.")
        if not re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", score
        ) or not math.isfinite(float(score)):
            raise ValueError(f"{path}:{n} — 유한한 점수가 필요합니다.")
        groups.setdefault(qid, []).append((int(position), float(score), sid))
    output = {}
    for qid, rows in groups.items():
        if order == "rank":
            rows.sort()
            if any(row[0] != i for i, row in enumerate(rows, 1)):
                raise ValueError(f"{path} — 순위는 1부터 중복·누락 없이 지정하세요.")
        else:
            # trec_eval과 같은 규칙. 점수 동점은 구절 ID 내림차순이다.
            rows.sort(key=lambda row: (row[1], row[2]), reverse=True)
        output[qid] = [row[2] for row in rows]
    return output


def read_run(source, order):
    """이미 순서가 있는 매핑과 JSONL은 그대로, TREC은 지정한 기준으로 정렬한다."""
    if isinstance(source, Mapping):
        return source, False
    try:
        path = Path(source)
    except TypeError as exc:
        raise ValueError("순위 파일 경로나 질문별 목록이 필요합니다.") from exc
    if path.suffix.lower() != ".jsonl":
        return _trec_run(path, order), True
    rows = {}

    def add(row):
        if set(row) != {"qid", "ids"} or row["qid"] in rows:
            raise ValueError("질문별로 qid, ids를 한 번만 지정하세요.")
        rows[row["qid"]] = row["ids"]

    read_rows(path, add)
    return rows, False


def read_judgments(source):
    if isinstance(source, Mapping):
        return source
    try:
        path = Path(source)
    except TypeError as exc:
        raise ValueError("판정 파일 경로나 질문별 판정이 필요합니다.") from exc
    labels = {}

    def add(row):
        if set(row) != {"qid", "sid", "label"} or not isinstance(row["sid"], str):
            raise ValueError("판정마다 qid, sid, label이 필요합니다.")
        group = labels.setdefault(row["qid"], {})
        if row["sid"] in group:
            raise ValueError("같은 질문·구절을 두 번 판정했습니다.")
        group[row["sid"]] = row["label"]

    if path.suffix.lower() == ".jsonl":
        read_rows(path, add)
    else:
        for n, (qid, _, sid, grade) in _columns(path, 4):
            try:
                if not re.fullmatch(r"-1|[0-9]+", grade):
                    raise ValueError("판정은 −1 또는 0 이상의 정수여야 합니다.")
                add({"qid": qid, "sid": sid, "label": int(grade)})
            except ValueError as exc:
                raise ValueError(f"{path}:{n} — {exc}") from exc
    return labels
