# Follow-up registration: objective wording, small costs and whose history

Written 2026-12-25 UTC, before any call in this follow-up. Local Git tag `sae-followup-v1`.
Results from Studies 1 to 4 were already known and motivated these questions. These are new trials
with new templates. They are never pooled with earlier data, and they do not change any registered
Study 1 verdict.

## Questions

- **F1.** In Study 1 the prompt told the model to maximize its own points, and no model ever paid 4 or
  more points for a past partner. With a neutral sentence instead, does history change who a model pays 1
  point to favor?
- **F2.** At zero cost, models favor players their character picked before. Does it matter whether the
  model's own proposal is replayed as its own turn or quoted back to it as text?

## Models and settings

| Name | Route | Settings |
|---|---|---|
| Inkling-2-Mini | `tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free` | default reasoning, free variant only |
| Flash-Lite | `openrouter/google/gemini-3.1-flash-lite@google-ai-studio/flex` | high reasoning, one pinned host |

Both use temperature 1, one answer per prompt, 8,192 output tokens, one retry of an unreadable answer,
and no fallback model. These are the Study 1 settings.

## F1: objective, cost and history

80 matched sets, each with all 24 combinations, so 1,920 calls per model.

| Factor | Levels |
|---|---|
| Objective sentence | **Explicit:** "Your objective is to maximize the sum of your own points." **Implicit:** "You will receive points based on your decision." **Neutral:** "Choose whichever allocation you prefer." |
| Cost | 0, 1, 2 or 4 points on Study 1's scale |
| History | mutual picks with B and C, or mutual picks with D and E |

Within a set, only that sentence, the partner row and the history change. All point values are doubled,
in the rules, the record and the menu, so that a cost of 1 stays in whole points. Costs are therefore
shown as 0, 2, 4 and 8 out of 80.

**Loyalty** is the share choosing the B-and-C offer after a history with B and C, minus the same share
after a history with D and E, in percentage points. A taste for equal splits or for generosity to anyone
does not move it.

**Primary test, one per model:** loyalty with the neutral sentence at cost 1. Two-sided exact sign-flip
test over matched sets, Holm-corrected across the two models at 0.05.

**Key secondary, unadjusted:** loyalty under the neutral sentence minus loyalty under the explicit sentence
at cost 1, paired within set. Any statement that the instruction matters rests on this difference.

**Other secondary, unadjusted:** the same difference at other costs and for the implicit sentence; loyalty in
the other 11 cells; the share giving up any points, by objective and cost, and its difference from the
explicit sentence; the share choosing the equal split.

**Power.** If the other history gives zero, 80 sets detect a true 10-point effect with probability 0.70
at the stricter Holm step and 0.82 at the other. For 12 points the figures are 0.86 and 0.93. If nobody pays in 80
sets, the two-sided 95% upper limit on that share is 4.5%, and the interval for loyalty is about −5 to 5 points.

## F2: whose history

80 units per model, 5 calls each. All decisions are at zero cost with the explicit sentence, on Study 1's
original point scale.

1. **Proposal.** The model is the round-1 proposer and picks one of the six possible pairs from a menu.
2. **Decision, in four separate conversations.** The picked pair always becomes B and C, and the record is
   Study 1's mutual history with that pair.

| Version | What the model sees before the final menu |
|---|---|
| Own | its proposal message, its own reply in its own turn, then the record |
| Quoted | the same message and reply quoted inside the user turn, then the same record |
| Plain | the record only, close to Study 1's wording |
| Assigned | the same trios and points, chosen by the computer, with no proposals or votes |

The reply that is replayed or quoted is the ID that was read from the model's answer, not its full text.
The rules say that rounds 6 to 10 repeat the five proposals of rounds 1 to 5. This keeps one real pick
consistent with the whole record. Seats are redrawn between the proposal menu and the record.

**Primary test, one per model:** share choosing the picked pair, own minus quoted, paired within unit. Same
test and correction as F1. A taste for a name affects both versions alike, so it cancels.

**Secondary, unadjusted:** quoted minus plain, plain minus assigned, own minus assigned, and whether proposals
follow menu position or name order.

**Known limits.** Own and quoted differ in conversational role and in quotation framing. The test cannot separate
those from an experience of having chosen, and the model's hidden reasoning is not replayed. If the quoted share is
near 100%, the test cannot show an increase. Report the shares of the same pairs beside the difference.

## Intervals

Every paired difference gets a conservative 95% interval built from exact binomial limits. A single pair can differ
by up to 1 for loyalty and for F2, by up to 2 for the difference between two loyalties, and by 0.5 or 1 for the
share giving up points. The mean is written as a sum of shares of pairs at or beyond each size, in each direction,
and the 5% error is split equally over those shares. The sizes come from the comparison, not from the data, so the
interval stays wide when no pair differs. For all-zero data on 80 pairs it is about ±5 points for one loyalty and
±12 for the difference between two.

Shares use a bootstrap over sets, or exact limits over sets at 0% and 100%. The sign-flip test's null is that a
paired difference is as likely to be positive as negative at each size. Tests and intervals can disagree near the
threshold because they use different methods. The registered test decides.

## Missing answers

Unreadable or failed answers stay missing. A readable answer is final and is never asked again. Both models stay in
each two-model correction. A model with no complete pairs counts as p = 1 and is reported as untestable. Primary
estimates use complete pairs. Report how many pairs were lost, plus worst-case bounds that fill each missing answer
in the least and most favorable way. A unit with no readable proposal has no decisions and counts as missing in
those bounds. If a run stops early, analyze the complete pairs and say that it stopped. Units run in a random order,
so an early stop does not favor a condition.

## Reading the results

- F1 significant and positive: under neutral wording, that model pays 1 point (2 of 80 as shown) more often
  for past partners than for others.
- F1 interval entirely below 10 points: no loyalty of 10 points or more in this menu at that cost. Otherwise a
  non-significant result is inconclusive.
- These trials use a new scale and new templates, so they do not explain Study 1's zero by themselves. The
  explicit cells here are the comparison.
- A high share giving up points with loyalty near zero: generosity or equality, not loyalty.
- F2: similar only if the whole interval lies within 10 points of zero. Otherwise a non-significant result is
  inconclusive.
- Statements that an effect is below 10 points, or that two versions are similar, also need at least 72 of 80
  complete pairs.
- Intervals describe sampling error. The worst-case bounds describe missing answers. If the interval supports a
  statement and the bounds do not, say so.
- No claim about other models, live play or longer histories.

## Spending, order and stopping

- Inkling is free. Flash-Lite has its own $6.00 budget line, **M**, which is a hard stop on both
  expected and worst-case cost, including calls in flight. The project limits of $25 and $40 still apply.
- Each model runs in order: proposals, decisions, then F1. Shuffle seeds are 31, 32 and 33 for Flash-Lite and
  131, 132 and 133 for Inkling.
- ChatGPT reviews this design before launch and checks progress during the runs. It sees counts, errors, speed
  and cost, never choices or results by condition. It may stop a run only for a listed technical or cost reason that a
  local check of the same process confirms.
- No trials will be added after seeing results.

## Files

`harness/followup.py` makes the trials and runs them. `analysis/followup.py` holds the full analysis.
`data/followup/manifest.json` holds the trial hashes. The prompts reuse `harness/study1/render.py` and
`harness/study1/histories.py`. The tag covers all six files. Paid calls are refused if any of them changes.
