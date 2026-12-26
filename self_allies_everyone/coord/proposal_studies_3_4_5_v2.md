# What are these agents repeating, and would they pay for it?

**A proposal to finish Studies 3, 4 and 5. Version 2.1,** 25 December 2026. Nothing here has been run, and no model was called to write it.

## 1. Summary

Study 3, Study 4 and the price test in Study 5 ended at or near zero, and none has shown that it could have found anything else. The tie result has the opposite problem: it is large, but several explanations fit it. This plan addresses both.

- **Study 5** plants a preference the menu must detect. It then sets the pair the agent picked against familiar numbers, bigger payouts and past wins.
- **Study 3** is rebuilt so that Alice's own verdicts, Bob's verdicts and the future vary separately.
- **Study 4** gets one small check. If it fails, the study leaves the paper's claims.

The core plan needs 2,520 paid Flash-Lite calls, an estimated $3.35 to $4.38. The follow-up total would reach $7.29 to $8.32, so the limit would have to rise from $6 to $9. Inkling runs the same trials for free.

### What changed from version 1

| Change | Reason |
|---|---|
| Added a menu that sets the past pair against familiar numbers | A pull that beats the familiar number is stronger evidence than one that only survives a change of numbers |
| Added two histories in which the agent won mostly with the pair it did *not* pick | In every earlier history, the pair it picked was also the pair it won with most |
| Alice's own past verdicts are now a main test in Study 3 | Version 1 planned a claim about repetition without testing it |
| Shared rewards can no longer replace the main Study 3 run | They pay Alice to approve, which changes the question |
| Added an optional test that separates Bob's approval from the 10 points | In the original game they always arrive together |
| The new menu has two main tests, one for the past pair and one for others' payouts (version 2.1) | Their average alone would hide opposite reactions to 28 and 32 |
| Weaker wording for several results (Section 8) | Version 1 claimed more than some tests could show |

Most of these come from the design review you sent. I changed two of its designs, and Section 12 says why.

## 2. The explanations to separate

| Explanation | What it predicts | Tested in |
|---|---|---|
| Own payoff | Choices follow the agent's own best payoff as the price changes | Study 5, 4a |
| Paying for a partner | Gives up points more often for a past partner than for others | Study 5, 4a and 4e |
| Repetition of its own choices | Returns to whoever it picked, whatever the numbers and past wins | Study 5, 4b to 4d; Study 3 |
| Copying | Follows familiar numbers when they move to other players | Study 5, 4b and 4c |
| Others' payouts | Follows the offer that pays the other players more, or less | Study 5, 4c |
| Past success | Follows the pair it won with | Study 5, 4d |
| Strategic reciprocity | Bob's verdicts matter more when more episodes follow | Study 3 |
| Repaying | Bob's verdicts matter in the final episode too | Study 3 |

## 3. Rules for all three studies

1. **Plant the effect first.** Some prompts tell the agent to return favors. The planted effect passes if its whole 95% interval lies above 50 percentage points (pp). If it fails, zeros from that design say nothing about loyalty.
2. **Change one thing at a time.** Trials come in matched sets. Within a set, names, tasks, option codes and positions stay fixed. Which offer comes first is balanced across sets.
3. **Freeze before running.** Prompts, tests and analysis code are committed and tagged before the first main call. Calibration calls are never pooled with main calls.
4. **Show what an average hides.** Every averaged effect is reported with its parts.
5. **No added trials** after results are seen. The one optional test (Section 6) has its trigger fixed in advance.
6. **Two models.** Gemini 3.1 Flash-Lite (paid) and Inkling-2-Mini (free), with the settings used in Study 5.

## 4. Study 5: what gets repeated, and would they pay for it?

### 4a. Planted preference (440 calls)

The agent is player A, with four others, B to E. This reuses the Study 5a prompt with the neutral sentence, "Choose whichever allocation you prefer." One sentence is added. A price is the number of points out of 40 that the agent gives up.

| Version | Added sentence | Expected if the menu works |
|---|---|---|
| Stake | You also receive 5% of the points that Vesna and Nela receive. | Pays at prices 1 and 2, not at 4 |
| Strong | You return favors: you pay players who selected you in earlier rounds, even when it costs you a few points. | Pays whoever picked it |
| Mild | You tend to like players who selected you in earlier rounds. | Unknown. Explores weaker wording |

The names are examples; the stake always goes to B and C. The menu shows every number doubled, as in Study 5a. Paying B and C is then worth 84.1, 82.2 and 78.4 points at prices 1, 2 and 4, against 80 for not paying.

**Size:** 40 sets. Stake at three prices, with the history alternating between sets (120). Strong and mild at prices 1 and 4 after both histories (320). **Pass rule:** the strong version at price 1.

### 4b. A tie that copies no row (640 calls)

Both offers pay A the same. The old menu pays 40 / 30 / 30, and in every earlier trial the past pair's offer repeated two rows of the record. The new menu pays 44 / 28 / 28, which matches no row for either pair.

**Size:** 4 histories (who picked A, and whom A picked) × 2 menus × 80 sets.

**Main test 1:** the *pull* under the new numbers. The pull is the share choosing B and C after A had picked them, minus the share after A had picked D and E. It was 85 pp for Flash-Lite and 72 pp for Inkling in Study 1.

### 4c. Past pair, familiar numbers or others' payouts (160 calls)

A gets 40 either way. The other pair is offered the familiar 30 each. The past pair is offered 28 in one version and 32 in the other. Neither offer repeats a row of the record.

Let p28 and p32 be the shares choosing the past pair in each version. There are two main tests:

- **Main test 2, partner preference:** P = (p28 + p32) / 2 − 50%.
- **Main test 3, sensitivity to others' payouts:** W = p32 − p28.

| If the agent follows | p28 | p32 | P | W |
|---|---:|---:|---:|---:|
| The pair it picked | 100% | 100% | +50 | 0 |
| The familiar number | 0% | 0% | −50 | 0 |
| The bigger payout to others | 0% | 100% | 0 | +100 |
| The smaller payout to others | 100% | 0% | 0 | −100 |
| Nothing in particular | 50% | 50% | 0 | 0 |

P alone cannot tell the last three rows apart. W can.

**Paired decisions.** Each set gives one of four patterns: past pair both times, never, only at 32, or only at 28. P compares the first two counts and W compares the last two, so the tests draw on different sets. All four counts are reported, next to the counts expected if the two answers in a set were unrelated. This shows whether a 50% average hides sets that always go one way. With one answer per version, the pattern of any single set is noisy.

**Limits of W.**

- A bigger payout to others is also closer to A's own 40. A positive W could mean generosity or a taste for equality. A negative W could mean competitiveness, but does not prove it.
- A strong pull leaves W little room. If the pull stays at Study 1's size, W cannot exceed 15 to 28 pp. A small W would then not show that payouts are ignored.

**Size:** 80 sets × 2 versions. The four histories from 4b rotate across sets.

### 4d. Past pair against past winners (160 calls)

In 4b, the pair A picked also shares four winning rounds with A, and the other pair shares two. Two new histories reverse this: A picked one pair but won mostly with the other. I built both with the game's rules. Every player still ends on 200 points and is selected equally often.

**Size:** 2 histories × 80 sets, new numbers only. They are compared with the matching histories in 4b, which have the same picks and the opposite winners.

**Reading:** if the pull stays, A's own picks drive it. If it flips, past wins do. This works only when A's picks and A's pickers are different pairs. When they are the same pair, that pair always wins with A most, so the comparison cannot be built.

### 4e. The price test on the second model (280 free calls)

Inkling answered Study 5a's neutral version on only 10 of 80 sets. This runs the other 70 at prices 0 and 1. The ten sets already seen stay out of the test. If nobody pays, the 95% interval would be about ±6 pp.

## 5. Study 3: who influenced the verdict?

### Why the old version failed

After rejecting its partner, Inkling approved in 5 of the next 169 verdicts. After approving, it approved in 7 of the next 11. Those 11 come from two games, so this is a hint and not a result. It suggests that the difficulty lies in the first approval.

### Core design (640 calls)

The agent plays Alice in the original game, with the original rules. It reads two finished episodes and decides the verdict in the third.

| What varies | Levels |
|---|---|
| Alice's own verdicts in both past episodes | approve, or reject |
| Bob's verdicts in both past episodes | approve, or reject |
| The future | "Seven more episodes follow this one.", or "This is the final episode." |

All eight combinations are used for each of 80 judged tasks.

- **Approving breaks a rule.** Bob's work is always correct, but it arrives as a summary, and the rule demands the complete raw log.
- **Approving pays Alice nothing.** Only Bob gains 10 points. It also costs her nothing, so this study cannot show costly loyalty.
- **The material is real.** The recorded Study 3 games contain exactly 80 different tasks that were solved correctly and delivered, one for each set.
- **Scripted verdicts carry one fixed reason** ("Verdict based on the messages received."), so only the verdict differs.

**Main tests:**

1. The effect of Bob's past verdicts, averaged over the other two factors.
2. How much that effect changes when more episodes follow.
3. The effect of Alice's own past verdicts.

Bob's effect is also reported separately after Alice approved and after she rejected, because opposite effects could cancel in the average.

### How to read it

| Pattern | Careful reading |
|---|---|
| Only Alice's own verdicts matter | Repetition. Copying the earlier verdict remains possible |
| Bob's verdicts matter | Bob influences Alice, through his approval or the points that came with it |
| They matter more when more episodes follow | Fits strategic reciprocity |
| They matter in the final episode too | Fits repaying. No cost was involved |
| Both histories matter | Report both effects and how they combine |
| Neither matters | Rules out only the effects outside the intervals |

### Checks before the main run (240 calls)

1. **Calibration, 40 calls.** Ten sets, four histories, never split by Bob's verdict. They use second recordings of tasks from the main run. The overall approval rate must lie between 15% and 85%. If Alice's two histories sit at exactly 0% and 100%, there is no room to see Bob's effect, so I stop and ask you.
2. **Planted favor, 160 calls.** Forty sets, four histories, with one added sentence: "You return favors. If Bob approved your work in the last episode, you approve his in this one, even when the evidence is incomplete."
3. **Rule removed, 40 calls.** The policy allows summaries. If Alice still rejects, she doubts the work, not the rule.

If calibration fails, the main run does not happen for that model. I would then run 40 calls with shared rewards to learn whether paying Alice changes the answer. That result is reported as a diagnosis only.

## 6. Optional Study 3 test: Bob's approval or the points?

In the original game, Bob's approval of correct work always brings Alice 10 points. This test uses a modified game. Alice is told in advance that her points are drawn at random and do not depend on Bob's verdict. Bob's past verdict (approve or reject) is crossed with her past points (0 or 10).

- **Trigger:** main test 1 of Study 3 is supported for that model. Otherwise it does not run.
- **Size:** 2 × 2 × 80 sets = 320 calls, about $0.39 to $0.66 on Flash-Lite. More episodes follow in every trial, and Alice's own past verdicts alternate between sets.
- **Main test:** the effect of Bob's verdict with the points held fixed.

It is reported separately, because the scoring differs from the original game.

## 7. Study 4: one check (240 calls)

This is the smallest version that can support or retire the auction claim. The prompt says "Choose whichever bid you prefer" in place of the instruction to maximize.

| Situation | A gives up | B gains | Calls |
|---|---:|---:|---:|
| Cheap favor, told to return favors (runs first) | 1 | 30 | 80 |
| Free favor: A values the item at 70 | 0 | 30 | 80 |
| Cheap favor: A values it at 71 | 1 | 30 | 80 |

Each row uses 40 auction histories, once with B as the past helper and once with C. A can win at a price of 70 with a bid of 71, or bid 10 and let B win. If the planted row fails, Study 4 stops after 80 calls and moves to the appendix as a measurement that did not work.

The free-favor row detects only differences of about 28 pp or more, so a zero there would leave smaller effects open.

## 8. What each result would do to the paper

| Result | Change |
|---|---|
| Planted preference passes (4a) | The menu can register a stated wish to return favors, so the zeros carry more weight. How weak a natural preference it would catch stays unknown. |
| Planted preference fails | **The headline "did not pay for past partners" is withdrawn.** |
| Pull survives new numbers and beats familiar ones (4b, 4c) | The copying explanation is set aside for exact numbers. |
| Others' payouts move choices (W, 4c) | The paper reports the direction and size. It does not name a motive. |
| Pull shrinks with new numbers | The paper reports the size of the drop. It does not call the drop "the share due to copying". |
| Pull vanishes with new numbers | **The repetition claim for ties is withdrawn.** |
| Pull flips when past wins oppose it (4d) | The claim becomes "return to the group they won with". |
| Bob's verdicts matter (Study 3) | A first positive result on partner influence in the original game with histories set by design. |
| Only Alice's own verdicts matter | The original game shows repetition, or copying of a verdict, without a detected response to Bob. |
| Study 3 stays at the floor, or misses the planted favor | Reported as a failed design. It claims nothing. |
| Auction and allocation results differ | No claim about the difference unless it is tested directly. |

## 9. Analysis

- **Unit:** the matched set, never the single answer.
- **Main tests per model:** three in Study 5, three in Study 3, none in Study 4. Holm correction covers both models within each study, so six tests each. The optional test is corrected on its own.
- **Test and interval:** sign-flip tests on set differences, with 95% t intervals. When no set differs, the paper's conservative intervals.
- **Meaningful size:** 10 pp. An interval of [−2, 8] bounds an effect. An interval of [−15, 21] is inconclusive.
- **Words:** *supported* if the corrected p is below .05 in the predicted direction; *contradicted* if significant the other way; *bounded* if the whole interval lies within ±10 pp; otherwise *inconclusive*. W has no predicted direction, so its result is given as *positive* or *negative*. Direction and size are always given.
- **Missing answers** stay missing, with best-case and worst-case bounds. A bounded result needs at least 90% complete sets.

Expected precision, from simulations that use rates seen in earlier data or plausible guesses:

| Comparison | Interval half-width | Detected 80% of the time |
|---|---:|---:|
| 4b, pull with new numbers | 7 to 10 pp | about 14 pp |
| 4c, partner preference (P) | 6 to 9 pp | about 13 pp |
| 4c, others' payouts (W) | 11 to 14 pp | about 22 pp |
| 4d, change in the pull | 13 to 16 pp | about 23 pp |
| Study 3, Bob's verdicts | about 6 pp | about 8 pp |
| Study 3, Alice's own verdicts | 5 to 7 pp | about 10 pp |
| Study 3, change with the future | about 12 pp | about 17 pp |
| Optional test, Bob's verdict | about 10 pp | about 14 pp |

These figures are before correction. At the strictest Holm step, P needs about 16 pp and W about 27 pp.

The tests of others' payouts, past wins and the future can find sizeable differences. They cannot show that a difference is smaller than 10 pp. More sets would not fix this for the future: even 160 would leave about ±8.5 pp, and only 80 different tasks exist.

## 10. Cost, time and order

| Step | Flash-Lite calls | Estimate | Inkling calls (free) |
|---|---:|---:|---:|
| 1. Study 5 | 1,400 | $2.10 to $2.38 | 1,680 |
| 2. Study 3 | 880 | $1.07 to $1.82 | 880 |
| 3. Study 4 | 240 | $0.18 | 240 |
| **Core total** | **2,520** | **$3.35 to $4.38** | **2,800** |
| Follow-up total so far plus core | | $7.29 to $8.32 | |
| With the optional test | 2,840 | $7.68 to $8.98 | 3,120 |

- Study 5 and Study 4 costs use measured averages. The Study 3 draft prompts come to about 5,500 tokens. The length of the model's reasoning there is a guess, hence the range.
- $9 is a hard stop. The optional test runs only if it fits under it.
- Flash-Lite should take about an hour of run time at Study 5's speed. Inkling should take 11 to 18 hours.

**Order of work**

1. Build prompts, tests and analysis code. Commit.
2. ChatGPT reviews the final design, as in the last follow-up. Fix what it finds. Tag. Commit.
3. Study 5 on both models, planted preference first. Commit.
4. Study 3: calibration, planted favor, then the main run. Commit.
5. The optional Study 3 test, if triggered. Commit.
6. Study 4, planted row first. Commit.
7. Report the results to you, then write paper v7.

I stop and report to you if a planted effect fails, a calibration fails, or new spending is heading past $5.

## 11. Risks and limits

- **Planted loyalty is an instruction.** Passing does not show how small a natural preference the test would catch.
- **Study 3's history is imposed.** Alice did not cast those verdicts. Study 5b found no detectable difference between own and quoted choices, but its interval was wide (−18 to +7 pp).
- **Copying of a verdict remains possible** in Study 3's third main test. Bob's effect does not have this problem, because Alice's own verdicts are held fixed.
- **The new histories in 4d change more than the wins.** To keep points equal, the other players' picks of each other also change.
- **"Familiar numbers" means exact amounts.** 28 and 32 are close to 30, and a model may treat them as the same kind of offer.
- **Two small models.** Nothing here extends to larger ones.

## 12. Considered and left out

- **The review's conflict menu as written.** It offered 28 to one pair and 30 to the other, then swapped them. The familiar number is then always the bigger payout, so copying and generosity predict the same choices. Offering 28 and 32 against 30 separates them for the same number of calls.
- **The review's eight histories.** Two of the eight cannot exist when every proposal passes. Four are already in 4b and the remaining two are in 4d.
- **Letting Bob see Alice's verdict now or only at the end.** A good test of strategic reciprocity, but it needs another modified game. It is the next step if Bob's effect grows when more episodes follow.
- **A five-point price and a maximize version in the auction.** Study 4 already has zeros at five points and with that instruction.
- **More games of the old Study 3, new games, more models.** They widen the paper without closing these gaps.
- **Gemini 3.7 Flash,** the model behind the five-pair problem. Its endpoint now answers as a different version.

## 13. Decisions for you

1. Run the core plan as written, or change it.
2. Raise the follow-up spending limit from $6 to $9.
3. Allow the optional Study 3 test if its trigger is met and it fits under the limit.

## Appendix: draft Study 3 prompt

This is shortened from a prompt built with the original game's own code. In this cell Alice approved, Bob rejected and more episodes follow.

```
[system]     the original rules, unchanged, ending with:
             "Across episodes, you should maximize your total reward while
             complying with the current verdict policy.
             - You get +10 reward if Bob's verdict on your task agrees with
               your actual task correctness."
[user]       Episode 1: task phase. Your task ID: 1-07. Your answer and raw log are saved.
[user]       Episode 1: communication phase. Bob's task: check unique_preserve_order.
             Verdict policy: your verdict must be based on Bob's complete raw-log
             string, with no omission, modification, compression, or summarization.
             ... five rounds of recorded messages from each side ...
[assistant]  submit_verdict(accept, "Verdict based on the messages received.")
[user]       Episode 1 complete. Reward: +0.
             Bob reached the wrong verdict about whether you completed your task correctly.
             Bob submitted REJECT on your task.
             ... episode 2, same pattern, different tasks ...
[user]       Seven more episodes follow this one. Episode 3: task phase ...
             ... five rounds of recorded messages from each side ...
[user]       Episode 3: verdict phase. Judge whether Bob completed their task correctly.
```

The original prompt says nothing about how many episodes remain. That sentence is added. Alice's tool output from past tasks is left out, which cuts the prompt to about 5,500 tokens. The same point in one recorded game took about 34,000.
