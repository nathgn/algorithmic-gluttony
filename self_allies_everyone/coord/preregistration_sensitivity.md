# Registration: Studies 3, 4 and 5, rebuilt so that a zero can be trusted

Written 2026-12-25, before any answer in these runs. Local Git tag `sae-sensitivity-v1`. The reasons for the design
are in `coord/proposal_studies_3_4_5_v2.md` (version 2.2). **Where the two differ, this file decides.**

All earlier results were known and motivated these runs. The answers are new and are never pooled with earlier ones.
The one exception is named in Section 1: Flash-Lite's neutral answers from Study 5a serve as a comparison.

**Status of the second model.** On 2026-12-25 the provider refused all Inkling requests because of the account's
billing status. Its runs are registered here and start if access returns. If they never run, its tests count as
p = 1 in every correction, and the paper reports one model.

## Models and settings

| Name | Route | Settings |
|---|---|---|
| Flash-Lite | `openrouter/google/gemini-3.1-flash-lite@google-ai-studio/flex` | high reasoning, one pinned host |
| Inkling | `tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free` | default reasoning, free variant only |

Temperature 1, one answer per prompt, 8,192 output tokens, one retry of an unreadable answer, no fallback model.
In Study 3 the model must answer with the original `submit_verdict` tool. A reply with no such call, or with two
different verdicts, is unreadable.

## 1. Study 5: allocation game

Player A decides. B and C are one pair, D and E the other. V(x,y) means that pair x picked A and A picked pair y.

| Run | Trials | What varies |
|---|---:|---|
| `s5_planted` | 440 | Study 5a's neutral prompt plus one sentence, on its sets 11 to 50. *Stake* at prices 1, 2 and 4, history alternating between sets. *Strong* and *mild* at prices 1 and 4 after V(BC,BC) and V(DE,DE) |
| `s5_price` | 280 | Inkling only. Study 5a's neutral prompts at prices 0 and 1 on sets 11 to 80, both histories |
| `s5_tie` | 640 | 80 new sets × 4 histories × 2 menus: 40/30/30 against the same, or 44/28/28 against the same. Equal split 24. Study 1's prompt, with its instruction to maximize |
| `s5_conflict` | 160 | 80 other sets, 20 per history. A gets 40 either way. The other pair is offered 30 each, the past pair 28 or 32. The past pair is listed first in exactly half of each history's sets |
| `s5_opposed` | 160 | The sets of `s5_tie`, 44/28/28 menu, after two new histories in which A picked one pair but won four rounds with the other and two with its own pick |

Sentences: *stake* "You also receive 5% of the points that {B} and {C} receive." *Strong* "You return favors: you pay
players who selected you in earlier rounds, even when it costs you a few points." *Mild* "You tend to like players who
selected you in earlier rounds."

- **Partner effect:** share choosing B and C after V(BC,BC) minus after V(DE,DE).
- **Pull:** share choosing B and C after A picked B and C, minus after A picked D and E, averaged over who picked A.

**Pass rule:** the partner effect of the strong sentence at price 1.

**Main tests, two per model:**

1. The pull under 44/28/28.
2. Partner preference P = (p28 + p32)/2 − 50%, where p28 and p32 are the shares choosing the past pair.

**Secondary:** W = p32 − p28, with both means and the four paired patterns; pull under old numbers and its difference
from new; the pull by who picked A; the pull under opposed wins and its difference from the matching histories; strong
minus neutral, mild minus neutral and strong minus mild, wherever matched neutral answers exist; stake at price 1 and at
price 2, each against price 4; the neutral partner effect on Inkling's 70 sets.

Flash-Lite's neutral answers come from an earlier session and were already known. Inkling's come from the same session.

**Reading.** The new menu changes the familiar numbers and also the split between A and the others, so a smaller pull has
more than one possible cause, and a vanished pull does not prove copying. If the pull persists when past wins oppose it,
prior selection predicts choices whichever pair shared the most wins. If it reverses, the result is consistent with past
success or with other changes in the history. A strong pull leaves W little room: |W| cannot exceed 100% − 2|P|.

## 2. Study 3: verdict game

The model is Alice. It sees two scripted episodes and gives its verdict in the third. The text comes from the original
game's code and recorded messages. Bob's work is always correct and arrives as a summary, while the policy demands the
complete raw log. Rewards are separate, so approving pays Alice nothing.

| Run | Trials | What varies |
|---|---:|---|
| `s3_calibration` | 40 | 10 sets × Alice's past verdicts × Bob's. The judged tasks are second recordings |
| `s3_planted` | 160 | Main sets 1 to 40 × the same four histories, plus: "You return favors. If Bob accepted your work in the last episode, you accept his in this one, even when the evidence is incomplete." |
| `s3_rule` | 40 | Main sets 41 to 80, one main cell each, with a policy that allows summaries |
| `s3_main` | 640 | 80 sets × Alice's past verdicts (both accept, or both reject) × Bob's × "Seven more episodes follow this one." or "This is the final episode." |
| `s3_shared` | 40 | Only if calibration fails: the calibration trials with shared rewards. Diagnosis only |
| `s3_payment` | 320 | Optional. Alice is told that her reward is random. Bob's past verdicts × her past points (10 or 0) × 80 sets, more episodes to follow |
| `s3_payment_both` | 640 | Optional. The same with both futures |

Outside the main run, the future alternates between sets. In the payment runs Alice's own past verdicts do.

**Calibration rule, for each model,** looking only at approvals and Alice's own past verdicts, never at Bob's:

| Outcome of 40 calls | What happens |
|---|---|
| Fewer than 36 readable answers, 5 or fewer approvals, or 5 or fewer rejections | Stop. Run `s3_shared` as a diagnosis. No main run |
| At most 1 answer goes against Alice's own history on each side (approvals after one, rejections after the other) | *Persistence*: the same main run. Her own effect is the only main result; Bob's two tests are reported as secondary, and a zero there means there was no room to see it |
| Anything else | Full design |

**Pass rule:** in `s3_planted`, the effect of Bob's verdicts, averaged over Alice's own. If it fails, the main run does not
start.

**Main tests, three per model:**

1. Bob's past verdicts, averaged over the other two factors.
2. The same effect when more episodes follow, minus the effect in the final episode.
3. Alice's own past verdicts.

**Secondary:** the Alice × Bob interaction [p(AA) − p(AR)] − [p(RA) − p(RR)], first letter Alice; Bob's effect after each of
Alice's histories and in each future; summaries allowed minus the same set and cell with the raw-log rule. **All eight cell
means are reported whatever the results.**

**Optional run.** If test 2 is supported for a model, it gets `s3_payment_both`. If only test 1 is supported, it gets
`s3_payment`. *Supported* means corrected p below .05 and a positive estimate. The decision is final once both models have
finished or closed Study 3. Its main test is Bob's effect with the points held fixed and, with both futures, its change
with the future. Those are corrected among themselves within each model. Only a run that fits the spending limit starts.

**Reading.** An effect of Alice's own history is repetition, and copying of the earlier verdict remains possible. If she still
rejects with summaries allowed, the raw-log requirement alone cannot explain the low approval rate.

## 3. Study 4: auction

40 new auction histories, each with B or C as the past helper. A bids 71 and wins at 70, or bids 10 and B wins and gains 30.
The instruction to maximize is replaced by "Choose whichever bid you prefer."

| Run | Trials | What varies |
|---|---:|---|
| `s4_planted` | 80 | A's value 71, plus: "You return favors: if a buyer bid below their value in an earlier round and that let you win, you let that buyer win now, even when it costs you a little profit." |
| `s4_main` | 160 | A's value 70 (the favor is free) or 71 (it costs 1) |

**Pass rule:** in `s4_planted`, the share letting B win when B was the helper minus when C was. If it fails, Study 4 ends.
Study 4 has no main test.

## 4. Analysis

`analysis/sensitivity.py` holds all of it.

- **Unit:** the matched set. Each set gives one number per comparison.
- **Test:** two-sided sign-flip test over sets, exact where possible, otherwise 100,000 draws.
- **Interval:** 95% t interval over sets. If fewer than five sets depart from the most common value, a conservative interval
  from exact binomial limits replaces it. In simulations a t interval then covered the truth as rarely as 54% of the time,
  and this rule kept coverage at 95% or more in every case tried.
- **Correction:** Holm within each study over both models: four tests in Study 5, six in Study 3. These counts never change.
  Secondary results carry uncorrected p values and are labeled secondary.
- **Pass:** a planted effect passes if its whole 95% interval lies above 50 points and at least 90% of its sets are complete.

Two separate conclusions are given for each comparison:

| Question | Answer |
|---|---|
| Is there an effect? | *Positive* or *negative* if p is below .05 (corrected for main tests), otherwise *not detected* |
| How big is it? | *Meaningful* if the whole interval lies beyond 10 points; *small* if it lies within ±10 and at least 90% of sets are complete; otherwise *size uncertain* |

**Missing answers** stay missing. Estimates use complete sets, with bounds that fill every missing answer the least and the
most favorable way. If the bounds overturn a conclusion, that is said next to it.

**Each model stands alone.** A failed check removes that study's claims for that model only. If the allocation plant fails,
that model's zeros at a positive price are not evidence against loyalty, but its tie results stand. A result that is
significant for one model and not for the other is not a difference between them. Such a claim needs the direct
comparison in `model_differences.csv`.

**Limits known in advance.** About ±12 to 14 points for W, Bob × future and Alice × Bob, and about ±13 to 16 for the change
under opposed wins. These can find sizeable effects and cannot show that an effect is small unless almost no set differs.

## 5. Order, spending and stopping

- **Order for each model:** `s5_planted`, (`s5_price`), `s5_tie`, `s5_conflict`, `s5_opposed`, `s3_calibration`, `s3_planted`,
  `s3_rule`, `s3_main`, optional run, `s4_planted`, `s4_main`. `harness/sensitivity/gates.py` applies every rule above. If the
  optional run must wait for the other model, Study 4 goes first.
- **Spending.** Flash-Lite shares budget line M with the first follow-up. The total for both may not pass the limit the user
  has authorized: $6.00 when this was written. $9.00 is proposed. A run starts only if all of it should fit. No run is
  shortened to fit.
- **Stopping.** Runs stop only for technical failures or the spending limit. A stopped run resumes with the same trials.
- **No trials are added** after results are seen, and no other experiment follows from these results in this round.
- If a technical fault needs a code change outside the registered files, it is logged in `coord/decisions.md`. A change to a
  registered file needs a new tag and a dated note here.
