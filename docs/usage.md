# GroundTruth Lab 0.12.0 사용 안내

**검색을 바꾼 뒤 정답을 찾는 질문 수가 줄었나요?** 같은 질문에 대한 두 순위와 이미 가진 판정으로 검사합니다. [English guide](usage.en.md)

[원래 기준으로 PR 검사하기](#원래-기준으로-pr-검사하기) · [예전 판정을 다시 써도 되는지 확인하기](#예전-판정을-다시-써도-되는지-확인하기) · [다음 검색 변경에 쓰기](#다음-검색-변경에-쓸-판정-저장하기) · [설치 안내](#1-설치하고-가상-예제-실행하기)

## 첫 테스트를 통과한 재정렬 함수 검사하기

`groundtruth-lab stress --demo`를 실행하세요. 원래 입력을 통과한 함수가 가상 도서관의 216가지 순서 중 88가지에서 실패합니다. [실패하는 테스트 만들고 고치기](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/stress/README.md#한국어-실습) · [내 재정렬 함수에 연결하기](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/stress/README.md#내-재정렬-함수에-연결하기)

프로젝트 기준을 적용해 `stress_test(reranker, cases, k=2, window=3, min_rel=2)`를 사용하세요. 원래 판정과 순서·ID 변경에 대한 경고를 구분하세요. 두 변경 모두 기본은 `observe`입니다. 필수 조건은 `require`, 의미 있는 신호라면 `off`로 바꾸세요. 기본 20회는 원래 입력까지 포함합니다. 검사 범위를 확인하고 검토한 함수만 실행하세요. `--save-failure`로 생성한 폴더에는 사례, 판정과 ID가 들어갑니다. Git에 올리지 말고 반례를 고친 뒤 전체 검사도 다시 실행하세요.

## 순서를 바꿔서 복구할 수 있는지 확인하기

`groundtruth-lab demo rerank`를 실행하세요. 소스에서는 `python3 -B -m groundtruth demo rerank`입니다. 같은 오답 두 개도 세 번째 결과에 따라 해결 방법이 달라집니다. [한 줄 수정으로 검색 고치기와 내 데이터 연동](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/diagnose/README.md#한국어-실습)

`check --diagnose` 또는 `check(..., diagnose=True)`로 화면에 보이는 k개를 고정하고 몇 위까지 재정렬해야 통과할 수 있는지 계산합니다. `possible_depth`는 미판정이 유리하게 채워질 때, `guaranteed_depth`는 미판정이 어떻게 채워져도 통과하는 한 가지 순서가 있을 때의 최소 깊이입니다. 값이 없으면 현재 후보로는 해당 조건을 만족할 수 없습니다. 실제 판정은 그대로입니다. [계산 근거](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/docs/reranking.md)

`verify-rerank` 또는 `verify_rerank(a, b, c, grades, k=2, window=3)`에 기준 순위, 기존 후보와 재정렬한 전체 순위를 넣으세요. PR에서는 `gate --rerank-window 3` 또는 `check_gate(base, proposal, rerank_window=3)`를 씁니다. 기준 폴더의 `candidate.jsonl`을 읽고 후보 교체와 3위 뒤의 이동을 거절하며 집계 진단을 포함합니다. SQLite 재검색은 따로 실행하세요. `--details NEW.json`과 Python의 질문별 결과는 개인 폴더에서만 확인하세요.

## SQLite 검색 다시 실행하기

SQLite FTS5를 지원하는 Python 3.9 이상에서 `groundtruth-lab demo sqlite`를 실행하세요. 소스에서는 `python3 -B -m groundtruth demo sqlite`를 씁니다. 가상의 도움말을 제목에서 본문 검색으로 바꾸면 성공한 질문이 2개에서 1개로 줄고 FAIL(1)로 끝납니다. [복구 실습과 내 데이터·PR 연결](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/sqlite/README.md#5분-실습)

`groundtruth-lab retrieve sqlite --input proposal --out fresh.jsonl`로 새 순위를 만듭니다. `gate`에 `--replay sqlite`를 붙이거나 `check_gate("base", "proposal", replay="sqlite")`로 기준과 후보를 다시 검색해 제출된 순위와 대조하세요. FTS5 미지원, 잘못된 파일과 순위 불일치는 ERROR(2) 또는 `GateError`로 멈춥니다. 재검색에 성공하면 검색 판정이 FAIL이나 REVIEW여도 JSON에 `"replay": "sqlite"`가 들어갑니다.

## 3분 실습 · 도움말 검색 바꿔 보기

Python 3.9 이상에서 시작하세요. 소스가 있다면 `pyproject.toml`이 있는 폴더에서 한 줄만 실행합니다.

```sh
python3 -B -m groundtruth check --demo
```

설치한 경우에는 `groundtruth-lab check --demo`를 실행하세요. 설치 파일만 있다면 아래 오프라인 설치 절차를 따르세요.

```text
PASS  Success@1 · 3개 질문 · B−A +1개
이 표본에서 성공 수가 감소하지 않습니다. 동률도 통과합니다.
```

기존 제목 검색 A는 작업 공간을 지우려는 질문에 멤버 삭제 문서를 보여 줍니다. B에서 “remove”를 “delete”로 바꾸면 작업 공간 삭제 문서를 찾습니다. 성공은 3개 중 2개에서 3개로 늘었습니다. `--demo` 뒤에 아래 이름을 붙여 다른 상황을 확인하세요.

| 이름 | 무엇이 바뀌었나 | B의 성공 수 | B−A | 결과와 종료 코드 |
| --- | --- | ---: | ---: | --- |
| `improved` | 위 동의어 적용 | 3 | +1 | PASS 0 |
| `regressed` | 본문만 검색 | 0~1 | −2~−1 | FAIL 1 |
| `pending` | “restore”를 검색어에서 제외 | 1~2 | −1~0 | REVIEW 3 |
| `reviewed` | 같은 순위에서 판정 한 건 추가 | 2 | 0 | PASS 0 |

입력 오류는 2입니다. 성공 수가 줄어들 가능성이 없으면 PASS, 어떤 판정을 추가해도 줄면 FAIL, 둘 다 가능하면 REVIEW입니다. 기본 검사는 동률을 허용합니다. **집계가 같아도 특정 질문이 실패로 바뀔 수 있습니다.** [중요한 질문을 지정](#중요한-질문의-하락-막기)하면 같은 실행에서 하락을 확인할 수 있습니다.

### 보류를 한 건으로 해소하기

설치 후 새 작업 폴더에서 **한 줄씩** 실행하세요. 소스 폴더에서는 `groundtruth-lab` 대신 `python3 -B -m groundtruth`를 사용합니다. 두 번째 명령은 의도적으로 종료 코드 3을 돌려줍니다.

```sh
groundtruth-lab check --init-example trial
groundtruth-lab check --baseline trial/baseline.jsonl --candidate trial/pending.jsonl --qrels trial/known.jsonl --k 1 --budget 1 --requests private.jsonl --format json
groundtruth-lab check --baseline trial/baseline.jsonl --candidate trial/pending.jsonl --qrels trial/reviewed.jsonl --k 1 --format json
```

1. 두 번째 명령의 `delta_hits`는 `[-1, 0]`입니다. 새로 만든 `private.jsonl`에는 `{"qid":"recover","sid":"d1"}`만 있습니다. 질문과 구절 ID도 민감할 수 있어 로컬에 보관합니다.
2. “restore snapshot”에 대해 d1은 History에서 저장한 판본을 골라 Restore를 누르라고 설명합니다. 그 구절만으로 복구할 수 있어 이 가상 예제의 판정은 1입니다. `reviewed.jsonl`에 이 답을 미리 넣어 두었습니다. 마지막 명령에서는 차이가 `[0, 0]`으로 바뀝니다.
3. 자신의 순위로 바꿀 때는 질문·문서 판본·구절 ID·k·등급 기준을 고정합니다. 원래 질문 목록과도 대조하세요. 양쪽에서 모두 누락된 질문은 `--protect-queries`에 포함한 경우에만 발견합니다. 실제 근거를 확인한 경우에만 판정표 사본에 답을 넣고 다시 실행합니다. 모르겠다면 보류하세요.

### 검수량을 정할 때

- `--budget 1`은 이번에 요청하거나 직접 답할 최대 건수입니다. 0이면 현재 상태만 계산합니다. 예산을 소진해도 REVIEW는 유지될 수 있습니다. `review_lower_bound`는 가장 유리한 판정과 순서를 가정한 최소 건수입니다. 이만큼으로 끝난다는 보장은 없습니다.
- `--requests`는 질문당 최대 한 건을 **새** 파일에 씁니다. 한 건씩 갱신하려면 매번 다른 출력 경로를 쓰세요. 기본 `round`는 덜 검수한 질문부터, `--strategy short`는 남은 후보가 적은 질문부터 확인합니다. 순서에 따라 걸리는 건수는 달라집니다.
- 원문과 A의 이진 판정이 있는 질문 파일에서는 `groundtruth-lab check --cases notes/cases.jsonl --answers review-log.jsonl --interactive --budget 1`로 한 건씩 진행합니다. 아래 질문별 명령의 `--init-example notes`로 입력을 만들 수 있습니다. 1과 0만 이력에 추가합니다. `?`와 `q`는 추측 없이 중단합니다. 같은 명령으로 재개하면 한 건마다 다시 계산합니다. `--interactive`를 빼면 이력을 읽기만 합니다.
- `check --format json`과 `check --format markdown`은 집계만 출력합니다. 후자는 대화형 검수나 요청 파일을 허용하지 않습니다. 소스의 `.github/workflows/retrieval.yml`은 가상 입력으로 PASS만 성공 처리합니다. 비밀 값, 원문과 실제 작업 경로는 워크플로에 넣지 마세요.

### 어떤 명령을 쓸까

`check`는 **하락 여부**를 묻습니다. `compare --require-decided`는 **순위를 정했는지** 묻기 때문에 A가 앞서도 0으로 끝납니다. 차이가 0~3개면 `check`는 통과하고, 순위는 동률 또는 B 우세라서 미정입니다. 고정한 평가 정책에 따른 지표 계산에는 [ir_measures](https://ir-measur.es/en/latest/measures.html#success)나 [trec_eval](https://github.com/usnistgov/trec_eval)을 함께 쓸 수 있습니다. 생성 답변이 문서에 근거하는지는 [별도 평가](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/)가 필요합니다.

- **표본 순위만 필요할 때**는 `groundtruth-lab compare`를 사용하세요. 양쪽에 미판정이 남아 있어도 됩니다. 순위가 확정되면 검수를 멈춥니다.
- **두 점수까지 필요할 때**는 `--goal scores`를 추가하세요. 점수가 확정돼도 정답일 수 있는 구절이 남습니다.
- **문장을 보면서 직접 검수할 때**는 `--cases`와 `--answers`로 이전 이력을 읽을 수 있습니다. 이 경로에는 기존 검색기 A의 상위 판정이 모두 필요합니다.

질문마다 같은 가중치를 줍니다. 각 검색기의 상위 k개 안에 기준을 충족하는 구절이 하나라도 있으면 그 질문은 성공입니다. 성공한 질문의 비율을 **Success@k**라고 합니다. 첫 정답의 순위나 모든 정답의 수를 측정하지 않습니다. 여러 구절을 조합해야 답할 수 있는 질문에는 이 기준이 맞지 않을 수 있습니다.

도구는 [MIT 라이선스](https://github.com/alsrjs951/groundtruth-check/blob/main/LICENSE)로 제공합니다. 원문과 판정은 로컬에서 처리합니다. 사용할 권한이 있는 자료만 입력하세요.

## 중요한 질문의 하락 막기

기존에 성공했다면 다음에도 성공해야 할 질문을 검색 변경 전에 고르세요. 도서관이라면 수령 기한과 회원증 발급 서류를 고를 수 있습니다. `critical.jsonl`에 한 줄에 하나씩 정확한 질문 ID를 적습니다. [5분 실습](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/audit/README.md#5분-실습으로-수령-기한-지키기)에서 바로 실행할 수 있습니다.

```jsonl
{"qid":"pickup"}
{"qid":"card"}
```

`check` 또는 `audit`에 `--protect-queries critical.jsonl`을 붙입니다. 전체 성공 수도 계속 확인합니다. 지정 질문의 하락은 A의 상위 k개에 기준을 만족한 구절이 있었는데 B에서는 모두 사라진 경우입니다. 양쪽 모두 실패하면 동률입니다. 정답 순위가 내려가도 상위 k개 안에 있으면 성공입니다. 지정하지 않은 질문은 전체 성공 수에만 반영합니다. `compare`에는 적용하지 않습니다.

| 결과 | 기준 |
| --- | --- |
| PASS(0) | 미판정을 어떻게 채워도 전체 성공 수가 줄지 않고 지정한 질문의 성공이 유지됩니다. |
| FAIL(1) | 전체 하락이 확정되거나 지정 질문 중 하나라도 하락이 확정됩니다. |
| ERROR(2) | 입력 오류입니다. 두 순위에서 모두 빠진 지정 ID도 확인합니다. |
| REVIEW(3) | 통과와 실패가 모두 가능합니다. 하락할 수 있는 지정 질문부터 검수를 요청합니다. |

목록은 비어 있지 않은 UTF-8 JSONL입니다. 줄마다 `qid` 문자열 하나만 허용합니다. 빈 줄, 중복 키·ID, 양쪽 자료에 일치하지 않는 ID는 거절합니다. 목록과 두 순위에서 모두 빠진 질문은 감지할 수 없습니다. 판정 정책·질문 목록·기준 순위의 신뢰할 수 있는 사본을 보관하고 변경을 따로 검토하세요.

JSON의 `status`는 최종 결론입니다. `protection.overall`은 전체 판정이고 `protection.status`는 지정 질문 판정입니다. `protection` 안의 `queries`, `confirmed_losses`, `unresolved`는 각각 지정 질문 수, 하락 확정 수, 하락 가능성이 남은 미확정 수입니다. `delta_hits`는 항상 전체 성공 수 차이입니다. `--sensitivity`와 `--recheck`, 최소 추가 검수 수는 결합한 결론을 기준으로 계산합니다. 예산이 0이어도 판정은 표시됩니다. 지정 질문의 성공만 유지하면 전체 통과가 보장될 경우 해당 위험이 남은 질문만 검수합니다.

`audit` 세션에서 지정 집합을 고정합니다. 줄 순서는 바꿔도 됩니다. 재개·정정·저장 때도 같은 옵션을 쓰세요. 목록을 바꾸려면 기존 등급을 저장한 뒤 새 비교를 시작하세요. 질문 지정은 판정의 유효성에 영향을 주지 않습니다. 재사용한 등급에도 오류가 있을 수 있습니다. 실제 목록·검수 요청·판정 기록은 공개하지 마세요. 작은 집단은 집계에서도 개별 결과를 추정할 수 있습니다.

Python의 `check`, `check_cases`, `audit`은 `protected_queries`에 비어 있지 않은 문자열 list·tuple·set·frozenset을 받습니다. 생략하면 기존 방식으로 검사합니다. 집계는 `result.protection` 또는 `audit_result.decision.protection`에서 확인합니다.

```python
from groundtruth import check

a = {"pickup": ["deadline"], "renew": []}
b = {"pickup": [], "renew": ["limit"]}
known = {"pickup": {"deadline": 2}, "renew": {"limit": 2}}
result = check(a, b, known, k=1, min_rel=2, protected_queries=["pickup"])
assert result.protection.overall == "PASS"
assert result.status == "FAIL" and result.protection.confirmed_losses == 1
```

## 원래 기준으로 PR 검사하기

[도서관 PR 실습](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/gate/README.md#5분-실습)과 [RAG 결과 연결](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/gate/README.md#내-rag에-연결하기)을 참고하세요. 설치 후 새 작업 폴더에서 `groundtruth-lab gate --init-example trial`로 시작합니다. `groundtruth-lab gate --base trial/base --proposal trial/proposal --format json`으로 확인하면 첫 하락은 종료 코드 1입니다. Python에서도 같은 파일을 읽습니다.

```python
from groundtruth import check_gate

result = check_gate("trial/base", "trial/proposal")
print(result.status, result.changes, result.exit_code)
print(result.to_dict()["base"]["status"], result.proposed.status)
```

제안 폴더의 후보 하나를 양쪽에 씁니다. 기존 기준에는 원래 순위·판정·지정 질문·깊이·성공 기준을 적용합니다. 두 기준의 질문 집합이 다르면 `result.base`는 `None`이고 집계에는 `NOT_COMPARABLE`이 표시됩니다. 잘못된 입력은 `GateError`입니다. 기존 기준에서 하락이 확정되면 실패합니다. 두 판정이 모두 통과해도 기준이 바뀌면 보류합니다. 한 세트의 기준만 비교한다면 기존 `check`와 `audit`를 계속 쓸 수 있습니다.

[호출 예제](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/gate/pull-request.yml)는 공개 가능한 가상 자료로만 실행하세요. 정당한 수정은 별도 검토로 채택한 뒤 다시 검사합니다. 실자료와 검수 이력은 로컬에 둡니다.

## 1. 설치하고 가상 예제 실행하기

Python 3.9 이상과 `venv`, `pip`가 필요합니다. 아래는 macOS의 터미널 기준입니다. 받은 파일에 따라 한 가지 방법을 선택하세요. 새 작업 폴더에서 시작하고 기존 파일과 같은 이름을 쓰지 마세요.

### 오프라인 설치 파일이 있는 경우

[GitHub 릴리스](https://github.com/alsrjs951/groundtruth-check/releases/tag/v0.12.0)에서 `groundtruth_lab-0.12.0-py3-none-any.whl`과 `SHA256SUMS`를 빈 폴더에 받습니다. 그 폴더에서 아래 명령을 한 줄씩 실행합니다. 첫 명령이 실패하면 설치를 중단합니다. Linux에서는 `shasum -a 256 -c -` 대신 `sha256sum -c -`를 씁니다.

```sh
grep -F '  groundtruth_lab-0.12.0-py3-none-any.whl' SHA256SUMS | shasum -a 256 -c -
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --no-deps ./groundtruth_lab-0.12.0-py3-none-any.whl
```

### 소스가 있는 경우

`pyproject.toml`이 있는 폴더에서 실행합니다. 소스 설치 때 빌드 도구를 내려받기 위해 네트워크가 필요할 수 있습니다. 실행에는 추가 패키지가 필요 없습니다.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
mkdir ../gt-work && cd ../gt-work
```

### 설치 후 첫 비교

```sh
groundtruth-lab --version
groundtruth-lab compare --demo --report first-comparison.html
groundtruth-lab compare --demo --goal scores --format json
```

`groundtruth-lab 0.12.0`이 보이면 첫 비교 결과를 브라우저로 여세요. 가상 도서관 질문 4개에서 A가 1개, B가 2~3개에 성공합니다. **B가 최소 한 질문 더 성공하므로 순위는 확정**입니다. 점수를 확정하려면 마지막 명령의 `next_reviews`에 나오는 `room` 질문의 `c4` 구절 한 건을 확인합니다. 기존 판정 한 건이 바뀌었을 때도 B 우세가 유지된다는 보장은 없습니다.

## 예전 판정을 다시 써도 되는지 확인하기

문서가 바뀔 수 있다면 판정할 때 `snapshot`으로 당시 자료와 등급을 묶고, 다음 비교에서 `audit`으로 대조합니다. 순위만 입력받는 `check`와 `compare`를 쓸 때는 판정과 구절이 같은지 직접 확인해야 합니다.

```sh
groundtruth-lab audit --demo
groundtruth-lab audit --demo reviewed
```

첫 명령은 9쌍 중 7개의 판정을 재사용하고 보류(3)합니다. 두 번째는 나머지 두 구절을 검수한 뒤 하락(1)을 확인합니다. 한 줄씩 실행하세요. 소스 루트에서는 `groundtruth-lab`을 `python3 -B -m groundtruth`으로 바꿔도 됩니다. [가상 도서관 실습](../examples/audit/README.md#예전-판정을-다시-써도-될까요)을 열거나 `groundtruth-lab audit --init-example trial`로 가상 자료를 새 폴더에 복사하세요.

### 판정할 때 기록할 것

UTF-8 JSONL 한 줄에 질문 하나를 다음 필드로만 적습니다. 현재 검색 결과는 나온 순서를 그대로 씁니다. 판정을 기록할 때는 한쪽에만 나온 구절을 포함해 실제로 등급을 준 모든 쌍을 담습니다.

```json
{"qid":"card","question":"어떤 서류가 필요한가요?","query":"도서관 카드 서류","passages":[{"sid":"proof","boundary":"안내서/카드#1문단","text":"사진이 있는 신분증을 가져오세요."}]}
```

- `question`은 원질문, `query`는 실제로 두 순위를 평가하는 공통 질의입니다. 변환하지 않았다면 원질문을 그대로 씁니다. 두 실행에서 질의 자체를 다르게 바꾸는 실험은 별도 검증이 필요합니다.
- `boundary`에는 문서 키와 쪽·문단 등 출처와 위치를 구별할 수 있는 안정적인 문자열을 씁니다. 순위가 달라져도 같아야 합니다. 판정에 영향을 주는 문서 판본이나 분할 규칙이 있다면 함께 담으세요. `text`에는 검수 때 읽은 구절을 그대로 적습니다. 입력에서 빠진 문맥의 변화는 찾을 수 없습니다.
- ID는 앞뒤 공백 없는 출력 가능한 문자열입니다. 한 실행에서 질문을 중복하거나 한 순위에서 구절을 반복할 수 없습니다. 같은 구절 ID의 본문과 경계는 모든 질문과 두 실행에서 일치해야 합니다. 상위 k 밖도 검사합니다. 검색이 정상적으로 끝나고 결과가 없을 때만 `[]`를 씁니다.
- `--policy`는 등급 의미를 정한 기준의 판본입니다. 기준을 바꾸면 이름도 바꾸세요. `--min-rel`은 해당 등급에서 성공으로 보는 문턱입니다. 판정표는 qrels 또는 `.jsonl`로 전달합니다. 0 이상의 정수만 등급으로 보며 0점도 보존합니다. 누락 또는 −1은 미판정입니다.

`trial`을 복사한 다음 아래 명령을 한 줄씩 실행합니다. 저장할 파일과 폴더에는 새 경로를 지정하세요.

```sh
groundtruth-lab snapshot --context trial/past.jsonl --qrels trial/past-grades.jsonl \
  --policy direct-v1 --out trial/history.json
groundtruth-lab audit --baseline trial/before.jsonl --candidate trial/after.jsonl \
  --history trial/history.json --policy direct-v1 --k 2 --min-rel 2 \
  --budget 1 --export trial/local --format json
```

**당시 자료가 없다면** `--history trial/history.json` 대신 `--legacy-qrels trial/past-grades.jsonl`을 넣으세요. 겹치는 키는 `unverified`로만 세고 점수를 사용하지 않습니다. 두 옵션 모두 빼면 빈 판정표에서 시작합니다. 오늘의 본문에 과거 점수를 붙여 과거 기록을 만들지 마세요.

### 로컬에서 검수 마치기

macOS나 Linux의 개인 터미널에서 [5분 실습](../examples/audit/README.md#5분-검수-실습)을 먼저 실행해 보세요. 내 RAG에 적용할 때는 변경 전후의 검색 결과를 위 JSONL 형식으로 내보냅니다. 질문마다 한 줄에 검색 순서대로 구절을 넣고 실제 읽을 본문을 포함하세요. 질문 집합과 문서 판본, 구절 경계를 양쪽에서 맞춥니다. 판정 당시 기록이 없으면 `--history`를 뺍니다.

앞서 복사한 실습 파일과 판본 기록으로 아래 명령을 실행하세요. 검수 폴더는 저장소 밖에 새 이름으로 정합니다. 상위 폴더는 이미 있어야 합니다.

```sh
groundtruth-lab audit --baseline trial/before.jsonl --candidate trial/after.jsonl \
  --history trial/history.json --policy direct-v1 --k 2 --min-rel 2 \
  --interactive --session "$HOME/library-review" --budget 1
```

- 예제에서는 직접 답하면 **2**, 관련은 있으나 답이 부족하면 **1**, 무관하면 **0**을 입력하고 Enter를 누릅니다. 여기서는 2만 성공입니다. 세션은 임계값 1(기본값)과 2를 지원합니다. 시작 전에 등급 기준을 정하세요.
- 순위와 이전 점수를 숨기고 현재 질문과 구절을 보여 줍니다. 매번 답을 저장한 뒤에만 다음 쌍을 묻습니다. 예산은 이번 실행에서 새로 답할 수 있는 건수입니다. 제한을 빼면 통과나 하락이 확정되는 즉시 멈춥니다. 미판정이 남을 수 있습니다.
- `?`로 보류하거나 `q`, Ctrl-C, 입력 종료로 멈추면 해당 쌍에 점수가 붙지 않습니다. 같은 명령으로 이어서 확인하세요. 저장 상태만 확인하려면 `--interactive`와 `--budget 1`을 빼고 `--format json`을 추가합니다. 세션과 입력은 유지하세요. 재사용 수와 새로 저장한 수를 따로 표시합니다. 예산이 소진돼도 미결이면 REVIEW(3)입니다.
- 실행할 때 입력을 한 번 읽으므로 도중에 수정하지 마세요. k 밖을 포함한 순위·문맥, 과거 근거, 등급 기준, k, 임계값이나 요청 순서가 바뀌면 재개를 거절합니다. 잘못 입력한 점수는 같은 세션에서 다시 검수하세요. `--export`는 세션 없는 검사에서만 씁니다.
- 신뢰하는 로컬 디스크를 사용하세요. 폴더 권한은 0700, 지문·등급·체크섬이 든 `progress.json`은 0600입니다. 암호화나 본인 인증 기능은 없고 예전의 정상 파일로 되돌린 경우도 알아낼 수 없습니다. 파일 공유와 터미널 녹화·로그 저장을 피하세요.

### 다음 검색 변경에 쓸 판정 저장하기

[두 번의 검색 변경 실습](../examples/audit/README.md#다음-검색-변경에-판정-쓰기)을 따라 하거나 위의 로컬 검수에서 이어서 진행하세요. 첫 명령에는 세션을 만들 때 쓴 입력 파일·과거 기록·판정 정책·검수 순서와 설정을 그대로 씁니다. 한 명령씩 실행하세요.

```sh
groundtruth-lab audit --baseline trial/before.jsonl --candidate trial/after.jsonl \
  --history trial/history.json --policy direct-v1 --k 2 --min-rel 2 \
  --session "$HOME/library-review" --save-snapshot trial/latest.json
groundtruth-lab audit --baseline trial/before.jsonl --candidate trial/reranked.jsonl \
  --history trial/latest.json --policy direct-v1 --k 2 --min-rel 2 --format json
```

첫 명령은 기존 세션을 잠그고 이력을 재생합니다. 현재 A 또는 B의 상위 k에 포함된 쌍 중 채택한 등급을 저장합니다. 재사용한 등급과 승인한 수정도 포함합니다. 일부만 검수해도 저장할 수 있습니다. 보류한 쌍, 근거를 검증하지 못한 점수, 범위 밖의 판정은 빠집니다. PASS·FAIL에도 미판정이 남을 수 있습니다. 이전 파일도 따로 보관하세요.

- **저장 확인**은 ‘판정 기록 저장’ 또는 JSON의 `session.snapshot_pairs`로 합니다. 종료 코드는 비교 결과를 따르므로 FAIL(1)·REVIEW(3)에서도 저장할 수 있습니다. 중단도 3일 수 있어 메시지와 파일을 함께 확인합니다.
- **오류가 나면** 최초 입력과 파일 권한, 다른 터미널의 세션 잠금을 확인합니다. 이미 있는 개인 폴더에 새 파일명을 지정하세요. CI 밖에서 text·json으로 실행하며 `--interactive`, `--recheck`, `--export`, `--budget`을 뺍니다. 기존 파일은 덮어쓰지 않습니다.
- **다음 비교**에서는 새 파일을 `--history`로 사용합니다. 더 검수하려면 새 세션 폴더를 씁니다. 근거가 바뀐 쌍은 다시 확인합니다. 판정 정책이 달라지면 이전 점수를 모두 제외합니다. 근거가 같아도 오판은 남을 수 있습니다. 수정했다면 새 이름으로 다시 저장하세요.
- **기록은 로컬에 보관**합니다. 지문과 개별 등급이 들어 있습니다. 체크섬으로 우발적인 손상을 점검할 수 있습니다. 작성자를 인증하거나 과거 정상 파일로 되돌린 일을 감지하거나 내용을 암호화하지는 않습니다.

### 판정 다시 확인하기

[5분 재검수 실습](../examples/audit/README.md#5분-재검수-실습) 또는 [내 RAG 검색 결과 변환](../examples/rag/README.md#내-rag-검색-결과로-실습하기)으로 시작하세요. 다음은 파일을 수정하지 않고 하락(1)을 확인하는 예입니다.

```sh
groundtruth-lab audit --demo reviewed --sensitivity --format markdown
```

`check`와 `audit`에 `--sensitivity`를 붙이면 이 예제에서 판정 9개 중 6개는 각각 하나만 바꿔도 하락을 통과로 뒤집을 수 있음을 확인할 수 있습니다. 판정 한 개를 성공 기준의 반대편으로 옮기고 나머지 관측값은 유지합니다. 같은 질문에서 양쪽에 있는 구절은 한 번만 셉니다. 재사용한 등급과 새로 저장한 등급을 모두 포함합니다.

| 집계 항목 | 의미 |
| --- | --- |
| `reverse` | 한 건 수정만으로 반대 결론을 확정하는 판정 수 |
| `reopen` | 한 건 수정으로 결론을 보류로 돌리는 판정 수 |
| `minimum_changes` | 미판정을 자유롭게 채울 때 반대 결과가 가능한 경우가 하나라도 생기는 최소 수정 수 |
| `pending` | 보류 중에는 위 세 값이 모두 null입니다. 확정 상태인데 최소 수정 수가 null이면 이 순위에서는 반대 결과가 불가능합니다. |

Python에서는 `check`, `check_cases`, `audit`에 `sensitivity=True`를 넘깁니다. 검사 결과의 `result.sensitivity` 또는 판본 검사 결과의 `report.decision.sensitivity`를 읽으세요. `reverse`와 `reopen`은 로컬에서 질문·구절 ID 쌍을 담습니다. 집계만 공유하려면 `to_dict()`를 사용합니다. 옵션을 생략하면 기존 출력 형식을 유지합니다.

- 같은 입력과 세션의 대화형 명령에 `--recheck --budget 3`을 붙이면 이번에 최대 3개를 다시 봅니다. 확정 반전, 보류 복귀 순으로 보고 같은 그룹은 질문·구절 ID 오름차순입니다. 보류가 되거나 이번 회차에 더 볼 대상이 없으면 멈춥니다.
- 이전 점수와 다르면 `y`로 교체하거나 `n`으로 유지합니다. 확정 전 `?`나 `q`를 누르면 해당 쌍은 저장하지 않고 중단합니다. 수정하면 결론과 다음 대상을 다시 계산합니다. REVIEW가 되면 `--recheck`와 `--recheck-round`를 빼고 미판정 검수로 돌아갑니다.
- `--recheck all`은 보류 중에도 범위 안의 알려진 등급 전체를 확인합니다. 두 방식 모두 같은 회차에 이미 본 쌍을 건너뜁니다. 같은 명령으로 이어서 진행합니다. 다음 회차에는 `--recheck all --recheck-round 2`처럼 번호를 하나 올립니다. 각 회차는 첫 재검수 저장 시 시작합니다.
- 세션에 이전 등급과 새 등급, 선택, 전후 결론이 남습니다. 원래 판본 기록은 유지됩니다. 0.12.0에서 지정 조건을 생략하면 0.5.0부터 0.8.0까지의 진행 기록을 열 수 있습니다. 0.8.0에서 질문을 지정한 세션은 같은 지정을 사용해 이어가세요. 재검수 이력을 읽으려면 0.6.0 이상, 세션에서 판정 기록을 저장하려면 0.7.0 이상이 필요합니다. 개인 기록은 공유하지 마세요.

**결론에 영향을 주는 판정도 맞을 수 있습니다.** A와 B가 모두 실패인데 둘 다 성공으로 잘못 채점해도 동률로 통과합니다. 여기서 B만 고치면 잘못된 하락 판정이 생깁니다. 여러 오류가 의심될 때는 전체를 다시 확인하세요. 이 계산은 사람의 정확도를 측정하지 않습니다.

### PR에서 집계만 확인하기

[순위 파일용 PR 워크플로](../examples/rag/README.md#copy-a-pr-check)를 복사하거나 아래 판본 검사 단계를 사용하세요.

CLI를 설치한 작업에서 공개 가능한 가상 입력만 사용하세요. 로컬 검수 폴더는 올리지 않습니다. 아래 예제는 요약에 집계만 남기며 통과(0)만 성공합니다. 하락(1), 입력 오류(2), 보류(3)는 검사를 중단합니다. [예제 워크플로](../.github/workflows/retrieval.yml)는 의도한 보류와 하락도 별도로 시험합니다.

```yaml
- name: Check retrieval
  run: |
    groundtruth-lab audit --baseline fixtures/a.jsonl --candidate fixtures/b.jsonl \
      --history fixtures/history.json --policy direct-v1 --k 2 --min-rel 2 \
      --sensitivity --format markdown >> "$GITHUB_STEP_SUMMARY"
```

### 검색 결과와 판정표를 구분해 읽기

현재 A와 B의 질문 집합, 원질문, 평가 질의 또는 같은 ID의 구절이 서로 다르면 비교를 중단합니다. 이때와 잘못된 형식은 오류 2입니다. 두 순위가 일치하는 조건에서 상위 k 합집합의 각 쌍을 과거 기록과 대조합니다. 등급 기준·질문·질의·경계·본문 순으로 처음 확인한 차이를 `policy_changed`, `question_changed`, `query_changed`, `boundary_changed`, `text_changed`로 집계합니다. 공백이나 유니코드 조합 차이도 구별합니다. 새 ID로 바뀌거나 분할된 구절에 옛 등급을 자동으로 옮기지 않습니다. 키가 없으면 `missing`입니다.

통과하더라도 미판정이 남을 수 있습니다. `audit.unresolved`는 전체 미판정, `request_count`는 결정을 위해 다음에 요청할 수량입니다. `--budget`은 이 수량만 제한합니다. `audit.out_of_scope`는 상위 합집합 밖의 이전 등급 수입니다. CI에서는 `--format markdown`으로 집계만 보내세요. `--export`는 로컬에서 텍스트나 JSON 출력과 함께 씁니다.

새 폴더의 `accepted.jsonl`에는 검증한 등급을, `review.jsonl`에는 미판정 쌍과 보류 사유를 담습니다. `request`가 1인 항목부터 검수하고 `null`이면 이번 요청에서 건너뜁니다. 확인한 답을 승인된 등급의 사본에 더하고 해당 쌍을 모두 포함하는 현재 자료로 새 판본을 기록해 다시 비교합니다. 이번 k 밖의 판정은 새 파일에 없으므로 이전 기록도 따로 유지하세요.

```python
from groundtruth import audit, snapshot

old = snapshot("trial/past.jsonl", "trial/past-grades.jsonl", policy="direct-v1")
report = audit("trial/before.jsonl", "trial/after.jsonl", history=old,
               policy="direct-v1", k=2, min_rel=2, budget=1)
assert report.status == "REVIEW" and report.decision.delta_hits == (-1, 1)
assert report.to_dict()["audit"]["reused"] == 7
```

Python에서는 입력 행의 반복 가능한 객체와 질문별 등급 사전도 쓸 수 있습니다. `snapshot`이 돌려준 바이트나 파일 경로를 `history`로 넘깁니다. `report.pairs`와 `report.decision.next_reviews`는 ID를 포함합니다. 집계에는 `report.to_dict()`를 쓰세요. 잘못된 입력은 `ValueError`입니다.

기록 파일에 등급과 SHA-256 지문이 남습니다. 예측 가능한 값은 추측할 수 있으므로 공개하지 마세요. 체크섬으로 우발적인 변경을 찾을 수 있지만 파일을 고칠 수 있는 사람은 체크섬도 다시 계산할 수 있습니다. 원본 출처와 판정의 타당성은 따로 확인해야 합니다.

## 2. 내 검색 결과와 판정표로 비교하기

먼저 새 폴더에 가상 입력을 복사해 판정 전후를 비교해 보세요. 원문이나 모델은 필요 없습니다.

```sh
groundtruth-lab compare --init-example runs
groundtruth-lab compare --baseline runs/baseline.txt --candidate runs/candidate.txt --qrels runs/qrels-start.txt --k 2 --report start.html
groundtruth-lab compare --baseline runs/baseline.txt --candidate runs/candidate.txt --qrels runs/qrels.txt --k 2 --require-decided
```

첫 판정표에서 A는 1개, B는 1~4개입니다. 동률일 수 있으므로 순위는 미정이고 다음 검수는 3건입니다. 두 번째 판정표에는 그 3건의 답이 들어 있습니다. `--demo`와 같은 B 우세가 나옵니다. 다음 작업용 ID가 필요하면 `--format json`을 붙이세요. 별도로 검수한 판정을 **판정표 사본**에 넣고 같은 순위, k와 기준으로 다시 실행하세요. 이미 −1인 행은 새 행을 추가하는 대신 그 값을 교체하세요.

### 입력을 준비할 때

두 검색기는 같은 질문 집합, 문서 판본, 구절 경계와 ID, 판정 기준을 사용해야 합니다. 순위 파일만으로는 판본의 일치 여부를 확인할 수 없습니다. 검색 실패를 빈 목록으로 기록하면 실패가 확정된 질문으로 계산됩니다. 빈 목록은 검색이 정상적으로 끝나고 결과가 없을 때만 사용하세요.

| 파일 | 형식과 예 |
| --- | --- |
| TREC run | 공백으로 나눈 여섯 열입니다. `room Q0 c4 2 0.6 B`는 질문, 보조 열, 구절, 순위, 점수, 검색기 이름 순입니다. 파일마다 한 검색기만 넣으세요. |
| TREC qrels | 네 열입니다. `room 0 c4 1`은 질문, 보조 열, 구절, 등급 순입니다. |
| 순위 JSONL | 확장자를 `.jsonl`로 지정합니다. 질문별 한 줄의 예는 `{"qid":"room","ids":["b4","c4"]}`입니다. `ids`가 빈 배열이어도 됩니다. |
| 판정 JSONL | 확장자가 `.jsonl`인 파일에 쌍마다 한 줄을 넣습니다. 예는 `{"qid":"room","sid":"c4","label":1}`입니다. |

- 파일은 UTF-8입니다. 빈 줄, 중복 구절·질문 행·판정 쌍·JSON 키, 순위에 없는 질문의 판정, 무한대나 NaN은 거부합니다. 질문·구절 ID는 비어 있지 않은 문자열로 쓰고 앞뒤 공백과 제어 문자를 빼세요. TREC ID에는 공백을 넣을 수 없습니다. 질문의 상위 k개 밖에 있는 구절 판정은 집계에서 제외합니다.
- 정수 등급 `−1`과 누락은 미판정입니다. 파일에는 ASCII `-1`을 씁니다. 0은 기준 미달입니다. 기본 최소 등급은 1입니다. TREC DL passage 자료에서 등급 1까지 기준 미달로 처리하려면 `--min-rel 2`를 지정하세요. 파일에 미판정 구절이 있어도 아래 구절을 끌어올리지 않습니다.
- 기본 TREC 정렬은 점수 내림차순, 동점이면 구절 ID 문자열 내림차순입니다. 순위 열에는 0 이상의 정수가 필요합니다. `--order rank`는 질문별 1부터 빠짐없고 중복 없는 순위 열을 사용합니다. 동점이 k 경계에 있으면 결과가 달라질 수 있습니다. JSONL과 Python 목록에서는 주어진 순서를 따릅니다.

### Python에서 같은 결과 얻기

```python
from groundtruth import check, compare

pending = check({"q": ["a"]}, {"q": ["b"]}, {"q": {"a": 1}}, k=1, budget=1)
assert pending.status == "REVIEW" and pending.delta_hits == (-1, 0)
assert pending.next_reviews[0].sid == "b"
assert "next_reviews" not in pending.to_dict()

result = compare("runs/baseline.txt", "runs/candidate.txt", "runs/qrels.txt", k=2)
assert result.winner == "B"
assert result.success_range == {"A": (0.25, 0.25), "B": (0.5, 0.75)}
assert result.next_reviews == ()
print(result.to_dict())

shared = compare({"q": ["s"]}, {"q": ["s"]}, {}, k=1, goal="scores")
assert shared.winner == "tie" and not shared.scores_complete
assert shared.delta_range == (0.0, 0.0)
assert shared.next_reviews[0].sid == "s"
```

판정표 매핑의 예는 `{"q": {"s": 1}}`입니다. 경로와 매핑을 함께 쓸 수 있습니다. `k`와 `min_rel`은 양의 정수입니다. `goal="rank"`, `min_rel=1`, `order="score"`가 기본값입니다. `result.to_dict()`는 JSON으로 변환할 수 있습니다.

| 값 | 의미 |
| --- | --- |
| `winner` | A 우세 `A`, B 우세 `B`, 동률 `tie`, 미정 `undecided`입니다. 범위의 한쪽 끝만 0이면 동률 가능성이 있어 미정입니다. |
| `a_hits`, `b_hits`, `delta_hits` | 각각 A와 B의 성공 수, B−A의 가능한 최솟값과 최댓값입니다. 같은 질문의 같은 구절은 양쪽에서 같은 판정을 받습니다. 이 제약 때문에 각 성공률의 양 끝만 빼면 범위가 과장될 수 있습니다. |
| `success_range`, `delta_range` | 성공 수와 차이를 질문 수로 나눈 값입니다. 텍스트와 HTML은 백분율과 퍼센트포인트로 표시합니다. 통계적 신뢰구간과 구분하세요. |
| `scores_complete`, `pending_questions` | 두 성공 수의 확정 여부와 한쪽 이상이 미결인 질문 수입니다. |
| `known_pairs`, `missing_pairs`, `reviewed` | 상위 합집합에서 판정한 쌍과 미판정 쌍입니다. 이력을 쓴 경우에만 `reviewed`에 추가 판정 수가 표시됩니다. |
| `safe_errors` | 우세가 확정된 표본에서 기존 질문·구절 판정 중 이만큼 바뀌어도 우세가 유지됩니다. 0은 한 건의 오류도 보장하지 않는다는 뜻입니다. 미정과 동률이면 `null`입니다. |
| `next_reviews` | 다음 묶음만 보여 줍니다. 순위 목표에서는 차이를 바꿀 수 있는 질문마다 하나를 요청합니다. 미결인 A부터 확인하고 다음은 B입니다. 신뢰할 수 있는 판정만 추가하세요. |

### 0.1.0 이력으로 표본 순위 검수하기

```sh
groundtruth-lab --init-example notes
groundtruth-lab compare --cases notes/cases.jsonl --answers notes/answers.jsonl --require-complete
groundtruth-lab compare --cases notes/cases.jsonl --interactive --answers new-log.jsonl
groundtruth-lab compare --cases notes/cases.jsonl --interactive --answers new-log.jsonl --goal scores
```

한 판본과 같은 k의 질문 파일을 사용합니다. `compare --interactive`는 판정 기준이 이진인 이 입력에서만 지원합니다. 답은 한 건씩 이력에 추가하고 묶음이 끝날 때 순위를 다시 봅니다. `?`는 보류하고 현재 묶음을 마친 뒤 멈춥니다. `q`는 즉시 멈춥니다. 재개하면 가장 적게 검수한 미결 질문부터 봅니다. 이력을 읽기만 하려면 `--interactive`를 빼거나 Python에서 `compare_cases("notes/cases.jsonl", "notes/answers.jsonl")`를 호출하세요. `compare_cases`는 `groundtruth`에서 가져옵니다.

### 자동화와 정보 보호

`compare`의 기본 종료 코드는 0입니다. 입력·경로 오류는 2입니다. `--require-decided`에서 순위 미정, `--require-complete`에서 점수 미결이면 결과 출력 후 3입니다. 옵션은 중단 목표를 바꾸지 않습니다. 예를 들어 `--goal rank --require-complete`는 우세가 정해지면 요청을 멈추더라도 점수가 미결이면 3입니다.

`compare`의 텍스트와 독립 HTML은 집계만 표시합니다. 질문·구절 ID와 검수 요청 키가 담길 수 있는 JSON은 접근을 제한하세요. 보고서는 새 `.html` 경로에만 저장합니다. 수치도 민감할 수 있습니다. 두 입력의 판본이나 사람의 판단 품질, 실제 서비스 성능과 시간 절감은 별도로 확인해야 합니다.

## 3. 기존 질문별 명령 사용하기

```sh
groundtruth-lab --demo --report first.html
```

`groundtruth-lab 0.12.0`이 표시되고 현재 폴더에 `first.html`이 생깁니다. 브라우저에서 열어 **판본 notes-v1, 상위 3개, 질문 4개 모두 완료**를 확인하세요. `--demo`는 가상 질문 4개와 미리 준비한 판정 5건을 재생합니다. `--report`를 생략하면 터미널에만 표시합니다.

| 확인할 값 | 예제 결과 | 읽는 방법 |
| --- | --- | --- |
| Success@3 | A와 B 각각 3/4, 75% | 4개 질문 중 3개에서 상위 3개에 정답이 있었습니다. |
| 한쪽만 성공 | A만 0개, B만 0개 | 이 예제에서는 같은 질문에 성공했습니다. 성공률이 같아도 성공한 질문은 다를 수 있습니다. |
| 추가 검수 | 8건 중 5건 판정 | A에 없고 B에만 있는 8건 중 3건을 생략해 37.5% 줄었습니다. |
| 기존 포함 | 20건 중 17건 판정 | 기존 A 판정 12건은 두 방식에 공통입니다. 전체 20건 중 같은 3건을 생략해 15% 줄었습니다. |

한 건은 **질문 하나와 문장 하나의 쌍**입니다. 문장이 같아도 질문이 다르면 따로 셉니다. 합동 검수는 두 목록의 합집합을 모두 확인합니다. 선택적 검수는 공통 정답을 먼저 찾고, 없으면 B에만 있는 문장을 순위대로 하나씩 확인합니다. 정답을 찾으면 멈춥니다. 생략한 3건 중에도 정답이 있을 수 있습니다. 이 예제로 실제 업무의 절감률이나 사람의 소요 시간을 예측할 수 없습니다.

### 직접 판정하고 이어서 작업하기

```sh
groundtruth-lab --init-example sample
cd sample
groundtruth-lab cases.jsonl --format text
groundtruth-lab cases.jsonl --interactive --answers mine.jsonl --format text
```

처음에는 공통 정답이 있는 질문 1개만 완료됐습니다. 미판정 8건 중 2건은 완료한 질문에서 생략했고, 미결 질문 3개에는 **최대 6건**이 남았습니다. 아직 성공률과 절감률은 나오지 않습니다.

- 제시된 문장만으로 답할 수 있으면 `1`, 부족하면 `0`을 입력하고 Enter를 누르세요. `?`는 이 질문을 보류하고 다음 질문으로 이동합니다. `q`는 이번 작업을 멈춥니다.
- 연습으로 `0`, `?`, `q`를 차례로 입력하세요. 첫 판정 1건만 `mine.jsonl`에 저장됩니다. 마지막 명령을 다시 실행하면 보류했던 문장이 나옵니다. `1`, `0`, `0`, `1`을 차례로 입력하면 위 표의 결과를 얻습니다.
- 같은 입력과 같은 이력으로 재개하세요. 한 파일에 한 번에 한 프로세스만 기록하세요. 새로 시작할 때는 새 이력 이름을 사용하세요. `answers.jsonl`은 완성된 가상 판정입니다.

```sh
groundtruth-lab cases.jsonl --answers mine.jsonl --report my-result.html
groundtruth-lab cases.jsonl --answers mine.jsonl --format json --require-complete
```

`--interactive`가 없으면 이력을 읽기만 합니다. 보고서는 생성 시점의 상태를 담습니다. 검수를 이어간 뒤 새 보고서를 만들려면 다른 이름을 지정하세요.

### 원문과 기존 판정으로 질문 파일 만들기

먼저 권한이 있는 자료로 순위와 판정 기준을 고정하세요. 두 설정에서 같은 문장은 같은 ID를 써야 합니다. 아래 가상 사례 한 줄을 새 UTF-8 파일 `work.jsonl`로 저장해 연습할 수 있습니다. 실제 자료는 저장소 밖의 접근이 제한된 폴더에서 관리하세요.

```jsonl
{"qid":"seminar-1","snapshot":"schedule-v1","k":2,"question":"세미나는 몇 시에 시작하나요?","a":["s1"],"b":["s2","s1"],"passages":{"s1":"세미나는 화요일에 열립니다.","s2":"세미나는 오후 2시에 시작합니다."},"prior":{"qid":"seminar-1","snapshot":"schedule-v1","source":"editor","labels":{"s1":0}}}
```

```sh
groundtruth-lab work.jsonl --format text
groundtruth-lab work.jsonl --interactive --answers work-log.jsonl --format text
```

`s1`은 요일만 알려 줍니다. `s2`에 `1`을 입력하면 A는 0/1, B는 1/1입니다. 추가 후보를 전부 확인했으므로 절감률은 0%입니다.

| 필드 | 입력 규칙 |
| --- | --- |
| `qid`, `question` | 파일 안에서 고유한 질문 ID와 질문 본문입니다. 한 줄에 질문 하나를 넣습니다. |
| `snapshot` | 질의·문서·구절 경계·판정 기준의 판본명입니다. 같은 이름 안에서 A·B의 역할과 검색 설정을 고정하세요. 비교 대상이 다르면 파일을 분리하세요. |
| `k`, `a`, `b` | 양의 정수 k와 각 검색 결과를 순서대로 넣습니다. 각 목록은 중복 없는 문자열 ID를 최대 k개 포함합니다. 정상적으로 적게 반환한 결과는 그대로 쓰고 검색 장애는 따로 처리하세요. |
| `passages` | 두 목록에 등장한 ID 전체와 해당 문장입니다. 빠진 문장이나 불필요한 문장을 넣지 마세요. |
| `prior` | 질문과 같은 `qid`·`snapshot`, 판정 출처 `source`, A의 모든 ID에 대한 정수 `0` 또는 `1`을 `labels`에 넣습니다. B에만 있는 ID의 판정은 넣지 마세요. |

B의 상위 목록을 다 확인해도 정답이 없으면 B는 실패입니다. 검색 범위 밖에 정답이 있는지는 알 수 없습니다. 기존 판정이 틀리면 비교도 틀릴 수 있습니다. 판본, 질문, 원문, 순위, 기준이 달라지면 기존 판정을 다시 확인하고 새 이력으로 시작하세요.

### 질문별 파일과 종료 코드 읽기

| 선택 | 표준 출력과 저장 내용 |
| --- | --- |
| `--format text` | 한국어 요약. `--demo` 또는 `--report`를 택하면 기본입니다. |
| `--format json` | 판본·깊이별 집계 객체 하나. 자동 처리할 때 사용합니다. |
| `--format jsonl` | 입력 파일만 지정한 경우의 기본값입니다. 질문별 `a_hit`·`b_hit`, 종료 사유, 다음 요청, 추가 판정 내역, 미판정 ID가 포함됩니다. |
| `--report 이름.html` | 현재 집계를 새 HTML 파일로 저장합니다. 형식 옵션과 함께 쓸 수 있습니다. 판정 사유별 질문 수는 펼치거나 접을 수 있습니다. |

- 집계 JSON의 `schema_version`은 1입니다. `complete`는 전체 완료 여부이고 `groups`는 `snapshot`과 `k` 조합별 결과입니다. 집단을 합친 점수는 내지 않습니다.
- `questions`는 질문 수, `reasons.pending`은 미결 질문 수입니다. `pairs`에서 기존 판정은 `prior`, B 전용 후보는 `candidates`입니다. 후보 수는 추가 판정 `reviewed`, 완료 후 생략 `skipped`, 미결 후보 `unresolved`의 합입니다. `joint`는 합동 검수량, `judged`는 현재까지의 기존·추가 판정 합계입니다.
- 미결이 한 개라도 있는 집단은 `final`이 `null`입니다. 완료하면 `a_hits`와 `b_hits`, 한쪽만 성공한 `a_only_hits`와 `b_only_hits`, 성공률 `a_success`와 `b_success`가 나옵니다. `additional_reduction`은 생략 건수를 B 전용 후보 수로, `total_reduction`은 합동 검수량으로 나눕니다. 비율은 0~1이며 분모가 0이면 `null`입니다.
- JSONL의 `b_hit: null`은 검수가 남았다는 뜻입니다. `unjudged`는 완료한 질문에도 남을 수 있습니다. 음성으로 바꾸지 마세요. 요청·응답 형식과 질문별 예시는 `--init-example`로 복사한 `README.md`에 있습니다.
- 검수 안내와 오류는 표준 오류로 나갑니다. 이력과 질문별 JSONL에는 ID와 판정 내역이 포함됩니다. 집계 JSON과 보고서에도 판본명이 표시됩니다. 민감한 식별자를 피하고, 실제 자료를 공유하기 전에 권한을 확인하세요.

| 증상 | 대응 |
| --- | --- |
| 명령을 찾지 못함 | 설치한 가상환경을 활성화하거나 그 환경의 `python -m groundtruth --version`을 확인하세요. |
| 종료 코드 0 | 실행을 마쳤습니다. 기본 동작은 미결도 정상 출력합니다. 전체 완료가 필요하면 `--require-complete`를 추가하세요. |
| 종료 코드 3 | `--require-complete`로 실행했고 미결이 남았습니다. 출력은 유효합니다. 같은 입력과 이력으로 재개하세요. |
| 종료 코드 2 | 경로와 입력을 확인하세요. 파일명 뒤 숫자가 오류 행입니다. UTF-8, 빈 줄, 중복 ID·키, A 판정 누락, 이력 순서를 확인하세요. |
| 기존 이력을 재생할 수 없음 | 원본과 이력을 보존하고 마지막으로 일치하던 입력을 찾으세요. 판정이나 원문을 고쳤다면 별도의 새 이력으로 검수하세요. |
| 예제 또는 보고서가 이미 있음 | 새 이름을 지정하세요. 셸의 `>`를 입력이나 이력 파일에 연결하면 도구 실행 전에 내용이 지워질 수 있습니다. |

프로그램은 한 번에 입력 전체를 메모리에 읽습니다. 판정 이력에 대한 동시 쓰기, 독립 감사, 문서 검색과 모델 추론은 담당하지 않습니다. 같은 표본에서 검수 건수가 줄어도 실제 시간은 준비·보류·재개·교정까지 별도로 측정해야 합니다.
