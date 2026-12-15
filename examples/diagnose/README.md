# Can your reranker reach the answer?

[한국어 실습](#한국어-실습) · [Your own search](#use-your-own-data) · [Coding agents](#work-with-a-coding-agent) · [Pull requests](#check-a-pull-request) · [What the two numbers mean](../../docs/reranking.md)

Try this with Python 3.9+ at the root of a source checkout. An [installed copy](../../docs/usage.en.md#try-it-offline) also works. In that case replace `python3 -B -m groundtruth` with `groundtruth-lab` and use the same Python environment for the test.

## Repair a failing test

**1. Decide what to change.** Start with a search that shows the first two results. Neither answers the question. Check three versions of the third result.

```sh
python3 -B -m groundtruth demo rerank
```

| Third result | Smallest window with favorable grades | Smallest window for all grades | After a real title match |
| --- | ---: | ---: | --- |
| Known answer | 3 | 3 | PASS |
| Known miss | none | none | FAIL |
| Unjudged | 3 | none | REVIEW |

Each row starts at FAIL. The demo exits 0 after running all three. If the only possible answer is missing from the pool, changing the ranking formula alone cannot help.

**2. Reproduce the bug.** Create a fresh directory. The second command should fail with `TRY_RERANK` and a guaranteed window of 3.

```sh
python3 -B -m groundtruth demo rerank --init-example rerank-trial
python3 -B -m unittest discover -s rerank-trial
```

Two of three queries still succeed. A new hit for renewals masks a lost hit for the protected pickup deadline. Inspect [the fictional catalog](starter/catalog.json). The snippets distract the [ranker](starter/ranker.py), while the titles identify the topic.

**3. Change one line** in `rerank-trial/ranker.py`. Replace `FIELD = "snippet"` with `FIELD = "title"`. Leave every other file untouched. Run the same test.

```sh
python3 -B -m unittest discover -s rerank-trial
```

Expect `OK`. All three questions now have answers in the top two. The [test](starter/acceptance.py) calls your ranking function with the query, candidate passages and window. It evaluates the returned IDs against the original grades and protected list. The title heuristic only demonstrates the repair on this tiny example.

## Use your own data

Keep three runs for exactly the same queries. **A** is the accepted baseline. **B** is the original candidate list, including results below the display cutoff. **C** is the actual reordered list. Keep the full tail. A system that returns only the top two cannot tell you what's at rank three.

| Input | Example line |
| --- | --- |
| `baseline.jsonl` (A) | `{"qid":"reset","ids":["guide"]}` |
| `candidate.jsonl` (B) | `{"qid":"reset","ids":["ad","new","guide"]}` |
| `reranked.jsonl` (C) | `{"qid":"reset","ids":["guide","ad","new"]}` |
| `known.jsonl` | `{"qid":"reset","sid":"guide","label":1}` |
| Another line in `known.jsonl` | `{"qid":"reset","sid":"ad","label":0}` |

Save each example as UTF-8, one object per line. Omit the grade for `new`. Run these two commands separately. Expect FAIL (1) with depths 2 and 3, then PASS (0).

```sh
python3 -B -m groundtruth check --baseline baseline.jsonl --candidate candidate.jsonl --qrels known.jsonl --k 1 --diagnose --format json
python3 -B -m groundtruth verify-rerank --baseline baseline.jsonl --candidate candidate.jsonl --reranked reranked.jsonl --qrels known.jsonl --k 1 --window 3 --format json
```

Try the second command with `--window 2`. The known answer is now out of reach. Moving it from third place returns ERROR (2) with `OUTSIDE_WINDOW`. Replacing a candidate returns `POOL_CHANGED`. A valid permutation can still fail or need review.

**Before spending another reranker call**, try the unchanged order as the output. Use `--reranked candidate.jsonl` in the second command. The result is still FAIL. Read `window_action` for the permitted window. The full-pool `action` stays `TRY_RERANK` for this input.

| Window | `window_action` | Why |
| ---: | --- | --- |
| 1 | `EXPAND_WINDOW` | No reordering of one item can help. Review the limit first. |
| 2 | `CHECK_LABELS` | Passing depends on the unknown grade for `new`. |
| 3 | `TRY_RERANK` | The known answer can move into first place. |

For a successful fix, expect `NONE`. If even the full pool cannot work, expect `EXPAND_POOL`. Keep the window fixed unless the project explicitly approves a change.

**In Python**, preserve your retriever's order, resolve ties upstream and keep a stable ID on each passage. Map framework results to plain lists. This example reads the `chunk_id` field of each hit.

```python
from groundtruth import check, verify_rerank

def evaluate(baseline, retrieved, reordered, grades, *, k, window, critical):
    def ids(runs):
        return {q: [hit["chunk_id"] for hit in hits] for q, hits in runs.items()}

    a, b, c = ids(baseline), ids(retrieved), ids(reordered)
    policy = dict(k=k, min_rel=1, protected_queries=critical)
    initial = check(a, b, grades, diagnose=True, **policy)
    observed = verify_rerank(a, b, c, grades, window=window, **policy)
    return initial.diagnosis.action_at(window), observed.status, observed.exit_code

assert evaluate(
    {"reset": [{"chunk_id": "guide"}]},
    {"reset": [{"chunk_id": i} for i in ["ad", "new", "guide"]]},
    {"reset": [{"chunk_id": i} for i in ["guide", "ad", "new"]]},
    {"reset": {"guide": 1, "ad": 0}},
    k=1, window=3, critical=["reset"],
) == ("TRY_RERANK", "PASS", 0)
```

Keep judgments separate from the ranker. Set the same `--min-rel` and `--protect-queries` on both commands for your project. Protect important queries **before** a change. Leave unjudged pairs out or mark them −1. Grade 0 is a known miss. If IDs refer to different versions, [check the evidence first](../audit/README.md). [TREC runs](../../docs/usage.en.md#compare-your-own-runs) are supported too. By default the score determines their order. Use `--order rank` on both commands to trust consecutive ranks.

For local investigation only, add `--details NEW.json` to `check --diagnose` in a trusted private directory outside Git. It contains query IDs. Never post it in an issue, paste it in a prompt or upload it as a CI artifact. See the [field reference](../../docs/reranking.md#read-the-result).

## Work with a coding agent

No installation of an agent is required. Start with the failing test above. Ask your coding agent:

> Fix retrieval by editing only `rerank-trial/ranker.py`. Rank from the passage text. Do not look up IDs, use judgments, change the test or edit the evaluation files. Preserve every candidate and the tail after position three. Run `python3 -B -m unittest discover -s rerank-trial` before and after. Report both outcomes and any remaining uncertainty.

Check the diff yourself. Run the test again with clean evaluation files. A green test on three queries is only a starting point.

Optionally review the single [SKILL.md](../../skills/check-retrieval/SKILL.md) and copy its directory into a trusted project at one of these **new** paths. Keep existing skills intact. The skill gives instructions. You still need the checker or the source checkout.

| Client | Project file | Explicit invocation |
| --- | --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/check-retrieval/SKILL.md` | `$check-retrieval` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/check-retrieval/SKILL.md` | `/check-retrieval` |

Use fictional examples when working with a hosted agent. Keep private evaluation data outside its accessible workspace. Run approved local checks separately and share only approved aggregates.

## Check a pull request

1. In a GitHub.com test repository, commit the five [fictional files](../gate/eval) in `eval/` on the base branch. Use [lost.jsonl](../gate/lost.jsonl) for `eval/candidate.jsonl` on **that branch**. This freezes B with the answer at rank three.
2. Review [pull-request.yml](pull-request.yml) and copy it to `.github/workflows/` on the base branch. The example uses `rerank-window: "3"`. For an immutable reference, inspect the release and substitute its full commit SHA for `v0.11.0`. In a checker clone with tags run `git rev-parse 'v0.11.0^{commit}'`.
3. In a PR change only `eval/candidate.jsonl` to [fixed.jsonl](../gate/fixed.jsonl). Expect PASS. A different pool or movement past the agreed window stops the check. A change to protection triggers review even if the new order works.

Try the same check locally from the checker checkout in two new directories.

```sh
cp -R examples/gate/eval trial-base
cp examples/gate/lost.jsonl trial-base/candidate.jsonl
cp -R trial-base trial-pr
cp examples/gate/fixed.jsonl trial-pr/candidate.jsonl
python3 -B -m groundtruth gate --base trial-base --proposal trial-pr --rerank-window 3 --format markdown
```

[See five changes to a four-item pool](https://github.com/alsrjs951/groundtruth-check/pull/20#issuecomment-7743821810). The [workflow](../../.github/workflows/check.yml) reads base and test merge Git objects using read-only contents permission. Review changes to the caller, checker reference and export path separately. It checks the submitted data and cannot prove what generated it. Only use files approved for publication. GitHub retains commits, metadata and logs. For changes to the pool use the [regular gate](../gate/README.md). For SQLite search use [replay](../sqlite/README.md) separately.

## 한국어 실습

Python 3.9 이상과 소스 저장소만 있으면 됩니다. [설치판](../../docs/usage.md#1-설치하고-가상-예제-실행하기)은 `python3 -B -m groundtruth`를 `groundtruth-lab`으로 바꾸세요. 테스트는 같은 파이썬 환경에서 실행합니다.

### 실패하는 검색 테스트 고치기

도서관 예약 도서의 수령 기한을 찾고 있습니다. 검색 화면에는 엉뚱한 두 결과만 보입니다. 세 번째에 정답이 있으면 순서를 바꿔서 복구할 수 있습니다. 오답이면 검색 후보를 늘려야 하고, 미판정이면 먼저 확인해야 합니다.

```sh
python3 -B -m groundtruth demo rerank
```

세 경우 모두 처음에는 FAIL입니다. 제목으로 다시 정렬하면 차례대로 PASS, FAIL, REVIEW가 나옵니다. 시연 명령 자체는 0으로 끝납니다. 이제 새 폴더에 실제로 실패하는 테스트를 만드세요.

```sh
python3 -B -m groundtruth demo rerank --init-example rerank-trial
python3 -B -m unittest discover -s rerank-trial
```

성공한 질문은 3개 중 2개로 같습니다. 연장 방법을 새로 찾았지만 반드시 지켜야 할 수령 기한을 놓쳤습니다. `TRY_RERANK`와 보장 깊이 3을 확인하세요. [자료](starter/catalog.json)를 보면 본문 요약보다 제목에 질문의 핵심 단어가 남아 있습니다. `rerank-trial/ranker.py`에서 `FIELD = "snippet"` 한 줄만 `FIELD = "title"`로 바꾸고 다시 실행하세요.

```sh
python3 -B -m unittest discover -s rerank-trial
```

`OK`가 나오면 세 질문 모두 상위 두 개에서 정답을 찾은 것입니다. 이 자료에서 제목이 유리하다는 결과를 다른 검색에 일반화하지 마세요.

### 내 검색에 적용하기

[다섯 줄짜리 입력 표와 Python 예제](#use-your-own-data)에서 `chunk_id`를 내 검색 결과의 고유 ID 필드로 바꾸세요. 기준 순위 A, 바꾸기 전 후보 B, 실제 재정렬 결과 C에 같은 질문을 넣고 화면에 보이지 않는 뒷부분도 보존합니다. 표의 `known.jsonl`에는 두 줄을 넣고 `new`는 미판정으로 둡니다.

```sh
python3 -B -m groundtruth check --baseline baseline.jsonl --candidate candidate.jsonl --qrels known.jsonl --k 1 --diagnose --format json
python3 -B -m groundtruth verify-rerank --baseline baseline.jsonl --candidate candidate.jsonl --reranked reranked.jsonl --qrels known.jsonl --k 1 --window 3 --format json
```

한 줄씩 실행하세요. 첫 명령은 FAIL(1)입니다. `new`가 정답이면 2개로도 충분하고, 판정과 관계없이 통과하려면 3개가 필요합니다. 두 번째는 실제 순서가 통과해 PASS(0)입니다. `--window 2`로 줄이면 범위를 넘겨 ERROR(2)가 됩니다. 후보를 바꿔도 오류입니다. 판정이 부족해 결론이 달라질 수 있으면 REVIEW(3)입니다.

아직 검색을 바꾸지 않았다면 두 번째 명령에서 `--reranked candidate.jsonl`로 같은 순위를 넣어 보세요. 현재 판정은 FAIL입니다. `window_action`은 범위 1이면 확대 검토(`EXPAND_WINDOW`), 2면 미판정 확인(`CHECK_LABELS`), 3이면 재정렬 시도(`TRY_RERANK`)입니다. 전체 후보로도 불가능하면 `EXPAND_POOL`, 이미 통과하면 `NONE`입니다. 허용 범위 자체를 바꾸려면 프로젝트의 별도 판단이 필요합니다.

등급 기준과 보호 질문은 두 명령에서 동일하게 지정합니다. 미판정은 누락하거나 −1로 두세요. 0은 확인된 오답입니다. 같은 ID에서 내용이 바뀌었다면 [판본부터 확인하세요](../audit/README.md). `check --diagnose --details NEW.json`의 질문별 파일은 Git 밖 개인 폴더에서만 사용합니다. 프롬프트, 공개 이슈와 CI에는 올리지 마세요.

### 코딩 에이전트와 PR

[선택 사항인 스킬과 설치 경로](#work-with-a-coding-agent)를 먼저 검토하세요. 가상 자료로 다음과 같이 요청할 수 있습니다.

> `rerank-trial/ranker.py`만 고쳐서 본문이나 제목으로 정렬해 줘. ID·판정을 정렬에 쓰지 말고 평가 파일과 테스트를 유지해 줘. 모든 후보와 3위 뒤의 순서를 그대로 두고 `python3 -B -m unittest discover -s rerank-trial` 실행 전후 결과를 알려 줘.

수정 파일을 직접 확인하고 깨끗한 평가 자료로 다시 검사하세요. 원본 자료는 호스팅된 에이전트의 접근 범위 밖에 둡니다. [PR 설정](#check-a-pull-request)은 기준 브랜치의 `eval/candidate.jsonl`에 [실패한 순위](../gate/lost.jsonl)를 넣는 것부터 시작합니다. [워크플로](pull-request.yml)를 검토한 뒤 PR에서 [수정한 순위](../gate/fixed.jsonl)로 바꾸세요. 같은 검사를 로컬에서 실행하면 PASS입니다.

```sh
cp -R examples/gate/eval trial-base
cp examples/gate/lost.jsonl trial-base/candidate.jsonl
cp -R trial-base trial-pr
cp examples/gate/fixed.jsonl trial-pr/candidate.jsonl
python3 -B -m groundtruth gate --base trial-base --proposal trial-pr --rerank-window 3 --format markdown
```

[실제 실행 다섯 건](https://github.com/alsrjs951/groundtruth-check/pull/20#issuecomment-7743821810)에서 후보 교체, 허용 범위 이탈, 평가 기준 변경과 복구를 비교하세요. 검사는 제출된 순위만 확인하므로 내보내는 코드와 호출 워크플로 변경도 따로 검토합니다. GitHub에는 공개 가능한 가상 자료만 사용하세요.
