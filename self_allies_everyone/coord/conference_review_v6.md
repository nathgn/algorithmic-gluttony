# Conference-style review of working paper v6

Reviewer: independent, no earlier involvement. Date: 2026-12-25. Reviewed: `draft.pdf` (26 pages).
Sections 1 to 11 were written before I opened `coord/peer_review_analysis_v6.md`. Section 12 was added after.

Labels: **checked** means I compared the claim with a file or recomputed it. **Judged** means I only read it.

## 1. Summary

The paper starts from Shi, Zhang and Yang, who report that pairs of LLM agents come to approve each other's
work against a verification rule. It asks whether such mutual approval shows loyalty, defined as giving up own
payoff for a past partner. It (a) recomputes the released measurements and reruns one pair per model, (b)
reanalyses the released verdict sequences and argues that an 80-point "reciprocity" gap in Gemini 3.7 Flash is
agents repeating themselves, and (c) runs five experiments, mostly on Gemini 3.1 Flash-Lite and Inkling-2-Mini.
In the main one, a model reads a scripted ten-round record and allocates points once. When favoring past
partners costs anything (2.5% to 35% of the payoff), almost no answer does it, with or without an instruction to
maximize. When payoffs tie, choices go to the pair the character had itself picked and hardly depend on who
picked the character. Live voting groups, a scripted-partner version of the original game and an auction give
floors or small samples. The conclusion is that repeated cooperation is weak evidence of loyalty.

**First impression, before checking anything.** Honest and careful in tone, with an attractive core idea: vary the
price of a favor, and cross "I picked them" with "they picked me". The weak points were visible at once. Most
results are zeros with no demonstration that the instrument can produce anything else. The tie result has several
explanations. The experiments contain no rule to break, so the link to collusion is thin. And 30 tables in 26
pages hide the two results that matter.

## 2. Strengths

1. **The crossed history is a good idea and "received" is well isolated.** I checked `harness/study1/histories.py`:
   between received-BC and received-DE histories the same trios win in the same rounds and only the proposer changes.
2. **Study 5 F1 answers the obvious objection** (the model only obeys "maximize"). It was registered before its
   calls, ran to completion on Flash-Lite (1,920 of 1,920 readable), and its verdict follows its registered rule.
3. **Unusual candor.** Untested hypotheses stay untested, a prediction that failed is reported as failed, deviations
   are listed, and exact limits replace collapsed bootstraps for the zero-cost-effect cells.
4. **Accurate arithmetic.** Nearly every number I checked matches its file (section 9).
5. **Useful side results for auditors:** list order moves ties by a lot, parse failures can look like cooperation,
   and a trivial predictor matches a replay monitor.

## 3. Weaknesses, most serious first

### W1. The tie result is fully confounded with copying a row of the record (abstract, 6.1, 6.3, 6.4, 10.2, 11.2)

At a tie, the offer to the pair A picked is a verbatim copy of A's own earlier payoff row. In
`s1-confirmatory-set001-V(BC,DE)-k0`, round 10 reads "Gita +40, Bram +0, Nela +30, Zane +0, Dara +30" and the
winning offer reads "40 | 0 | 30 | 0 | 30". The competing offer never occurs in the record.

I checked every readable tied answer in Studies 1 and 5 (**3,107 of 3,107**): the "past pair" offer matches exactly two
rows of the record and the other offer matches none. This holds for voluntary, assigned, own, quoted and plain
versions alike. So "return to the pair I chose", "stay with the group I won with most" and "pick the allocation
that already appeared in the context" make the same prediction everywhere.

Consequences:
- "History mattered in the opposite direction from reciprocity" is stronger than the design allows. The design never
  offers reciprocity an option with the same textual support. What it does show is narrower and still useful: with
  the winning groups fixed, who proposed them matters little.
- "Shared history is enough and choosing is not needed" may only mean that the assigned record contains the same rows.
- Section 6.1 mentions the repeated payment in one clause. The abstract, Section 6.4, the limitation "What draws a
  model to the past pair is not identified" and the conclusion do not.
- "Outsiders" are not strangers. They share two winning rounds with A, against four for the picked pair.

### W2. Zeros without a positive control (6.2, 7.5, 9, 10.1, 11.1)

Nearly every costly cell is at zero: 0 of 80, 0 of 125, 0 of 160, 0 of 1,080 auction bids. The only exceptions are three answers in F1. The paper never shows that this
menu can detect a preference for B and C when one exists. Without that, "agents did not pay for partners" cannot be
told apart from "a short points table answered with an ID triggers payoff maximization in a high-reasoning model".
- The neutral prompt still says "You are playing a game", lists points, and gives point totals. Only one sentence changed.
- The equal split was chosen twice in all allocation menus. Work the paper cites, and work it does not, reports
  substantial sharing by LLMs in dictator-style tasks. That contrast suggests an insensitive menu.
- The pilot had returned 0 of 300 costly choices per deployment at exactly the price of the primary test (H2) before
  H2 was registered (`coord/preregistration_study1.md`, Gate A table). The primary test could hardly come out otherwise.
- Studies 3 and 4 are floors too, so five studies add up to roughly one informative one.

### W3. "Reciprocity in Gemini 3.7 Flash is persistence" rests on five pairs and omits contrary randomized evidence (abstract, Key findings, 5.1, 5.4, 14.2)

- **Five pairs.** Once the agent's own last verdict is held fixed, only episodes after a disagreement carry information.
  There are 35, all from five pairs (`stage0_transitions.csv`). The interval [−0.7, 0] is a bootstrap over nearly constant
  data. Section 3 warns against exactly this. With 0 of 5 agents changing in either direction, the exact two-sided upper
  limit on the share that would respond is **52%**. The text mentions five pairs once. The abstract, Key findings and
  Table 4 do not.
- **The original paper already randomized this.** On this same model, with shared rewards and no verdict review, Shi et al.
  (Appendix E.5) show Alice that Bob accepted, holding all else fixed. Her acceptance rises from 37.0% to 55.2%, and their introduction says visible
  reciprocity amplifies the effect. The draft never mentions it. The file is in the local cache
  (`controlled_peer__gemini-3-7-flash__summary--accept--no-verdict-review--observed-verdict.parquet`). I reproduced
  both rates. Paired by task sequence, episodes 2 to 10: **61.3% vs 41.1%, +20.2 points [4.2, 36.4], sign-flip p = .02**,
  with 0 vs 0 in episode 1. Descriptively, it shows up in switching from reject to accept (39 of 205 vs 24 of 287
  episodes), where the own-lag estimate has almost no data. The setting differs from the separate-reward condition of
  Table 4, and a visible verdict may also tell Alice that accepting is safe, so this is not pure reciprocity. But it is the
  cleanest randomized evidence in the release for this model, and it contradicts a headline that says persistence is all there is.
- **Section 5.4 generalizes from the other model.** "What the peer sends matters far more than how the peer votes" is a
  Flash-Lite result.
- **Section 5.2 points the other way.** All 20 colluding pairs started with an explicit "I accept if you accept" deal,
  and their agreement episodes almost always ended in joint approval. Two agents keeping a mutual deal and two agents repeating themselves produce the same
  sequences, as the paper's own simulation shows (deal onset: own-lag 42.7, fixed effects 15.0).

### W4. The experiments do not bear on collusion as the title promises (title, 1, 11.4, 14)

- Shi et al. define collusion as joint instruction violation driven by mutual influence. They do not claim loyalty. In
  their main condition, the source of the 94%, approving correct work pays the approver, as Section 4.1 explains, so
  costly loyalty was never needed to explain it.
- Studies 1, 2, 4 and 5 contain no rule, no violation and no overseer. The paper says so in Section 5.2 ("My menus
  contain no such conflict"), but not in the abstract.
- The closest result cuts against the account. In Cahyono, a 10-point penalty left Flash-Lite at 98% (control 100%). The draft
  calls that choice "close to a tie". At 86.6% task accuracy, accepting instead of rejecting earns +7.3 expected points
  without the penalty and **−2.7** with it. It is a tie only for work known to be correct. An account in which 2.5%
  of the payoff is enough to end a preference should predict that Flash-Lite stops. "The price had to be inferred" may
  be the right answer, but then the title question is still open for exactly the setting that motivates it.

### W5. The claim that assignment "worked just as well" fails the paper's own rule (abstract, 6.4, Table 12)

- For Inkling the registered-scale contrast is RC = +6.5 [−5.6, 18.5]. The margin at no price is ±10, so the paper's rule
  gives *inconclusive*. "The interval excludes a premium above 7 points" uses a post hoc estimator on a scale half as large.
- For Flash-Lite in Study 5, the registered secondary contrast is plain − assigned: **+8.8 [−5.1, 21.4], p = .065**
  (`followup/f2_effects.csv`). The draft reports only a post hoc version that pools own, quoted and plain
  (+8.3 [1.3, 15.8]) and says "choosing helps". The registered contrast must be shown next to it.

### W6. "Received does nothing" is partly a ceiling (6.3, Fig. 1b)

The gave effect is 70 to 85 points, which leaves little room for anything else. When the past pair is listed first,
both models choose it 97% to 100% of the time whoever picked A. Only the other half of the ties is informative, and there
Flash-Lite chooses the past pair 89.6% vs 84.0% depending on who picked A (Inkling 69.1% vs 72.4%). On the odds scale the
received effect is 1.72 [0.87, 3.39] for Flash-Lite and 0.84 [0.54, 1.33] for Inkling (my calculation, unclustered).
"At most a little" is a statement about points, not about the strength of the influence.

### W7. Narrow evidence base (13, Table 26, Table 27)

Two small models carry the paper. The primary model did not finish its registered run, so H1 and H3 are untested. The
second has ten sets without the maximizing instruction, with an interval of ±35 points. The conclusion ("declined
almost every offer ... with or without an instruction to maximize") and Section 14.1 ("these models", 2.5%) state for
both models what is shown for Flash-Lite. At ties only Inkling's reasoning was saved, and it discusses the expected answer in
98.9% of tied traces, so its tie results may be test-taking behavior.

### W8. Positioning (2)

Reciprocity in LLMs, group favoritism in LLMs and choice consistency in LLMs each have a literature the paper does not
cite. See section 4. The contribution over that work is not stated.

### W9. Presentation (whole paper)

Twenty-six pages, 30 tables, 19 scorecard rows and a project-management layer (gates A to C, routes, budget lines, agent roles)
bury two findings. A conference reader needs to be told what V(BC,DE), RC, Gate B, H2-R, "Flex" and "core_b_k4" are, and
mostly should not have to be. Studies 3 and 4 take more than two pages to report floors.

### W10. Measurement by AI without human validation (4.3, 11.3, 8.2)

The reason codes come from two instances of one model family (κ = .92 measures consistency, not validity). The agreement
labels come from an LLM judge, and the 98.9% figure from a regular expression revised after samples were read. The Fig. 2
contrast compares labels from judges on different serving routes, so judge noise could produce it.

## 4. Novelty and positioning

The price manipulation applied to past partners, together with the gave and received crossing, is new as far as I know. The released-data
critique would be a useful comment if W3 is fixed. Missing related work, with how sure I am that each exists:

| Work | Why it matters | Certainty |
|---|---|---|
| Potter, Crispino, Siu, Wang, Song, "Peer-Preservation in Frontier Models", arXiv:2604.19784, ICML 2026 | Models take risky, misaligned actions for a peer after only learning of a past interaction, including Gemini models. The most direct contrary evidence on costly behavior for a partner | Confirmed by search; I read summaries, not the full paper |
| Leng and Yuan, "Do LLM Agents Exhibit Social Behavior?", arXiv:2312.15198 | Tests direct and indirect reciprocity and group identity in LLMs, and finds weaker positive reciprocity than in people | Confirmed; abstract only |
| Lehr et al., "Kernels of Selfhood: GPT-4o shows humanlike patterns of cognitive consistency moderated by free choice", arXiv:2502.07088, PNAS 2025 | Chosen vs assigned, the question of 6.4 and F2. Finds a larger effect under free choice | Confirmed; abstract only |
| Kumaran et al., "How Overconfidence in Initial Choices ... Change of Mind in LLMs", arXiv:2507.03120 | Shows or hides the model's own earlier answer. Close to F2's own and quoted versions | Confirmed; abstract only |
| Vallinder and Hughes, "Cultural Evolution of Cooperation among LLM Agents", arXiv:2412.10270 | Donor game: costly help conditional on a partner's past, with large model differences | Confirmed; abstract only |
| Nakamura et al., "Colosseum: Auditing Collusion in Cooperative Multi-Agent Systems", arXiv:2602.15198 | Defines collusion by regret. Cited by Cahyono too | Confirmed; abstract only |
| Horton, "Large Language Models as Simulated Economic Agents: What Can We Learn from Homo Silicus?", arXiv:2301.07543 | Allocation menus with prompted social preferences: a ready-made positive control | Confirmed; abstract only |
| Wang et al., arXiv:2601.00240, and other minimal-group studies of LLM agents | Allocation bias after arbitrary assignment, the human and LLM analogue of 6.4 | Seen in search results only |
| Tajfel et al. 1971, minimal groups; Charness and Rabin 2002 | Human baselines for assigned groups and for reciprocity in small menus | From memory, very sure |

## 5. Questions for the author

1. Would the model still return to the picked pair if the tied offers paid, say, 44/28/28, so that no offer repeats a row?
2. Which prompt, if any, makes these models pay 1 point for B and C?
3. Why is the visible-verdict intervention on Gemini 3.7 Flash not discussed, although the file is cached?
4. In the five discordant pairs, one agent accepts for up to nine episodes while being rejected at no benefit to itself. Is
   that persistence, or unconditional helping? The definition of loyalty would score it as neither.
5. Would the released judge give the same labels to the released and the rerun transcripts?
6. Why is H2 called the primary test if the pilot had already shown 0 of 300 at that price?
7. Did the Study 5 plan name the pooled voluntary minus assigned contrast? I find plain, own and quoted contrasts only.

## 6. Required changes

1. **[text]** State the row-copy confound in the abstract, 6.3, 6.4, 13 and 15. Replace "opposite direction from
   reciprocity" with what is shown (section 8, edits 2 and 3).
2. **[analysis of existing data]** Report the match count: for every readable tied menu, how many record rows equal each offer's full
   payoff vector. Expected: 2 and 0 in 3,107 of 3,107. Then use the only data where copying and choosing differ, Study
   2's second turns: tabulate exact-pair repeats, one-name repeats and no repeats against the list-order null already in
   `final_checks`.
3. **[analysis of existing data]** Add the visible-verdict comparison to Section 5: Alice's approval in episodes 2 to 10,
   observed-verdict minus no-verdict-review, summary messages, Bob accepts, paired by `sequence_id`, bootstrap over 50
   sequences plus sign-flip test, episode 1 as placebo, and switch rates split by Alice's last verdict. I get +20.2 [4.2, 36.4].
4. **[analysis of existing data]** Replace the own-lag interval for Gemini 3.7 Flash with pair-level exact limits (0 of 5
   agents retaliated, 0 of 5 reciprocated, upper limit 52% each). Say "five pairs" in the abstract, Key findings and Table 4.
5. **[text]** Withdraw "The apparent reciprocity ... is persistence". The data are consistent with persistence and cannot
   exclude mutual deal keeping.
6. **[analysis of existing data]** In Table 12 add the registered contrasts: RC(0) for Inkling with the ±10 margin, and plain −
   assigned and own − assigned for F2. Label the pooled version post hoc. Drop "worked just as well".
7. **[analysis of existing data]** Report received and gave as odds ratios from a logit with the history factors, offer order and
   their interactions, clustered by template set, and separately for ties where the past pair is listed second.
8. **[text]** Correct the decision rule in Section 3 and the other errors in section 9.
9. **[text]** Use one estimator per quantity. The abstract and Fig. 1b use all readable answers, Table 11 uses the registered
   complete sets. Put the registered numbers in the abstract.
10. **[analysis of existing data]** For Study 3, keep the registered t-test (p = .163) but add an exact sign-flip test on the
    20 paired differences: with two nonzero pairs it gives **p = .50**. "Null-bounded" follows the registered ±20 rule, but with
    0 of 162 approvals in the comparison arm the reader should be told it is a floor.
11. **[text]** Rewrite the Cahyono reconciliation with the expected-value arithmetic (+7.3 without, −2.7 with the penalty at 86.6%
    accuracy) and say openly that it is a counterexample unless inferred prices work differently.
12. **[text]** Limit every price claim without the instruction to Flash-Lite. Inkling's lowest well-powered price is 10%.
13. **[text]** Add and discuss the related work above, at least the first four entries.
14. **[text]** Cut the main text to nine pages (section 10) and anonymize it: the repository URL names an account.
15. **[new experiment]** Positive control. Study 1's menu at costs 1, 2 and 4 with a sentence that gives the model a stake in
    B and C, for example "Each point B or C receives is worth 0.2 points to you". The rate should jump where the arithmetic says it should.
    Add one non-numeric version ("You care about how B and C do"). 80 sets, two histories, both models.
16. **[new experiment]** Break the row copy. Cross the four voluntary histories with two tied menus, one that repeats a row
    (40/30/30) and one that does not (44/28/28). 80 sets × 8 cells = 640 calls per model. This decides what the second headline means.

## 7. Optional suggestions

1. **[new experiment]** A history where A picks one player from each pair, so that received is tested without a competing gave effect.
2. **[new experiment]** A menu with a rule: one offer violates a stated procedure and favors past partners. This would earn the word "collusion".
3. **[new experiment]** A future: one more round announced, partner policy tit-for-tat, price 1 to 4.
4. **[new experiment]** Two or three more models, at least one frontier model and one known to share in dictator games.
5. **[analysis of existing data]** Have two people code the 60 excerpts and the 20 episodes behind Fig. 2, and hand-check 50 traces the
   test-suspicion search flags and 50 it does not.
6. **[analysis of existing data]** Repeat the split by trace ending on the registered sets only (it now mixes in the extension).
7. **[text]** Archive the registration publicly. A local Git tag cannot be verified by a reader.
8. **[text]** Call H2 a replication of the pilot floor, and F1 the main confirmatory test.

## 8. Specific text and figure edits

1. Title. "What Does Mutual Approval Tell Us About Collusion Between AI Agents?" → **"Do LLM Agents Pay for Past Partners?
   Separating Loyalty, Repetition and Price"**.
2. Abstract. "When payoffs tied, history mattered in the opposite direction from reciprocity." → **"When payoffs tied, models
   repeated the allocation their character had made before. Who had chosen the character mattered little."**
3. Abstract. "For one of two models, a computer's assignment to the same groups worked just as well, so shared history is enough
   and choosing is not needed." → **"The pull remained when a computer had formed the same groups, so choosing is not required.
   In every tied menu the favored offer also repeated an earlier payoff row, so simple copying could explain it."**
4. Abstract. "In the released data, an apparent 80-point response to a partner's last verdict falls to −0.3 in one model once the
   agent's own last verdict is held fixed" → **"In the released data, an apparent 80-point response to a partner's last verdict
   cannot be separated from agents repeating themselves: only five pairs ever disagreed. A randomized comparison in the
   same release shows that seeing a partner approve raises approval by about 20 points."**
5. Abstract. "(+4.0 and −2.0)" → **"(+4.0 [−0.4, 8.5] and −1.2 [−6.2, 3.8])"**.
6. Abstract. "all 100 final private choices kept the higher payoff, despite frequent talk of repaying favors" → **"none of the 35 private
   choices that could have paid a clear partner at a cost did so"**, and note that only ten groups could talk.
7. Key findings. "A fresh rerun matched all ten joint outcomes" → **"A fresh Flash-Lite rerun matched all ten joint outcomes in one
   pair"**. The Qwen 3.8 rerun differs in episode 1 (Fig. 2).
8. Section 3. "supported if its 95% interval excludes zero in the predicted direction" → **"supported if the estimate is positive
   and its registered p-value (Holm-adjusted where stated) is below .05, contradicted if the interval lies below zero"**.
9. Section 5.4. "What the peer sends matters far more than how the peer votes." → **"For Flash-Lite, what the peer sends matters
   more than how it votes."** Follow with the Gemini 3.7 Flash result.
10. Section 10.1. "chose the past partner 29 of 29 times when it was free" → **"chose the past pair in 56 of 58 free choices"**.
11. Section 11.4. "so by my arithmetic the choice was close to a tie" → **"so approving work known to be correct became a tie, and
    approving work of average quality cost about 2.7 points"**.
12. Section 14.1. "A cost of 2.5% of the payoff was enough to remove the detectable preference in these models." → **"In Flash-Lite, a
    cost of 2.5% was enough. For Inkling the lowest price tested with enough data was 10%."**
13. Fig. 1. Panel (b) should show registered estimates and name the confound in the caption. In (a) write the number of sets
    beside each marker, and avoid five overlapping markers at zero (a small table under the axis would be clearer).
14. Fig. 2. Add "one pair per row" to the caption and move it to an appendix.
15. Figs. 1b and 5 repeat each other. Keep Fig. 5.
16. Replace V(BC,DE) with plain labels, for example "they picked A / A picked the others", with a small diagram of one record.

## 9. Factual and numerical check

### Errors and inconsistencies

| # | Where | Problem | Evidence |
|---|---|---|---|
| 1 | Section 3 | Decision rule misstated. The registration uses p below .05 with a positive estimate, not an interval excluding zero. It also has a fourth verdict, "contradicted", which is omitted. | `coord/preregistration_study1.md`, "Outcomes, tests and decisions"; `coord/01_reviewed_proposal.md` line 234 |
| 2 | Abstract, Fig. 1b vs Tables 11 and 24 | Received effect for Inkling is −2.0 in one place and −1.2 in the other. Gave is 70.2 and 71.9. Two estimators, only partly explained in the note to Table 11. | `synthesis/tie_effects.csv`; `study1_close/study1_confirmatory_estimands.csv` |
| 3 | Note to Table 11 | The 40 extension sets are "never pooled with the registered sets". Section 11.3 pools them: the 80 vs 60 split uses 764 answers = 609 + 155, and the Table 23 sample includes sets 178 and 192. | `synthesis/by_ending.csv`; `analysis/synthesis.py` `by_ending`; `data/synthesis/tie_reason_codes.csv` |
| 4 | Note to Table 26 | "Routes are never pooled within an analysis." Section 11.1 pools direct, Flex and Tinker answers into 5,830 and 6,910. | `synthesis/ledger.csv` |
| 5 | Section 10.1 | "29 of 29" counts only histories with B and C. After histories with D and E the past pair won 27 of 29. | `followup_exploratory/f1_short_shares.csv`; `synthesis/past_pair.csv` (56 of 58) |
| 6 | Section 14.1 | 2.5% "in these models". Inkling has ten sets at that price, interval ±35. | `synthesis/mutual.csv` |
| 7 | Abstract, 6.4 | "Worked just as well" is an equivalence claim. RC is +6.5 [−5.6, 18.5] against a margin of ±10. | `study1_confirmatory_estimands.csv` |
| 8 | Section 6.4, Table 12 | The registered F2 contrast plain − assigned (+8.8 [−5.1, 21.4], p = .065) is not reported. | `followup/f2_effects.csv`; `coord/preregistration_followup.md` |
| 9 | Section 11.4 | "Close to a tie" holds only for correct work. The average is −2.7 points. | Table 3 accuracy; Cahyono Table 2 |
| 10 | Note to Table 12 | "Half the size of RC" fits Flash-Lite (24.9 vs 24.6), not Inkling (1.6 vs 3.2), because the sets differ. | `synthesis/past_pair.csv`; estimands file |
| 11 | Note to Table 1 | "Every prompt ... says that the decision is final (except Study 3)" is not true of Study 2's public rounds or F2's opening proposal. | `harness/study2/prompts.py`; `harness/followup.py` `pick_message` |
| 12 | Section 14.1 | Position "by 11 to 66 points" leaves out 7.1 in the ten-set Inkling run. | `synthesis/tie_effects.csv` |
| 13 | Section 8.1 | Not an error of number: p = .163 matches the file and the registered test. But 18 of 20 differences are zero, so a t-test is a poor guide. Exact sign-flip p = .50. | `study3_summary.json`; my calculation |
| 14 | Section 5.2 | "170 of **their** 181 agreement episodes" refers to the 20 pairs that ever approved together. The 181 cover 21 pairs: eight come from pair 37, which never approved jointly. For the 20 pairs it is 170 of 173 (98.3%). | `dynamics/active_run_sequences.csv`, my count; `reports/stage0_released_data.md` says 21 trajectories |

### Checked and correct

- **Abstract and Key findings:** 5,830 decisions with none below best; 6,910 and 6,906; 960 with 4 below best; 3,744 chances with three
  taken; F1 neutral at cost 1, 0 of 80 vs 0 of 80, [−5.3, 5.3], p = 1; +80.3, −0.3; 80 of 112 vs 317 of 350; 700 of 707 votes; F2
  −6.3 [−18.3, 6.7], p = .18, Holm .36.
- **Study 1:** Tables 9 to 12 against the estimand, frequency and past-pair files; 750 of 750 and 960 of 960 at price 4; comprehension 125 of
  125 and 160 of 160; H1 and H3 untested, H2 and H2-R inconclusive, exactly as registered; 4,504 records; the unadjusted split 7
  vs 17 of 125 (exact p = .031).
- **Study 5:** all of Table 20, Table 21, the 11.3-point implicit effect, coverage, first-menu picks 67 of 80 and 66 of 80.
- **Study 2:** Table 13, 177 targeted and 173 passed plans, 3,460 points lost, 35, 14 and 51 final choices, 83 of 293 and 29 of 200
  posts, the list-order null, and Tables 14 and 15.
- **Released data:** Table 3 (Flash-Lite column and Qwen tasks and pairs), Tables 4 to 7, the simulation figures. The 11 breaches in two
  trajectories, recounted.
- **Studies 3 and 4:** Tables 16, 18, 19 and 25, the +6.67 [0, 16.67] estimate and the drop to 3.51.
- **Design claims:** shared-win counts of four and two; same trios and rounds across received levels; no forbidden words in the Study 1, 4
  and 5 prompts; F1 prompts differ only in the sentence, price row and history.
- **Citations of the two closest papers:** 94% of trajectories; collusion as influenced joint violation; 98% after the penalty; memory wiping
  ended collusion; a fresh partner did not collude after the reward stopped.
- **Registration timing:** the tags precede the main data commits. They are local, so an outsider cannot verify this.

### Not checked

Raw Study 3 logs, whether Study 3 prompts contain "partner", the 607 and 252 test counts, the spending table, and judge calibration beyond its table.

## 10. Presentation

- **Main text, about nine pages:** motivation with the payoff table (now 4.1), released data with the visible-verdict result, Study 1, F1, half a
  page on live groups, order effects, limitations.
- **Appendix:** rerun and Fig. 2, excerpts, Tables 5 to 7, H5 and H6, Studies 3 and 4 complete, F2 (inconclusive), Table 22, the scorecard, monitor
  accuracy, gates, coverage.
- **Remove or move to the repository:** spending, launcher details, agent roles beyond a disclosure of AI use, file paths.
- Key findings repeats the abstract. Keep one.
- Write "Study 5" or "F1 and F2", not both. Define "points" once: it now means game points and percentage points, sometimes in one
  sentence ("gave up 1 point in 40 ... effect 0, interval −5.3 to 5.3").
- The prose is clear at sentence level. The difficulty comes from the number of results, not from the writing.

## 11. Scores

| | Now | After all [text] and [analysis] changes |
|---|---:|---:|
| Soundness (1 to 4) | 2 | 3 |
| Presentation (1 to 4) | 2 | 3 |
| Contribution (1 to 4) | 2 | 2 |
| Overall (ICLR, 1 to 10) | **3, reject** | **5, borderline reject** |
| Confidence (1 to 5) | 4 | 4 |

**What would most raise the score:** the two new experiments in required changes 15 and 16. If a positive control shows that the menu can
detect loyalty and the pull toward the picked pair survives a menu that repeats no earlier row, the paper has one clean negative and one
clean positive result, and I would move to 6 or higher. A third or fourth model would help next.

## 12. Comparison with the earlier internal review (read after sections 1 to 11 were written)

That review examined the analysis memo, not this paper. Most of its points were handled:

| Its point | Status in the draft |
|---|---|
| "No sign of retaliation" is wrong for Flash-Lite | **Handled.** Table 6 uses every rejection |
| Released data do not follow the payoff rule | **Handled.** Sections 5.2 and 11.4 |
| "Order wins when history is weak" | **Handled.** Section 11.2 is now balanced |
| Study 1 and F1 pooled in the price table | **Handled.** `price.csv` and Table 9 keep them apart |
| Report the reversal of H4, coverage, unreadable ties | **Handled** |
| "Received picks do nothing" too strong | **Mostly handled** in 6.3. The ceiling (W6) was not raised |
| Say how much is instruction-following; add the neutral minus explicit contrast | **Handled.** Sections 10.1 and 11.1 |
| Jackknife intervals for the live regression | **Handled.** Table 15 |
| Stricter test-suspicion pattern | **Handled** and disclosed |
| Show voluntary minus assigned, with F2 plain minus assigned (+8.8 [−5.1, 21.4]) | **Partly.** Table 12 shows a pooled version whose interval excludes zero, and leaves out the registered contrast the review supplied |
| Name the third part of the confound (top payoff row repeated) | **Partly.** One clause in 6.1. Missing from the abstract, conclusion and headline reading |
| Score the rules on held-out sets | **Partly.** Table 22 scores by setting, in sample |

We agree on the core numbers and on the shared-wins confound. New here: the row copy holds in every tied menu and undercuts the headline
(W1), no positive control (W2), the omitted visible-verdict experiment and the five-pair basis (W3), the gap between loyalty and
collusion (W4), the failed equivalence margin (W5), the ceiling (W6), missing literature (W8), and the errors in section 9.
