# How far down would a reranker have to look?

[Run the example](../examples/diagnose/README.md) · [Implementation](../groundtruth/diagnosis.py) · [Enumeration tests](../tests/test_diagnosis.py) · [한국어 실습](../examples/diagnose/README.md#한국어-실습)

Take an accepted baseline A and a candidate ranking B for the same queries. For one query let A be `[guide]` and B be `[ad, new, guide]`. The guide is relevant, the ad is irrelevant and the new page has no grade. Only the first result is shown.

| Allowed window | Best choice | If the new page is irrelevant | If the new page is relevant |
| ---: | --- | --- | --- |
| 1 | ad | loss | loss |
| 2 | new | loss | tie |
| 3 | guide | tie | tie |

The current verdict is FAIL. At depth 2 an order **can** tie given a favorable grade. At depth 3 a **single fixed order** ties regardless of that grade. Even a perfect estimate of these two depths cannot predict what your reranker will actually return.

## Specify the question

For each query, a hit means at least one passage in the first `k` has grade at least `min_rel`. Unknown grades may fall on either side of the threshold. The same query and passage ID share one grade across rankings. Other pairs vary independently. This model assumes the query, passage and grading rule behind each ID are stable.

Use the same integer window `d >= k` for all queries. For each query independently you may permute B's first `d` items, or its full list if shorter. Positions past `d` must stay fixed. Keep A fixed. Score only the first `k` on both sides. Ties pass.

A completed set of grades passes if the total hit count in B is at least that of A **and** no protected query loses its hit. For a query let Δ be its B hit indicator minus its A hit indicator.

- `possible_depth` is the smallest d admitting an order and a completion that pass together.
- `guaranteed_depth` is the smallest d admitting an order that passes for **every** completion. Choose the order before filling in the missing grades.
- `null` means even the full exported pool cannot meet that condition. It says nothing about passages outside this export.

The smallest reportable window is k, even for empty or short lists. A depth of k means the current top-k set already suffices for that condition. A REVIEW therefore has possible depth k and no guarantee at k. A FAIL has neither at k.

## Why scanning each list once works

Let U contain all unknown passage IDs in A's top k for one query. Imagine starting with an empty B and growing its prefix one rank at a time. Each endpoint of the best attainable Δ can increase at most once, by exactly one. For the favorable endpoint maximize Δ over orders and completions. For the guaranteed endpoint maximize the worst Δ over fixed orders.

| A in the first k | Favorable start | First increase | Guaranteed start | First increase |
| --- | ---: | --- | ---: | --- |
| Known hit | −1 | Known hit or any unknown | −1 | Known hit |
| No known hit, U nonempty | 0 | Known hit or unknown outside U | −1 | Known hit or all of U available |
| All known misses or empty | 0 | Known hit or any unknown | 0 | Known hit |

**Shared unknowns matter.** If A has no known hit, a favorable gain requires B to succeed while A fails. Assign all of U negative grades. A shared unknown cannot give B that gain. An unknown outside U can.

**A guarantee can exist without a known answer.** Suppose A can succeed only via U. If all of U appear in B's prefix, move them into B's first k slots. They fit because U came from k slots. Whenever A hits, B hits too. If even one is missing and B has no known hit, making only that missing passage relevant produces a loss. When A already has a known hit, only a known B hit guarantees a tie.

For either endpoint, count the queries that start at −1. Call this count N. At least N increases are needed for a nonnegative sum. They can come from any queries, including ones that already started at 0. Also require the increase on **every protected query that starts at −1**. The answer is the maximum of k, the Nth earliest increase if N is positive, and all mandatory increases. If a required increase does not exist, return `null`. This works because each query can realize its own best outcome independently. The scan takes time linear in the inspected entries after parsing. Sorting the per-query ranks takes O(Q log Q) time for Q queries.

### Two common mistakes

- With k = 1, A = `[x]` and B = `[miss, x]`, an unknown `x` gives depths 1 and 2. Moving `x` first guarantees a tie even though neither ranking has a known hit.
- With k = 1, a lost hit on one query and a new hit on another can yield PASS with one confirmed loss. Protect the first query and the same order fails. Counting missing answers alone cannot recover the minimum global window.

## Read the result

Enable `check(..., diagnose=True)` or `check --diagnose --format json`. The normal decision still describes the submitted order. The optional `diagnosis` object is version 1.

| Field | Meaning |
| --- | --- |
| `possible_depth`, `guaranteed_depth` | The two minimum windows, integers or `null` |
| `max_candidates` | Length of the longest submitted B list |
| `confirmed_losses` | Number of queries where even the largest current Δ is negative |
| `at_risk` | Additional queries where Δ could be negative or nonnegative |
| `action` | Next investigation to try, given the whole exported pool |

| Action | Condition | Next step |
| --- | --- | --- |
| `NONE` | Guaranteed depth equals k | Check individual losses hidden by gains |
| `TRY_RERANK` | A larger finite guaranteed depth | Check the permitted window and try a real reorder |
| `CHECK_LABELS` | Only the possible depth exists | Get a trustworthy grade or keep the uncertainty |
| `EXPAND_POOL` | Neither depth exists | Inspect truncation and candidate generation |

For a smaller budget use `result.diagnosis.action_at(window)` before invoking the reranker. The argument must be an integer at least k. At d = 2 the opening example returns `CHECK_LABELS` even though the full-pool action is `TRY_RERANK`. At d = 1 it returns `EXPAND_WINDOW`. This fifth value means a larger window could help but no ordering in the allowed prefix can pass. Review that limit with the project. Never expand it automatically.

The Python object exposes `result.diagnosis.queries`. Each entry targets no loss on that query alone. It reports the ID, protection, current Δ range, list length, first known hit in A's top k, first known hit and unknown anywhere in B, both local depths and the local action. Ranks are one-based. Missing ranks are `None`. Global depths allow offsets on unprotected queries. Taking the maximum of all local depths can overstate the required window.

Only `to_dict()` on the comparison or diagnosis is intended for aggregate output. Keep `queries`, `to_local_dict()` and recursive dataclass serialization private. For a local file use `--diagnose --details NEW.json` with text or JSON output. It requires a new file in a trusted directory with hard-link support. The CLI refuses Markdown, `CI` or `GITHUB_ACTIONS` environments and refuses to combine diagnosis with `check --cases` or `--requests`. Environmental checks are a precaution. Choose a private directory outside Git and any sync service.

Local file version 1 includes `scope` (`check` or `base`), the final `status`, changed rule names in `changes`, the aggregate `comparison` and private `queries`. A gate diagnoses the proposed candidate under the original rules. If those queries cannot be compared in ordinary gate mode, the comparison is `null` and the query list is empty. Always follow the gate's final status.

## Check an actual order

`verify_rerank(A, B, C, grades, k=2, window=3)` checks A against B and A against C under identical rules. It accepts mappings and files like `check`. A valid C contains exactly the original IDs per query and preserves the suffix past the window. Version 1 output includes `before`, `after`, `window`, `window_action`, `changed_queries`, `last_changed_rank` (zero if unchanged) and `status`. The verdict comes from the actual C. A no-op can pass when B already passed.

`window_action` describes C under the agreed window. It equals `after.diagnosis.action_at(window)`. A valid permutation preserves which orders are reachable in that window. If C already passes the ranking check the action is `NONE`. The PR gate reports this value under `rerank.window_action` for the original rules only. Always follow the final gate status even if this action is `NONE`.

`verify-rerank` returns PASS (0), FAIL (1), ERROR (2) or REVIEW (3). In Python catch `RerankError` and inspect `reason`. `INVALID_INPUT` and `INVALID_WINDOW` indicate invalid comparisons. `POOL_CHANGED` and `OUTSIDE_WINDOW` reject invalid repairs. The [PR gate](../examples/diagnose/README.md#check-a-pull-request) additionally checks the proposed rules and can require review.

A feasible solution may involve a different permutation on every query. No model, latency constraint, score consistency, or probability of finding that solution is assumed. The result concerns retrieval success on this sample. It cannot measure answer quality, model generalization or annotation accuracy.
