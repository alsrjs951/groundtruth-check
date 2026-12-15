"""0.1.0 질문 파일과 판정 이력을 표본 단위로 검수한다."""

from dataclasses import replace
from pathlib import Path

from .comparison import ReviewRequest, compare
from .session import answer_log, prepare


def case_inputs(sessions):
    a, b, judgments, counts, tasks = {}, {}, {}, {}, {}
    group = None
    for case in sessions:
        row = case.review.result()
        key = (row["snapshot"], row["k"])
        if group is not None and key != group:
            raise ValueError("비교에는 한 판본과 같은 k가 필요합니다.")
        group = key
        qid = row["qid"]
        a[qid], b[qid] = case.a, case.b
        judgments[qid] = dict(case.prior)
        judgments[qid].update((x["sid"], x["label"]) for x in row["reviewed"])
        counts[qid] = len(row["reviewed"])
        tasks[qid] = row["next"]

    return a, b, judgments, group[1], counts, tasks


def compare_sessions(sessions, goal):
    a, b, judgments, k, counts, tasks = case_inputs(sessions)
    result = compare(a, b, judgments, k=k, goal=goal)
    # 검수 도중 멈춘 경우, 같은 깊이에서 남은 질문부터 이어간다.
    depth = min((counts[r.qid] for r in result.next_reviews), default=None)
    batch = []
    for request in result.next_reviews:
        task = tasks[request.qid]
        if not task or task["sid"] != request.sid:
            raise ValueError("질문별 요청과 비교 요청이 일치하지 않습니다.")
        if counts[request.qid] == depth:
            batch.append(ReviewRequest(**task))
    return replace(result, next_reviews=tuple(batch), reviewed=sum(counts.values()))


def compare_cases(cases, answers=None, *, goal="rank"):
    """파일을 변경하지 않고 기존 검수 이력을 재생한다."""
    sessions = prepare(Path(cases), Path(answers) if answers is not None else None)
    return compare_sessions(sessions, goal)


def review_batches(sessions, path, goal):
    """요청 한 묶음이 끝날 때마다 중단 여부를 다시 판단한다."""
    state = compare_sessions(sessions, goal)
    by_id = {c.review.result()["qid"]: c for c in sessions}
    with answer_log(path) as record:
        while state.next_reviews:
            deferred = False
            for request in state.next_reviews:
                label = record(by_id[request.qid])
                if label == "q":
                    return compare_sessions(sessions, goal)
                if label == "?":
                    deferred = True
            state = compare_sessions(sessions, goal)
            if deferred:
                break
    return state
