# GroundTruth Lab 0.12.0

**Did the new search return an answer for fewer queries?** Check two rankings on the same queries, even if some passages still need judgments. Python 3.9 or newer is the only runtime requirement.

[Check a PR against the base](#check-the-original-rules) · [Check whether old grades still apply](#verify-old-grades-before-reuse) · [Reuse a review](#save-grades-for-the-next-change) · [Install offline](#try-it-offline)

## Test a reranker after it passes the first example

Run `groundtruth-lab stress --demo`. The fictional library shows a fix that passes on the original order and fails on 88 of 216 possible orders. [Create a failing test and repair it](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/stress/README.md) or [adapt your own reranker](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/stress/README.md#bring-your-own-reranker).

Use `stress_test(reranker, cases, k=2, window=3, min_rel=2)` with your settings. Keep the original verdict separate from order and ID warnings. Each change defaults to `observe`. Switch to `require` for an agreed requirement or `off` if a signal is meaningful. The default 20 trials include the original. Check coverage. Use only trusted functions. A failure saved with `--save-failure` contains sensitive cases, grades and IDs. Keep it outside Git and rerun the full check after repairing one failure.

## Find the minimum reranking window

Run `groundtruth-lab demo rerank` or `python3 -B -m groundtruth demo rerank` from a checkout. The same two misses need different fixes depending on the third result. [Fix a failing search test](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/diagnose/README.md#repair-a-failing-test) and [connect your own retriever](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/diagnose/README.md#use-your-own-data).

Use `check --diagnose` or `check(..., diagnose=True)` to compute the smallest candidate prefix that could pass at fixed k. `possible_depth` allows favorable missing grades. `guaranteed_depth` requires a single order that passes for all missing grades. A missing depth means the submitted pool cannot meet that condition. The current verdict stays intact. [How the bounds work](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/docs/reranking.md)

Test the actual order using `verify-rerank` or `verify_rerank(a, b, c, grades, k=2, window=3)`. Pass the accepted baseline, original candidate list and complete new list. For a PR use `gate --rerank-window 3` or `check_gate(base, proposal, rerank_window=3)`. This mode reads the original `candidate.jsonl` from the base, rejects replacements and movement after rank three, and includes aggregate diagnosis. Use SQLite replay separately. Keep `--details NEW.json` and per-query Python objects private.

## Replay a SQLite search

With Python 3.9+ and SQLite FTS5, try `groundtruth-lab demo sqlite` or run `python3 -B -m groundtruth demo sqlite` from the source. The fictional switch from title to body search returns FAIL (1) with 2 → 1 successful queries. [Repair it, bring your own data and set up a PR](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/sqlite/README.md).

Use `groundtruth-lab retrieve sqlite --input proposal --out fresh.jsonl` to generate a new local ranking. Add `--replay sqlite` to `gate` or call `check_gate("base", "proposal", replay="sqlite")` to compare submitted rankings with both searches. Missing FTS5, invalid files or mismatched rankings stop the check with ERROR (2) or `GateError`. Only a successful replay includes `"replay": "sqlite"` in the result, even when the retrieval verdict is FAIL or REVIEW.

## Three-minute walkthrough

From the source directory that contains `pyproject.toml`, run this command.

```sh
python3 -B -m groundtruth check --demo --format markdown
```

With an installed copy, use `groundtruth-lab check --demo --format markdown`. For offline installation, follow the [wheel instructions](#try-it-offline).

**PASS · Success@1**. The old title search answers two of three questions. For “remove workspace” it picks **Remove member**. Replacing “remove” with “delete” finds **Delete workspace** and brings the total to three. Try the following names after `--demo`.

| Name | Candidate change | Hits out of 3 | B minus A | Decision and exit |
| --- | --- | ---: | ---: | --- |
| `improved` | Use the synonym | 3 | +1 | PASS 0 |
| `regressed` | Search only the body | 0 to 1 | −2 to −1 | FAIL 1 |
| `pending` | Drop “restore” | 1 to 2 | −1 to 0 | REVIEW 3 |
| `reviewed` | Same ranking, one more judgment | 2 | 0 | PASS 0 |

Invalid input exits with 2. By default a tie passes. A drop under every possible completion fails. If both a drop and a tie or gain remain possible, the decision is REVIEW. An aggregate pass can hide losses on individual queries. [Protect critical queries](#protect-critical-queries) to check them in the same run.

### Resolve REVIEW with one judgment

Run each line separately in a new directory after installation. From a source checkout, substitute `python3 -B -m groundtruth` for `groundtruth-lab`. The second command deliberately exits with 3.

```sh
groundtruth-lab check --init-example trial
groundtruth-lab check --baseline trial/baseline.jsonl --candidate trial/pending.jsonl --qrels trial/known.jsonl --k 1 --budget 1 --requests private.jsonl --format json
groundtruth-lab check --baseline trial/baseline.jsonl --candidate trial/pending.jsonl --qrels trial/reviewed.jsonl --k 1 --format json
```

1. The second command reports `delta_hits` of `[-1, 0]`. Its new local file contains `{"qid":"recover","sid":"d1"}`. Keep even these IDs private.
2. For “restore snapshot”, the first article tells you to open History, select the saved version and click Restore. The article answers the question. We put that fictional judgment of 1 in `reviewed.jsonl`. The third command returns PASS with `[0, 0]` on exactly the same rankings.
3. Substitute your own runs, keep a copy of the original judgments and add only labels you have verified. Check the query IDs against your intended list too. The tool detects a query omitted from both runs only when you list it in `--protect-queries`. Leave the decision open if you cannot verify the next passage.

### Plan a small review

- `--budget 1` caps requests or answers in this invocation. Zero only computes the current status. The smallest possible number of additional judgments under favorable labels and ordering is `review_lower_bound`. A real review can require more. Exhausting a budget never turns REVIEW into PASS.
- `--requests` writes a list with at most one pair per query to a new file. Use a fresh path for each batch. The default `round` starts with less reviewed questions. `--strategy short` starts with fewer remaining passages. Neither order always finishes earlier.
- With texts and complete binary judgments for A, try `groundtruth-lab check --cases notes/cases.jsonl --answers review-log.jsonl --interactive --budget 1` after the `--init-example notes` step below. Only 0 and 1 are saved. Either `?` or `q` stops this check without guessing. Repeat the command to resume. Each answer triggers a fresh decision. Omit `--interactive` for read-only replay.
- `check --format json` and `check --format markdown` give aggregates. Markdown disallows interactive input and request files. In the source checkout, `.github/workflows/retrieval.yml` runs fictional examples on pull requests and pushes to the main branch. Only PASS succeeds. Keep secrets and sensitive inputs out of the job.

### Pick the right comparison

Use `check` to detect a drop. Use `compare --require-decided` to settle a ranking. A clear win for A exits with 0 under the latter. With a difference of 0 to 3, a tie and a win for B remain possible, so `check` passes and the ranking stays undecided. For scores under a chosen evaluation convention, see [ir_measures](https://ir-measur.es/en/latest/measures.html#success) or [trec_eval](https://github.com/usnistgov/trec_eval). Grounding of generated answers requires [separate evaluation](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/).

GroundTruth Lab is distributed under the [MIT license](https://github.com/alsrjs951/groundtruth-check/blob/main/LICENSE). Use data you have permission to process.

## Protect critical queries

Choose a few queries whose previous success must survive the change. For a library these might include the pickup deadline and the documents needed for a new card. Write one exact ID per line in `critical.jsonl` before comparing. Start with the [five-minute library example](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/audit/README.md#protect-the-pickup-deadline-in-five-minutes).

```jsonl
{"qid":"pickup"}
{"qid":"card"}
```

Add `--protect-queries critical.jsonl` to `check` or `audit`. Both still check the total number of successful queries. A protected loss means the baseline had at least one qualifying top-k result and the candidate has none. Two misses are a tie. A lower rank within the cutoff can still pass. Changes outside the list affect the total only. The option does not apply to `compare`.

| Result | What it means |
| --- | --- |
| PASS (0) | Every way of filling the missing grades preserves the total and every protected hit. |
| FAIL (1) | The total must drop or at least one protected loss is certain. |
| ERROR (2) | Invalid input. Check for missing IDs, including queries absent from both runs. |
| REVIEW (3) | Both passing and failing remain possible. The next request prioritizes a potential protected loss. |

The list must be nonempty UTF-8 JSONL with only a `qid` string in each object. No duplicate IDs, duplicate keys or blank lines. IDs must match both inputs exactly. A question omitted from both runs and the list remains invisible. Keep a trusted copy of the policy, query list and baseline. Review changes to these separately.

In JSON, `status` is the final decision. `protection.overall` describes the total and `protection.status` the selected queries. `queries`, `confirmed_losses` and `unresolved` inside `protection` count selected queries, certain losses and other queries still at risk. `delta_hits` always refers to the entire sample. `--sensitivity`, `--recheck` and the best-case review count use the combined decision. A review budget of zero still reports the status. When preserving the protected hits alone would guarantee the total, only those at risk need review.

An audit session fixes the membership of the list. Reordering is fine. Keep the option on every resume, correction and snapshot save. To change the selection, open a fresh comparison with the saved grades. A selection never changes the validity of a grade. A verified grade can still be wrong. Keep real lists, requests and snapshots private. Even a count can reveal a result for a small group.

Pass `protected_queries` as a nonempty list, tuple, set or frozenset of strings to `check`, `check_cases` or `audit`. Omit it to keep the default. In Python use `result.protection` or `audit_result.decision.protection` for the counts.

```python
from groundtruth import check

a = {"pickup": ["deadline"], "renew": []}
b = {"pickup": [], "renew": ["limit"]}
known = {"pickup": {"deadline": 2}, "renew": {"limit": 2}}
result = check(a, b, known, k=1, min_rel=2, protected_queries=["pickup"])
assert result.protection.overall == "PASS"
assert result.status == "FAIL" and result.protection.confirmed_losses == 1
```

## Check the original rules

[Try the library PR](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/gate/README.md#five-minute-exercise) or [adapt paired RAG results](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/gate/README.md#use-your-rag-results). With the wheel installed, run `groundtruth-lab gate --init-example trial` in a new workspace. Then run `groundtruth-lab gate --base trial/base --proposal trial/proposal --format json`. The initial loss exits 1. Read the same files in Python.

```python
from groundtruth import check_gate

result = check_gate("trial/base", "trial/proposal")
print(result.status, result.changes, result.exit_code)
print(result.to_dict()["base"]["status"], result.proposed.status)
```

Both columns use the proposal's candidate. The base column uses the original baseline, grades, protected queries, k and minimum grade. If the question sets differ, `result.base` is `None` and the summary shows `NOT_COMPARABLE`. Invalid inputs raise `GateError`. Changed rules require review even if both columns pass. A confirmed base loss takes precedence. For single-folder comparisons, `check` and `audit` still work independently.

Use the [caller example](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/gate/pull-request.yml) only with approved fictional fixtures. Adopt genuine corrections separately and rerun. Keep real inputs and all review histories local.

## Try it offline

Use Python 3.9 or later. Download `groundtruth_lab-0.12.0-py3-none-any.whl` and `SHA256SUMS` from the [GitHub release](https://github.com/alsrjs951/groundtruth-check/releases/tag/v0.12.0) into an empty directory. After downloading, you can install and run the examples offline. The HTML and default terminal summaries are in Korean. The Markdown check is in English. Use `--format json` for English field names and machine-readable results.

On macOS, run these commands in the download directory. On Linux, replace `shasum -a 256 -c -` with `sha256sum -c -`. Stop if the checksum fails.

```sh
grep -F '  groundtruth_lab-0.12.0-py3-none-any.whl' SHA256SUMS | shasum -a 256 -c -
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-index --no-deps ./groundtruth_lab-0.12.0-py3-none-any.whl
groundtruth-lab --version
groundtruth-lab compare --demo --format json --report first-comparison.html
groundtruth-lab compare --demo --goal scores --format json
```

If you have the source archive, make the virtual environment and run `python -m pip install .` from the directory containing `pyproject.toml`. The build may need network access. Run the installed command from a new working directory.

A succeeds on one of four questions. B succeeds on two or three. **B wins on this sample even if the remaining question fails.** The default goal, `rank`, stops here. Set `--goal scores` to request the one judgment that would settle the scores. The next pair is question `room` and passage `c4`. A single incorrect judgment could change the conclusion.

## Verify old grades before reuse

When documents can change, use `snapshot` at judgment time and `audit` on the next comparison. `check` and `compare` still accept rank-only data and assume you checked the correspondence yourself. A new ranking by itself does not invalidate a judgment.

```sh
groundtruth-lab audit --demo --format markdown
groundtruth-lab audit --demo reviewed --format markdown
```

The first example keeps 7 of 9 grades and exits 3. After two fictional passages are judged, the second exits 1 with a confirmed loss. Run the commands separately. See [the library walkthrough](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/audit/README.md) or copy the files with `groundtruth-lab audit --init-example trial`. From a source checkout you can replace `groundtruth-lab` with `python3 -B -m groundtruth`.

### Record the original context

Use UTF-8 JSONL. Each line contains one question with exactly these fields. Supply the passages in retrieval order for current runs. When recording a snapshot, include the union of all passages you graded, even those present on only one side.

```json
{"qid":"card","question":"What proof do I need?","query":"library card proof","passages":[{"sid":"proof","boundary":"handbook/card#paragraph-1","text":"Bring photo ID."}]}
```

- `question` is the original question. `query` is the exact evaluation query shared by the two runs. If there is no rewrite, repeat the question. A changed query between A and B needs a separate evaluation.
- `boundary` is a stable, nonblank source and span marker such as a document key with a page and paragraph, independent of rank. Include any source version or segmentation detail that affects interpretation. Use the exact passage shown to the judge. The tool cannot detect an omitted change in context.
- IDs are printable strings without outer whitespace. Use one row per question and no repeated passage ID in a ranking. A passage ID must represent one text and boundary everywhere in the current inputs. The tool checks even ranks below k. Use `[]` only for a query that genuinely returned no hits.
- `--policy` identifies the grading rubric. Change it if the meaning of the grades changes. `--min-rel` is a separate threshold applied to those grades. Use nonnegative integer grades in qrels or `.jsonl`. Zero counts as judged. A missing grade or −1 stays unknown.

After copying `trial`, run the following lines. Use fresh output paths each time.

```sh
groundtruth-lab snapshot --context trial/past.jsonl --qrels trial/past-grades.jsonl \
  --policy direct-v1 --out trial/history.json
groundtruth-lab audit --baseline trial/before.jsonl --candidate trial/after.jsonl \
  --history trial/history.json --policy direct-v1 --k 2 --min-rel 2 \
  --budget 1 --export trial/local --format json
```

Only use evidence that existed at grading time. If the original context is missing, replace `--history trial/history.json` with `--legacy-qrels trial/past-grades.jsonl` to measure overlap. Every matching grade stays `unverified`. Omitting both options starts with no grades. Do not attach old labels to new text to manufacture a snapshot.

### Finish a review locally

Use a private terminal on macOS or Linux. Try the [five-minute walkthrough](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/audit/README.md#five-minute-review) first. To use your own RAG results, export one row per question in the format above, in retrieval order before and after your change. Include the text seen by the judge. Keep the same question set, corpus revision and passage boundaries. Use the original snapshot only if you have it. Otherwise omit `--history`.

Starting with the files from the previous example, run this in a terminal. Choose a new directory outside your checkout for each comparison. Its parent must already exist.

```sh
groundtruth-lab audit --baseline trial/before.jsonl --candidate trial/after.jsonl \
  --history trial/history.json --policy direct-v1 --k 2 --min-rel 2 \
  --interactive --session "$HOME/library-review" --budget 1
```

- Press Enter after each grade. In this example use **2** for a direct answer, **1** for related but insufficient text, **0** for unrelated text. Only 2 counts here. Sessions support thresholds 1 (default) and 2. Set your rubric before starting.
- The terminal shows the current question and passage without rank or previous grade. Each grade is saved before the next prompt. The budget limits new answers per invocation. Remove it to keep going until PASS or FAIL. Either decision can leave unjudged pairs.
- `?` defers the pair and ends this run. `q`, Ctrl-C or EOF at the prompt also stops without grading it. Repeat the command to resume at the same pair. After an interruption, inspect saved progress by replacing `--interactive --budget 1` with `--format json` while retaining `--session` and the original inputs. The summary reports reused and newly saved counts. An exhausted budget leaves an undecided case at REVIEW (3).
- Keep inputs fixed during the run. Each invocation reads them once. Changing either ordered context (even below k), the prior evidence, policy, k, threshold or strategy invalidates a session. For an incorrect grade, recheck it in the same session. Leave `--export` for separate, non-session audits.
- Store the session on a trusted local filesystem. The directory uses mode 0700 and `progress.json` uses 0600. It contains fingerprints, grades and a checksum. Keep it private. There is no encryption, authentication or protection against restoring an earlier valid copy. Avoid shared terminals, scrollback capture and screen recording.

### Save grades for the next change

Use the [two-change tutorial](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/audit/README.md#reuse-a-review-in-five-minutes) or continue with the local review above. Run each command separately. Save with the same original files, policy, strategy, history and settings used to start that session.

```sh
groundtruth-lab audit --baseline trial/before.jsonl --candidate trial/after.jsonl \
  --history trial/history.json --policy direct-v1 --k 2 --min-rel 2 \
  --session "$HOME/library-review" --save-snapshot trial/latest.json
groundtruth-lab audit --baseline trial/before.jsonl --candidate trial/reranked.jsonl \
  --history trial/latest.json --policy direct-v1 --k 2 --min-rel 2 --format json
```

The first command locks the existing session and replays its decisions. It saves the adopted grades from the current top k of either run, including reused grades and confirmed corrections. A partial review is fine. Skipped, unverified and out-of-scope pairs stay out. Even PASS or FAIL may leave some pairs unknown. Keep previous snapshots separately.

- **Confirm the save.** Look for `Snapshot saved` or `session.snapshot_pairs` with `--format json`. Exit codes still describe the comparison. FAIL (1) and REVIEW (3) can both save. An interruption can also exit 3. Check for the message and the file before continuing.
- **If saving fails**, check the original inputs, permissions and session lock. Use a new filename in an existing private directory. Save locally in text or JSON mode, outside CI. Omit `--interactive`, `--recheck`, `--export` and `--budget`. Existing paths are never replaced.
- **For the next comparison**, pass the new file to `--history`. Use a fresh session directory if you need more grades. Changed evidence invalidates the affected pairs. Changing the grading policy invalidates all prior grades. An old mistake can still match. Recheck and save a new file if you correct it.
- **Keep the snapshot local.** It contains fingerprints and individual grades. The checksum detects accidental damage. It cannot authenticate a writer, detect an old valid copy or protect the data from someone who can read it.

### Recheck a grade

Use the [five-minute correction](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/audit/README.md#correct-a-grade-in-five-minutes) or [convert your own ranked chunks](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/rag/README.md). For a quick read-only example, run the following line. The example exits 1.

```sh
groundtruth-lab audit --demo reviewed --sensitivity --format markdown
```

`check` and `audit` accept `--sensitivity`. For this example, changing one of six grades out of nine could reverse FAIL to PASS. Each edit moves a known grade across the success threshold and keeps other known grades fixed. A shared passage for a question counts once. Both reused and newly saved judgments count.

| Aggregate field | Meaning |
| --- | --- |
| `reverse` | Number of individual edits that force the opposite decision |
| `reopen` | Number of individual edits that return a decision to REVIEW |
| `minimum_changes` | Fewest known edits that allow at least one completion with the opposite result. Unknown grades may take either value. |
| `pending` | During REVIEW the three fields above are null. For a settled decision, a null minimum means the opposite outcome is impossible for these rankings. |

In Python, pass `sensitivity=True` to `check`, `check_cases` or `audit`. Read `result.sensitivity` on a check or `report.decision.sensitivity` on an audit. The local `reverse` and `reopen` tuples contain query and passage IDs. Use `to_dict()` for aggregate output. Leave the option off to keep the existing report format.

- To recheck, repeat the interactive audit with the same inputs and session, adding `--recheck --budget 3`. The budget limits repeat judgments in this run. `--recheck` selects decision reversals first, then reopening cases. Within a group it uses ascending question and passage IDs. Selection ends on REVIEW or when no more eligible grades remain.
- For a disagreement, choose `y` to replace or `n` to keep the old grade. Use `?` or `q` to pause before saving the pair. A replacement recomputes the decision and queue. If REVIEW returns, remove `--recheck` and `--recheck-round` to grade missing passages.
- Use `--recheck all` to revisit all known in-scope grades, even during REVIEW. Both modes skip pairs already seen in this round. Repeating the command resumes the current round. To start another, supply the next number, for example `--recheck all --recheck-round 2`. A round starts with its first saved recheck.
- Keep the session private. It records the previous grade, new grade, choice and decisions before and after each recheck. The original snapshot stays unchanged. Version 0.12.0 can open sessions from 0.5.0 through 0.8.0 without query protection. To resume a protected 0.8.0 session, supply the same selection. Recheck events require 0.6.0 or later. Saving a session snapshot requires 0.7.0 or later.

**An influential grade can be correct.** Several errors can cancel each other out. If both searches missed an answer but were mistakenly graded as hits, a tie still passes. Correcting just B would produce a false loss. Review all known pairs when you suspect multiple errors. No procedure here measures a person's accuracy.

### Check a pull request

[Copy a complete PR workflow for rank files](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/examples/rag/README.md#copy-a-pr-check) or adapt the audit step below.

Use only approved fictional fixtures in a job with the CLI installed. Never upload a local session. This step sends counts to the job summary and allows only PASS (0). A drop (1), bad input (2) or pending review (3) blocks the step. The [example workflow](https://github.com/alsrjs951/groundtruth-check/blob/v0.12.0/.github/workflows/retrieval.yml) also tests expected nonzero results separately.

```yaml
- name: Check retrieval
  run: |
    groundtruth-lab audit --baseline fixtures/a.jsonl --candidate fixtures/b.jsonl \
      --history fixtures/history.json --policy direct-v1 --k 2 --min-rel 2 \
      --sensitivity --format markdown >> "$GITHUB_STEP_SUMMARY"
```

### Read the decision and the audit separately

`audit` checks the current question sets, questions, queries and passage identities first. A conflict or malformed file exits 2 without a decision. For each pair in the top-k union it then checks the recorded policy, original question, evaluation query, boundary and text, in that order. The first difference is reported as `policy_changed`, `question_changed`, `query_changed`, `boundary_changed` or `text_changed`. Comparisons are exact, including spaces and Unicode composition. A new or split ID stays `missing`. No similarity match is attempted.

A PASS means the total hit count cannot fall on this sample given the accepted grades. Some pairs may still be unknown. `audit.unresolved` counts all of them. `request_count` counts the next batch needed for the decision, capped by `--budget`. `audit.out_of_scope` counts prior grades outside the union. Use `--format markdown` for an aggregate CI summary. Keep `--export` for local text or JSON runs.

The new directory contains `accepted.jsonl` with verified grades and `review.jsonl` with unresolved pairs, reasons and a one-based `request` order. A null order means the pair is outside this batch. Start with the numbered items. Add real grades to a copy of the accepted file, record the corresponding current context and rerun. Keep previous records for later runs. A small k may have excluded usable judgments.

```python
from groundtruth import audit, snapshot

old = snapshot("trial/past.jsonl", "trial/past-grades.jsonl", policy="direct-v1")
report = audit("trial/before.jsonl", "trial/after.jsonl", history=old,
               policy="direct-v1", k=2, min_rel=2, budget=1)
assert report.status == "REVIEW" and report.decision.delta_hits == (-1, 1)
assert report.to_dict()["audit"]["reused"] == 7
```

The Python functions also accept iterables of context rows and nested grade mappings. `snapshot` returns bytes. Pass those bytes or a file path as `history`. `report.pairs` and `report.decision.next_reviews` contain local IDs. Use `report.to_dict()` for counts. Invalid input raises `ValueError`.

Keep snapshots private. They contain numeric grades and SHA-256 fingerprints. Predictable values can be guessed. The checksum detects accidental changes. Anyone who can rewrite the file can recompute it. Verify the source, the original grading conditions and the quality of the judgments independently.

## Compare your own runs

Copy a working example into a new directory, then try the two judgment files.

```sh
groundtruth-lab compare --init-example runs
groundtruth-lab compare --baseline runs/baseline.txt --candidate runs/candidate.txt --qrels runs/qrels-start.txt --k 2 --format json
groundtruth-lab compare --baseline runs/baseline.txt --candidate runs/candidate.txt --qrels runs/qrels.txt --k 2 --format json --require-decided
```

The first output is `undecided` and lists three requests. The second uses their answers and returns `B`. To settle the scores, append `room 0 c4 1` on a new line to a copy of `runs/qrels.txt`. Use that copy for `--qrels` and add `--goal scores --require-complete`. A stays at 25% and B reaches 75%. A label of 0 would give B 50%.

Every question has equal weight. A run succeeds on a question if at least one of its first k passages meets the grade threshold. Success@k is the fraction of questions that succeed. Keep the question set, document snapshot, passage boundaries, IDs and relevance policy fixed. Run files alone cannot establish that the snapshots match.

| Input | Example and behavior |
| --- | --- |
| TREC run | `room Q0 c4 2 0.6 B` gives the question, unused column, passage, rank, score and run name. Use six whitespace-separated fields, one run per file. |
| TREC qrels | `room 0 c4 1` gives the question, unused column, passage and integer grade. |
| Ranked JSONL | In a `.jsonl` file put one object per question, e.g. `{"qid":"room","ids":["b4","c4"]}`. Use `[]` only for a successful search that returned no results. |
| Judgment JSONL | One object per pair, e.g. `{"qid":"room","sid":"c4","label":1}`. |

- Use UTF-8, printable nonempty string IDs with no outer whitespace, and no blank lines. The runs must cover the same nonempty question set. Duplicate passages within a question, duplicate judgments, extra judgment questions, duplicate JSON keys and nonfinite scores are rejected. Short lists are allowed. A search error requires investigation before comparison.
- Unlisted pairs and grade `-1` are unknown. Zero is negative. The default minimum positive grade is 1. Use `--min-rel 2` for the TREC DL passage policy used here. Keep unjudged passages in place. A passage below k cannot move up because a higher result lacks a judgment.
- TREC runs default to descending score, then descending passage ID as a string. The rank column must contain a nonnegative integer. With `--order rank`, supply unique consecutive positions starting at 1 per question. Ties across the cutoff can change results. JSONL and Python lists keep their given order.
- Inspect `next_reviews`, obtain judgments separately, update a copy of the judgment file and rerun with the same settings. Replace an explicit `-1` in place. Never add a second judgment for the same pair.

## Python API

Run this after copying the example above. You can mix paths and mappings. An example judgment mapping is `{"q": {"s": 1}}`. The defaults are `goal="rank"`, `order="score"` and `min_rel=1`.

```python
from groundtruth import check, compare

pending = check({"q": ["a"]}, {"q": ["b"]}, {"q": {"a": 1}}, k=1, budget=1)
assert pending.status == "REVIEW" and pending.delta_hits == (-1, 0)
assert pending.next_reviews[0].sid == "b"
assert "next_reviews" not in pending.to_dict()

result = compare("runs/baseline.txt", "runs/candidate.txt", "runs/qrels.txt", k=2)
assert result.winner == "B"
assert result.success_range == {"A": (0.25, 0.25), "B": (0.5, 0.75)}
assert result.next_reviews == ()
print(result.to_dict())

shared = compare({"q": ["s"]}, {"q": ["s"]}, {}, k=1, goal="scores")
assert shared.winner == "tie" and not shared.scores_complete
assert shared.delta_range == (0.0, 0.0)
assert shared.next_reviews[0].sid == "s"
```

## Interpret the result

- `a_hits` and `b_hits` are inclusive integer bounds. `success_range` divides them by the number of questions. `delta_hits` and `delta_range` measure B minus A. A shared question–passage pair receives the same judgment on both sides. In the last example each run could score 0% or 100%, yet their difference must be zero.
- `winner` is `B` if the entire difference is positive, `A` if negative, `tie` if both endpoints are zero and `undecided` otherwise. A range touching zero at just one endpoint still permits a tie. The bounds describe possible completions of the sample. They do not measure sampling uncertainty.
- `safe_errors` gives a conservative number of observed pair judgments that may change while preserving a strict lead. Zero offers no guarantee against a single error. Ties and undecided results return `null`.
- `pending_questions` counts questions for which either success value remains open. `scores_complete` can be true while `missing_pairs` is positive. `known_pairs` and `missing_pairs` count distinct pairs in the top-k union only. `reviewed` counts additional logged judgments when replaying a history.
- `next_reviews` is one batch. The rank goal skips questions whose difference is fixed. The scores goal continues until both scores are exact. Each request takes the first unjudged passage from an unresolved A, then from B if A is settled.

## Resume a 0.1.0 review

```sh
groundtruth-lab --init-example notes
groundtruth-lab compare --cases notes/cases.jsonl --answers notes/answers.jsonl --format json
groundtruth-lab compare --cases notes/cases.jsonl --interactive --answers new-log.jsonl
groundtruth-lab compare --cases notes/cases.jsonl --interactive --answers new-log.jsonl --goal scores
```

This mode requires original question and passage text, a single snapshot, a single k and complete binary judgments for A. The prompts show the question and a passage. Enter `1` if the passage alone answers the question, `0` otherwise, `?` to defer and finish the batch, or `q` to stop immediately. Each answer is appended as it is given. Resume with the same files and settings. Use one writer per log. A changed input or broken history fails validation. Keep the originals and start a new log for corrected inputs.

Omit `--interactive` to read an existing log without writing it. In Python, import `compare_cases` from `groundtruth` and call `compare_cases("notes/cases.jsonl", "notes/answers.jsonl")`. The original per-question command is still available as `groundtruth-lab notes/cases.jsonl --answers notes/answers.jsonl --format json`.

## Automation and limits

By default `compare` exits with 0 for valid input, even when undecided. Input and path errors exit with 2. Use `--require-decided` for a settled ranking or `--require-complete` for exact scores. If the requirement fails, the tool prints the result and exits with 3. These checks do not change the review goal.

Choose a new `.html` filename for each report. The comparison report contains aggregates only. Keep JSON requests, logs, original per-question reports and sensitive aggregates private. All inputs must fit in memory.

The result applies to these runs and judgments. You cannot infer performance on new questions, human review accuracy, elapsed time savings, exhaustive relevance labels or the position of the first correct answer. A policy that requires multiple passages to support an answer may need a different metric.
