# R6 — Project tracking, final report, and the in-depth write-up for the user

**Status:** DRAFT v0 · **Owner:** Results (drafts); Supervisor (signs off) · **Serves:** every hypothesis; the
user's request to explain the results in depth · **Depends on:** every other ticket

## Spec
1. **`coord/results_status.md`**, a living tracker, updated after every delivery. It contains:
   - the plan §3.2 matrix with each cell's status and N achieved vs minimum and target;
   - stage and gate status;
   - Tinker spend by bucket vs allocation (from the ledger); Gemini requests used per model;
   - the **deviations register** (every departure from the proposal, its reason, its impact on interpretation);
   - red flags: off-task drift, design changes not routed through `change_requests.md`, data that cannot be traced to
     code.
2. **`reports/final_report.md`**, technical:
   - summary;
   - a hypothesis table, H1–H11: prediction, test, result with interval, verdict (supported / refuted /
     inconclusive / not testable, with reason);
   - one section per study;
   - Stage 0, gates, deviations, limitations (including in-context points vs trained rewards, model drift, judge
     substitution, stand-in models), provenance (commits, run records, hashes), spend.
3. **`reports/results_explained.md`**, the in-depth plain-language write-up for the user:
   - what each study asked;
   - what happened, with the actual numbers;
   - what it means and what it does not mean;
   - how the four models differ;
   - how the results bear on the Emergent Collusion paper's 94% collusion claim, using the proposal's interpretation
     guide;
   - what remains uncertain and what would settle it.

   Tables and figures are reused from `outputs/`.

## Supervisor sign-off checklist (applies to both reports)
- Every number matches a table produced by committed code.
- Every hypothesis has a verdict and its interval.
- Every deviation is disclosed where it matters to a claim.
- Pilot and confirmatory results are never mixed.
- Underpowered results are labelled.
- No claim exceeds what the interpretation guide allows ("not enough to claim" column).
- Dual-use rule respected.
- Spend reconciles.

## Acceptance tests
The Supervisor records the sign-off in `decisions.md`. The orchestrator commits both reports at M8.
