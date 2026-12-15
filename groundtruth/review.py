"""정답표를 참조하지 않고 현재까지 공개된 판정만으로 다음 요청을 결정한다."""

import hashlib
import json
import math


def _name(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip() == value


def _binary(label):
    # JSON true/false는 정수 1/0과 구분한다.
    return type(label) is int and label in (0, 1)


def _ranking(ids, k):
    if not isinstance(ids, (list, tuple)) or not all(map(_name, ids)):
        raise ValueError("순위는 비어 있지 않은 문자열 ID의 목록이어야 합니다.")
    if len(ids) > k or len(set(ids)) != len(ids):
        raise ValueError("상위 k개 이내의 중복 없는 목록이 필요합니다.")
    return tuple(ids)


def digest(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


class Review:
    """한 질문의 재개 가능한 Success@k 비교. prior에는 A 판정만 허용한다."""

    def __init__(self, *, qid, snapshot, k, a, b, prior, context_hash=""):
        if not _name(qid) or not _name(snapshot) or type(k) is not int or k < 1:
            raise ValueError("질문 ID, 판본, 양의 정수 k가 필요합니다.")
        a, b = _ranking(a, k), _ranking(b, k)
        if not isinstance(prior, dict) or set(prior) != {
            "qid",
            "snapshot",
            "source",
            "labels",
        }:
            raise ValueError("기존 판정의 출처와 키를 확인하세요.")
        if (
            prior["qid"] != qid
            or prior["snapshot"] != snapshot
            or not _name(prior["source"])
        ):
            raise ValueError("다른 질문·판본이거나 출처가 없습니다.")
        labels = prior["labels"]
        if (
            not isinstance(labels, dict)
            or set(labels) != set(a)
            or not all(map(_binary, labels.values()))
        ):
            raise ValueError("A 상위 목록과 정확히 일치하는 0/1 판정이 필요합니다.")

        self._qid = qid
        self._snapshot = snapshot
        self._k = k
        self._a_hit = int(any(labels.values()))
        self._b_hit = any(labels.get(sid) == 1 for sid in b)
        self._new = tuple(sid for sid in b if sid not in labels)
        self._history = []
        self._key = digest(["success-v1", qid, snapshot, context_hash, k, a, b, prior])

    @property
    def next_task(self):
        """미결이면 다음 한 건만, 완료이면 None을 반환한다."""
        i = len(self._history)
        if self._b_hit or i == len(self._new):
            return None
        return {"qid": self._qid, "sid": self._new[i], "task": self._key}

    def accept(self, answer):
        task = self.next_task
        if task is None:
            raise ValueError("이미 종료된 질문입니다.")
        required = set(task) | {"label", "source"}
        if (
            not isinstance(answer, dict)
            or set(answer) - required - {"seconds"}
            or not required.issubset(answer)
            or any(answer[key] != value for key, value in task.items())
        ):
            raise ValueError(
                "검수 요청과 일치하지 않습니다. 판본, 순서, 중복을 확인하세요."
            )
        if not _binary(answer["label"]) or not _name(answer["source"]):
            raise ValueError("0/1 판정과 출처가 필요합니다.")
        seconds = answer.get("seconds")
        if seconds is not None and (
            type(seconds) not in (int, float)
            or seconds < 0
            or not math.isfinite(seconds)
        ):
            raise ValueError("시간은 유한한 0 이상의 초 단위 수치여야 합니다.")
        # 이력의 앞부분이 바뀌면 이후 요청 키도 무효가 된다.
        self._key = digest([self._key, answer])
        self._history.append(answer.copy())
        self._b_hit = answer["label"] == 1

    def result(self):
        task = self.next_task
        if task is not None:
            reason = "pending"
        elif self._b_hit:
            reason = "new_positive" if self._history else "shared_positive"
        else:
            reason = "exhausted"
        return {
            "qid": self._qid,
            "snapshot": self._snapshot,
            "k": self._k,
            "a_hit": self._a_hit,
            "b_hit": None if task else int(self._b_hit),
            "reason": reason,
            "next": task,
            "reviewed": [answer.copy() for answer in self._history],
            "unjudged": list(self._new[len(self._history) :]),
        }
