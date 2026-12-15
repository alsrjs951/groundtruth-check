# A passing search test can hide a broken fix

[한국어 실습](#한국어-실습) · [Bring your own reranker](#bring-your-own-reranker) · [Use an agent](#give-a-coding-agent-the-test) · [Check a PR](#check-a-reviewed-pull-request)

One library search shows a reader two results. The answer happens to be third. Moving the last result first fixes that one test. Swap two inputs and the answer disappears again.

## Try it locally

Start in a new folder outside your repository. Use Python 3.9+ on macOS or Linux. The wheel has no runtime dependencies. The download needs a connection. All checks below run locally.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --no-deps https://github.com/alsrjs951/groundtruth-check/releases/download/v0.12.0/groundtruth_lab-0.12.0-py3-none-any.whl
```

```sh
groundtruth-lab stress --demo
groundtruth-lab stress --init-example library
```

The demo shows **88 failed orders out of 216** for the positional fix. Each of three questions has six orders. The ID change is a separate check. The demo exits 0. Run the actual test next. **Expect a failure** in this step and the next two checks.

```sh
python -IB -m unittest discover -s library
```

## Keep one counterexample

Only run Python you trust. The checker gives the function the question, candidate copies and allowed window. A Python file can still read files, print, use the network or hang. Review it first. Keep real data and saved failures out of Git, logs, issue reports and AI prompts.

```sh
groundtruth-lab stress --ranker library/ranker.py --cases library/cases.jsonl \
  --k 2 --window 3 --min-rel 2 --order require --ids require \
  --save-failure example-loss
```

The original passes, and trial 4 fails. There are 20 trials, including the original, one ID change and 18 changed orders. This example makes 60 calls. Before saving, the checker repeats two inputs for three questions each, adding 6 calls. Saving needs a fresh local directory. CI and Markdown output refuse exports.

```sh
export GROUNDTRUTH_RANKER="$PWD/library/ranker.py"
python -IB -m unittest discover -s example-loss
```

`example-loss/failing_case.json` contains the **full private cases and grades** plus one failing change. Removing even a passing query can change the decision. The generated `test_regression.py` pins the data digest. The checker detects edits to either file when replaying. A person able to replace the entire directory can replace both. Trust only folders you created and reviewed.

## Repair the function

The next command changes just `USE_TITLE` in `library/ranker.py`. Title overlap is enough on these made-up passages. Run both the full test and the saved counterexample again in the same shell.

```sh
python -c 'from pathlib import Path; p = Path("library/ranker.py"); p.write_text(p.read_text().replace("USE_TITLE = False", "USE_TITLE = True"))'
python -IB -m unittest discover -s library
python -IB -m unittest discover -s example-loss
```

Both should pass. If pytest is installed, `python -IB -m pytest -q library example-loss` runs the same tests. To rerun just the saved input and original without test discovery, use the following command.

```sh
groundtruth-lab stress --replay example-loss --ranker library/ranker.py
```

Now check all 216 orders plus one independent ID change. Expect **PASS**, 217 trials and 651 calls. A limited run of `exhaustive` still stops at the budget.

```sh
groundtruth-lab stress --ranker library/ranker.py --cases library/cases.jsonl \
  --k 2 --window 3 --min-rel 2 --order require --ids require \
  --strategy exhaustive --max-trials 217
```

## Bring your own reranker

Start with one fictional JSON object per line in `retrieval_cases.jsonl`. Keep stable document versions. `baseline` is the accepted reference. `hits` is the full candidate list in its original order. The missing grade for `login` stays unknown.

```jsonl
{"qid":"reset","query":"reset password","baseline":["guide"],"protected":true,"hits":[{"id":"billing","text":"payment","score":0.91},{"id":"login","text":"login","score":0.72},{"id":"guide","text":"reset password","score":0.68}],"grades":{"guide":2,"billing":0}}
```

Save this example as `ranker.py`. In your project, wrap the reviewed function you already use. Take only the first `window` hits for reranking, then append the remaining IDs unchanged.

```python
def rerank(query, hits, window):
    words = set(query.casefold().split())

    def key(hit):
        matches = len(words & set(hit["text"].casefold().split()))
        return -matches, -hit["score"]

    front = sorted(hits[:window], key=key)
    return [hit["id"] for hit in front + hits[window:]]
```

```sh
groundtruth-lab stress --ranker ranker.py --cases retrieval_cases.jsonl \
  --k 2 --min-rel 2 --window 3 --format json
```

For a callable in an existing Python project, use the same inputs directly. Expect PASS on the example.

```python
from groundtruth import stress_test
from ranker import rerank

result = stress_test(
    reranker=rerank, cases="retrieval_cases.jsonl",
    k=2, window=3, min_rel=2, max_trials=20,
    order="observe", ids="observe",
)
print(result.to_dict())  # aggregate counts
```

- `cases` accepts a path or a list of dictionaries. Each row needs a unique `qid`, a nonempty `query`, `baseline`, `hits` and `grades`. Set `protected` to true for any question that must keep its answer even if others improve.
- A hit has a unique string `id` within that query. Optional fields are `title`, `text`, `snippet` and a finite numeric retrieval `score`. A score travels with its hit. Strip other metadata before testing. Never use a judgment as a score. Return every supplied ID exactly once as a list or tuple.
- Each grade maps a baseline or candidate ID to a nonnegative integer. Omit unknown grades or use −1. A query succeeds when at least one of its top k hits reaches `min_rel`. A missing grade shared by the baseline and candidate is one unknown.
- Keywords, embeddings or dependencies can live in your own wrapper. Keep the function deterministic and local. Use the Python API for code that imports the rest of your project. The CLI expects a standalone trusted `.py` file defining `rerank(query, hits, window)`.
- Want a saved case from Python? Set `save_failure` to a new private folder, then use `replay_failure(rerank, folder)` from `groundtruth`. Only confirmed FAIL results are saved. Repeat with the same package and Python version. Rerun the whole check after repairing one example.

## Choose the contract

| Setting | Use it when | Loss on that change |
| --- | --- | --- |
| `observe` (default) | You want to learn whether a signal matters | REVIEW |
| `require` | The change should preserve retrieval quality | FAIL |
| `off` | The signal is intentionally meaningful | Skipped |

For example, choose `--order off` if the original sequence encodes a useful rank and `--ids off` for a ranker that looks up documents by ID. Neither option disables the original comparison. ID testing uses one consistent alias per ID across all questions and reverses the mapping before evaluation. It changes IDs independently of order. It cannot rule out every dependency on ID spelling.

**Read the exit code.** An invalid case, changed pool, altered tail or callback error gives ERROR (2). A confirmed loss on the original or a required change gives FAIL (1). An inconclusive comparison, an observed loss or a feasible required change left untested gives REVIEW (3). Other tested inputs give PASS (0). A changed top-k set can preserve Success@k. `changed_top_k` counts trials with at least one such set change.

`--max-trials` is 1–10,000 (default 20). Trial 1 uses the original input. If enabled and possible, the next trial changes IDs. `mixed` first swaps neighbors around the cutoff in up to three questions, then samples distinct orders. `random` skips those initial swaps. `exhaustive` visits orders lexicographically. Keep the file, row order, strategy, package, Python and seed fixed to repeat a run. The default seed is 0. Try another seed or increase the budget if `coverage` says `partial` or `untested`. ID coverage refers to the single alias check. The budget counts trials, so 100 questions × 20 trials can call a ranker 2,000 times before any export. No wall-clock timeout is imposed on local Python.

## Give a coding agent the test

Use the fictional project above or the [optional skill](../../skills/check-retrieval/SKILL.md). With Codex or Claude Code, give the agent a specific boundary and the command it can rerun.

> Change only `library/ranker.py`. Preserve the questions, grades, cutoff, window and tests. Use content. Run `python -IB -m unittest discover -s library` and the 217-trial command. Report original status, failed orders, coverage and unresolved judgments. Keep inputs and IDs out of the reply.

For real data, work from synthetic cases or approved local aggregates. Never paste the saved case into an agent. Recheck independently after the change.

## Check a reviewed pull request

Use [this workflow](pull-request.yml) only for a personal repository with a trusted standalone `ranker.py` and **fictional** `eval/cases.jsonl` on the base branch. Copy the workflow to `.github/workflows/stress.yml`. Set your own cutoff, window and policy. Review the pinned checker. Create the `run-reviewed-ranker` label once. The owner reviews the exact revision, including its workflow, before applying the label to a same-repository PR. Remove and reapply it after reviewing each new revision. Check the run SHA before relying on a result.

The job reads the base fixture and stops if it changed. It runs the reviewed Python file from the merge result on a hosted runner with read-only permissions. A PR can change its workflow. A label does not isolate code. Avoid secrets, self-hosted runners and privileged events. Keep the [file-only comparison](../gate/README.md) for outside contributions. See the [five fictional outcomes](https://github.com/alsrjs951/groundtruth-check/pull/23#issuecomment-7746799135) and [retrieval score check](https://github.com/alsrjs951/groundtruth-check/pull/23#issuecomment-7747090373).

Found a mismatch? [Report a fictional reproduction](https://github.com/alsrjs951/groundtruth-check/issues/new?template=reproduction.md) with version, modes, budget, seed, first differing step and aggregate result. Keep the failure directory local.

## 한국어 실습

도서관 검색에서 수령 기한을 물었습니다. 화면에는 상위 두 결과가 보이고 정답은 우연히 세 번째에 있습니다. 마지막 문서를 앞으로 옮기면 기존 테스트는 통과합니다. 다른 순서에서도 답을 찾을 수 있을지 확인해 봅니다.

저장소 밖의 빈 폴더에서 시작합니다. 아래 명령은 macOS·Linux와 Python 3.9 이상을 기준으로 작성했습니다. 설치 파일을 받은 뒤에는 모델이나 API 키 없이 로컬에서 실행됩니다.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --no-deps https://github.com/alsrjs951/groundtruth-check/releases/download/v0.12.0/groundtruth_lab-0.12.0-py3-none-any.whl
```

```sh
groundtruth-lab stress --demo
groundtruth-lab stress --init-example library
```

가상 질문 세 개에 후보가 세 개씩 있어 순서는 모두 216가지입니다. 마지막을 앞으로 옮기는 함수는 그중 **88가지에서 실패**합니다. ID만 바꾼 경우는 따로 셉니다. 시연 자체는 종료 코드가 0입니다. **다음 세 검사는 각각 실패하는 것이 정상입니다.** 한 단계씩 실행하세요.

```sh
python -IB -m unittest discover -s library
```

### 반례 하나 저장하기

검토한 Python 파일만 실행하세요. 함수에는 질문과 후보 사본, 허용 범위만 전달하지만 Python 코드는 파일을 읽거나 외부 통신을 하거나 멈추지 않을 수 있습니다. 실제 사례나 저장 폴더는 Git과 이슈, 로그, AI 대화에 올리지 마세요.

```sh
groundtruth-lab stress --ranker library/ranker.py --cases library/cases.jsonl \
  --k 2 --window 3 --min-rel 2 --order require --ids require \
  --save-failure example-loss
```

원래 입력은 통과합니다. 네 번째 시행에서 처음 실패합니다. 원래 입력 1회, ID 변경 1회, 순서 변경 18회로 총 20회입니다. 3개 질문에 60번 호출하고, 저장 직전에 두 입력의 순위가 같은지 6번 더 호출합니다. 새 로컬 경로에만 저장하며 CI나 Markdown 출력에서는 저장을 거절합니다.

```sh
export GROUNDTRUTH_RANKER="$PWD/library/ranker.py"
python -IB -m unittest discover -s example-loss
```

`example-loss/failing_case.json`에 **질문, 본문, ID, 판정 전체**와 실패한 변경 한 건이 있습니다. 통과한 질문 하나를 빼도 합계가 달라질 수 있어 모든 질문을 유지합니다. `test_regression.py`에 고정한 검사합과 대조해 변경을 감지합니다. 두 파일을 함께 바꿀 수 있는 사람은 검사도 바꿀 수 있으므로, 직접 생성하고 검토한 폴더에서만 실행하세요.

### 함수만 고쳐서 재실행하기

아래 첫 명령은 `library/ranker.py`에서 `USE_TITLE`만 바꿉니다. 이 가상 예제는 제목에 질문 단어가 몇 개 있는지로 구분할 수 있습니다. 같은 셸에서 전체 검사와 저장한 반례를 각각 실행합니다.

```sh
python -c 'from pathlib import Path; p = Path("library/ranker.py"); p.write_text(p.read_text().replace("USE_TITLE = False", "USE_TITLE = True"))'
python -IB -m unittest discover -s library
python -IB -m unittest discover -s example-loss
```

두 검사 모두 통과합니다. pytest를 설치한 환경에서는 `python -IB -m pytest -q library example-loss`도 쓸 수 있습니다. 원래 입력과 저장한 입력만 바로 실행하려면 다음 명령을 사용하세요.

```sh
groundtruth-lab stress --replay example-loss --ranker library/ranker.py
```

마지막으로 원래 입력을 포함한 모든 순서 216가지와 별도 ID 변경 한 번을 확인합니다. 예상 결과는 **PASS**, 217회 시행, 함수 651번 호출입니다. `exhaustive`도 예산에 도달하면 멈춥니다.

```sh
groundtruth-lab stress --ranker library/ranker.py --cases library/cases.jsonl \
  --k 2 --window 3 --min-rel 2 --order require --ids require \
  --strategy exhaustive --max-trials 217
```

### 내 재정렬 함수에 연결하기

먼저 아래 한 줄을 `retrieval_cases.jsonl`로 저장하세요. 질문과 문서의 판본을 고정합니다. `baseline`은 기준 순위이고 `hits`는 원래 순서의 전체 후보입니다. `login`의 판정은 비어 있으므로 미판정으로 남습니다.

```jsonl
{"qid":"reset","query":"reset password","baseline":["guide"],"protected":true,"hits":[{"id":"billing","text":"payment","score":0.91},{"id":"login","text":"login","score":0.72},{"id":"guide","text":"reset password","score":0.68}],"grades":{"guide":2,"billing":0}}
```

아래 코드를 `ranker.py`로 저장합니다. 실제 프로젝트에서는 사용 중인 함수를 연결하세요. 앞에서 `window`개까지만 정렬하고 나머지는 그대로 이어 붙입니다.

```python
def rerank(query, hits, window):
    words = set(query.casefold().split())

    def key(hit):
        matches = len(words & set(hit["text"].casefold().split()))
        return -matches, -hit["score"]

    front = sorted(hits[:window], key=key)
    return [hit["id"] for hit in front + hits[window:]]
```

```sh
groundtruth-lab stress --ranker ranker.py --cases retrieval_cases.jsonl \
  --k 2 --min-rel 2 --window 3 --format json
```

Python 프로젝트에서는 같은 입력을 다음처럼 직접 검사할 수 있습니다. 위 예제의 결과는 PASS입니다.

```python
from groundtruth import stress_test
from ranker import rerank

result = stress_test(
    reranker=rerank, cases="retrieval_cases.jsonl",
    k=2, window=3, min_rel=2, max_trials=20,
    order="observe", ids="observe",
)
print(result.to_dict())  # aggregate counts
```

- `cases`에 JSONL 경로나 딕셔너리 목록을 넣습니다. 행마다 고유한 `qid`, 비어 있지 않은 질문 `query`, 기준 `baseline`, 후보 `hits`와 판정 `grades`가 필요합니다. 다른 질문이 개선돼도 답을 잃으면 안 되는 질문은 `protected`를 true로 설정하세요.
- 후보마다 질문 안에서 고유한 문자열 `id`가 필요합니다. 문자열 `title`, `text`, `snippet`과 유한한 숫자 검색 점수 `score`는 선택 사항입니다. 점수는 해당 문서와 함께 이동합니다. 다른 메타데이터는 빼고 판정 등급을 점수로 넣지 마세요. 함수는 모든 후보 ID를 한 번씩 목록이나 튜플로 반환합니다.
- 등급은 기준 또는 후보의 ID별로 0 이상 정수입니다. 모르는 항목은 빼거나 −1로 둡니다. 상위 k개 중 하나라도 `min_rel` 이상이면 해당 질문은 성공입니다. 같은 질문의 기준과 후보에 있는 동일한 미판정 구절에는 같은 값을 적용합니다.
- 로컬에서 같은 입력에 같은 결과를 내는 함수를 쓰세요. 프로젝트의 다른 모듈을 불러와야 한다면 Python API가 편합니다. CLI에는 `rerank(query, hits, window)`가 있는 독립된 `.py` 파일을 지정합니다.
- Python에서는 `save_failure`에 개인용 새 폴더를 넣고 `groundtruth`에서 가져온 `replay_failure(rerank, folder)`로 재생합니다. 확정된 FAIL만 저장합니다. 같은 제품과 Python 버전을 사용하고 반례를 고친 뒤 전체 검사를 다시 실행하세요.

### 검사 가정 정하기

| 설정 | 적용할 때 | 바꾼 입력에서 손실이 나면 |
| --- | --- | --- |
| `observe` 기본 | 어떤 정보에 민감한지 탐색할 때 | REVIEW |
| `require` | 바뀌어도 검색 품질을 지켜야 할 때 | FAIL |
| `off` | 해당 정보를 의도적으로 사용할 때 | 그 변경은 생략 |

입력 순위가 유용한 신호라면 `--order off`, ID로 문서를 조회해야 한다면 `--ids off`를 선택하세요. 원래 입력은 항상 검사합니다. 같은 ID에 질문 간 동일한 대체 이름을 한 번 부여하고 결과를 원래 ID로 되돌린 뒤 평가합니다. 순서 변경과는 따로 실행합니다. 모든 ID 의존성을 검사하지는 않습니다.

잘못된 입력·후보 교체·허용 범위 밖 이동·함수 오류는 ERROR(2)입니다. 원래 입력이나 필수 변경에서 손실이 확정되면 FAIL(1)입니다. 판정이 부족하거나 관찰에서 손실이 발견되거나 가능한 필수 변경을 한 번도 검사하지 못하면 REVIEW(3)입니다. 그 외 검사한 입력은 PASS(0)입니다. 상위 k개의 집합이 바뀌어도 성공 여부는 유지될 수 있습니다. `changed_top_k`는 한 질문이라도 이 집합이 달라진 시행 수입니다.

`--max-trials`는 1~10,000이고 기본값은 20입니다. 원래 입력을 1회로 세고, ID 검사가 켜져 있고 후보가 있으면 다음 1회를 씁니다. `mixed`는 최대 세 질문에서 k위와 그다음 문서를 먼저 교환하고 이후 중복 없이 무작위로 고릅니다. `random`은 처음부터 무작위, `exhaustive`는 사전식 순서입니다. 파일·행 순서·전략·제품과 Python 버전·시드를 고정하면 재현할 수 있습니다. 기본 시드는 0입니다. `coverage`가 `partial` 또는 `untested`라면 예산을 늘리거나 다른 시드로 다시 확인하세요. ID 검사의 완료는 대체 이름 한 세트에만 해당합니다. 질문 100개에 20회면 내보내기 전에도 함수를 최대 2,000번 호출합니다. 로컬 Python 함수에 시간 제한을 걸지 않습니다.

### Codex나 Claude Code에 맡기기

가상 실습과 [선택형 스킬](../../skills/check-retrieval/SKILL.md)을 활용하세요. 아래처럼 바꿀 파일과 다시 확인할 명령을 지정할 수 있습니다.

> `library/ranker.py`만 수정해 줘. 질문, 판정, k, 허용 범위와 테스트는 그대로 두고 본문이나 제목으로 정렬해 줘. `python -IB -m unittest discover -s library`와 위 217회 검사를 실행해 줘. 원래 결과, 실패한 순서 수, 검사 범위와 남은 보류를 구분하고 입력이나 ID는 답변에 넣지 마.

실제 자료는 가상 예제나 승인된 로컬 집계로 대체합니다. 저장한 반례를 프롬프트로 전달하지 마세요. 수정 후 독립적으로 재검사하세요.

### 검토한 PR에서 실행하기

개인 저장소의 기준 브랜치에 가상 `eval/cases.jsonl`과 독립적인 `ranker.py`가 있을 때만 [예제](pull-request.yml)를 `.github/workflows/stress.yml`로 복사하세요. k, 허용 범위와 정책을 정하고 고정된 검사기 버전을 검토합니다. `run-reviewed-ranker` 라벨을 한 번 만듭니다. 소유자가 같은 저장소의 PR에서 워크플로까지 해당 판본을 검토한 뒤 라벨을 붙이면 실행됩니다. 새 커밋은 다시 검토하고 라벨을 떼었다 붙이세요. 결과를 사용하기 전에 커밋 SHA를 확인합니다.

기준 사례가 바뀌면 멈춥니다. 읽기 권한의 호스팅 실행기에서 병합 결과의 검토한 함수를 실행합니다. PR은 워크플로도 바꿀 수 있으며 라벨은 코드를 격리하지 않습니다. 비밀값, 자체 호스팅 실행기와 권한이 높은 이벤트를 피하세요. 외부 기여에는 [파일 전용 검사](../gate/README.md)를 유지하세요. [가상 변경 다섯 건](https://github.com/alsrjs951/groundtruth-check/pull/23#issuecomment-7746799135)과 [검색 점수 검사](https://github.com/alsrjs951/groundtruth-check/pull/23#issuecomment-7747090373)도 확인할 수 있습니다.

예상과 다르면 [가상 예제로 제보](https://github.com/alsrjs951/groundtruth-check/issues/new?template=reproduction.md)해 주세요. 버전, 모드, 예산, 시드, 처음 달라진 단계와 집계면 충분합니다. 반례 폴더는 올리지 마세요.
