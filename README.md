# GroundTruth Lab

**Did fewer queries return a relevant result after your change?** GroundTruth Lab compares two search rankings on the same queries. Unjudged passages stay unknown. When the outcome depends on a missing judgment, the tool can suggest which passage to check next.

Use it before merging a change to a retriever, a reranker or a search index. A query succeeds when at least one passage in its top `k` meets your relevance threshold. The check runs locally on Python 3.9+ with no runtime dependencies.

[SQLite quickstart](examples/sqlite/README.md) · [한국어 실습](examples/sqlite/README.md#5분-실습) · [Guide](docs/usage.en.md) · [한국어 안내](docs/usage.md) · [PR check](examples/gate/README.md) · [Releases](https://github.com/alsrjs951/groundtruth-check/releases) · [MIT](LICENSE)

After downloading the source, you can run the examples offline without installing anything. No model or API key is required.

```sh
git clone https://github.com/alsrjs951/groundtruth-check.git
cd groundtruth-check
```

## Did the search change while the results file stayed the same?

Run a real SQLite FTS5 search over six fictional help articles. With the wheel installed, use `groundtruth-lab demo sqlite`. From the clone, run the following command.

```sh
python3 -B -m groundtruth demo sqlite
```

**Expected FAIL (exit 1)** · Title search finds 2 of 3 answers. Body search finds 1 of 3 and loses the protected answer about sync intervals. No setup or network call is needed on Python builds with FTS5.

In a PR, `gate --replay sqlite` rebuilds both rankings first. An old file can pass a file-only check. If the ordered IDs differ, replay stops with ERROR (2) and asks you to regenerate. [Try the repair](examples/sqlite/README.md#five-minute-exercise) · [Use your own data](examples/sqlite/README.md#your-own-search) · [Copy the workflow](examples/sqlite/pull-request.yml) · [See the live PR](https://github.com/alsrjs951/groundtruth-check/pull/17#issuecomment-7741026785)

## Would the pull request pass under the original rules?

A search update loses the pickup deadline. Changing the protected list makes the new test pass. Try the **same candidate** under both sets of rules in a fresh directory.

```sh
python3 -B -m groundtruth gate --init-example trial
cp trial/replacement.jsonl trial/proposal/critical.jsonl
python3 -B -m groundtruth gate --base trial/base --proposal trial/proposal --format markdown
```

Expect **Base FAIL · Proposed PASS · Final FAIL** (exit 1). Both totals are 2 of 3. Restore the original protection and recover the missing answer to reach 3 of 3. Changing even a legitimate grade requires separate review.

[Try the repair](examples/gate/README.md#five-minute-exercise) · [Bring RAG rankings](examples/gate/README.md#use-your-rag-results) · [Copy a workflow](examples/gate/pull-request.yml) · [See seven real PR runs on fictional inputs](https://github.com/alsrjs951/groundtruth-check/pull/14#issuecomment-7737396623)

## Catch a lost answer even when the total passes

A library reranker finds the renewal limit and loses the pickup deadline. Two out of three questions still succeed. To keep the deadline searchable, list its ID in [critical.jsonl](examples/audit/critical.jsonl) before evaluating the change. Run these three commands separately from the source root.

```sh
python3 -B -m groundtruth audit --demo reranked --format markdown
python3 -B -m groundtruth audit --demo reranked --protect-queries examples/audit/critical.jsonl --format markdown
python3 -B -m groundtruth audit --demo fixed --protect-queries examples/audit/critical.jsonl --format markdown
```

| Ranking | Total hits | Pickup deadline | Result |
| --- | --- | --- | --- |
| Reranked, default check | 2 → 2 | Lost, outside the check | PASS (0) |
| Same ranking, deadline protected | 2 → 2 | Lost | FAIL (1) |
| Fixed, deadline protected | 2 → 3 | Kept | PASS (0) |

If the grades cannot settle a protected loss, the result stays REVIEW (3) unless another failure is certain. A query that fails in both runs has lost nothing. Use `--protect-queries` with `check` for ranked IDs or `audit` for versioned text.

[Five-minute walkthrough](examples/audit/README.md#protect-the-pickup-deadline-in-five-minutes) · [한국어 5분 실습](examples/audit/README.md#5분-실습으로-수령-기한-지키기) · [Python API](docs/usage.en.md#protect-critical-queries) · [Protect a RAG query](examples/rag/README.md#protect-a-rag-query) · [PR workflow](examples/rag/retrieval.yml)

## Review once, check the next ranking

In the [five-minute library example](examples/audit/README.md#reuse-a-review-in-five-minutes), you grade two passages. The first candidate loses an answer. A second candidate brings it back. All nine verified grades still apply, so the next comparison passes without asking again.

| What changed? | What to do |
| --- | --- |
| Paused partway through | Resume the same inputs with `--session DIR --interactive`. |
| Finished or paused a review | Save the accepted grades locally with `--session DIR --save-snapshot NEW_FILE`. |
| New search results | Supply the new inputs and `--history NEW_FILE`. Open a new session for any missing evidence. |

A matching grade can still be wrong. Check sensitive results before carrying them forward. Keep snapshots out of Git and CI.

[한국어 5분 실습](examples/audit/README.md#다음-검색-변경에-판정-쓰기) · [Try your RAG results](examples/rag/README.md#review-only-the-new-passage) · [내 검색 결과로 연습하기](examples/rag/README.md#새-구절만-검수하기)

## Could one wrong grade change the decision?

In the library example, enter a mistaken `0` for a passage that answers the question. The change passes. You can now check the grade again without editing a file. On macOS or Linux, use a new private folder and run these commands **one at a time**.

```sh
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive --sensitivity
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive --recheck --budget 1
python3 -B -m groundtruth audit --demo --session "$HOME/library-fix" --interactive --sensitivity
```

| Step | What to enter | What changes |
| --- | --- | --- |
| 1. Make the mistake | `0` | PASS. Four grades could reopen the decision. |
| 2. Read the card requirements again | `2`, then `y` to replace | REVIEW. The original grade is preserved in the session. |
| 3. Check the pickup deadline | `2` | FAIL. Two successful queries fall to one. |

For a read-only example on any platform, run `python3 -B -m groundtruth audit --demo reviewed --sensitivity --format markdown` (expected exit 1). Six of nine grades could individually turn the loss into a pass. This tells you which grades matter, even when all nine are correct.

[Five-minute correction](examples/audit/README.md#correct-a-grade-in-five-minutes) · [Bring your RAG results](examples/rag/README.md) · [Copy a PR check](examples/rag/README.md#copy-a-pr-check) · [5분 재검수 실습](examples/audit/README.md#5분-재검수-실습) · [내 RAG에 적용](examples/rag/README.md#내-rag-검색-결과로-실습하기)

## Did a passage change under the same ID?

A library replaced its opening hours with instructions for getting a card. Keeping the old grade of 0 makes a losing search change pass. Try this from the source directory. The command intentionally exits 3.

```sh
python3 -B -m groundtruth audit --demo --format markdown
```

Seven grades still apply. One text changed and one passage has a new ID. Run `python3 -B -m groundtruth audit --demo reviewed --format markdown` to see the loss after both are checked. The baseline answers two questions and the new ranking answers one.

[Reproduce the false pass](examples/audit/README.md) · [Verify your own grades](docs/usage.en.md#verify-old-grades-before-reuse) · [한국어 실습](examples/audit/README.md#예전-판정을-다시-써도-될까요)

### Finish the review in your terminal

On macOS or Linux, run this from a private terminal with a new session directory. Enter `2` for the card documents and `2` for the five-day pickup window. Each answer is saved. The result goes from **REVIEW → REVIEW → FAIL**. To pause, enter `?` or `q` and repeat the command later.

```sh
python3 -B -m groundtruth audit --demo --interactive --session "$HOME/library-demo"
```

[Five-minute review](examples/audit/README.md#five-minute-review) · [Use your RAG results](docs/usage.en.md#finish-a-review-locally) · [5분 검수 실습](examples/audit/README.md#5분-검수-실습) · [내 검색 결과에 적용](docs/usage.md#로컬에서-검수-마치기)

## Try a change with stable passage IDs

```sh
python3 -B -m groundtruth check --demo --format markdown
```

**PASS · Success@1** &nbsp; The title search found the answer for 2 of 3 queries. Treating “remove” as “delete” helps the search find **Delete workspace** instead of **Remove member**. The new search gets 3 of 3.

Try another change by giving `--demo` a name. The [six articles and labels](examples/regression/manual.json) are fictional. The search code sees the articles and queries only.

| Change | Possible change in hits | Decision | Exit |
| --- | ---: | --- | ---: |
| `improved` · add the synonym | +1 | PASS | 0 |
| `regressed` · search only the body | −2 to −1 | FAIL | 1 |
| `pending` · drop the word “restore” | −1 to 0 | REVIEW | 3 |
| `reviewed` · same ranking, one more judgment | 0 | PASS | 0 |

By default, a tie passes. Invalid input exits with 2. REVIEW stays unresolved even if your review budget runs out. Only PASS exits zero. The [example workflow](.github/workflows/retrieval.yml) checks that a deliberately unresolved fixture returns 3 and that the normal comparison passes.

## Why a missing judgment matters

In this example, removing “restore” moves a different article to the top for “restore snapshot”. Scoring every unseen article as irrelevant would count a loss. The new article actually explains how to recover the snapshot.

Run the commands separately. The first exits with 3 to ask for review. The second uses one additional fictional judgment on the same rankings.

```sh
python3 -B -m groundtruth check --demo pending --format markdown
python3 -B -m groundtruth check --demo reviewed --format markdown
```

The possible change goes from `[−1, 0]` to `[0, 0]`. The [walkthrough](docs/usage.en.md#resolve-review-with-one-judgment) shows how to request one query and passage ID and rerun the check. A different answer could establish a loss.

**Can missing judgments hide a regression?** In the [library reranking exercise](examples/rerank/README.md), assigning zeros to two unseen passages makes a losing change pass. Compare the same rankings with three judgment files and check what happens when a passage changes its ID or keeps an old one. [한국어 실습](examples/rerank/README.md#도서관-검색-재정렬-실습)

## Use your own rankings

If passage identities and labels are already verified, provide a baseline, candidate and judgments in [TREC or JSONL format](docs/usage.en.md), or use Python mappings.

```python
from groundtruth import check

a = {"reset": ["old"]}
b = {"reset": ["new"]}
labels = {"reset": {"old": 1}}
result = check(a, b, labels, k=1, budget=1)
assert result.status == "REVIEW" and result.delta_hits == (-1, 0)
assert result.next_reviews[0].sid == "new"

# In this fictional example the new passage answers the question.
labels["reset"]["new"] = 1
assert check(a, b, labels, k=1).status == "PASS"
```

Unjudged passages keep their positions. A shared passage for the same query receives one judgment across both rankings. The bounds cover all ways of filling the missing judgments on this sample.

## Check a pull request

For a comparison across commits, use the [reusable check](examples/gate/README.md#set-up-a-pull-request). For a single set of rules, save the old and new rankings for the same questions, then supply a partial judgment file. This example uses the [installed command](#install-and-contribute) and JSONL files you provide. Set `k` and the positive grade threshold to match your task.

```sh
groundtruth-lab check --baseline before.jsonl --candidate after.jsonl \
  --qrels judgments.jsonl --k 5 --min-rel 2 --sensitivity --format markdown
```

The check passes if every way to fill the missing judgments preserves or increases the total hit count. It fails if every completion reduces it. Otherwise, it returns REVIEW. The [test suite](tests/test_regression.py) fills in every possible answer on small examples and checks both ends of the reported range.

In [GitHub Actions](.github/workflows/retrieval.yml), the example appends the aggregate Markdown to `$GITHUB_STEP_SUMMARY`. Use only non-sensitive fixtures in pull requests. To get review IDs, run locally with `--budget 1 --requests private.jsonl --format json` in place of `--format markdown`.

## Choose the question

- **Do the rankings match the declared SQLite searches?** Add [`--replay sqlite`](examples/sqlite/README.md) to `gate`. Use a trusted local export for other retrievers.
- **Did the PR also change the evaluation?** Use `gate` to compare the candidate under the base and proposed rules.
- **Can I reuse these labels?** Record the context with `snapshot` when grading. Run `audit` with both current contexts before accepting a change. Keep real snapshots private.
- **Could the hit count drop?** Run `check` for a non-decrease test. Ask for review IDs locally with `--requests`.
- **Who won?** Use `compare` for a strict lead or a tie, and `--goal scores` for exact sample scores.
- **What are the scores under my usual evaluation policy?** Use [ir_measures](https://ir-measur.es/en/latest/measures.html#success) or [trec_eval](https://github.com/usnistgov/trec_eval). Compare the same query set, tie order and grade threshold.
- **Is a generated answer faithful to its context?** That needs a separate evaluation, such as [Ragas faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/).

Keep the queries, passage boundaries, document versions and labeling policy fixed. A pass can hide losses on unprotected queries. These bounds cannot account for incorrect labels or predict behavior on unseen traffic. See the [guide](docs/usage.en.md) for review budgets, input formats and limitations.

## Install and contribute

For a separate project, use a fresh virtual environment. The [release](https://github.com/alsrjs951/groundtruth-check/releases/tag/v0.10.0) includes the wheel, source archive and checksums.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --no-deps https://github.com/alsrjs951/groundtruth-check/releases/download/v0.10.0/groundtruth_lab-0.10.0-py3-none-any.whl
groundtruth-lab check --demo --format markdown
```

The Python package is `groundtruth` and the command is `groundtruth-lab`. See the [English guide](docs/usage.en.md) or [한국어 안내](docs/usage.md) for offline installation. Default terminal summaries and HTML reports are in Korean. The Markdown check is in English.

Maintained by [@alsrjs951](https://github.com/alsrjs951). Run `python3 -B -m unittest discover -s tests` from the source directory. Use [GitHub Issues](https://github.com/alsrjs951/groundtruth-check/issues) with a [small fictional example](CONTRIBUTING.md). Keep real queries, judgments and review histories local. See the [changelog](CHANGELOG.md) and [MIT license](LICENSE).
