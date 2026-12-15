# Check results from a RAG retriever

[한국어 실습](#내-rag-검색-결과로-실습하기) · [Example input](results.json) · [Adapter](convert.py) · [Pull request workflow](retrieval.yml)

A library visitor asks how long they can borrow a laptop. The new ranker moves the four-hour answer below an announcement about paintings. Does the change lose the answer at your cutoff? Try the fictional example locally, then map your own retriever's output to the same fields. You need Python 3.9+ and the [source](https://github.com/alsrjs951/groundtruth-check/tree/v0.12.0).

## Protect a RAG query

A new ranking answers a question about paintings and loses the laptop loan period. Before ranking, the library chose `laptop` as a protected ID. Compare the [two fictional retrieval results](two-queries.json), the [grades for their original context](grades.jsonl) and the [one-line list](critical.jsonl).

From a source checkout, use a new local folder and run the commands separately. The source includes the adapter. To use a wheel, call the adapter with the source files and replace `python3 -B -m groundtruth` with `groundtruth-lab`.

```sh
work="$HOME/rag-protected"
python3 -B -m examples.rag.convert examples/rag/two-queries.json "$work"
python3 -B -m groundtruth snapshot --context "$work/before.jsonl" \
  --qrels examples/rag/grades.jsonl --policy direct-v1 --out "$work/grades.json"
python3 -B -m groundtruth audit --baseline "$work/before.jsonl" --candidate "$work/after.jsonl" \
  --history "$work/grades.json" --k 1 --min-rel 2 --policy direct-v1 --format markdown
python3 -B -m groundtruth audit --baseline "$work/before.jsonl" --candidate "$work/after.jsonl" \
  --history "$work/grades.json" --k 1 --min-rel 2 --policy direct-v1 \
  --protect-queries examples/rag/critical.jsonl --format markdown
```

Expected results are **PASS (0)** at one hit each, then **FAIL (1)** on the same rankings. All four judgments still match. Only the protected requirement changed.

For your own retriever, map `question_id` to a stable ID and keep the original order of `before` and `after`. Pick IDs for the list before you inspect the new results. Use only judgments collected on the recorded context. If you have none, skip the snapshot and remove `--history`. For unresolved pairs, replace `--format markdown` with `--session "$work/review" --interactive` on a private terminal. Keep real rankings, grades and the list local.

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

## Review only the new passage

After the k = 1 review above, save its two grades in a new file. Continue with the same `work` variable in a private terminal. The first command prints **Snapshot saved** and still exits 1 for the original loss. Run each command separately.

```sh
python3 -B -m groundtruth audit --baseline "$work/before.jsonl" \
  --candidate "$work/after.jsonl" --policy direct-v1 --min-rel 2 --k 1 \
  --session "$work/review" --save-snapshot "$work/first.json"
python3 -B -m examples.rag.convert examples/rag/next.json "$work/next"
python3 -B -m groundtruth audit --baseline "$work/next/before.jsonl" \
  --candidate "$work/next/after.jsonl" --policy direct-v1 --min-rel 2 --k 1 \
  --history "$work/first.json" --session "$work/next-review" --interactive
```

The [next candidate](next.json) returns a new passage about the service desk. The old loan rule is reused. The paintings are outside the new cutoff. Enter `2` for the new four-hour answer. The two runs tie and pass. To continue, save from the new session using the same `--history` and a fresh destination.

For your own runs, use a stable ID and a location that identifies the actual source span. A build number in every ID makes every passage look new. Preserve changes that affect meaning, including a heading if it determines how a passage should be read. Never force a match by reusing an old location after a split or by supplying stale text.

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

If a pull request may change the evaluation files too, use [the two-revision workflow](../gate/README.md#set-up-a-pull-request). [Export these two questions](../gate/README.md#use-your-rag-results) as rank IDs to try it. The following example reads one revision.

[retrieval.yml](retrieval.yml) is a complete check for a different repository. It uses **rank IDs and a judgment file**. The private audit contexts above stay local. To exercise it with public fictional data, install the [wheel](../../docs/usage.en.md#try-it-offline), then run the following in your target repository with new paths.

```sh
groundtruth-lab check --init-example eval
cp eval/improved.jsonl eval/candidate.jsonl
printf '%s\n' '{"qid":"recover"}' > eval/critical.jsonl
```

Copy [retrieval.yml](retrieval.yml) to `.github/workflows/retrieval.yml` and include only the workflow and `eval/{baseline,candidate,known,critical}.jsonl` in a test PR. It verifies the download against the release checksums and writes aggregate Markdown. After the real check passes, a fictional example expects PASS, a protected FAIL, then a fixed PASS. Only that example accepts the deliberate failure. Review changes to the selection and baseline separately. A contributor can weaken the test by changing either file. No real snapshot or session is needed. Replacing the candidate with `regressed.jsonl` returns FAIL (1), and `pending.jsonl` returns REVIEW (3). Invalid input exits 2. All three stop the job. For your own fixture, use approved [rank and grade files](../../docs/usage.en.md#compare-your-own-runs) and set the depth and threshold. Keep IDs and labels stable across versions.

## 내 RAG 검색 결과로 실습하기

[이 두 질문을 순위 ID로 변환](../gate/README.md#내-rag에-연결하기)해 기준 커밋과 PR의 판정을 함께 확인할 수도 있습니다. 기존 `retrieval.yml`은 한 판본만 읽습니다.

가상 도서관의 검색 결과에서 노트북 대여 시간이 적힌 구절이 2위로 밀렸습니다. 위 [첫 명령 묶음](#one-query-two-cutoffs)을 소스 루트에서 한 줄씩 실행하세요. macOS·Linux의 개인 터미널과 새 폴더를 사용합니다. Python 3.9 이상이면 별도 모델이나 API 키가 필요 없습니다.

1. [입력 예시](results.json)를 변경 전후의 두 파일로 변환합니다. **k가 2**이면 같은 두 구절이 양쪽에 있으므로 등급을 몰라도 동률로 통과합니다. 실제 성공 수는 미정입니다.
2. **k가 1**이면 보류로 시작합니다. 4시간이라고 답하는 구절에 `2`, 그림 전시 안내에 `0`을 입력하면 성공 수가 1에서 0으로 줄어 하락(종료 코드 1)합니다. 두 판정 중 하나만 성공 기준 반대편으로 바꿔도 결론이 뒤집힙니다. 마지막 명령에서 `--interactive`를 빼고 `--format json`을 붙이면 저장된 집계를 읽습니다.

[변환 코드](convert.py)의 `context()`를 복사해 내 검색기의 필드명에 맞추세요. 질문마다 `question_id`, 검수할 원질문 `question`, 평가 질의 `query`를 둡니다. `before`와 `after`에 각 검색 결과를 순서대로 넣습니다. 점수로 다시 정렬하지 않습니다. 검색 결과가 없으면 빈 목록을 둡니다. 각 결과의 `chunk_id`는 구절 ID, `location`은 판본과 위치, `text`는 실제 검수할 본문입니다. 전체에서 같은 ID의 위치와 본문은 같아야 합니다. 질문과 문서 판본도 맞춰야 합니다.

설치판에서는 복사한 파일로 `python convert.py input.json NEW_FOLDER`를 실행합니다. 파일 없이 `before, after = convert(results)`로 받아 [audit](../../docs/usage.md#예전-판정을-다시-써도-되는지-확인하기)에 넘겨도 됩니다. 판정 당시의 기록이 있는 경우에만 `--history`를 지정하세요. 원문·출력·검수 폴더는 저장소 밖에 보관합니다.

**PR 검사**는 위 [PR 실습 명령](#copy-a-pr-check)으로 공개 가능한 가상 순위와 등급을 만듭니다. [워크플로](retrieval.yml)를 내 저장소의 `.github/workflows/retrieval.yml`에 복사하고 `eval`의 `baseline.jsonl`, `candidate.jsonl`, `known.jsonl`과 `critical.jsonl`만 함께 올립니다. 내려받은 설치 파일의 체크섬을 확인하고 집계만 요약에 남깁니다. 예시는 통과합니다. 후보 파일을 `regressed.jsonl`로 교체하면 하락(1), `pending.jsonl`이면 보류(3), 입력 오류는 2로 검사가 중단됩니다. 다른 [가상 순위와 등급](../../docs/usage.md#2-내-검색-결과와-판정표로-비교하기)을 사용하려면 k와 성공 기준도 맞추세요. 실제 자료는 로컬에서만 처리하세요.

PR 검사가 통과하면 설치판의 가상 자료에서 기본 통과, 지정 하락, 수정 후 통과 순서를 확인합니다. 가상 재현에서만 의도한 실패 코드를 허용합니다. 기준 순위와 지정 목록을 바꾸면 검사 기준이 달라지므로 변경 내역을 따로 검토하세요. 실제 검수 이력이나 판정 기록은 CI에 올리지 않습니다.

## 내 RAG에서 중요한 질문 지정하기

새 검색기는 그림이 들어오는 시기를 찾아주지만 노트북 대여 시간은 놓칩니다. 도서관은 비교 전에 대여 시간 질문의 ID인 `laptop`을 지정했습니다. [가상 검색 결과](two-queries.json), [기존 문맥의 등급](grades.jsonl), [지정 목록](critical.jsonl)을 확인하세요.

소스 저장소 루트에서 새 경로를 정하고 명령을 따로 실행하세요. 변환기는 소스에 들어 있습니다. 설치판을 쓸 때도 첫 변환에는 소스의 예제 파일을 사용하고 나머지 명령의 `python3 -B -m groundtruth`를 `groundtruth-lab`으로 바꾸세요.

```sh
work="$HOME/rag-protected"
python3 -B -m examples.rag.convert examples/rag/two-queries.json "$work"
python3 -B -m groundtruth snapshot --context "$work/before.jsonl" \
  --qrels examples/rag/grades.jsonl --policy direct-v1 --out "$work/grades.json"
python3 -B -m groundtruth audit --baseline "$work/before.jsonl" --candidate "$work/after.jsonl" \
  --history "$work/grades.json" --k 1 --min-rel 2 --policy direct-v1 --format markdown
python3 -B -m groundtruth audit --baseline "$work/before.jsonl" --candidate "$work/after.jsonl" \
  --history "$work/grades.json" --k 1 --min-rel 2 --policy direct-v1 \
  --protect-queries examples/rag/critical.jsonl --format markdown
```

같은 판정 네 쌍을 재사용합니다. 전체 성공 수는 하나씩 같아 **PASS(0)**입니다. 같은 순위에 대여 시간 질문을 지정하면 **FAIL(1)**입니다.

내 자료에서는 `question_id`를 일관된 ID로 두고 `before`와 `after`의 순서를 보존하세요. 새 결과를 보기 전에 지킬 질문을 고릅니다. 판정 당시 문맥이 남아 있는 등급만 기록하세요. 검수 기록이 없으면 저장 단계를 건너뛰고 `--history`를 뺍니다. 보류가 나오면 개인 터미널에서 `--format markdown` 대신 `--session "$work/review" --interactive`를 넣고 검수하세요. 실제 자료와 지정 목록은 로컬에 두세요.

## 새 구절만 검수하기

위 k=1 실습에서 두 건을 입력했다면 [두 번째 검색 실습 명령](#review-only-the-new-passage)을 같은 터미널에서 한 줄씩 실행하세요. 첫 명령은 기존 하락으로 종료 코드 1을 내고 ‘판정 기록 저장 2’를 표시합니다. 두 번째 명령으로 [새 검색 결과](next.json)를 변환합니다.

마지막 명령은 기존 대여 규칙을 재사용합니다. 그림 안내는 상위 1개에서 빠집니다. 새로 들어온 안내 데스크 구절에 4시간이라고 적혀 있으므로 `2`를 입력하세요. 양쪽 모두 성공해 동률로 통과합니다. 다음에도 쓰려면 이번 `--history`와 새 세션을 그대로 두고 `--interactive` 대신 `--save-snapshot`과 새 파일명을 지정합니다.

내 검색 결과에서는 구절을 일관되게 식별할 ID와 실제 위치를 쓰세요. 빌드 번호를 모든 ID에 넣으면 매번 전부 새 구절로 보입니다. 제목이 답의 의미에 영향을 준다면 그 정보도 문맥에 담으세요. 구절을 분할한 뒤 옛 경계를 그대로 쓰거나 바뀐 본문을 예전 내용으로 덮어 일치를 강제하면 안 됩니다.
