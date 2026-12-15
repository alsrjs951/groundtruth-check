# Contributing to GroundTruth Lab

Use [GitHub Issues](https://github.com/alsrjs951/groundtruth-check/issues) for reproducible bugs or feature requests in English or Korean. The project is available under the [MIT license](LICENSE). You can run the product tests locally with Python 3.9 or newer. No service, dataset, key or extra runtime dependency is required.

## Report a bug

For `stress`, start with [the fictional ranker](examples/stress/README.md). Include modes, seed, coverage, the original result and the first failing trial. Explain whether array order or IDs carry meaning. A saved counterexample contains private inputs and grades. Keep it out of GitHub. If a single query cannot reproduce an aggregate loss, use a small fictional group that preserves the interaction.

First shrink the case to one or two made-up queries and passages. Remove real text and identifiers, local paths, snapshots, customer details, credentials and logs. A useful report includes the package and Python versions, operating system, exact command or short script, expected result, observed result and exit code. Include k, the grade policy and ordering if they matter.

```python
from groundtruth import check

shared = {"query": ["passage"]}
result = check(shared, shared, {}, k=1)
assert result.status == "PASS" and result.delta_hits == (0, 0)
```

For identical passages, the two rankings above always tie. If old grades may be stale, include fictional contexts and the observed `audit` reason. If your observation differs, provide a similarly small example. Avoid posting sensitive details in a public issue. Never attach a real qrels file, document, request list, session or screen recording.

If the total and the protected result differ, report both statuses, the counts and the final exit code. Use `audit --demo reranked` with a fictional list to illustrate the issue. Never upload the original list.

## Make a change

1. State the decision that should change. Add a small failing test using fictional inputs. For a bounds change, enumerate all labels in a tiny case and check the minimum and maximum difference.
2. Keep the runtime local and dependency-free. Preserve older JSONL histories, reject conflicting labels and write requests only on explicit local opt-in.
3. Run the commands below from the source root. For a CLI change, also check FAIL, REVIEW and invalid input as described in the [guide](docs/usage.en.md).
4. Update both guides and [changes](CHANGELOG.md) when behavior changes. Record tested versions, limitations and a reproducible result in the review. Do not bundle build outputs or personal histories.

```sh
python3 -B -m unittest discover -s tests
python3 -B -m groundtruth check --demo --format markdown
python3 -B -m groundtruth audit --demo unchanged --format markdown
python3 -B -m groundtruth compare --demo --require-decided
python3 -B -m groundtruth demo rerank
```

## 한국어로 제보할 때

[GitHub Issues](https://github.com/alsrjs951/groundtruth-check/issues)에 버전, 운영체제, 짧은 재현 명령, 기대와 실제 결과, 종료 코드를 알려 주세요. 위 예시처럼 가상 ID와 판정만 사용하세요. 실제 문서, 순위, 검수 이력, 화면 녹화와 로컬 경로는 첨부하지 마세요. 수정할 때는 실패를 재현하는 검사부터 추가하고 위 명령, [한국어 안내](docs/usage.md)와 영어 안내를 함께 확인하세요.

## Reporting a repeated comparison

Use the [library exercise](examples/audit/README.md#reuse-a-review-in-five-minutes) to reproduce the problem. Describe the first decision, number of grades saved, what changed and the next decision. Include only aggregate counts for the fictional example. Do not upload snapshots, even if you cannot see the original text in them.

[실습](examples/audit/README.md#다음-검색-변경에-판정-쓰기)으로 문제를 재현했다면 첫 결과와 저장 건수, 무엇을 바꿨는지, 다음 결과를 적어 주세요. 가상 입력의 집계만 사용합니다. 원문이 보이지 않더라도 스냅샷은 첨부하지 마세요.

For `gate`, name the fictional step, the changed field, both decisions and the final exit code. Omit real IDs, directory names, event payloads and workflow logs.

`gate`는 가상 실습 단계, 변경 항목, 양쪽 판정과 최종 종료 코드만 알려 주세요. 실제 ID·폴더명·이벤트 내용·실행 로그는 제외하세요.

## Reranking

Try the [failing test](examples/diagnose/README.md#repair-a-failing-test) first. For a depth calculation, show the smallest invented case where [enumerating grades and orders](tests/test_diagnosis.py) disagrees with the reported minimum. For a repair, include k, the window and the before/after verdicts. Keep `--details` files private.

[한국어 실습](examples/diagnose/README.md#한국어-실습)에서 막힌 단계, 가상의 후보와 허용 범위, 수정 전후 결과를 적어 주세요. 질문별 파일은 제외하세요.

## SQLite replay

The SQLite exercise and the full test suite use Python's `sqlite3` with FTS5. Try `python3 -B -m groundtruth demo sqlite` and expect exit 1 with one protected loss. If reporting an issue, send the first failing step in the [exercise](examples/sqlite/README.md), the expected and observed status and a tiny invented example. A missing FTS5 build produces exit 2. File-only commands remain available. Review the reusable check and the caller separately. Keep all private data and service credentials off the runner.

[한국어 실습](examples/sqlite/README.md#5분-실습)에서 막힌 첫 단계와 기대한 결과, 관찰한 종료 코드를 가상 사례로 알려 주세요. FTS5가 없으면 실습은 코드 2로 멈춥니다. 개인 자료와 실제 검색 서비스 접속 정보는 GitHub에 올리지 마세요.
