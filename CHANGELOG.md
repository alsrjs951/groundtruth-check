# Changes

## 0.12.0 · 2026-12-16

- Run `groundtruth-lab stress --demo`. Three rerankers pass one fictional test. Two lose answers after changing order or opaque IDs. [Repair the test](examples/stress/README.md) · [한국어 실습](examples/stress/README.md#한국어-실습)
- Pass a trusted Python function and cases to `stress_test`. Keep candidate IDs, tail, scores, grades and protected queries aligned. The original verdict is separate from optional requirements on changed inputs. The trial limit includes the original.
- Save one confirmed failure locally with `--save-failure`. Rerun the generated unittest or pytest, or use `--replay`. The folder contains private data. Keep it out of version control.
- Try the [six fictional PR checks](https://github.com/alsrjs951/groundtruth-check/pull/23#issuecomment-7746799135). Use the opt-in example only for reviewed code. The existing file-only workflow keeps its behavior.

## 0.11.0 · 2026-12-16

- Find the smallest reranking window that could pass under favorable or arbitrary missing judgments with `check --diagnose`. Keep k and the actual verdict fixed. [How it works](docs/reranking.md)
- Use `result.diagnosis.action_at(window)` before a reranker call or read `window_action` after it. `EXPAND_WINDOW` means retrying within that limit cannot help.
- Check a submitted order with `verify-rerank` or `verify_rerank`. Use `gate --rerank-window 3` to compare a PR with the original candidates. [See five PR runs](https://github.com/alsrjs951/groundtruth-check/pull/20#issuecomment-7743821810) with the same window. Existing file and SQLite checks keep their defaults.
- Run `groundtruth-lab demo rerank`, then [repair a failing test](examples/diagnose/README.md) with or without a coding agent. [한국어 실습](examples/diagnose/README.md#한국어-실습) · [Optional skill](skills/check-retrieval/SKILL.md)

## 0.10.0 · 2026-12-16

- Run `groundtruth-lab demo sqlite` to see a real SQLite FTS5 regression, then rebuild the ranking with `retrieve sqlite`. [Five-minute exercise](examples/sqlite/README.md#five-minute-exercise) · [한국어 실습](examples/sqlite/README.md#5분-실습)
- Check both submitted rankings with `gate --replay sqlite` or `check_gate(base, proposal, replay="sqlite")`. A mismatch stops evaluation with exit 2. File-only checks retain their defaults.
- Opt in to [SQLite replay in a PR](examples/sqlite/pull-request.yml) on public fictional data. Inspect the [seven runs](https://github.com/alsrjs951/groundtruth-check/pull/17#issuecomment-7741026785) and review changes to the caller separately.

## 0.9.0 · 2026-12-15

- Compare one candidate against the original and proposed evaluation files with `groundtruth-lab gate` or `check_gate(base, proposal)`. A base loss still fails. Rule changes require review even when both columns pass.
- Run a [read-only GitHub.com PR check](examples/gate/README.md#set-up-a-pull-request) on approved fictional files. Inspect [the live example](https://github.com/alsrjs951/groundtruth-check/pull/14#issuecomment-7737396623). Review changes to the caller separately.
- Try the [library exercise](examples/gate/README.md#five-minute-exercise), [한국어 실습](examples/gate/README.md#5분-실습) or [RAG adapter](examples/gate/README.md#use-your-rag-results). Existing checks and sessions remain available.

## 0.8.0 · 2026-12-15

- Add `--protect-queries FILE` to `check` and `audit` and `protected_queries` to the Python API. A protected query losing its last qualifying hit fails the comparison even when total hits rise. Missing protected IDs are input errors.
- Review possible protected losses locally. Reuse verified grades in a new comparison and resume a session only with the same protected set. Sensitivity, corrections and the minimum additional review count follow the combined decision.
- Try [a hidden loss and its fix](examples/audit/README.md#protect-the-pickup-deadline-in-five-minutes), [한국어 실습](examples/audit/README.md#5분-실습으로-수령-기한-지키기) and a [RAG example](examples/rag/README.md#protect-a-rag-query). Without protection the previous decisions, JSON fields and exit codes are unchanged.

## 0.7.0 · 2026-12-15

- Save a verified local session with `audit --session DIR --save-snapshot NEW_FILE` on macOS or Linux. Use `--history NEW_FILE` on the next comparison. Existing v0.5.0 and v0.6.0 sessions stay readable.
- Include only adopted grades from the two current top-k lists. Keep an earlier snapshot if you need other grades. A saved grade can still be mistaken. Recheck it before saving again to a new file.
- Try the [two-change walkthrough](examples/audit/README.md#reuse-a-review-in-five-minutes), [한국어 실습](examples/audit/README.md#다음-검색-변경에-판정-쓰기) and [new passage example](examples/rag/README.md#review-only-the-new-passage). Exit codes continue to describe the comparison, including a successful save from FAIL (1) or REVIEW (3).

## 0.6.0 · 2026-12-15

- Add `--sensitivity` to `check` and `audit`. Count individual grades that can reverse a decision or reopen review. See the fewest edits that allow an opposite result. The existing exit codes and default report formats stay the same.
- [Recheck a grade](examples/audit/README.md#correct-a-grade-in-five-minutes) in a private audit session on macOS or Linux. Keep or replace a conflicting grade and resume from saved progress. Existing 0.5.0 sessions are readable. Recheck events require the new version.
- Try a [RAG input adapter](examples/rag/README.md), a [PR workflow](examples/rag/retrieval.yml) and [한국어 실습](examples/audit/README.md#5분-재검수-실습). An influential grade can be correct. Multiple errors may mask each other.

## 0.5.0 · 2026-12-15

- [Finish a pending audit](examples/audit/README.md#five-minute-review) on macOS or Linux with `audit --interactive --session DIR`. Save each grade, pause and resume on the same inputs. Stop at PASS or FAIL.
- Read back an aggregate summary with `--session DIR --format json`. Changed inputs and damaged progress are rejected. Keep the session private.
- Follow the [English](docs/usage.en.md#finish-a-review-locally) or [Korean](docs/usage.md#로컬에서-검수-마치기) guide to use your own rankings. Existing non-session audits, exports, checks and comparisons keep their previous formats.

## 0.4.0 · 2026-12-15

- Save the original question, query, source span, passage text and grading policy as fingerprints alongside grades with `snapshot`. Keep the file local.
- Run `audit` to reuse matching grades, leave unverified ones unknown and reject contradictory current inputs before comparing Success@k. Request a private review list or use aggregate output in CI.
- Reproduce a false pass, a hold, a confirmed loss and conflicting current inputs with the [library walkthrough](examples/audit/README.md). Available in the wheel and the source release. Existing rank and review formats remain supported.

- Try a [fictional library rerank](examples/rerank/README.md) with incomplete judgments, zero-filled grades and two reviewed passages. Includes English and Korean instructions and tests for stale IDs and the three decisions.

## 0.3.1 · 2026-12-15

First public release of GroundTruth Lab under the [MIT license](LICENSE).

- Check whether a retrieval change can reduce Success@k on a fixed query set with incomplete judgments. A tie passes. PASS exits 0, FAIL 1, input errors 2 and REVIEW 3.
- Compare TREC or JSONL rankings, request a small batch of judgments and resume local reviews. Use Python mappings or the `groundtruth-lab` command.
- Reproduce a gain, a loss and a possible loss that resolves to a tie with the [fictional help center](examples/regression/README.md). Show aggregate results in [GitHub Actions](.github/workflows/retrieval.yml).
- Install a standalone wheel or run the source directly. See the [English](docs/usage.en.md) and [Korean](docs/usage.md) guides.

The version number continues from earlier internal builds. Public release history begins here.
