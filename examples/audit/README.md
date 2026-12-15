# Can we still use these grades?

[한국어 실습](#5분-실습으로-수령-기한-지키기) · [Source and tests](https://github.com/alsrjs951/groundtruth-check/tree/v0.11.0/tests) · [Usage](https://github.com/alsrjs951/groundtruth-check/blob/v0.11.0/docs/usage.en.md)

A fictional library edited its handbook, then changed its search ranking. One passage kept the same ID. A second got a new ID. Using the old grades would clear a change that actually loses an answer.

The three questions ask what proof to bring for a library card, how long to collect a hold and how often to renew a book. A passage can give a direct answer (2), relate to the topic (1) or miss it (0). A query succeeds if either of the first two passages scores 2.

## Protect the pickup deadline in five minutes

A library promises that visitors can find the deadline for collecting a hold. Decide that this query matters **before** trying the new ranking. The fictional [critical.jsonl](critical.jsonl) contains just `{"qid":"pickup"}`.

| Query | Before | Reranked | Fixed |
| --- | --- | --- | --- |
| Proof for a library card | Hit | Hit | Hit |
| Pickup deadline | Hit | **Miss** | Hit |
| Renewal limit | Miss | Hit | Hit |
| Total | 2 | 2 | 3 |

Run these commands separately in a **new folder**. With a source checkout, replace `groundtruth-lab` with `python3 -B -m groundtruth` and run from its root. The first command copies fictional files. The demos use the same nine verified grades and cutoff of two.

```sh
work="$HOME/library-protected"
groundtruth-lab audit --init-example "$work"
groundtruth-lab audit --demo reranked --format markdown
groundtruth-lab audit --demo reranked --protect-queries "$work/critical.jsonl" --format markdown
groundtruth-lab audit --demo fixed --protect-queries "$work/critical.jsonl" --format markdown
```

1. The total stays at two. The default check returns **PASS (0)**.
2. The same ranking returns **FAIL (1)** with protection. Read the table in the report. Overall is PASS and Protection is FAIL. The new renewal hit cannot offset a lost pickup answer.
3. [The fix](fixed.jsonl) puts the five-day answer back in the first two results and keeps the renewal hit. Both checks **PASS (0)**.

**Try an incomplete history.** On a private macOS or Linux terminal, continue in the same shell. Make a snapshot of the original handbook. Confirming the changed wording takes one new grade. The overall count already passes. With protection, the middle command returns **REVIEW (3)**.

```sh
groundtruth-lab snapshot --context "$work/past.jsonl" --qrels "$work/past-grades.jsonl" \
  --policy direct-v1 --out "$work/past.json"
groundtruth-lab audit --baseline "$work/before.jsonl" --candidate "$work/reranked.jsonl" \
  --history "$work/past.json" --k 2 --min-rel 2 --policy direct-v1 \
  --protect-queries "$work/critical.jsonl" --format markdown
groundtruth-lab audit --baseline "$work/before.jsonl" --candidate "$work/reranked.jsonl" \
  --history "$work/past.json" --k 2 --min-rel 2 --policy direct-v1 \
  --protect-queries "$work/critical.jsonl" --session "$work/one" --interactive
```

Enter `2` for the passage giving the five-day deadline. Review stops at **FAIL (1)** without asking about a library card. To pause, enter `?` or `q` before grading and repeat the last command. Keep the same protected IDs when resuming. To change the selection, start a new comparison using a verified snapshot. Never commit a real list, history or session.

## Reuse a review in five minutes

Try two retrieval changes on macOS or Linux. Use a private terminal and a **new folder**. From the source root replace `groundtruth-lab` with `python3 -B -m groundtruth`. Run one step at a time.

**1. Review the first change.** Enter `2` for the documents needed for a card and `2` for the five-day collection deadline. You should see FAIL (exit 1). The candidate loses one successful query.

```sh
work="$HOME/library-repeat"
groundtruth-lab audit --init-example "$work"
groundtruth-lab audit --demo --session "$work/review" --interactive
```

**2. Save the accepted grades.** Use the original inputs. Expect **Snapshot saved** with 9 pairs. Exit 1 still describes the first ranking. Keep the file private.

```sh
groundtruth-lab audit --demo --session "$work/review" --save-snapshot "$work/grades.json"
```

**3. Test the next candidate.** The [new ranking](reranked.jsonl) puts the proof of address back in the first two results. Both systems answer two of the three questions. The tie passes with 9 of 9 grades reused and no new requests.

```sh
groundtruth-lab audit --baseline "$work/before.jsonl" --candidate "$work/reranked.jsonl" \
  --policy direct-v1 --k 2 --min-rel 2 --history "$work/grades.json" --format markdown
```

If a grade was wrong, [correct it](#correct-a-grade-in-five-minutes) on the original inputs and save to a fresh filename. Previously saved copies do not update. For a new passage that needs a new judgment, try the [RAG example](https://github.com/alsrjs951/groundtruth-check/blob/v0.11.0/examples/rag/README.md#review-only-the-new-passage).

## Correct a grade in five minutes

Try a fresh session on macOS or Linux. These commands run from the source root. With the wheel, use `groundtruth-lab` in place of `python3 -B -m groundtruth`. Run one line at a time in a private terminal. The last two commands intentionally exit 1.

```sh
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive --sensitivity
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive --recheck --budget 1
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --sensitivity --format markdown
```

1. **PASS (0)**. Intentionally enter `0` for the card requirements. Eight grades are known. Changing any one of four could send the decision back to REVIEW. No single edit forces FAIL yet.
2. **REVIEW (3)**. Read the passage again with the previous score and rank hidden. It names photo ID and a utility bill. Enter `2`, then `y` to apply the change. The original grade stays in the history. To practice resuming, enter `q` instead of `y`, then repeat this step.
3. **FAIL (1)**. Resume regular review. Enter `2` for the five-day pickup deadline. With both answers confirmed, the new ranking loses one successful query.
4. **Read only**. The sensitivity row is `9 | 6 | 0 | 1`. Nine grades are known. Six could each reverse the result by crossing the threshold. None could reopen it. One edit is enough for an opposite outcome to be possible.

You can also try `python3 -B -m groundtruth audit --demo reviewed --sensitivity --format markdown` without a session. Influential grades can be correct. Two errors can cancel each other out, so correcting just one may introduce a wrong decision. Consider `--recheck all` when you suspect multiple mistakes. See the [guide](https://github.com/alsrjs951/groundtruth-check/blob/v0.11.0/docs/usage.en.md#recheck-a-grade) and [RAG adapter](https://github.com/alsrjs951/groundtruth-check/blob/v0.11.0/examples/rag/README.md).

## Five-minute review

From the source directory on macOS or Linux, run this in a private terminal. With the wheel installed, replace `python3 -B -m groundtruth` with `groundtruth-lab`. Choose a fresh directory under your home folder.

```sh
python3 -B -m groundtruth audit --demo --interactive --session "$HOME/library-demo"
```

| At the prompt | Enter | What happens |
| --- | --- | --- |
| REVIEW · proof for a card | `2` | The passage names both documents. One answer is saved. |
| REVIEW · time to collect a hold | `?` | Stop with exit 3. Run the same command again. |
| REVIEW · same question | `2` | Five days answers it. FAIL (1), two successful queries fall to one. |

For a counterfactual, use a fresh directory and enter `0` or `1` first. That one answer yields PASS (0) because the baseline can now answer at most one question. This illustrates the impact of a mistaken grade. Use the text to decide in real reviews.

## Run the four outcomes

Run each line separately from a source checkout. With the wheel installed, replace `python3 -B -m groundtruth` with `groundtruth-lab`. Examples run offline.

```sh
python3 -B -m groundtruth audit --demo --format markdown
python3 -B -m groundtruth audit --demo reviewed --format markdown
python3 -B -m groundtruth audit --demo unchanged --format markdown
python3 -B -m groundtruth audit --demo conflict --format markdown
```

| Example | What the tool sees | B − A hits | Result |
| --- | --- | ---: | --- |
| `stale` (default) | 7 valid grades, 1 changed text and 1 new ID | −1 to +1 | REVIEW 3 |
| `reviewed` | All 9 current grades | −1 | FAIL 1 |
| `unchanged` | Same current run twice, all 6 in-scope grades verified | 0 | PASS 0 |
| `conflict` | One ID refers to two different texts in the runs being compared | No comparison | ERROR 2 |

## Follow the evidence

1. Open [the original context](past.jsonl) and [its grades](past-grades.jsonl). `proof` used to give opening hours, so it scored 0. `hold-v1` gave a location, also 0.
2. Read [the current baseline](before.jsonl) and [candidate](after.jsonl). `proof` now asks for photo ID and a utility bill. `hold-v2` gives a five-day deadline. Both drop from first to third. The new ranking gains a direct answer about renewals.
3. A rank-only check cannot see edits. From the **source root**, deliberately supply the stale 0 to reproduce a false PASS. That one score forces A to at most one hit and B to exactly one.

```sh
python3 -B -m groundtruth check --baseline examples/rerank/before.jsonl \
  --candidate examples/rerank/after.jsonl --qrels examples/audit/past-grades.jsonl \
  --k 2 --min-rel 2 --format markdown
```

4. With a record of the original inputs, `audit` drops the old 0 and leaves the new ID unjudged. A could now have two hits. See [the two new grades](reviewed.jsonl). Both are 2, so A has two hits and B has one. Three queries have the same weight.

## Try the files locally

From the source root, create a fresh folder with the inputs. These commands also work with the installed command. The two audit commands below intentionally exit 3 and 1. Run one at a time.

```sh
python3 -B -m groundtruth audit --init-example trial
python3 -B -m groundtruth snapshot --context trial/past.jsonl \
  --qrels trial/past-grades.jsonl --policy direct-v1 --out trial/old.json
python3 -B -m groundtruth audit --baseline trial/before.jsonl \
  --candidate trial/after.jsonl --history trial/old.json --policy direct-v1 \
  --k 2 --min-rel 2 --budget 1 --export trial/review --format json
python3 -B -m groundtruth snapshot --context trial/before.jsonl \
  --qrels trial/reviewed.jsonl --policy direct-v1 --out trial/current.json
python3 -B -m groundtruth audit --baseline trial/before.jsonl \
  --candidate trial/after.jsonl --history trial/current.json --policy direct-v1 \
  --k 2 --min-rel 2 --format markdown
```

Inspect `trial/review/accepted.jsonl` and `trial/review/review.jsonl` locally. The second file lists both unresolved pairs. Only one has `request: 1`. With a real collection, grade the requested passage first and rerun. An answer can make the other request unnecessary. Here both new grades are needed to prove a loss.

When saving new work, the context must cover every graded passage, including any candidate-only passages. The current baseline happens to include every passage in this fictional rerank. Keep real text, judgments, snapshots and exports private. Never reconstruct a past snapshot from today's text.

## 예전 판정을 다시 써도 될까요?

가상 도서관이 안내문을 고치고 검색 순서도 바꿨습니다. 카드 발급에 필요한 서류, 예약 도서 수령 기한, 연장 횟수를 묻는 질문 세 개를 비교합니다. 상위 두 구절 중 하나라도 질문에 직접 답하면 성공입니다. 위의 네 가지 결과를 확인하는 명령은 소스 루트에서 각각 실행하세요. 설치한 뒤에는 `python3 -B -m groundtruth` 부분을 `groundtruth-lab`으로 바꿉니다.

### 5분 실습으로 수령 기한 지키기

도서관에서 예약 도서를 언제까지 찾아야 하는지 꼭 검색할 수 있어야 합니다. 새 순위를 보기 전에 이 질문을 지정합니다. 가상 [critical.jsonl](critical.jsonl)에 `{"qid":"pickup"}` 한 줄이 들어 있습니다.

| 질문 | 기존 | 순위 변경 | 수정 후 |
| --- | --- | --- | --- |
| 회원증 발급 서류 | 성공 | 성공 | 성공 |
| 예약 도서 수령 기한 | 성공 | **실패** | 성공 |
| 대출 연장 횟수 | 실패 | 성공 | 성공 |
| 전체 성공 수 | 2 | 2 | 3 |

새 경로를 정해 한 줄씩 실행하세요. 소스에서 실행한다면 저장소 루트에서 `groundtruth-lab`을 `python3 -B -m groundtruth`로 바꾸세요. 첫 명령은 가상 파일을 복사합니다. 세 비교 모두 같은 판정 아홉 쌍을 쓰고 상위 두 구절을 봅니다.

```sh
work="$HOME/library-protected"
groundtruth-lab audit --init-example "$work"
groundtruth-lab audit --demo reranked --format markdown
groundtruth-lab audit --demo reranked --protect-queries "$work/critical.jsonl" --format markdown
groundtruth-lab audit --demo fixed --protect-queries "$work/critical.jsonl" --format markdown
```

1. 성공 수가 2개로 같아 기본 검사는 **PASS(0)**입니다.
2. 같은 순위에서 수령 기한을 지정하면 **FAIL(1)**입니다. 표의 Overall은 PASS이고 Protection은 FAIL입니다. 대출 연장 질문의 개선이 수령 기한 질문의 하락을 가렸습니다.
3. [수정한 순위](fixed.jsonl)는 5일 안에 찾으라는 구절을 두 번째로 올리고 연장 횟수 정답도 유지합니다. 두 검사 모두 **PASS(0)**입니다.

**아직 판정하지 않은 구절이 있다면** macOS·Linux의 개인 터미널에서 앞서 사용한 경로로 이어가세요. 이전 안내서를 기준으로 판정 기록을 만듭니다. 두 번째 명령의 전체 성공 수는 통과해도 지정한 질문 때문에 **REVIEW(3)**가 됩니다.

```sh
groundtruth-lab snapshot --context "$work/past.jsonl" --qrels "$work/past-grades.jsonl" \
  --policy direct-v1 --out "$work/past.json"
groundtruth-lab audit --baseline "$work/before.jsonl" --candidate "$work/reranked.jsonl" \
  --history "$work/past.json" --k 2 --min-rel 2 --policy direct-v1 \
  --protect-queries "$work/critical.jsonl" --format markdown
groundtruth-lab audit --baseline "$work/before.jsonl" --candidate "$work/reranked.jsonl" \
  --history "$work/past.json" --k 2 --min-rel 2 --policy direct-v1 \
  --protect-queries "$work/critical.jsonl" --session "$work/one" --interactive
```

5일 안에 찾으라는 구절에 `2`를 입력하세요. 회원증 질문을 묻지 않고 **FAIL(1)**로 끝납니다. 입력 전에 `?`나 `q`로 멈추고 같은 명령으로 재개할 수 있습니다. 재개할 때는 같은 질문 집합을 쓰세요. 목록을 바꾸려면 검증된 판정 기록으로 새 비교를 시작하세요. 실제 지정 목록·판정 기록·세션은 Git에 올리지 마세요.

### 다음 검색 변경에 판정 쓰기

macOS 또는 Linux의 개인 터미널에서 진행하는 가상 도서관 5분 실습입니다. 새 폴더를 고르고 아래 명령을 단계별로 실행하세요. 소스 루트에서는 `groundtruth-lab`을 `python3 -B -m groundtruth`으로 바꿉니다.

**1. 첫 변경을 검수합니다.** 도서관 카드에 필요한 서류와 예약 도서 수령 기한에 각각 `2`를 입력합니다. 성공한 질문이 두 개에서 하나로 줄어 FAIL(1)이 나옵니다.

```sh
work="$HOME/library-repeat"
groundtruth-lab audit --init-example "$work"
groundtruth-lab audit --demo --session "$work/review" --interactive
```

**2. 채택한 등급을 저장합니다.** 첫 비교의 입력을 그대로 씁니다. ‘판정 기록 저장 9’를 확인하세요. 이때 종료 코드 1은 첫 비교의 하락을 뜻합니다. 기록은 개인 폴더에 보관합니다.

```sh
groundtruth-lab audit --demo --session "$work/review" --save-snapshot "$work/grades.json"
```

**3. 새 검색 순위를 확인합니다.** [다음 후보](reranked.jsonl)는 주소 증빙 안내를 다시 상위 두 개에 올립니다. 두 검색기 모두 세 질문 중 두 개에서 성공합니다. 9쌍을 모두 재사용해 새 요청 없이 동률로 통과합니다.

```sh
groundtruth-lab audit --baseline "$work/before.jsonl" --candidate "$work/reranked.jsonl" \
  --policy direct-v1 --k 2 --min-rel 2 --history "$work/grades.json" --format markdown
```

잘못 입력했다면 원래 판본에서 [다시 검수](#5분-재검수-실습)하고 다른 이름으로 저장하세요. 과거에 저장한 사본은 바뀌지 않습니다. [새 구절만 검수하는 RAG 실습](https://github.com/alsrjs951/groundtruth-check/blob/v0.11.0/examples/rag/README.md#새-구절만-검수하기)도 따라 해 보세요.

### 5분 재검수 실습

macOS·Linux의 개인 터미널에서 새 폴더 이름을 사용하세요. 소스 루트에서 한 줄씩 실행합니다. 설치판에서는 `python3 -B -m groundtruth`를 `groundtruth-lab`으로 바꿉니다. 마지막 두 줄은 하락(1)으로 끝나는 것이 정상입니다.

```sh
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive --sensitivity
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive --recheck --budget 1
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --sensitivity --format markdown
```

1. **통과(0)** · 카드 서류에 일부러 `0`을 입력합니다. 현재 판정 8개 중 4개는 각각 성공 기준 반대편으로 바꾸면 보류로 돌아갑니다. 아직 한 건만으로 하락을 확정할 수는 없습니다.
2. **보류(3)** · 이전 점수와 순위를 가린 상태로 다시 읽습니다. 신분증과 공과금 고지서가 명시돼 있습니다. `2`를 입력한 뒤 `y`로 수정을 확정합니다. 원래 점수도 이력에 남습니다. 재개를 연습하려면 `y` 대신 `q`로 나갔다가 이 단계를 반복하세요.
3. **하락(1)** · 일반 검수로 돌아와 수령 기한이 5일인 구절에 `2`를 입력합니다. 성공 수가 2개에서 1개로 줄어듭니다.
4. **읽기 전용** · 민감도 표에 `9 | 6 | 0 | 1`이 표시됩니다. 판정 9개 중 6개는 한 건만 바꿔도 결론이 뒤집힙니다. 보류로 돌아가는 판정은 없고 반대 결과가 가능해지는 최소 수정 수는 1개입니다.

영향이 큰 판정도 맞을 수 있습니다. 서로 상쇄되는 오류 두 개 중 하나만 고치면 오히려 틀릴 수 있으므로 여러 오류가 의심되면 `--recheck all`로 전체를 확인하세요. [재검수 안내](https://github.com/alsrjs951/groundtruth-check/blob/v0.11.0/docs/usage.md#판정-다시-확인하기) · [내 RAG 결과 변환](https://github.com/alsrjs951/groundtruth-check/blob/v0.11.0/examples/rag/README.md#내-rag-검색-결과로-실습하기)

### 5분 검수 실습

macOS·Linux의 개인 터미널에서 새 폴더 이름을 지정합니다. 설치판에서는 `python3 -B -m groundtruth` 대신 `groundtruth-lab`을 씁니다.

```sh
python3 -B -m groundtruth audit --demo --interactive --session "$HOME/library-demo"
```

1. **REVIEW** · 카드 발급 서류를 묻습니다. 신분증과 공과금 고지서가 명시돼 있어 `2`를 입력하고 Enter를 누릅니다.
2. **REVIEW** · 예약 도서 수령 기한에서 `?`로 보류합니다. 종료 코드 3입니다. 같은 명령을 다시 실행합니다.
3. **FAIL** · 같은 구절에 5일이라고 나와 있으므로 `2`를 입력합니다. 성공 질문이 2개에서 1개로 줄어 하락(1)으로 끝납니다.

다른 새 폴더에서 첫 점수를 일부러 `0`이나 `1`로 바꾸면 A가 성공할 수 있는 질문이 최대 하나여서 한 건만으로 PASS(0)입니다. 잘못된 점수가 결론을 뒤집는 예입니다. [내 검색 결과에 적용하기](https://github.com/alsrjs951/groundtruth-check/blob/v0.11.0/docs/usage.md#로컬에서-검수-마치기)

### 판정 근거

- **옛 0점을 믿으면 통과합니다.** `proof`에는 원래 개관 시간만 있었습니다. 같은 ID의 본문이 신분증과 공과금 고지서를 안내하는 내용으로 바뀌었습니다. 이전의 0점을 그대로 넣으면 A가 성공할 수 있는 질문이 최대 하나로 제한됩니다.
- **판본을 확인하면 보류합니다.** 아홉 쌍 중 일곱 쌍은 다시 쓸 수 있습니다. `proof`의 0점은 본문이 달라 보류하고 수령 장소만 설명하던 `hold-v1`의 0점도 새 ID `hold-v2`에 옮기지 않습니다. A는 0~2개, B는 1개라서 아직 하락할 수 있습니다.
- **두 구절을 확인하면 하락이 드러납니다.** 새 안내는 필요한 서류와 5일의 수령 기한을 각각 명시합니다. 둘 다 2등급입니다. B에서 두 구절은 3위로 내려갑니다. 연장 횟수 질문 하나를 새로 맞혀도 A의 2개에서 B의 1개로 줄어듭니다.
- **현재 입력도 확인합니다.** 같은 순위를 두 번 주면 동률로 통과합니다. 두 순위에서 같은 ID가 서로 다른 본문을 가리키면 오류 2로 끝납니다. 그때는 판정을 추가하기 전에 비교할 두 순위의 자료부터 맞추세요.

`--init-example trial`은 새 폴더에 가상 입력을 복사합니다. 위 파일 실습에서 `review.jsonl`에는 미판정 두 건이 남고, `--budget 1` 때문에 이번 요청 순번은 한 건에만 붙습니다. 새 판정을 남길 때는 이번에 실제로 읽은 구절을 모두 포함한 입력을 쓰세요. 원래 판정할 때 본 자료가 없으면 `--legacy-qrels`로 겹치는 키만 확인할 수 있습니다.
