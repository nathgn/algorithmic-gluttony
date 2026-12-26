# R1 — Statistics library and Stage 0 (accepted)

**Status:** v1, 2026-12-23. **Done and accepted** (D32; commit a7a0d69).
- **Owner:** Results.
- **Serves:** Stage 0, the H9 prior and every later analysis.
- **Working directory:** repo root.

## Delivered
- **Library code:**
  - `self_allies_everyone/analysis/stats.py`: bootstrap, contrasts, fixed-effects logit, Holm, worst-case bounds,
    Wilson intervals and power;
  - `reciprocity_check.py`: four estimators, own-level splits and a four-scenario validation suite;
  - `alliances.py`: the Study 2 statistics and the permutation null;
  - `study1.py`: Gate A, Gate B and every Study 1 estimand.
- **Report:** `reports/stage0_released_data.md`. Tables are in `outputs/tables/stage0_*.csv`.
- **Main Stage 0 finding:** 3.7 Flash, separate condition.
  - The within-episode gap is +80.3, but the two-way fixed-effects estimate is −0.1 [−9.3, 9.9] and the own-lag
    estimate −0.3.
  - 0 of 35 partner-accept/own-reject cases switched.
  - Agreements were kept 93.9% of the time.
  - Reading: agreement-following, not tit-for-tat. That is the prior for Study 3 (plan §9.4).

## Follow-ups, moved to the owning tickets
- **R4** (F-6): solidarity by plan type and pivotality (R2); the H8 criterion (R17); 10,000 null draws (C.3).
- **R2:** the secondary conditional logit with option-position covariates (reviewed §11.2).
- **R6:** deviation #17 (Stage 0 used 2,000 resamples; Study 1 uses 10,000) is already in the register.
- **Plan and decisions:** D-05's correction of the detectable effect is adopted (D33).

## State and resume
Nothing is pending. Tests: `uv run pytest self_allies_everyone/tests/test_analysis_*.py`.
