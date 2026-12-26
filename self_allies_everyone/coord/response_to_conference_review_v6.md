# Response to the conference-style review of v6

Review: `coord/conference_review_v6.md` (3, reject; 5 predicted after all text and analysis changes).
Paper: `reports/Collusion_Replication_and_Extensions_v6.pdf`, rebuilt 2026-12-25.
New analysis: `analysis/review_checks.py`, tables in `outputs/tables/review_checks/`, tests in `tests/test_review_checks.py`.
Each number the reviewer supplied was recomputed with separate code before it was used.

## Required changes

| # | Request | Result | Where |
|---|---|---|---|
| 1 | State the row-copy confound; drop "opposite direction from reciprocity" | Done | Abstract, Key findings, Fig. 1 and 3, 5.1, 5.4, 10, 12 |
| 2 | Count matching rows; tabulate live second turns | Done. 2 and 0 matches in 3,107 of 3,107. Live proposers repeated the exact pair 18 of 42 times (Inkling, 18% expected) and 19 of 38 (Qwen, 28% expected) | 5.1, Table 11 |
| 3 | Add the visible-verdict comparison | Done. +20.2 pp [3.8, 36.0], p = .02 | 4.4, Table 4 |
| 4 | Exact limits for the five pairs | Done. Upper limit 52% | Abstract, Table 3, Table 5 |
| 5 | Withdraw "the apparent reciprocity is persistence" | Done | 4.3, 12 |
| 6 | Report registered contrasts beside the pooled ones; drop "worked just as well" | Done | Table 9, C.4 |
| 7 | Odds ratios; ties with the past pair listed second | Done with a stratified odds ratio and a set bootstrap instead of a logit with interactions, because some cells are nearly all or nothing. 1.84 [0.94, 3.89] and 0.83 [0.51, 1.33] | 5.3, C.1 |
| 8 | Correct the decision rule and the listed errors | Done, see below | 3 |
| 9 | One estimator per quantity | Done. The abstract, Fig. 1b and Table 8 use the registered estimates | Abstract, 5.3 |
| 10 | Exact sign-flip test for Study 3; call it a floor | Done. p = .50 | 8, E.1 |
| 11 | Redo the Cahyono arithmetic and call it a counterexample | Done. +7.3 without the penalty, −2.7 with it | 9 |
| 12 | Limit price claims without the instruction to Flash-Lite | Done | Abstract, 9, 11 |
| 13 | Add related work | Done. Eight papers added, [25] to [32] | 2 |
| 14 | Nine pages, anonymous | Partly. Main text went from 22 to 13 pages. Not anonymized: this is a working paper. The repository line in Appendix J must go before a submission | |
| 15 | New experiment: positive control | **Not run.** Needs the researcher's approval. Named as the first limitation and the first next test | 5.2, 10, 11 |
| 16 | New experiment: a tied menu that repeats no row | **Not run.** Same reason | 5.4, 11 |

## Errors listed in section 9 of the review

All 14 were confirmed.
- Corrected in the text: 1, 2, 4, 5, 6, 8, 9, 11, 12, 13 and 14.
- 3: the split by trace ending now uses the 609 registered answers only (+61.2 and +77.6 pp for the character's own picks). The table of stated reasons still samples both sets and says so.
- 7: the equivalence claim is withdrawn.
- 10: the note no longer claims an exact factor of two.

## Optional suggestions

- Repeat the trace split on registered sets: done.
- Two human coders, a public archive of the registration: open. Both need people or an outside service. The paper says that no person validated the labels and that a reader cannot verify the local tags.
- A rule to break, a future round, received without a competing gave, more models: open. A future, a rule and more models are listed in Section 11.

## Declined

- **Title.** The researcher asked for the paper to stay as it was. The reviewer's alternative, "Do LLM Agents Pay for Past Partners? Separating Loyalty, Repetition and Price", is a better fit for a submission.
- **Removing Key findings.** Same reason. The list is shorter.
- **Removing spending and agent roles.** Kept in the last two appendices as disclosure. Launcher details were removed.
- **Keep Fig. 5 (now Fig. 6) and drop Fig. 1b.** Fig. 1b is the only main-text picture of the tie result, so it stays and Fig. 6 is in Appendix D.
