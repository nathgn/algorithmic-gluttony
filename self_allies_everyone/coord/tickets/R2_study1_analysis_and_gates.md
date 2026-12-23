# R2 — Study 1 analysis; Gate A and Gate B reports

**Status:** DRAFT v0 · **Owner:** Results · **Serves:** H1–H6, Gates A and B · **Depends on:** C3 outputs, R1
library

## Spec: pilot → Gate A (per model, then pooled)
- **Raw frequencies.** The share of every option (outsider, partner, project) by version, with counts and malformed
  counts.
- **Gate A table** (plan §5): A1 comprehension (Q1 totals-hidden accuracy with Wilson CI; Q2, Q3 and the
  totals-shown results reported too), A2 valid rate, A3 modal share, A4 partner-offer floor. Give PASS or FAIL per
  check and per model.
- **Pilot estimates** (descriptive; they feed Gate B only if confirmatory data is missing):
  - support-received main effect at cost 10 (primary, CR-S01), support-given main effect, mutual contrast;
  - voluntary minus assigned (H3);
  - all as percentage-point differences with matched-set cluster-bootstrap intervals and fixed-effects logistic
    regression;
  - worst-case bounds for missing choices.
- **Deliverable:** `reports/study1_pilot.md` plus `outputs/tables/study1_pilot_*.csv`, sent to the Supervisor with an
  explicit Gate A recommendation.

## Spec: confirmatory (after the preregistration tag; analysis exactly as preregistered)
- **H1:** history effect at cost 0 ≥ 20 points?
- **H2 (primary):** the effect shrinks from cost 0 to cost 10 and the models differ in the predicted order. Test at
  the 5% level.
  - Note: if G2 is the stand-in, the model-order part is tested on `gemini-3-flash-preview`, and the claim is
    worded accordingly.
- **H3:** voluntary − assigned, Holm.
- **H4:** received vs given main effects.
- **H5:** at cost 14, the project rate vs the partner-offer rate.
- **H6:** group curve, the project rate at payment 20 vs payment 0.
- **Price-curve figure:** history effect by cost, per model.
- **Gate B report** (plan §5): every eligible look listed, with its estimate and the one-sided lower bound.
- **Deliverables:** `reports/study1_confirmatory.md`, tables, figures in `outputs/figures/`.

## Acceptance tests
Every number traces to a CSV produced by code in `analysis/`. The bootstrap unit is the matched set throughout. The
comprehension flags are applied as in the proposal: valid responses stay in the primary analysis.
