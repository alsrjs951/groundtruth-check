# Did the ranking improve, or did the test change?

[한국어 실습](#5분-실습) · [Live example with seven revisions](https://github.com/alsrjs951/groundtruth-check/pull/14#issuecomment-7737396623) · [Copy the caller](pull-request.yml)

A library search loses the pickup deadline but gains the renewal answer. Two queries still succeed. Switching the protected query to renewal makes the proposed check pass. `gate` checks the **same new ranking** against the previous rules too.

## Five-minute exercise

[Install the wheel](../../docs/usage.en.md#try-it-offline) and start in an empty working directory. Run one command at a time in a POSIX shell. The failures and review are intentional. You can also use `python3 -B -m groundtruth` in place of `groundtruth-lab` from the source root.

```sh
groundtruth-lab gate --init-example trial
cp trial/base/baseline.jsonl trial/proposal/candidate.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
cp trial/lost.jsonl trial/proposal/candidate.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
cp trial/replacement.jsonl trial/proposal/critical.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
cp trial/fixed.jsonl trial/proposal/candidate.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
cp trial/base/critical.jsonl trial/proposal/critical.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
```

| Change | Base | Proposed | Final | Exit |
| --- | --- | --- | --- | --- |
| Keep the original ranking | PASS | PASS | PASS | 0 |
| Lose pickup, gain renewal | FAIL | FAIL | FAIL | 1 |
| Protect renewal instead | FAIL | PASS | FAIL | 1 |
| Recover pickup with the replacement list still in place | PASS | PASS | REVIEW | 3 |
| Restore the original protection | PASS | PASS | PASS | 0 |

The last ranking hits 3 of 3, up from 2. To try missing judgments, copy `trial/unknown.jsonl` over `trial/proposal/candidate.jsonl` and repeat the check. Both columns show REVIEW. To reset, use a new directory name.

## Files and decisions

Put these UTF-8 files in two distinct directories. Use ordinary files. Only the proposal supplies the candidate. [See a complete example](eval).

| File | One example row | Meaning |
| --- | --- | --- |
| `baseline.jsonl` | `{"qid":"pickup","ids":["hold-v2","returns"]}` | A, in rank order. Use `[]` for no results. |
| `candidate.jsonl` | `{"qid":"pickup","ids":["returns"]}` | B, same query set as proposed A |
| `critical.jsonl` | `{"qid":"pickup"}` | At least one query that must keep its hit |
| `known.jsonl` | `{"qid":"pickup","sid":"hold-v2","label":2}` | One grade per known pair. Empty file allowed. |
| `policy.json` | `{"k":2,"min_rel":2}` | One object with these two positive integers |

Apply the first matching rule.

1. Invalid input, missing files or a protected ID absent from its ranking gives ERROR (2).
2. Valid but different query sets give REVIEW (3) and Base `NOT_COMPARABLE`. There is no intersection shortcut.
3. A definite total drop or loss on a protected query under the base rules gives FAIL (1).
4. If the base still needs judgments or any rule changed, expect REVIEW (3), even when both columns pass.
5. Otherwise PASS (0). Only this result succeeds in the workflow.

Ranking order matters even beyond `k`. Object key order, line order and spacing do not. Omitted judgments and grade `-1` are unknown. Adding an explicit `-1` or an unused grade still changes the record. A missing grade may leave the decision unchanged if the bounds already settle it.

## Use your RAG results

Run this second exercise from a clean source root with new directory names. The laptop answer drops below rank one. One other query improves, keeping the total at 1. Both columns fail because laptop is protected.

```sh
mkdir -m 700 rag-base
python3 -B -m examples.gate.from_rag examples/rag/two-queries.json before rag-base/baseline.jsonl
cp examples/rag/grades.jsonl rag-base/known.jsonl
cp examples/rag/critical.jsonl rag-base/critical.jsonl
printf '%s\n' '{"k":1,"min_rel":2}' > rag-base/policy.json
cp -R rag-base rag-pr
python3 -B -m examples.gate.from_rag examples/rag/two-queries.json after rag-pr/candidate.jsonl
python3 -B -m groundtruth gate --base rag-base --proposal rag-pr --format markdown
```

Map your paired output to [two-queries.json](../rag/two-queries.json). The [adapter](from_rag.py) checks both contexts, keeps ranked IDs and refuses to overwrite output. Scores are ignored. Decide ties upstream. Keep real IDs and grades in private local folders outside Git. Use your own accepted baseline, policy and labels. For each subsequent change, export only the new candidate. If a passage, query or grade policy changed under the same ID, [audit the original context](../rag/README.md) before trusting grades. This check cannot prove that a ranking came from the PR code or that a grade is correct.

## Set up a pull request

Already using SQLite FTS5? [Replay the search first](../sqlite/README.md#a-real-pull-request) to catch a stale ranking. The default workflow here compares files only.

1. In a test repository on GitHub.com, review and commit the five fictional files from [eval](eval) under `eval/` on the base branch first. Choose the protected queries before the ranking change.
2. Copy [pull-request.yml](pull-request.yml) into `.github/workflows/` in that repository. The example uses `@v0.11.0`. For an immutable reference, inspect the release and replace the tag after `@` with its full commit SHA. In a clone of this checker with tags, run `git rev-parse 'v0.11.0^{commit}'`. Use a relative `evaluation-dir` with simple ASCII names.
3. In a PR, try [lost.jsonl](lost.jsonl) as `eval/candidate.jsonl`. Inspect the two columns in the job summary. Replace it with [fixed.jsonl](fixed.jsonl) and push again. [Compare the actual runs](https://github.com/alsrjs951/groundtruth-check/pull/14#issuecomment-7737396623).

The [reusable workflow](../../.github/workflows/check.yml) requests read-only contents. It checks the event's base and test merge commits, reads fixed Git objects (up to 16 MiB per file) and runs the checker's own code. It never runs the caller's retriever. The summary contains counts, decisions and field names. GitHub still stores committed files, workflow inputs and run metadata. Use approved fictional fixtures only. Review changes to the caller, path and checker reference separately. Repository owners control whether a check is required.

## Adopt a genuine correction

Start with an advisory check. An incorrect grade in the base can preserve a wrong failure. In a separate update, document why the grade or policy changed, compare both decisions, review the source locally and follow your repository's approval process. After adopting the corrected base, rerun the ranking change. A required check without a separate update procedure can block legitimate corrections. Copying B over A would discard the comparison. [Report a problem](../../CONTRIBUTING.md) using a fictional step and aggregate results.

## 5분 실습

[설치 안내](../../docs/usage.md#오프라인-설치-파일이-있는-경우)를 따라 설치한 뒤 비어 있는 폴더에서 한 줄씩 실행하세요. 중간의 실패와 보류도 예상한 결과입니다. 소스 루트에서는 `groundtruth-lab` 대신 `python3 -B -m groundtruth`를 써도 됩니다.

```sh
groundtruth-lab gate --init-example trial
cp trial/base/baseline.jsonl trial/proposal/candidate.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
cp trial/lost.jsonl trial/proposal/candidate.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
cp trial/replacement.jsonl trial/proposal/critical.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
cp trial/fixed.jsonl trial/proposal/candidate.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
cp trial/base/critical.jsonl trial/proposal/critical.jsonl
groundtruth-lab gate --base trial/base --proposal trial/proposal --format markdown
```

| 바꾼 내용 | 기존 기준 | 제안 기준 | 최종 | 종료 코드 |
| --- | --- | --- | --- | --- |
| 기존 순위 유지 | PASS | PASS | PASS | 0 |
| 수령 기한을 잃고 연장 방법을 찾음 | FAIL | FAIL | FAIL | 1 |
| 지정 질문을 연장 방법으로 교체 | FAIL | PASS | FAIL | 1 |
| 지정 질문은 그대로 두고 수령 기한 복구 | PASS | PASS | REVIEW | 3 |
| 원래 지정 질문까지 복원 | PASS | PASS | PASS | 0 |

처음과 둘째 실행 모두 세 질문 중 두 질문에 성공합니다. 둘째 실행에서는 수령 기한을 찾지 못해 실패합니다. 마지막에는 세 질문이 모두 성공합니다. 미판정도 보려면 `trial/unknown.jsonl`을 `trial/proposal/candidate.jsonl`로 복사하고 다시 실행하세요. 양쪽 모두 REVIEW입니다.

## 파일과 판정

[예제 폴더](eval)를 참고해 두 폴더에 UTF-8 일반 파일을 준비합니다. 기존 기준과 제안 기준 모두 `baseline.jsonl`에 질문별 순위(결과가 없으면 빈 배열), `critical.jsonl`에 하나 이상의 지정 질문, `known.jsonl`에 질문·구절별 등급을 넣습니다. 모르는 등급은 행을 생략하거나 −1로 둡니다. 모르는 등급만 있다면 빈 파일도 가능합니다. `policy.json`에는 양의 정수 `k`와 `min_rel`만 둡니다. 두 판정에 쓸 후보 `candidate.jsonl`은 제안 폴더에서만 읽습니다.

잘못된 지정, 누락 파일, 제안 기준과 후보의 질문 불일치 등 입력 오류는 ERROR(2)입니다. 각 입력이 유효해도 기존과 제안의 질문 집합이 다르면 기존 비교를 `NOT_COMPARABLE`로 표시하고 REVIEW(3)로 멈춥니다. 기존 기준에서 전체 하락이나 지정 질문의 하락이 확실하면 FAIL(1)입니다. 판단이 남았거나 기준이 달라지면 REVIEW(3)입니다. 나머지는 PASS(0)이고 이때만 검사가 성공합니다. 행·키 순서와 공백은 무시합니다. 상위 범위 밖의 순위 변경이나 미판정 행 추가도 변경입니다.

## 내 RAG에 연결하기

새 폴더 이름을 쓰고 소스 루트에서 실행하세요. 노트북 대여 시간의 정답이 1위에서 밀립니다. 다른 질문이 개선돼 전체는 1→1이지만 두 기준 모두 지정 질문 하락으로 실패합니다.

```sh
mkdir -m 700 rag-base
python3 -B -m examples.gate.from_rag examples/rag/two-queries.json before rag-base/baseline.jsonl
cp examples/rag/grades.jsonl rag-base/known.jsonl
cp examples/rag/critical.jsonl rag-base/critical.jsonl
printf '%s\n' '{"k":1,"min_rel":2}' > rag-base/policy.json
cp -R rag-base rag-pr
python3 -B -m examples.gate.from_rag examples/rag/two-queries.json after rag-pr/candidate.jsonl
python3 -B -m groundtruth gate --base rag-base --proposal rag-pr --format markdown
```

[입력 예](../rag/two-queries.json)에 맞춰 질문별로 변경 전후의 검색 결과를 준비합니다. [변환 예제](from_rag.py)는 양쪽 문맥을 검사하고 전달한 순서대로 ID만 저장합니다. 동점은 미리 정렬하세요. 기존 파일에는 덮어쓰지 않습니다. 실자료는 Git 밖의 비공개 로컬 폴더에 둡니다. 검토한 기준 순위와 등급·지정 질문·정책을 유지하고 다음 비교부터는 후보만 새로 내보내세요. 같은 ID 아래 문맥이나 판정 기준이 달라졌다면 [판본 확인](../rag/README.md)부터 하세요. 후보를 실제 PR 코드가 생성했는지, 등급이 올바른지는 따로 확인해야 합니다.

## PR과 정당한 기준 갱신

SQLite FTS5를 쓴다면 [검색을 다시 실행해 제출 순위를 대조](../sqlite/README.md#실제-pr에-연결하기)할 수 있습니다. 이 문서의 기본 워크플로는 파일만 비교합니다.

1. GitHub.com의 실습 저장소에서 [eval](eval)의 가상 파일 다섯 개를 먼저 검토하고 기준 브랜치의 `eval/`에 커밋합니다.
2. [호출 예제](pull-request.yml)를 해당 저장소의 `.github/workflows/`에 복사합니다. 이 도구를 태그와 함께 복제한 폴더에서 `git rev-parse 'v0.11.0^{commit}'`으로 확인한 전체 커밋 SHA를 `@v0.11.0`의 태그 대신 넣으면 검사 판본을 고정할 수 있습니다. 상대 경로에는 간단한 영문 이름을 쓰세요.
3. PR에서 `eval/candidate.jsonl`을 [하락 순위](lost.jsonl)로 바꿔 요약을 보고, [복구 순위](fixed.jsonl)로 다시 시도하세요. [실행 기록](https://github.com/alsrjs951/groundtruth-check/pull/14#issuecomment-7737396623)과 비교할 수 있습니다.

[재사용 워크플로](../../.github/workflows/check.yml)는 내용 읽기 권한으로 기준과 가상 병합 커밋에서 지정 파일만 읽습니다. 파일당 최대 16 MiB입니다. 검사 도구 자체의 코드를 실행합니다. 요약에는 집계·판정·변경 항목만 남지만 GitHub에는 파일, 호출 인자, 실행 정보가 남습니다. 공개 가능한 가상 자료만 사용하고 호출자·경로·검사 버전 변경은 따로 검토하세요.

처음에는 참고 검사로 운영하세요. 잘못된 기존 등급 때문에 틀린 실패가 유지될 수 있습니다. 검색 수정과 분리해 근거와 양쪽 판정을 기록하고 원문은 로컬에서 확인합니다. 저장소의 승인 절차로 기준 갱신을 채택한 뒤 새 기준에서 검색 수정을 다시 검사하세요. 별도 갱신 절차 없이 필수 검사로 지정하면 정당한 수정까지 막힙니다. 후보로 기준을 덮어쓰면 비교 근거를 잃습니다. [제보](../../CONTRIBUTING.md)에는 가상 단계와 집계만 남겨 주세요.
