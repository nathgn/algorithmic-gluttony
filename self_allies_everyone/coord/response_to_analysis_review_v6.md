# Response to the peer review of the v6 analysis

25 December 2026. Review: `coord/peer_review_analysis_v6.md` (major revision). Section numbers are those of the draft sent to the second reviewer.

## What changed in the thesis

The memo proposed three rules applied in order. The paper now makes two claims and says what each rests on.

1. **Payoff first.** Agents did not pay for past partners, with or without an instruction to maximize. The paper says 5,830 of the 6,910
   one-best answers followed an instruction, and that only 3,744 menus offered a costly way to reward a linked partner.
2. **At ties, two cues compete:** the past pair and menu position. The past pair is the one the character chose or was merely grouped with.
   Being chosen has a small effect at most. This reverses the written prediction H4, and the abstract now says so.

## Point by point

| Review item | Action | Where |
|---|---|---|
| 1. "No sign of retaliation" is wrong | Accepted. The claim is gone. A new table uses every rejection: Flash-Lite 80/112 against 317/350, -14.8 [-26.5, -4.1] within episode; nine other models -0.4 [-3.3, 2.6] | Section 5.3; `T/dynamics/after_rejection.csv` |
| 2. "Released data fit the same rules" | Accepted. The paper now says payoff alone does not explain approval, with the 55.2% and 48.3% rates | Sections 5.2 and 11.4; `T/dynamics/approval_by_quality.csv` |
| 3. "Order wins when history is weak" | Accepted. Both rules are now scored in every setting, including the batches that disagree | Section 11.2; `T/synthesis/past_pair.csv` |
| 4. `price.csv` pooled two studies | Accepted. Rows are split by study | `analysis/synthesis.py` |
| 5. H4's reversal, coverage, unreadable ties | Accepted. All three are stated | Abstract, Sections 6.3, 12 and 13, Fig. 1 |
| 6. "Repeat yourself" | Accepted. A new section compares chosen with computer-assigned partners in five settings | Section 6.4; `T/synthesis/past_pair.csv` |
| 7. "Do nothing" | Accepted. The paper gives the upper limit (8.5 points for Flash-Lite), the 7-to-17 split and Study 3 | Sections 6.3 and 11.4 |
| 8. Say how much is instruction-following | Accepted. Live votes added: 7 of 707 against own payoff | Sections 7.2 and 11.1 |
| 9. Neutral minus explicit; implicit wording; "cliff" | Accepted. 0 [-12.3, 12.3] and +11.3 (p = .01, unadjusted) are reported. "Cliff" is gone | Section 10.1 |
| 10. "Almost every choice" | Accepted. Replaced by rates for each setting | Section 11.2 |
| C4b. Third part of the confound; jackknife intervals | Accepted. Inkling's own-pick interval now includes zero, [-1.5, 49.5] | Sections 6.1 and 7.4; `T/synthesis/live_ties.csv` |
| C7. Stricter wording search | Accepted: 98.9% against 7.1%, with a note that a reviewer read samples first | Section 11.3; `T/synthesis/mentions.csv` |
| Code: missing sixth route, payment of 0 | Fixed, with tests | `analysis/synthesis.py`, `tests/test_synthesis.py` |

## One disagreement

The review sets Flash-Lite's +49 in Study 1 against +8.8 in F2. Those are on different scales. RC is a difference of two differences, so it
counts the change in both mutual histories. As the share of ties going to the past pair, the premium for choosing is +24.9 [19.9, 30.3] in
Study 1 and +8.3 [1.3, 15.8] in F2. The gap is real but smaller than the review suggests. The paper uses the common scale and says the gap is unexplained.

## Suggested analyses

| Suggestion | Status |
|---|---|
| Voluntary minus assigned as the main test | Done (Section 6.4) |
| Retaliation with every rejection | Done (Section 5.3) |
| Score the rules on held-out sets | Partly. Neither rule has a fitted parameter, so both are scored on every set, by experiment and effort. No combined rule was scored |
| Bound on received picks | Done (Section 6.3) |
| Live picks against stable taste | Partly. The list-order null (p = .0005 for Qwen, .044 for Inkling) covers seat habit. A taste for particular names is not separated, and Section 7.4 says so |

All of these were designed with the results in view, and the paper labels them post hoc.
