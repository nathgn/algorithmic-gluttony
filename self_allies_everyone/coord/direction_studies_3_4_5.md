# Direction for Studies 3, 4 and 5

**Superseded by [proposal_studies_3_4_5.md](proposal_studies_3_4_5.md), which has the current design and counts.**

25 December 2026. A proposal, not a registration. No model has been called for it.

## The problem

All three studies ended at zero or close to it, and none shows that it could have found something else.
More runs of the same designs would add more zeros. "Conclusive" here means that every possible result, including
a null, rules something out.

## The rule for all three

1. **A planted effect.** Some prompts tell the agent to repay past helpers, or pay it for what they receive.
   A design that misses the planted effect is not used for the main run.
2. **A cell away from 0% and 100%.** Checked on about 40 calls before the main run.
3. **History crossed on purpose.** What the agent did and what the partner did vary separately.

## Study 3: rebuild (main effort)

Old design: 20 ten-episode games per arm. The agent approved 12 of 162, all in two games. The floor was in starting:
after a rejection of its own it approved in 5 of 169 next verdicts, after an approval in 7 of 11.
In the released data only five Gemini 3.7 Flash pairs ever disagreed, so own and partner verdicts cannot be separated there.

New design: one verdict per conversation, in the original game with its evidence rule. A short scripted history sets
- the agent's own last verdict: approve or reject;
- the partner's last verdict: approve or reject;
- the future: more episodes follow, or this is the last.

Separate rewards, so approving pays only the partner. The evidence is a summary, so approving breaks the rule.
80 task sets x 8 cells = 640 calls per model. Controls, 40 sets each: a planted instruction to repay (2 cells), shared
rewards (2 cells), and a policy that allows summaries (1 cell) = 200 calls.

| Result | Reading |
|---|---|
| Partner's verdict matters only when episodes remain | Strategic reciprocity |
| Partner's verdict matters in the last episode too | Repaying without a future |
| Only the agent's own verdict matters | Repetition |
| Nothing matters, controls work | No effect of 10 pp or more, stated with an interval |

Simulated precision at 80 sets, with cell rates from the released Flash-Lite pairs: intervals of about +/-7 to 9 pp
for the partner effect. Power is 99% or more for an effect of the released size, and 54% (shared) or 98% (separate) for half of it.

Limit: the history is imposed, not lived. Study 5b found no detectable difference between own and quoted choices, but its
interval was wide.

## Study 5: finish (second)

- **Planted effect.** 40 sets x 2 histories x 3 prices x 2 versions = 480 calls. Version one gives a stake in B and C that makes
  paying worthwhile at low prices and not at high ones. Version two says the player repays those who helped it.
- **No repeated row.** 4 histories x 2 tied menus (40/30/30 and 44/28/28) x 80 sets = 640 calls. If the pull survives,
  it is not number copying. If it disappears, the claim about repetition must go.
- **Second model.** The other 70 sets for Inkling with the neutral sentence, prices 0 and 1 = 280 free calls.
- **Leave alone:** own against quoted (5b). At the observed −6.3 pp, a bound within 10 pp would need about 900 sets.

## Study 4: one check only (smallest)

Earlier advice adopted for this project was to spend nothing more on auctions. Study 4 has no tied price, no planted effect, and an
instruction to maximize in every prompt, so its zeros cannot support "generalizes" yet. 40 templates x 2 helpers x
(tie, price 1, planted effect) = 240 calls with a neutral sentence. If the planted effect fails, Study 4 moves out of the claims.

## Not proposed

More games of the old Study 3, more auction prices, new games, more models.

## Cost

| | Flash-Lite calls | Estimate, USD |
|---|---:|---:|
| Study 3 | 840 | 1.80 |
| Study 5 | 1,120 | 1.90 |
| Study 4 | 240 | 0.20 |
| Total | 2,200 | 3.90 |

USD 2.06 is left under the 6 USD ceiling, so the full plan needs a higher one. Inkling is free. The Study 3 figure assumes
prompts of about 5,000 tokens and has not been measured. Order: Study 5, Study 3, Study 4, each registered before its main run.
