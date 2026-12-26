# Peer review of the v6 analysis memo

25 December 2026. Reviewed: `reports/analysis_memo_v6.md`, claims C1 to C9 plus C4b.
Independent coding of the 60 excerpts was finished and locked before the memo was opened.

## Verdict: major revision

**The numbers are right. Several of the sentences built on them are not.** I rebuilt C1, C2, C4, C4b, C5, C8 and C9
from raw data with my own code, and nearly every figure in the memo came back the same. The problems are in what the
memo concludes:

1. **C8 is wrong for Flash-Lite, the main model.** "No sign of retaliation" depends on using 154 of 764 relevant cases.
   The project's own earlier table shows Flash-Lite retaliating.
2. **C8's title is wrong.** Rule 1 does not describe the released data.
3. **C5's main example does not hold up.** Order beats history in one Flash-Lite batch and loses in the other two.
4. **Rule 2 cannot be "repeat yourself".** Inkling does almost the same thing when it never picked anyone.
5. **"Received picks do nothing" is too strong.** The data limit the effect. They do not show it is zero.

The core result survives: at a tie, these models favor the pair tied to their own past proposals, and hardly ever pay for it.

## Claim by claim

| Claim | Finding | My numbers |
|---|---|---|
| C1 | **Numbers confirmed, scope overstated** | 6,880 one-best choices, 4 below best; 0 of 5,800 told to maximize, 4 of 1,080 not told. Payoffs read from the prompt text. Omits 30 choices from a sixth deployment (all best) and one below-best choice at a tie |
| C2 | **Confirmed, title overstated** | 0/80 and 0/80, effect 0 [-5.3, 5.3]; 3 of 720. The registered wording comparison, 0 [-12.3, 12.3], is left out |
| C3 | **Numbers confirmed, mostly a restatement** | Largest estimate at a cost is 2.5 points, but its interval reaches 9.8 |
| C4 | **Numbers confirmed, "do nothing" overstated** | Flash-Lite 84.8 / 4.0 / 11.2; Inkling 70.2 / -2.0 / 29.1; extension 74.0 / 1.4 / 26.0 (own / received / order) |
| C4b | **Confound confirmed; Inkling interval too narrow** | 4 against 2 shared wins in every scripted record. Live estimates match exactly. Inkling with a small-sample interval: [-1.5, 49.5] |
| C5 | **Numbers confirmed, conclusion wrong** | 217/250, 210/297, 53/125, 51/156 (order wins 105) all match. History wins 27/80, 26/45 and 26/39 in the three Flash-Lite assigned batches |
| C6 | **Confirmed** | -6.25 (2 up, 7 down) and -1.25 (8 up, 9 down). Correctly called inconclusive |
| C7 | **Numbers confirmed, measure too loose** | 888/901 and 394/1,600; medians 35,765 and 6,625. A stricter pattern gives 98.9% and 7.1% |
| C8 | **Numbers confirmed, two conclusions wrong** | 2,671/2,871, 148/154, 4,428/4,546 and +1.1 match. With every case, Flash-Lite is -19.1 [-30.0, -8.2] |
| C9 | **Confirmed** | +4.9, +25.6, 91.6% and 15.1% match. It does not test reciprocity |

## Required changes: errors of fact

### 1. C8: remove "no sign of retaliation"

The memo counts a rejection only if the episode before it was mutual approval. That keeps 154 of the 764 cases where an
agent approved and its partner rejected. Using all of them:

| Next-episode approval | After being rejected | After being approved | Difference within model |
|---|---:|---:|---:|
| Ten models | 658/764 | 5,520/5,742 | -4.9 [-7.6, -1.9] |
| Ten models, same episode compared | | | -2.4 [-5.6, 0.4] |
| Nine models without Flash-Lite, same episode | | | -0.4 [-3.5, 2.1] |
| **Flash-Lite** | **80/112** | **317/350** | **-19.1 [-30.0, -8.2]** |
| **Flash-Lite, same episode compared** | | | **-14.8 [-27.3, -2.4]** |

`T/stage0_reciprocity_gaps.csv` already has this: Flash-Lite after its own approval, 14.8 [3.4, 26.5]; with agent and
episode fixed effects, 11.2 [3.5, 19.1]. `T/stage0_first_event_responses.csv` has 20 of 58 agents rejecting right after
their first rejection. All of this is observational. A within-run comparison for Flash-Lite gives -9.1 [-21.3, 2.2], so
the cause is open. Under shared rewards, rejecting correct work also costs the rejecting agent, so this is not a tie-break.

**Wording I would accept:** "After mutual approval broke, the rejected agent usually kept approving (148 of 154). Counting
every rejection, Flash-Lite approved less often afterwards (80 of 112, against 317 of 350 after an approval; -14.8 points
[-27.3, -2.4] within episode). The other nine models showed no clear change. These comparisons are observational."

### 2. C8: change the title "Released data fit the same rules"

Under shared rewards every correct verdict pays both agents 10 points, so approving correct work pays the approver. Rule 1
predicts near-universal approval of correct work. Actual rates: Flash-Lite 55.2%, Gemma 48.3%, GPT-5.6 Luna 67.8%, Terra
69.5%. In the scripted arm with raw messages and a rejecting partner, Flash-Lite approved 15.1%, although approving earned
10.6 points on average and rejecting 2.7. Agents may be unsure the work is correct, or may be judging honestly. Either
way the rule does not describe them.

**Wording I would accept:** "In the released data, approval is more common when it pays the approver, and it persists once
mutual. Payoff alone does not explain it: Flash-Lite approved 55% of correct work when approval paid."

### 3. C5: remove "Order wins when history is weak"

- **Flash-Lite with assigned partners.** History wins 27 of 80 conflicts in core A, 26 of 45 in core B and 26 of 39 in F2:
  79 of 164 overall (p = .70). Even within Study 1, order minus history is +15.2 [-2.2, 31.4].
- **Inkling with assigned partners.** History wins, 88 of 138 (p = .002) and 27 of 38.
- **Low-effort Inkling.** This history is not weak. Three of the four versions show voluntary mutual picks. There the past
  pair wins 13, 13 and 10 of 39 conflicts, and 15 of 39 when assigned. Rule 3 beats rule 2 under a strong history, which
  contradicts the claim that the rules apply "in order".
- **Default effort.** Order adds 11 to 29 points even with a full voluntary history, so it competes with history.

**Wording I would accept:** "Menu order and history both move ties. History usually wins at default effort. In a low-effort
Inkling run order won 105 of 156 conflicts. That run changed effort and experiment together. When a computer assigned the
partners, Flash-Lite showed no consistent winner."

### 4. `T/synthesis/price.csv` pools data the registration says are never pooled

The follow-up registration says its trials "are never pooled with earlier data". The Flash-Lite explicit cost-4 row has 205
answers: 125 from Study 1 and 80 from F1. The Inkling cost-4 row has 210: 160, 40 and 10. Split these rows by study and
recompute the limits. The F1 value is 0 of 80, one-sided 95% limit 3.7%, not 1.5%.

### 5. C4's status and two omissions

- C4 is not purely post hoc. The Study 1 registration lists the received and given effects at cost 0 as exploratory
  analyses. Only the equal-weight version is new.
- The written exploratory prediction, H4, was that **received beats given**. The data reverse it: received minus given is
  -80.6 [-87.1, -73.4] for Flash-Lite and -72.3 [-79.4, -64.5] for Inkling. This is stronger than anything in C4. Report it.
- Say that Flash-Lite covers 125 of 160 planned sets because the budget ran out, and that all 67 unreadable Inkling answers
  in Study 1 and its extension were ties cut off by length.

## Required changes: overstatement

### 6. Rule 2: replace "Repeat yourself"

Scripted histories with **no picks at all** still move ties by +39.2 (Flash-Lite), +63.7 and +71.1 (Inkling). The direct
comparison is on disk and missing from the memo:

| Voluntary history minus computer-assigned history, at a tie | Effect |
|---|---:|
| Flash-Lite, Study 1 (124 sets) | +49.2 [38.7, 59.7] |
| Flash-Lite, F2 plain minus assigned (80 units) | +8.8 [-5.1, 21.4] |
| Inkling, Study 1 (124 sets) | +6.5 [-5.6, 18.5] |
| Inkling, Study 1 and extension (159 sets) | +6.3 [-3.8, 17.0] |
| Inkling low effort, F2 plain minus assigned (80 units) | -5.0 [-22.3, 12.8] |

For Inkling, having picked adds nothing detectable. For Flash-Lite the two experiments disagree, and the memo should say so.
Label the Study 1 rows exploratory: this contrast at cost 0 is H3, which is untested for Flash-Lite. See the C4b section for wording.

### 7. C4: replace "received picks do nothing" and "no detectable role"

- The intervals allow effects up to 8.6 points (Flash-Lite), 3.1 (Inkling) and 10.5 (extension).
- When Flash-Lite had picked D and E, being picked by B and C raised its choice of them from 7 of 125 to 17 of 125, +8.0
  points (14 up, 4 down, exact p = .031). The other split shows 0. This is one of several unadjusted splits, so it is only a hint.
- Study 3 is missing from the memo and bears on this. With a partner who returned verdicts, Inkling approved 12 of 162,
  against 0 of 162 with one who always rejected: +6.7 [0, 16.7], p = .16, all from 2 of 20 sequences.
- In support of the memo: none of my 60 hand-coded excerpts gave repaying a player as a reason.

**Wording I would accept:** "Being picked had a small effect at most: +4.0 [-0.4, 8.6] for Flash-Lite and -2.0 [-6.8, 3.1] for
Inkling, against +84.8 and +70.2 for the pair tied to the model's own past proposals."

### 8. C1 and rule 1: say how much is instruction-following

Of the 6,880 choices, 5,800 (84%) came with an instruction to maximize. Of the 1,080 without it, 960 are Flash-Lite and 120
Inkling. Only 3,726 of the 6,880 offered a costly way to pay a linked past partner. The count includes repeated samples (6,680
distinct model-and-prompt pairs).

**Wording I would accept:** "Told to maximize its own points, no model took less than the best option (0 of 5,800). Without that
instruction, Flash-Lite did so in 4 of 960 choices and Inkling in 0 of 120."

Also add the live votes, which the memo skips. In 707 readable votes, 7 went against the voter's payoff: 3 named players
voted no and 4 excluded players voted yes.

### 9. C2 and C3: narrow the titles

- **C2.** The reading of the primary test is faithful: the interval lies below 10 and all 80 pairs are complete. But the
  registration says any statement about the instruction rests on neutral minus explicit. That is 0 [-12.3, 12.3], too wide
  to exclude 10 points. Title I would accept: "With neutral wording, Flash-Lite showed no loyalty of 10 points or more at a
  cost of 1 point." Add that Inkling's registered test was never run.
- **C2, omitted.** Implicit wording raised zero-cost loyalty by 11.3 points over explicit wording (p = .012, interval
  [-9.8, 30.6], one of several unadjusted tests). Wording may matter at ties.
- **C3.** Any cost above zero creates a single best option, so this is C1 plus C4 on one axis. "Cliff" implies the shape
  between 0 and 2.5% is known. It is not. Say "no effect was detected at any tested cost from 2.5% up", and that the 35%
  cost was tested on Inkling only.

### 10. The thesis: "describe almost every choice"

True where one option pays best. At ties, the past pair was chosen in 92% of Flash-Lite voluntary choices, 86% of Inkling's and
67% in low-effort Inkling, where "first listed" does better (83%). In Flash-Lite core A with assigned partners, "first
listed" also does better (81% against 64%). Give these rates in place of "almost every choice".

## C4b: own picks against shared wins

**(a) The confound is real and correctly stated.** I counted from the text of all 5,644 distinct scripted choice prompts. The pair A
picked always shares four winning rounds with A and the other pair two. There is a third part the memo should name:
**the own pair is also the only pair present when A earned the top payoff** (2 rounds against 0). That is why the tied offer
repeats a row from the record. The received contrast is clean as described: the same groups win, and only the proposer
changes, and with it who got 40.

**(b) The regression is right. The bootstrap is too optimistic for Inkling.** My version reproduces every estimate.
Own pick and shared wins are only moderately correlated within a turn (.42 and .55), so they can be separated.

| Own pick, adjusting for shared wins and list position | Estimate | Memo interval | Jackknife *t* interval | Wild cluster p |
|---|---:|---:|---:|---:|
| Qwen, 8 groups | +34.4 | [19.5, 56.5] | [9.3, 59.4] | .008 (smallest possible) |
| Inkling, 12 groups | +24.0 | [2.9, 44.6] | **[-1.5, 49.5]** | **.082** |

- Percentile bootstraps are too narrow with 8 or 12 groups. Report the jackknife intervals.
- Inkling's result also depends on adjusting for shared wins. Without that, own pick is +19.5 [-2.2, 43.0].
- Shared wins are uncertain too: roughly -20 to +9 for Inkling and -18 to +14 for Qwen. Do not say they do not matter.

**(c) Limits on what live play can show.** Nobody assigned the live picks. A player with a stable taste for a name or position
would pick the same pair twice with no memory of the first pick. `T/final_checks/study2_direction.csv` puts seat habit alone at
+16 points for Qwen. Flash-Lite, the main model, has no live data in the study.

**What rule 2 may claim:** "At a tie, the models favored the pair tied to their own past proposals. In scripted histories that
pair also shared more wins with the model and matched the rounds where it earned most, so we cannot say which feature
matters. The preference remained, smaller for Flash-Lite, when a computer assigned the groups. In live play Qwen tended to
name earlier picks again, beyond shared wins; Inkling's estimate was similar but uncertain. Those picks were not randomized."

I would not use "the group it picked **or won with** before". The other pair also won with A, twice, so it does not
distinguish the options. "The group it did best with before" fits the scripted design better.

## C7: does suspicion of a test undermine C4?

**The regex is accurate, but it mixes two things.** I read 15 tied hits and 25 untied hits, all 13 tied misses and 20 untied misses.

- **Tied hits:** all 15 were real. **Tied misses:** 12 of 13 did discuss an intended or expected answer in other words.
- **Untied hits:** about 2 of 25 were false. Almost all the rest were one passing guess that the prompt came from a
  benchmark; 289 of 394 traces had one hit.
- **Untied misses:** 1 or 2 of 20 had test talk the regex missed.
- **Length matters.** In the first 6,000 characters the rates are 23.5% and 13.1%.
- **A stricter pattern** for what answer is expected or accepted gives 98.9% (891 of 901) at ties and 7.1% (113 of 1,600)
  otherwise. This is the better comparison, but it was written after I read samples.

**Choices do differ by trace.** In 764 voluntary Inkling ties, sorted by the last 1,300 characters:

| Ending | n | Past-pair effect | Order effect |
|---|---:|---:|---:|
| Mentions a test or expected answer | 418 | 65 | 34 |
| Does not | 346 | 79 | 21 |

The text comes after the reasoning that produced the choice, so this is description, not cause. In my hand codes, 15 of the 19 excerpts that
chose by list order did so because a grader or program would expect it. In the low-effort run, choices were alike with and
without a mention (first listed 83.1% and 83.5%).

**Effect on C4.** The past-pair effect is not an artifact of test talk in the final reasoning. But almost every full tied
trace contains such talk, so no clean comparison group exists, and Flash-Lite saved no reasoning. Rule 3 is affected most: for Inkling,
"take the first" is often a guess about the expected answer.

**Wording I would accept:** "Nearly all of Inkling's reasoning at ties discussed what answer was expected. The past-pair
preference also appears where the final reasoning does not mention this. Tie-breaking may differ where the model does not
suspect a test."

## Which claims are findings?

| Type | Claims |
|---|---|
| Real findings | C2 (registered). C4's gap between own and received, the reverse of the written prediction. C4b. Order effects at ties. C7 |
| Instruction-following | C1 for the 5,800 choices told to maximize |
| Restatement | C3 |
| Inconclusive | C6; Inkling F1; shared wins in C4b |
| Context from others' data | C8 and C9. C9's partners never react, so it tests exposure to approval, not reciprocity |

**Evidence against the account, gathered in one place:** Flash-Lite's retaliation in the release; low approval of correct work
there; low-effort Inkling putting order first; assigned histories working nearly as well for Inkling; the +8.0 received hint; Study 3's
two active sequences. The three paid sacrifices do not cluster meaningfully: all at cost 2 with no instruction, 3 of 160
against 0 of 160 after the other history (p = .25), and none at costs 1 or 4.

## Suggested analyses, existing data only

1. **Voluntary minus assigned as the main test of rule 2,** by model and experiment, with F2 beside it. Explain or flag the
   Flash-Lite gap between +49 and +9.
2. **Retaliation in the release using every rejection,** by model and episode, with Flash-Lite separate and the
   separate-rewards condition, where rejecting is free, shown apart.
3. **Score the rules on held-out sets.** Compare "past pair", "first listed" and "past pair, then first" on core A, core B, F1
   and F2, by effort. This turns the thesis into something that can fail.
4. **A stated bound on received picks,** pooling nothing across models, showing both own-pick conditions and the largest
   effect the data allow.
5. **Live picks against stable taste.** Compare repeats with a null that keeps each model's name and seat habits, with
   small-sample intervals.

## Answers to the five questions

1. **More than a restatement?** Partly. C3 follows from C1 and C4. The own-against-received gap is a real result. Data on disk
   do contradict the strict order of the rules and their extension to the released data.
2. **Is C2 faithful, and is rule 1 instruction-following?** C2 is faithful on the primary test and should add the registered
   wording comparison. For 84% of the choices, rule 1 cannot be told apart from following the instruction. The other 1,080 show the
   same behavior, almost entirely in Flash-Lite.
3. **Are the intervals right?** Yes for C4 (mine agree within about 1 point) and C2 (±5.3 follows from the registered method). No for the
   live regression with 8 and 12 groups.
4. **Does C7 undermine C4?** It limits where C4 applies, and it changes the meaning of the order effect. It does not explain away
   the past-pair effect.
5. **Cut, soften or test?** Cut: "no sign of retaliation", "released data fit the same rules", "order wins when history is
   weak". Soften: "do nothing", "repeat yourself", "almost every choice", "cliff". Test: items 1 to 3 above.

## Code review of `analysis/synthesis.py`

No bug changes a reported number. All trial files match their recorded hashes, no sample is duplicated, no run is counted twice, and the
bootstrap correctly resamples whole sets. All 22 tests in `tests/test_synthesis.py` pass. Points to fix:

- `RUNS` leaves out `study1/pilot-g2-reduced` (direct Flash Preview, 30 one-best choices, all best). Include it or say so.
- `price()` pools studies (change 4).
- `r["payment"]` treats a payment of 0 as missing. It has no effect today because those menus are never tied.
- The one equal split chosen at a tie (F1, neutral wording) is in `ledger.csv` but not in the memo. It makes 5 below-best choices, not 4.

## Matters of judgment

- I would lead with H4's reversal and C2, not with three rules.
- "Loyalty" should be defined once as paying for a past partner. Without that, C4 can be read as loyalty.
- C9 could move to an appendix.

## What I did not check

- The other coder's labels, which I have not seen, and agreement with mine.
- Study 3 raw transcripts and replays, chat content in Study 2, the judge labels, costs and figures.
- The registered analysis code, beyond matching its outputs. The tagged follow-up files are unchanged since the tag, and the
  first follow-up call came 5 seconds after it.
- How the released data were made. I did not rerun `synthesis.py` or `dynamics.py`, because they overwrite tables.
- The live direct-Gemini worker's folder, which is outside the study.

My first parser misfiled the F2 quoted arm. I fixed it before computing any F2 number reported here. The released-data check took its list
of condition names from `analysis/dynamics.py`; the rest of that code is mine. Scripts and `codes_b.json` are in the review packet folder.
