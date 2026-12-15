# A reranker that looks better with missing judgments

[한국어 실습](#도서관-검색-재정렬-실습) · [Back to the project](../../README.md) · [Tests](../../tests/test_rerank.py)

A fictional library reranks the same three passages for each of three questions. Only the first two results count. The new ranking gains one answer about renewals. Did it lose anything else?

Run the commands below from the source checkout with Python 3.9+. No installation, model, API key or network is needed. Run each check separately because **REVIEW exits 3 and FAIL exits 1**.

```sh
d=examples/rerank
python3 -B -m groundtruth check --baseline "$d/before.jsonl" --candidate "$d/after.jsonl" --qrels "$d/known.jsonl" --k 2 --min-rel 2 --format markdown
```

**REVIEW**. A has 0 to 2 hits. B has exactly 1. Two unjudged passages could turn an apparent gain into a loss. The difference B − A can be −1, 0 or +1.

| Question | Before, top two | After, top two | What changed? |
| --- | --- | --- | --- |
| What proof do I need for a library card? | `proof`, `card-overview` | `fees`, `card-overview` | `proof` dropped to third |
| How long can I wait to collect a hold? | `hold-v2`, `pickup-map` | `returns`, `pickup-map` | `hold-v2` dropped to third |
| How often can I renew a book? | `account`, `renew-guide` | `renew-limit`, `renew-guide` | `renew-limit` moved up and directly answers the question |

The [before](before.jsonl) and [after](after.jsonl) files contain the complete rankings. The [known judgments](known.jsonl) give 2 for a direct answer, 1 for related text and 0 for irrelevant text. A missing judgment stays unknown. Both rankings share one judgment per question and passage.

## Check the passage version first

[See the same rankings with the actual fictional text](../audit/README.md). The `audit` command can catch the stale label before comparing results.

- **New ID**. An older passage `hold-v1` only listed the location of the hold shelf. Its grade 0 says nothing about `hold-v2`. Removing the old row leaves the same bounds.
- **Reused ID**. The library rewrote `proof`, which used to list opening hours. Its old grade 0 was discarded. The checker only sees IDs and labels. Supplying that stale grade would force a PASS. Check the question, text, passage boundaries and grading rule before carrying any grade forward.

## Try the two completions

First try the tempting shortcut. [Zero](zero.jsonl) assigns 0 to both missing passages. This produces **PASS**, 0 → 1.

```sh
python3 -B -m groundtruth check --baseline "$d/before.jsonl" --candidate "$d/after.jsonl" --qrels "$d/zero.jsonl" --k 2 --min-rel 2 --format markdown
```

Now read the two fictional passages in the order requested by `check`.

1. `proof` says “Bring a photo ID and a recent utility bill.” Grade 2 makes the range [−1, 0]. A loss is still possible. If this passage had earned 0, the range would be [0, +1] and a tie would pass.
2. `hold-v2` says “Collect your hold within five days of the notification.” Grade 2 fixes the difference at −1.

Run the same check with the [reviewed judgments](reviewed.jsonl). The result is **FAIL**, 2 → 1. Keep both questions as regression cases when revising the reranker.

```sh
python3 -B -m groundtruth check --baseline "$d/before.jsonl" --candidate "$d/after.jsonl" --qrels "$d/reviewed.jsonl" --k 2 --min-rel 2 --format markdown
```

[Run the tests](../../tests/test_rerank.py) to check all four combinations of relevant and irrelevant answers. See [how to request one review](../../docs/usage.en.md#resolve-review-with-one-judgment) when adapting this exercise. Keep your queries, judgments and request files local.

```sh
python3 -B -m unittest discover -s tests -p test_rerank.py
```

## 도서관 검색 재정렬 실습

가상 도서관에서 질문마다 구절 3개의 순서를 바꿨습니다. 상위 2개에 직접 답하는 구절(2등급)이 하나라도 있으면 성공입니다. 관련만 있는 구절은 1, 무관하면 0입니다. 질문과 순위를 고정하고 판정표만 바꿔 봅니다.

저장소 루트에서 위 명령을 순서대로 한 번씩 실행하세요. Python 3.9 이상이면 설치나 모델 없이 실행됩니다. 보류와 하락은 의도한 종료 코드입니다.

| 판정표 | A 성공 | B 성공 | B−A | 결과와 종료 코드 |
| --- | ---: | ---: | ---: | --- |
| [빈칸을 남김](known.jsonl) | 0~2 | 1 | −1~+1 | REVIEW 3 |
| [빈칸을 모두 0으로 채움](zero.jsonl) | 0 | 1 | +1 | PASS 0 |
| [두 구절을 확인함](reviewed.jsonl) | 2 | 1 | −1 | FAIL 1 |

새 검색은 대출 연장 횟수에 대한 답을 찾았습니다. 반면 회원증 발급 서류를 설명한 `proof`와 예약 도서 수령 기한을 알려 주는 `hold-v2`가 3위로 밀려났습니다. 첫 구절은 사진이 있는 신분증과 최근 공과금 고지서를, 둘째 구절은 알림 후 5일 이내 수령을 안내합니다. 첫 구절에 2점을 주면 −1~0으로 여전히 보류입니다. 둘째 구절도 2점이므로 총 성공 수가 하나 줄었습니다.

기존 `hold-v1`은 서가 위치만 설명해 0점이었습니다. 새 ID에는 그 값을 쓰지 않습니다. `proof`는 ID는 같지만 예전의 개관 시간 안내에서 발급 서류 안내로 바뀌었습니다. 예전 0점을 넘기면 잘못 통과합니다. 검사기는 원문을 읽을 수 없으므로 질문·본문·구절 경계·판정 기준이 그대로인지 먼저 확인하세요.

[한국어 사용 안내](../../docs/usage.md)에서 실제 순위와 판정 파일을 준비하는 방법도 확인할 수 있습니다. 실제 데이터와 이력은 로컬에서만 다루세요.
