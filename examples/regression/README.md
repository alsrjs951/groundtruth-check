# 문서 검색 변경 실습 · Try a retrieval change

[가상 도움말](manual.json)에는 구절 6개와 질문 3개가 있다. 문서 하나는 제목과 본문으로 구성한다. 기준 검색기는 질문과 제목의 단어 교집합 크기가 큰 순서, 동점이면 구절 ID 오름차순으로 정렬한다. 겹치는 단어가 없으면 제외한다. 상위 1개에서 제목과 본문이 질문에 답하는지 평가한다. 순위 생성에는 판정을 쓰지 않는다.

저장소 루트에서 빈 경로를 지정한다. Python 3.9 이상에서 모델이나 서버 없이 실행할 수 있다.

```sh
python3 -B -m groundtruth.demo_search trial
python3 -B -m groundtruth compare --baseline trial/baseline.jsonl --candidate trial/pending.jsonl --qrels trial/known.jsonl --k 1
python3 -B -m groundtruth compare --baseline trial/baseline.jsonl --candidate trial/pending.jsonl --qrels trial/reviewed.jsonl --k 1
```

| 파일 | 변경 | A 성공 | B 성공 | B−A | 해석 |
| --- | --- | ---: | ---: | ---: | --- |
| improved | remove를 delete로 치환 | 2 | 3 | +1 | 성공 한 건 증가 |
| regressed | 본문만 검색 | 2 | 0~1 | −2~−1 | 어떤 판정에도 감소 |
| pending | restore를 불용어로 처리 | 2 | 1~2 | −1~0 | 감소 또는 동률 |
| pending + reviewed | 같은 순위에 판정 한 건 추가 | 2 | 2 | 0 | 동률 |

`remove workspace`에서 제목 검색은 동점인 멤버 삭제 문서를 먼저 찾는다. 동의어를 바꾸면 작업 공간 자체를 삭제하는 문서를 찾는다. 본문 검색은 `sync interval`의 설정 방법 대신 로그 형식을 찾는다. `restore`를 무시하면 `d2` 대신 `d1`이 먼저 나온다. 이 질문에서 `d1`을 읽고 복구 방법을 알려 준다고 판정하면 보류가 해소된다. `known.jsonl`과 `reviewed.jsonl`을 대조할 수 있다.

## English

From the repository root run the commands above, using a new output directory. The toy retriever scores six fictional help articles by word overlap, breaking ties by ascending ID. It uses no relevance labels. The existing title search answers two of three queries at rank one. A synonym fixes one miss. Body search loses the scheduling answer. Dropping “restore” moves an unjudged article to rank one. Confirm that article explains recovery, then rerun with the updated labels to verify the tie. These are constructed examples, not user measurements.

## 회귀 검사 · Regression check

```sh
python3 -B -m groundtruth check --demo improved
python3 -B -m groundtruth check --demo regressed
python3 -B -m groundtruth check --demo pending --budget 1 --requests private.jsonl
python3 -B -m groundtruth check --demo reviewed
```

위 명령은 한 줄씩 실행한다. 종료 코드는 순서대로 0, 1, 3, 0이다. 세 번째 명령은 식별자가 담긴 새 파일을 로컬에만 만든다. 예제에서 받은 요청은 `recover`의 `d1`이다. 실제 업무에서는 근거를 확인한 뒤 판정표를 갱신한다. 추가 검수가 어렵다면 REVIEW를 유지한다.

Run each line separately. Expect PASS (0), FAIL (1), REVIEW (3), then PASS (0). Keep the request file local. In production, obtain a real judgment before updating the labels. The final example uses a prewritten judgment for the fictional article.

## PR에서 검사하기 · GitHub Actions

[복사 가능한 워크플로](../../.github/workflows/retrieval.yml)를 소스 루트의 `.github/workflows/retrieval.yml`에 둔다. 같은 루트에 검토한 이 버전의 `groundtruth/`, `examples/`, `tests/`가 있으면 추가 설치가 필요 없다. [MIT 라이선스](../../LICENSE)의 저작권과 허락 고지를 함께 유지한다.

1. 예제는 가상 검색 결과를 만들고 동의어 변경을 검사한다. 각 명령은 별개의 프로세스다. 실제로 적용할 때는 생성 단계를 승인된 테스트 입력으로 바꾸고 기존·변경 순위, 판정표, k와 등급 기준을 고정한다. 두 실행의 질문 집합을 원래 목록과 대조한다.
2. `improved.jsonl`을 `regressed.jsonl`로 바꾸면 FAIL(1), `pending.jsonl`로 바꾸면 REVIEW(3), 없는 파일을 지정하면 ERROR(2)다. REVIEW일 때 로컬에서 판정을 보완하고 같은 순위로 재검사한다. 예제에서는 `pending.jsonl`과 `reviewed.jsonl`이 동률로 통과한다.
3. 결과가 PASS(0)일 때만 검사 단계가 성공한다. GitHub의 [종료 코드](https://docs.github.com/en/actions/how-tos/create-and-publish-actions/set-exit-codes)와 [작업 요약](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary)을 사용한다. `continue-on-error`, `|| true`를 덧붙이지 않는다. 필수 검사 지정과 병합은 별도 결정이다.

[PR 이벤트](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)에서는 변경된 코드도 실행된다. [GitHub의 안전한 사용 안내](https://docs.github.com/en/actions/reference/security/secure-use)를 따른다. 비밀 값, 민감한 입력이나 권한 있는 실행 환경을 연결하지 않는다. Markdown 모드에는 고정 문구와 숫자만 들어가며 대화형 검수와 요청 파일 생성은 허용하지 않는다. 실행기 로그에는 워크플로 자체의 명령과 인프라 경로가 남을 수 있다. 원문, 실제 ID, 경로를 워크플로에 써 넣지 않는다. 로컬 검수 이력과 요청 파일은 업로드하지 않는다.

Copy the [workflow](../../.github/workflows/retrieval.yml) with the reviewed `groundtruth/`, `examples/` and `tests/` trees and the [license](../../LICENSE). The test suite checks all four exit codes. The final step checks one change. Only PASS succeeds. Replace the toy generator with non-sensitive test inputs and verify the fixed query set separately. Keep review files local. A PR can change code, so keep credentials and private inputs out of this job. The summary contains only counts and fixed messages. The workflow sets no merge policy.
