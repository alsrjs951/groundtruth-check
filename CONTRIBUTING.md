# Contributing to GroundTruth Lab

Use [GitHub Issues](https://github.com/alsrjs951/groundtruth-check/issues) for reproducible bugs or feature requests in English or Korean. The project is available under the [MIT license](LICENSE). You can run the product tests locally with Python 3.9 or newer. No service, dataset, key or extra runtime dependency is required.

## Report a bug

First shrink the case to one or two made-up queries and passages. Remove real text and identifiers, local paths, snapshots, customer details, credentials and logs. A useful report includes the package and Python versions, operating system, exact command or short script, expected result, observed result and exit code. Include k, the grade policy and ordering if they matter.

```python
from groundtruth import check

shared = {"query": ["passage"]}
result = check(shared, shared, {}, k=1)
assert result.status == "PASS" and result.delta_hits == (0, 0)
```

For identical passages, the two rankings above always tie. If old grades may be stale, include fictional contexts and the observed `audit` reason. If your observation differs, provide a similarly small example. Avoid posting sensitive details in a public issue. Never attach a real qrels file, document, request list, session or screen recording.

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
```

## 한국어로 제보할 때

[GitHub Issues](https://github.com/alsrjs951/groundtruth-check/issues)에 버전, 운영체제, 짧은 재현 명령, 기대와 실제 결과, 종료 코드를 알려 주세요. 위 예시처럼 가상 ID와 판정만 사용하세요. 실제 문서, 순위, 검수 이력, 화면 녹화와 로컬 경로는 첨부하지 마세요. 수정할 때는 실패를 재현하는 검사부터 추가하고 위 명령, [한국어 안내](docs/usage.md)와 영어 안내를 함께 확인하세요.
