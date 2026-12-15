# Did the ranking come from the search you meant to test?

[한국어 실습](#5분-실습) · [Use your own data](#your-own-search) · [GitHub Actions](#a-real-pull-request) · [Maintainer exercise](https://github.com/alsrjs951/groundtruth-check/pull/17#issuecomment-7741026785)

A passing results file stays on disk. Someone changes title search to body search. The test can still pass if it reads only the file. Rebuild both searches, check every ordered ID and then measure the change.

## Five-minute exercise

Use Python 3.9+ with SQLite FTS5. Start in the source root or in a scratch directory with the wheel installed. Run one line at a time in a POSIX shell. With the wheel you can replace `python3 -B -m groundtruth` with `groundtruth-lab`. No network, server or API key is needed.

**1. Find the regression.** The first command intentionally exits 1. The second creates a new fictional exercise without overwriting a previous one.

```sh
python3 -B -m groundtruth demo sqlite
python3 -B -m groundtruth demo sqlite --init-example sqlite-trial
```

Title search finds the sync interval settings. Body search ranks a log entry instead. The number of successful queries falls from 2/3 to 1/3. One protected answer is lost. The demo builds a fresh index from [six fictional articles](../regression/manual.json).

**2. Change the recipe alone.** The repair searches titles and rewrites “remove” to “delete”. The submitted file still holds the body results.

```sh
cp sqlite-trial/repair.json sqlite-trial/proposal/retrieval.json
python3 -B -m groundtruth gate --base sqlite-trial/base --proposal sqlite-trial/proposal --replay sqlite
```

Expect **ERROR (2)** and an instruction to regenerate. The gate has no retrieval verdict yet. [In the live example](https://github.com/alsrjs951/groundtruth-check/actions/runs/49581607015) the opposite happens. A passing file survives a bad change. The same check catches both directions.

**3. Rebuild the candidate.** The first command creates a new file. Only after it succeeds, replace the fictional result and rerun.

```sh
python3 -B -m groundtruth retrieve sqlite --input sqlite-trial/proposal --out sqlite-trial/fresh.jsonl
mv sqlite-trial/fresh.jsonl sqlite-trial/proposal/candidate.jsonl
python3 -B -m groundtruth gate --base sqlite-trial/base --proposal sqlite-trial/proposal --replay sqlite --format markdown
```

Expect **PASS (0)** in both rows, 2 → 3 hits and zero losses. With a missing grade or a rule change you may see **REVIEW (3)**. Check the evidence separately before merging. [Decision rules](../gate/README.md#files-and-decisions)

## Your own search

First choose the search you currently ship as the baseline. Set `k` to the number of passages the answerer actually sees. Keep a local folder outside Git for real data. Start with a small slice and one query you cannot afford to lose.

| File in each folder | One fictional record |
| --- | --- |
| `corpus.jsonl` | `{"sid":"a","title":"Library hours","body":"The library opens at nine."}` |
| `queries.jsonl` | `{"qid":"hours","text":"opening time"}` |
| `retrieval.json` | `{"field":"all","rewrite":{"opening":"opens"},"limit":6}` |
| `known.jsonl` | `{"qid":"hours","sid":"a","label":1}` |
| `critical.jsonl` | `{"qid":"hours"}` |
| `policy.json` | `{"k":1,"min_rel":1}` |

Create `base` with these six files. Supply your approved grades and a nonempty protected list. Omit a grade you do not know. Generate the baseline once, copy the folder and edit only `proposal/retrieval.json` to try a change, for example switching `all` to `title`. The example then loses the only answer.

```sh
groundtruth-lab retrieve sqlite --input base --out base/baseline.jsonl
cp -R base proposal
```

After editing the proposal, run the following commands.

```sh
groundtruth-lab retrieve sqlite --input proposal --out proposal/candidate.jsonl
groundtruth-lab gate --base base --proposal proposal --replay sqlite --format json
```

In Python, call `check_gate("base", "proposal", replay="sqlite")` and use `result.to_dict()` for aggregates. Input failures raise `GateError`. The CLI writes ID-only rows such as `{"qid":"hours","ids":["a"]}` to a **new** JSONL file. An empty result needs a row with `"ids":[]`. Keep IDs private.

### What matches

- The corpus and queries must match between the two folders by ID and exact text. A change under the same ID requires a separate evaluation update. Both copies of `baseline.jsonl` must reproduce the base search. Compare `candidate.jsonl` with the proposal. Order within each list matters beyond `k`. Row order is irrelevant.
- The three search files use UTF-8, at most 4 MiB each. Allow up to 2,000 documents and 256 queries. IDs are unique per file, printable, 1–128 characters without outer whitespace. At least one of title and body must contain text. Existing evaluation files are limited to 16 MiB each in replay mode.
- Choose `title`, `body` or `all`. Both recipes need the same `limit`, 1–50 and at least both values of `k`. Each query supplies 1–16 words of up to 128 characters. The checker lowercases the query, splits it into Unicode alphanumeric runs and applies up to 64 lowercase, one-word rewrite rules once. The search joins quoted terms with OR. It uses the default [FTS5](https://www.sqlite.org/fts5.html) ranking, then ascending ID for ties. The recipe accepts no raw SQL or FTS expression.
- The same lists can result from different recipes. A match says nothing about when the file was created, which program wrote it or the accuracy of the grades. For an FTS5 error, use a Python distribution with FTS5. File-only checks still work without it.

### Other RAG retrievers

Run your own retriever in a trusted local environment against the approved queries. Export the new ordered IDs **from that run** to a new proposal folder. Use the [paired RAG adapter](../gate/README.md#use-your-rag-results) and the default file-only gate. Review changed passages with [audit](../rag/README.md) before reusing labels. Do not give untrusted PR code access to credentials or private data. SQLite replay cannot check the behavior of a vector database or a remote service.

## A real pull request

1. Use **public fictional fixtures only**. On the base branch of a test repository, copy `sqlite-trial/base` to a new `eval` folder and commit it. Copy [pull-request.yml](pull-request.yml) into `.github/workflows/`. The example requests read-only contents and sets `replay: sqlite`. Review the checker version, caller and path separately. To pin the checker, replace `v0.12.0` after `@` with the full commit from `git rev-parse 'v0.12.0^{commit}'` in a trusted clone of this project.
2. In a branch, put the repaired proposal's `retrieval.json` and `candidate.jsonl` into `eval`. Open a PR and confirm the two rows in the job summary. Switch only the field to `body` and push again. Regenerate locally, replace the candidate and push. Expect PASS → ERROR → FAIL. Restore the two repaired files for PASS.
3. The [called workflow](../../.github/workflows/check.yml) checks out the checker, verifies the base and test merge revisions, and reads a fixed list of data files from Git objects. It runs its own SQLite code. The check cannot stop someone from editing or removing the caller. Review workflow changes and decide which checks to require. GitHub shows nonzero exits as failed checks and retains committed inputs and workflow metadata.

[Report a confusing step](https://github.com/alsrjs951/groundtruth-check/issues/new?template=reproduction.md) using only a made-up example, the expected status and the observed exit. Never attach a private index, grades, paths or logs.

## 5분 실습

검색을 제목에서 본문으로 바꿨는데 예전 순위 파일은 그대로일 수 있습니다. SQLite로 양쪽 검색을 다시 실행하고 제출한 목록과 일치할 때만 답을 찾은 질문 수를 비교합니다.

SQLite FTS5를 지원하는 Python 3.9 이상을 사용하세요. 소스 루트에서 시작하거나 wheel을 설치하고 빈 폴더에서 시작하세요. macOS나 Linux 셸에서 한 줄씩 실행합니다. 설치했다면 `python3 -B -m groundtruth` 대신 `groundtruth-lab`을 써도 됩니다. 실습 중에 서버나 API 키가 필요하지 않습니다.

**1. 하락을 찾습니다.** 첫 줄은 의도한 실패로 종료 코드 1을 냅니다. 둘째 줄은 새 실습 폴더를 만듭니다.

```sh
python3 -B -m groundtruth demo sqlite
python3 -B -m groundtruth demo sqlite --init-example sqlite-trial
```

[가상 도움말 6개](../regression/manual.json)에서 제목 검색은 동기화 주기를 설정하는 답을 찾습니다. 본문 검색은 로그 항목을 먼저 보여 줍니다. 성공한 질문이 2/3에서 1/3로 줄고, 지정한 질문 하나를 잃습니다.

**2. 검색 설정만 복구합니다.** 제목으로 돌아가고 질의의 remove를 delete로 바꿉니다. 파일에는 아직 본문 검색 결과가 남아 있습니다.

```sh
cp sqlite-trial/repair.json sqlite-trial/proposal/retrieval.json
python3 -B -m groundtruth gate --base sqlite-trial/base --proposal sqlite-trial/proposal --replay sqlite
```

**ERROR(2)** 와 재생성 안내가 나오면 정상입니다. 순위가 맞지 않아 검색 판정을 멈췄습니다. [실제 PR](https://github.com/alsrjs951/groundtruth-check/actions/runs/49581607015)에서는 반대 방향으로 검색이 나빠졌는데 예전 통과 파일이 남은 경우를 검사했습니다.

**3. 순위를 다시 만듭니다.** 첫 명령의 성공을 확인한 뒤에만 가상 후보 파일을 교체하고 다시 검사하세요.

```sh
python3 -B -m groundtruth retrieve sqlite --input sqlite-trial/proposal --out sqlite-trial/fresh.jsonl
mv sqlite-trial/fresh.jsonl sqlite-trial/proposal/candidate.jsonl
python3 -B -m groundtruth gate --base sqlite-trial/base --proposal sqlite-trial/proposal --replay sqlite --format markdown
```

두 줄 모두 **PASS(0)** 이고 2→3, 지정 손실 0건입니다. 등급이 부족하거나 기준이 바뀌면 **REVIEW(3)** 가 나올 수 있습니다. [기준을 따로 검토하는 방법](../gate/README.md#파일과-판정)을 확인하세요.

## 내 검색에 적용하기

지금 배포한 검색을 기준으로 삼고 실제 답변 생성에 넘기는 구절 수로 `k`를 정하세요. 개인 자료는 Git 밖의 로컬 폴더에서만 사용하세요. 꼭 지켜야 할 질문 하나를 포함한 작은 표본으로 시작할 수 있습니다.

[위 표의 가상 입력 여섯 개](#your-own-search)를 파일 이름대로 `base` 폴더에 저장하세요. 문서와 질문, 검색 설정, 등급, 지정 질문, 판정 정책이 필요합니다. 모르는 등급은 생략해도 됩니다. 지정 질문은 한 개 이상 있어야 합니다.

```sh
groundtruth-lab retrieve sqlite --input base --out base/baseline.jsonl
cp -R base proposal
```

`proposal/retrieval.json`에서 `field`만 `all`에서 `title`로 바꾼 뒤 실행하세요. 가상 예제는 본문에서 찾던 유일한 답을 잃고 FAIL(1)이 됩니다.

```sh
groundtruth-lab retrieve sqlite --input proposal --out proposal/candidate.jsonl
groundtruth-lab gate --base base --proposal proposal --replay sqlite --format json
```

Python에서는 `check_gate("base", "proposal", replay="sqlite")`로 실행하고 `result.to_dict()`로 집계만 확인하세요. 입력 오류는 `GateError`입니다. 순위 생성 명령은 `{"qid":"hours","ids":["a"]}`처럼 ID만 새 파일에 씁니다. 검색 결과가 없을 때도 해당 질문에 `"ids":[]`를 남깁니다. ID도 개인 자료일 수 있습니다.

### 일치 기준

- 두 폴더의 문서·질문은 ID와 내용이 같아야 합니다. 내용이 바뀌면 기준 갱신을 따로 검토하세요. 두 `baseline.jsonl`은 모두 기준 검색을, `candidate.jsonl`은 제안 검색을 재현해야 합니다. 행 순서는 무관하고 각 목록 안에서는 k 이후의 순서까지 봅니다.
- 검색용 파일 세 개는 UTF-8로 각각 최대 4 MiB입니다. 문서는 2,000개, 질문은 256개까지입니다. 중복 없는 ID는 앞뒤 공백 없이 출력 가능한 1~128자입니다. 제목이나 본문 중 하나에는 내용이 있어야 합니다. 기존 평가 파일은 재검색 시 각각 16 MiB까지입니다.
- `field`는 `title`, `body`, `all` 중 하나입니다. 양쪽 `limit`은 같고 1~50 사이이며 양쪽 k 이상이어야 합니다. 질문을 소문자로 바꿔 유니코드 문자와 숫자가 이어진 단어 1~16개로 나눕니다. 한 단어는 최대 128자입니다. 소문자 한 단어를 다른 한 단어로 바꾸는 규칙을 최대 64개까지 두고 한 번만 적용합니다. 각 단어를 인용해 OR로 연결합니다. [FTS5](https://www.sqlite.org/fts5.html) 기본 순위를 따르며 동점이면 ID 오름차순입니다. SQL이나 FTS 수식을 입력받지 않습니다.
- 설정이 달라도 순위가 같을 수 있습니다. 일치해도 생성 시각과 실행한 코드, 등급의 정확성을 보증할 수 없습니다. FTS5 오류가 나면 FTS5를 지원하는 Python 배포판에서 실행하세요. 재검색 옵션을 생략한 파일 검사는 그대로 쓸 수 있습니다.

### 다른 RAG 검색기

신뢰하는 로컬 환경에서 승인된 질문으로 검색을 다시 실행하고 **방금 얻은 순위**를 새 제안 폴더로 내보내세요. [RAG 변환 예제](../gate/README.md#내-rag에-연결하기)와 기본 파일 검사를 사용합니다. 구절이 바뀌었다면 등급을 재사용하기 전에 [판본 검사](../rag/README.md)를 하세요. 검토하지 않은 PR 코드에 인증 정보나 개인 자료를 넘기지 마세요. 다른 벡터 DB나 원격 서비스의 실행 여부는 SQLite 검사로 확인할 수 없습니다.

## 실제 PR에 연결하기

1. **공개해도 되는 가상 자료만** 쓰세요. 연습용 저장소의 기준 브랜치에 `sqlite-trial/base`를 새 `eval` 폴더로 복사해 커밋하고 [호출 예제](pull-request.yml)를 `.github/workflows/`에 넣습니다. 읽기 권한과 `replay: sqlite`를 확인하세요. 검사기를 고정하려면 신뢰하는 제품 복제본에서 `git rev-parse 'v0.12.0^{commit}'`으로 확인한 전체 커밋 값을 `@` 뒤의 태그 대신 넣으세요.
2. 새 브랜치에서 복구한 `retrieval.json`과 `candidate.jsonl`을 `eval`에 넣고 PR을 열어 실행 요약을 확인하세요. 필드만 `body`로 바꿔 푸시합니다. 다음에는 로컬에서 다시 만든 후보를 넣고 푸시하세요. PASS → ERROR → FAIL 순서입니다. 복구한 파일 두 개로 되돌리면 다시 PASS입니다.
3. [재사용 워크플로](../../.github/workflows/check.yml)는 검사기 코드를 내려받고 기준·예상 병합 판본을 확인합니다. 호출 쪽에서 지정된 데이터 파일만 읽어 자체 SQLite 검색을 실행합니다. 호출 설정을 바꾸거나 없애는 일은 막을 수 없으니 호출 파일·경로·검사 판본 변경을 별도로 검토하세요. GitHub는 0이 아닌 종료를 실패로 표시하며 커밋한 자료와 실행 정보를 보관합니다.

[막힌 단계 알리기](https://github.com/alsrjs951/groundtruth-check/issues/new?template=reproduction.md)에 가상 사례와 기대한 판정·관찰한 종료 코드만 적어 주세요. 개인 색인·등급·경로·로그는 첨부하지 마세요.
