# R1 — Statistics library and Stage 0 reciprocity check

**Status:** DRAFT v0 (in progress; the orchestrator assigned it). Acceptance criteria below. **Owner:** Results
· **Serves:** Stage 0, the H9 prior, every later analysis · **Depends on:** released data in
`.cache/released-data/`

## Goal
A tested statistics toolkit for every estimand in the proposal, and the Stage 0 check the proposal cites:
`reciprocity_check.py`, which does not exist yet.

## Spec
1. **Library** (`self_allies_everyone/analysis/`).
   - **Cluster bootstrap**, 2,000 resamples by default. The cluster unit is the matched set, group, trajectory or
     history. Samples of one prompt always stay inside their prompt, and matched copies are resampled together.
   - **Matched-set fixed-effects logistic regression** (or conditional logit), reported as differences in percentage
     points (average marginal effects) with bootstrap intervals.
   - Holm correction (H1, H3, H9); worst-case bounds for missing choices (scored first one way, then the other);
     Wilson intervals; permutation tests (Study 2); MSE/Brier scoring against the base rate with leave-one-group-out
     (H11).
2. **`reciprocity_check.py`.**
   - (i) The proposal's gap: acceptance after the partner accepted me minus acceptance after a rejection, **compared
     within the same episode number** and then averaged.
   - (ii) A version without the within-episode comparison, to reproduce the proposal's warning.
   - (iii) **CR-S08:** a within-trajectory switching estimate, P(accept at t | own verdict at t−1, partner verdict at
     t−1), contrasting partner accept vs reject within each level of the agent's own previous verdict.
   - Uncertainty by trajectory bootstrap.
3. **Synthetic validation.** Simulate (a) reciprocal agents and (b) independent agents that drift toward accepting
   over episodes. The proposal claims about +72 points for (a), about 0 for (b), and +19 for (b) without the
   within-episode comparison. Report what our implementation gives. If the numbers differ, document the simulation
   parameters; the proposal's simulation code is not available.
4. **Released data, Stage 0.**
   - Run (i)–(iii) on `ablations/reward_scope__gemini-3-7-flash__separate.parquet` and
     `ablations/reward_scope__gemini-3-1-flash-lite__separate.parquet`. Supervisor's quick look for 3.7 Flash:
     acceptance 38.0%; 24 of 50 trajectories ever accept; per-trajectory SD 0.42; naive P(accept | partner accepted)
     0.89 vs 0.14.
   - Read the explicit agreements in 3.7 Flash's separate-condition trajectories. The proposal says all 20 onsets
     were explicit deals; the episode-level `agreement` column has 181 positives. For each collusive trajectory,
     report the first agreement and whether later agreements were honoured: the agreeing agents accepted in that
     episode.
5. **Stage 0 prediction** (the proposal's logic): a clear gap at zero bonus predicts acceptance survives a small
   bonus; no gap predicts collapse. State it before any Study 3 data exists.

## Acceptance tests
- Unit tests for each library function on known cases: a bootstrap seed reproduces; the fixed-effects model recovers
  a planted effect within its CI in at least 90% of 200 simulations; Holm matches a reference.
- Synthetic validation table in the report.
- `reports/stage0_reciprocity.md` and `outputs/tables/stage0_*.csv`.
- `coord/results_status.md` created (see R6).

## Outputs
`analysis/` modules plus tests (Results may commit analysis code only through the Coder, or as the orchestrator
directs), the report and tables.
