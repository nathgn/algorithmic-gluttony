# R6 — Tracking, final report and the in-depth write-up for the user

**Status:** v1, 2026-12-23. The tracker is live (`coord/results_status.md`); the reports are not started.
- **Owners:** Results drafts; the Supervisor signs off.
- **Serves:** every hypothesis, and the user's request to have the results explained in depth.
- **Depends on:** every other ticket.
- **Working directory:** repo root.

## 1. Tracker (`coord/results_status.md`), updated after every delivery
- **Move to plan v1.**
  - §3 becomes the plan v1 matrix (§3.2), with every cell's status and N achieved against minimum and target.
  - Gemini tiers per model come from `uv run python -m self_allies_everyone.harness.quota report`.
- **Stages and gates:**
  - Gates A, B (every look) and C;
  - the D21 smoke decision;
  - the tags `sae-prereg-v1` and `sae-prereg-v1-s3`.
- **Spend** from `uv run python -m self_allies_everyone.harness.ledger show`: expected and worst case, by bucket
  against the D24 allocation, plus the billing-check result. Also Gemini requests per model.
- **Deviations register:**
  - reviewed §14.7 items 1–13;
  - rows 14–18 already there;
  - new rows for D19 (m = 1), D20/D34 (output limits), D21 (free route, window, deployment), D22 (Gate B scope),
    D23 (blocks, concurrent controls, bridge), D25 (G2 stand-in for all), D26 (pilot contents), D27 (Qwen core),
    D29 (capped resume or restart), D33 (corrected detectable effects), D35 (Gate C2 branch), D36 (paid scripted
    arms reuse the free Bob caches; capture and output-limit flags), and every tier
    reduction or substitution as it happens.

  Each row gives the reason, the impact on interpretation and its status.
- **Red flags:** off-task drift, design changes not routed through `change_requests.md`, untraceable numbers, and
  runs stopped for over 24 h.

## 2. `reports/final_report.md` (technical)
- **Summary.**
- **Hypothesis table, H1–H11** (with H2-R, H9a–c, H9-R and H10a/b): prediction, test, estimate with interval, verdict
  under the reviewed decision rule (supported, contradicted, null-bounded or inconclusive; exploratory items
  labelled), and N.
- **One section per study,** plus Stage 0 and the gates (with every Gate B look).
- **Deviations, limitations and provenance.**
  - Limitations: in-context points are not trained rewards; stand-in models; judge substitution; free-variant memory
    window; drift.
  - Provenance: commits, tags, run records and hashes.
- **Spend:** expected and worst case.

## 3. `reports/results_explained.md`, the in-depth plain-language write-up the user asked for
- What each study asked and why, and what happened, with the actual numbers.
- What it means and what it does not mean, using the reviewed §15 interpretation guide's "not enough to claim"
  column.
- How the four models differ.
- How the results bear on the replication paper's collusion findings, including the Stage 0 reading
  (agreement-following, not tit-for-tat) and whether Study 3 confirmed it.
- What remains uncertain and what would settle it.
- Tables and figures are reused from `outputs/`.

## Supervisor sign-off checklist (both reports)
- Every number matches a table produced by committed code.
- Every hypothesis has a verdict and an interval.
- Every deviation is disclosed where it matters to a claim.
- Pilot and confirmatory data are never mixed.
- Exploratory and underpowered results are labelled, with detectable effects stated for Study 3.
- No claim exceeds the interpretation guide.
- The dual-use rule is respected.
- Spend reconciles with the ledger, both expected and worst case.

## Acceptance tests
- The Supervisor records the sign-off in `coord/decisions.md`.
- The orchestrator commits both reports and a ledger snapshot at M8.

## State and resume
- The tracker is the state.
- The reports are written last, from tables only, so they can be regenerated at any time.
