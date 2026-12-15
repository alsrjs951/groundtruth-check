# Changes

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
