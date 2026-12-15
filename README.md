# GroundTruth Lab

**Does your RAG fix pass because the answer is always third?**

Test a Python reranker against the grades you already have. Change the candidate order or rename opaque IDs, then turn a failure into a local regression test. Python 3.9+ · no runtime dependencies, API key or model required.

[Try the repair](examples/stress/README.md) · [한국어 실습](examples/stress/README.md#한국어-실습) · [Use your data](examples/stress/README.md#bring-your-own-reranker) · [Codex & Claude Code](examples/stress/README.md#give-a-coding-agent-the-test) · [PR runs](https://github.com/alsrjs951/groundtruth-check/pull/23#issuecomment-7746799135) · [MIT](LICENSE)

```sh
uvx --no-index --from https://github.com/alsrjs951/groundtruth-check/releases/download/v0.12.0/groundtruth_lab-0.12.0-py3-none-any.whl groundtruth-lab stress --demo
```

All three functions pass the **same** fictional library test. Only one passes every order of the three candidates for all three questions.

| Reranker | Original | Failed orders | Rename IDs once |
| --- | --- | ---: | --- |
| Move the last result first | PASS | **88 / 216** | PASS |
| Promote a memorized ID | PASS | **24 / 216** | **FAIL** |
| Match query terms in the title | PASS | **0 / 216** | PASS |

The demo exits 0 and writes nothing. The table measures this example only. A missing grade stays unknown. A protected question can fail even when the total improves.

## Give a coding agent a failing search test

Without [uv](https://docs.astral.sh/uv/guides/tools/), run from a checkout. The second command block creates a fictional project. **The first test should fail.**

```sh
git clone --depth 1 https://github.com/alsrjs951/groundtruth-check.git
cd groundtruth-check
python3 -B -m groundtruth stress --demo
```

```sh
python3 -B -m groundtruth stress --init-example stress-trial
python3 -B -m unittest discover -s stress-trial
```

> Fix only `stress-trial/ranker.py`. Use the passage content. Keep all candidates, cases, grades, tests and cutoffs fixed. Rerun the test, check every order in this small example, and report the original and changed-input results separately.

[See the one-line fix](examples/stress/README.md#repair-the-function) · [Save a private failing test](examples/stress/README.md#keep-one-counterexample) · [Optional agent skill](skills/check-retrieval/SKILL.md)

## Test your own function

After [installing the wheel](#install-and-contribute), adapt the [JSONL example](examples/stress/README.md#bring-your-own-reranker) and supply a trusted local function that returns the full ordered list of IDs.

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

The original is always checked. A loss on a changed input gives **REVIEW** by default. Choose `require` only if that change should preserve quality. Choose `off` for a signal your system needs. Check coverage before interpreting a pass. [Policies, costs and limits](examples/stress/README.md#choose-the-contract)

## Why the third result matters

Already have two ranking files? Use `groundtruth-lab demo rerank` to see whether any reorder could help. A known answer just below the cutoff, another miss and an unjudged passage call for different next steps. [Find the minimum window](examples/diagnose/README.md) · [Verify a submitted ranking](docs/reranking.md)

## Use your own rankings

A query succeeds when at least one of its first `k` passages reaches the minimum grade. Success@k is the fraction of queries that succeed. A missing grade stays unknown. A passage shared by the two rankings for one query gets one grade.

Run this in the source directory or [install the wheel](docs/usage.en.md#try-it-offline) in your project. The `uvx` command above runs in an isolated environment.

```python
from groundtruth import check, verify_rerank

baseline = {"reset": ["guide"]}
candidate = {"reset": ["ad", "new", "guide"]}
grades = {"reset": {"guide": 1, "ad": 0}}  # "new" is unjudged

r = check(baseline, candidate, grades, k=1, diagnose=True)
assert r.status == "FAIL"
assert r.diagnosis.possible_depth == 2
assert r.diagnosis.guaranteed_depth == 3
assert r.diagnosis.action_at(1) == "EXPAND_WINDOW"
assert r.diagnosis.action_at(2) == "CHECK_LABELS"
assert r.diagnosis.action_at(3) == "TRY_RERANK"

# Supply the actual output of your reranker, including the full tail.
updated = {"reset": ["guide", "ad", "new"]}
assert verify_rerank(baseline, candidate, updated, grades, k=1, window=3).status == "PASS"
```

Two candidates could be enough if `new` is relevant. Three admit a fixed ordering that works either way. A particular reranker may never find it. The check uses your submitted order and keeps `k` fixed.

By default, a gain on one query can offset a loss on another. Set `protected_queries=["reset"]` for questions that must keep their hit. Results apply to this sample and depend on stable IDs and correct labels.

[Use JSONL or TREC files](examples/diagnose/README.md#use-your-own-data) · [How the bounds work](docs/reranking.md) · [Exhaustive tests](tests/test_diagnosis.py) · [English guide](docs/usage.en.md) · [한국어 안내](docs/usage.md)

## Check a pull request

For trusted Python in a personal project, [run the opt-in example](examples/stress/README.md#check-a-reviewed-pull-request) after reviewing the exact revision. Use a data-only comparison for outside contributions.

The [read-only workflow](examples/diagnose/pull-request.yml) checks whether a PR reranks the original pool within an agreed window. It rejects a changed fourth candidate even when the first two now answer the question. A separate [file-only gate](examples/gate/README.md) allows a new candidate pool.

| Your question | Start here |
| --- | --- |
| Could a PR pass by changing the evaluation? | [Compare against the base rules](examples/gate/README.md) |
| Are the exported results stale? | [Replay SQLite search](examples/sqlite/README.md) |
| Did a passage change under the same ID? | [Audit grades and resume a local review](examples/audit/README.md) |
| What do I do with raw RAG results? | [Convert a retrieval trace](examples/rag/README.md) |
| Can a wrong grade hide a loss? | [Test judgment sensitivity](examples/audit/README.md#correct-a-grade-in-five-minutes) |
| Is one ranking strictly better? | [Compare the same sample](docs/usage.en.md#compare-your-own-runs) |

For a score under a particular evaluation policy, see [ir_measures](https://ir-measur.es/en/latest/measures.html#success) or [trec_eval](https://github.com/usnistgov/trec_eval). Evaluate the faithfulness of a generated answer [separately](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/).

<details>
<summary>More worked examples, from a stale export to a local review</summary>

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

</details>

## Install and contribute

For a separate project, use a fresh virtual environment. The [release](https://github.com/alsrjs951/groundtruth-check/releases/tag/v0.12.0) includes the wheel, source archive and checksums.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --no-deps https://github.com/alsrjs951/groundtruth-check/releases/download/v0.12.0/groundtruth_lab-0.12.0-py3-none-any.whl
groundtruth-lab check --demo --format markdown
```

The Python package is `groundtruth` and the command is `groundtruth-lab`. See the [English guide](docs/usage.en.md) or [한국어 안내](docs/usage.md) for offline installation. Default terminal summaries and HTML reports are in Korean. The Markdown check is in English.

Maintained by [@alsrjs951](https://github.com/alsrjs951). Run `python3 -B -m unittest discover -s tests` from the source directory. Use [GitHub Issues](https://github.com/alsrjs951/groundtruth-check/issues) with a [small fictional example](CONTRIBUTING.md). Keep real queries, judgments and review histories local. See the [changelog](CHANGELOG.md) and [MIT license](LICENSE).
