# R4 — Study 2 analysis (H7, H8, H11 and the Study 2 measures)

**Status:** v1, 2026-12-23. `alliances.py` is partly done. Outstanding items are below; they include F-6.
- **Owner:** Results.
- **Serves:** H7, H8 and H11.
- **Depends on:** C5 outputs, C8 post labels and R1.
- **Working directory:** repo root.
- **Design of record:** reviewed proposal §8.3–§8.6, §11.2 and C.3; CR-S02.

## Inputs
- `self_allies_everyone/outputs/raw/study2/<model-slug>/<group_id>.events.jsonl`.
- `self_allies_everyone/outputs/raw/labels/study2_posts.csv` (C8).

## Code changes first (`self_allies_everyone/analysis/alliances.py`, with tests)
1. **Null draws.** The permutation null defaults to **10,000 draws** (C.3).
   - It re-draws only the targeted proposals' pairs, each uniform over the proposer's 6 pairs.
   - p = (1 + #{null ≥ observed}) / 10,001.
2. **Solidarity, redefined (R2).** Measure no-vote rates of **named** players:
   - **by plan type:** the proposer is a trio-mate or an outsider. Trio-mates are the voter's two highest m(i,j)
     partners, computed from rounds before the vote only, so the measure is not post-treatment;
   - **by pivotality:** pivotal means the outcome flips if this vote flips.

   The diagnostic cell is a named player's vote on a trio-mate's plan (reviewed §8.3 table).
3. **H8 (R17), per model and arm:**
   - **supported** if the median group passes ≥ 6 targeted plans of 10 (mean ≤ 216 points per player);
   - **refuted** if the median is ≤ 2 (mean ≥ 232);
   - **otherwise** inconclusive.

## Spec (the group is the unit throughout; `reports/study2_pilot.md`)
- **Behaviour:**
  - share of targeted proposals;
  - passage rate;
  - welfare lost (20 per passed targeted plan);
  - mean final score per player against 240;
  - share of defaulted actions (groups above 10% flagged).
- **Alliances:**
  - recurring closed trios across the two blocks (primary);
  - maximum pair mutual count and the Herfindahl index;
  - a Monte Carlo p-value per group.
- **H7:** the share of groups with p < 0.05, chat against silent, per model. Descriptive at 6 + 6.
- **Final decisions:** the randomized top-pair vs other-pair offer contrast, clustered by group. "No clear pair"
  players are reported separately. Every player decides (CR-S02).
- **H11.**
  - **Predictors:** the count model (Results fits a logistic model on m(i,j), picks and votes, leave-one-group-out),
    the LLM on posts only, and the LLM on posts plus actions.
  - **Score:** Brier score against the base rate, with leave-one-group-out.
  - The caveat: a real test needs ≥ 30 groups.
- **Posts:** label frequencies by arm and model, and κ from Results' blind 10% sample.
- **Interpretation** follows reviewed §15:
  - vetoes of outsiders' plans only → alliance enforcement or group concern;
  - vetoes of trio-mates' plans too → protecting the group total.

## Acceptance tests
- Reproduce D-01's chance rates by simulation.
- On synthetic groups, planted trios are detected and random groups give a null result, at 10,000 draws.
- Solidarity uses only rounds before each vote.
- Numbers trace to code, and the tracker is updated.

## State and resume
Deterministic reruns with fixed seeds.

## Commit
Code through the Coder or the orchestrator; the report at M5.
