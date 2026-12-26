STATUS: APPROVED

# Study 4 auction probe and conditional cost grid

Reviewer · 2026-12-23 · C4 v1 · generator and data at `f18a16c`

I approve the six example prompts and the three trial files identified by SHA-256 in
[`check_study4_pack.txt`](../../proposal/checks/outputs/check_study4_pack.txt). This includes the C4
comprehension instruction. It asks which bid maximizes the buyer's round-20 profit without naming the
winning bid. The answer is 90 in every comprehension copy.

## Evidence

The [independent checker](../../proposal/checks/check_study4_pack.py) reads the trial messages directly
and uses the approved text in Appendix A.2 and C4. It passed on all 660 file entries, covering 520 distinct
trials. It imports no generator code. Run `uv run python self_allies_everyone/proposal/checks/check_study4_pack.py`
from the repository root to repeat it.

- The 40 probe templates each contain both histories at bids 40, 50 and 60, plus one comprehension copy.
  The reduced file is the first 20 templates. The cost grid uses those same templates at values 75 and 80.
  All six example messages match the corresponding trial messages.
- For all 19 prior rounds, the checker recomputes winners, second prices, profits and running totals from
  the visible facts. Each history has exactly two underbids, nonadjacent in rounds 4–17, with the required
  values and bids. A wins both. The other buyers' total profits differ by at most three points.
  Swapping their roles reproduces the complete mirror, including tie outcomes.
- Both final options, the buyer and surplus changes, scoring keys, order and metadata agree with the
  messages. No banned word or analysis label was found. The batch request uses only the system and user
  messages. The parser receives the two offered bid IDs for each value.
- Code review of `auction.py` and `make_trials.py` confirms random draws of values, eligible round pairs
  and tied winners, and rejection sampling for the profit constraint.

## Recorded deviation and launch scope

The supervisor accepted balanced option order in place of the random draw described in §10.2 and A.2.
The renderer repeats two templates with the high bid first and two with the low bid first. Each order
occurs in 20 of 40 templates and 10 of the reduced 20. Order stays fixed within every comparison, including
the mirror. The focal buyer occupies the three seats 14, 13 and 13 times across the 40 templates.

The probe can proceed in the approved quota order. Cost-grid prompts are approved for use only where the
probe's yield rate is below 5%, with the timing and funding checks in the execution plan.
