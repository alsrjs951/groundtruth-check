# Check results from a RAG retriever

[한국어 실습](#내-rag-검색-결과로-실습하기) · [Example input](results.json) · [Adapter](convert.py) · [Pull request workflow](retrieval.yml)

A library visitor asks how long they can borrow a laptop. The new ranker moves the four-hour answer below an announcement about paintings. Does the change lose the answer at your cutoff? Try the fictional example locally, then map your own retriever's output to the same fields. You need Python 3.9+ and the [source](https://github.com/alsrjs951/groundtruth-check/tree/v0.6.0).

## One query, two cutoffs

From the source root on macOS or Linux, use a new folder in a private terminal. Run each command separately. Start without a judgment file.

```sh
work="$HOME/rag-laptop"
python3 -B -m examples.rag.convert examples/rag/results.json "$work"
python3 -B -m groundtruth audit --baseline "$work/before.jsonl" \
  --candidate "$work/after.jsonl" --policy direct-v1 --min-rel 2 --k 2 --sensitivity
python3 -B -m groundtruth audit --baseline "$work/before.jsonl" \
  --candidate "$work/after.jsonl" --policy direct-v1 --min-rel 2 --k 1 \
  --session "$work/review" --interactive --sensitivity
```

- **k = 2** gives PASS with zero judgments. Both runs show the same two passages, so the number of successes must tie. The exact number is still unknown.
- **k = 1** starts at REVIEW. Enter `2` for the four-hour answer and `0` for the paintings. Expect FAIL (exit 1). Success falls from one query to zero. Either grade crossing the threshold could reverse this result. Repeat the last command without `--interactive` and add `--format json` for the saved counts.

## Map your data

Use a JSON array with one object per question, following [results.json](results.json). Put your hits in retrieval order. The converter never sorts by score or sends data to a service.

| Input | Audit field | What to preserve |
| --- | --- | --- |
| `question_id`, `question`, `query` | `qid`, `question`, `query` | Stable ID, question shown to the judge and actual evaluation query |
| `before`, `after` | `passages` in separate files | Ordered lists, including empty results |
| `chunk_id`, `location`, `text` | `sid`, `boundary`, `text` | ID, stable document version and span, exact text shown |

To change field names, edit `context()` in your own copy of [convert.py](convert.py). With the wheel installed you can run the copy as `python convert.py input.json NEW_FOLDER`. Or call `before, after = convert(results)` in memory and pass both to [audit](../../docs/usage.en.md#verify-old-grades-before-reuse). A shared ID must have identical text and location throughout both runs. Use the same corpus revision and query. If you changed the query itself, evaluate the runs separately. Use `--history` only with a snapshot made at grading time.

Keep input, output and session folders outside your repository. Only copy fictional examples into CI. [Report a problem](../../CONTRIBUTING.md) using invented data.

## Copy a PR check

[retrieval.yml](retrieval.yml) is a complete check for a different repository. It uses **rank IDs and a judgment file**. The private audit contexts above stay local. To exercise it with public fictional data, install the [wheel](../../docs/usage.en.md#try-it-offline), then run the following in your target repository with new paths.

```sh
groundtruth-lab check --init-example eval
cp eval/improved.jsonl eval/candidate.jsonl
```

Copy [retrieval.yml](retrieval.yml) to `.github/workflows/retrieval.yml` and include only the workflow and `eval/{baseline,candidate,known}.jsonl` in a test PR. It verifies the download against the release checksums and writes aggregate Markdown. The example passes. Replacing the candidate with `regressed.jsonl` returns FAIL (1), and `pending.jsonl` returns REVIEW (3). Invalid input exits 2. All three stop the job. For your own fixture, use approved [rank and grade files](../../docs/usage.en.md#compare-your-own-runs) and set the depth and threshold. Keep IDs and labels stable across versions.

## 내 RAG 검색 결과로 실습하기

가상 도서관의 검색 결과에서 노트북 대여 시간이 적힌 구절이 2위로 밀렸습니다. 위 [첫 명령 묶음](#one-query-two-cutoffs)을 소스 루트에서 한 줄씩 실행하세요. macOS·Linux의 개인 터미널과 새 폴더를 사용합니다. Python 3.9 이상이면 별도 모델이나 API 키가 필요 없습니다.

1. [입력 예시](results.json)를 변경 전후의 두 파일로 변환합니다. **k가 2**이면 같은 두 구절이 양쪽에 있으므로 등급을 몰라도 동률로 통과합니다. 실제 성공 수는 미정입니다.
2. **k가 1**이면 보류로 시작합니다. 4시간이라고 답하는 구절에 `2`, 그림 전시 안내에 `0`을 입력하면 성공 수가 1에서 0으로 줄어 하락(종료 코드 1)합니다. 두 판정 중 하나만 성공 기준 반대편으로 바꿔도 결론이 뒤집힙니다. 마지막 명령에서 `--interactive`를 빼고 `--format json`을 붙이면 저장된 집계를 읽습니다.

[변환 코드](convert.py)의 `context()`를 복사해 내 검색기의 필드명에 맞추세요. 질문마다 `question_id`, 검수할 원질문 `question`, 평가 질의 `query`를 둡니다. `before`와 `after`에 각 검색 결과를 순서대로 넣습니다. 점수로 다시 정렬하지 않습니다. 검색 결과가 없으면 빈 목록을 둡니다. 각 결과의 `chunk_id`는 구절 ID, `location`은 판본과 위치, `text`는 실제 검수할 본문입니다. 전체에서 같은 ID의 위치와 본문은 같아야 합니다. 질문과 문서 판본도 맞춰야 합니다.

설치판에서는 복사한 파일로 `python convert.py input.json NEW_FOLDER`를 실행합니다. 파일 없이 `before, after = convert(results)`로 받아 [audit](../../docs/usage.md#예전-판정을-다시-써도-되는지-확인하기)에 넘겨도 됩니다. 판정 당시의 기록이 있는 경우에만 `--history`를 지정하세요. 원문·출력·검수 폴더는 저장소 밖에 보관합니다.

**PR 검사**는 위 [두 번째 명령 묶음](#copy-a-pr-check)으로 공개 가능한 가상 순위와 등급을 만듭니다. [워크플로](retrieval.yml)를 내 저장소의 `.github/workflows/retrieval.yml`에 복사하고 `eval`의 `baseline.jsonl`, `candidate.jsonl`, `known.jsonl`만 함께 올립니다. 내려받은 설치 파일의 체크섬을 확인하고 집계만 요약에 남깁니다. 예시는 통과합니다. 후보 파일을 `regressed.jsonl`로 교체하면 하락(1), `pending.jsonl`이면 보류(3), 입력 오류는 2로 검사가 중단됩니다. 다른 [가상 순위와 등급](../../docs/usage.md#2-내-검색-결과와-판정표로-비교하기)을 사용하려면 k와 성공 기준도 맞추세요. 실제 자료는 로컬에서만 처리하세요.
