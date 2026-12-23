# R2 — Study 1 analysis: Gate A, preregistration inputs, confirmatory analysis, Gate B

**Status:** v1, 2026-12-23. The script is ready (`analysis/study1.py`, tested on fake data). It waits for data.
- **Owner:** Results.
- **Serves:** H1–H6, H2-R, and Gates A and B.
- **Depends on:** C3 outputs and R1.
- **Working directory:** repo root.
- **Design of record:** reviewed proposal §6, §7 and §11–§13; plan §5; D22, D26 and D31.

## Inputs
- **Trials:** `self_allies_everyone/data/study1/trials_<file>.jsonl`.
- **Calls:** `self_allies_everyone/outputs/raw/study1/<run-name>/<model-slug>/calls.jsonl`, in the nested layout.
- **Command:** `uv run python -m self_allies_everyone.analysis.study1 --stage {pilot|confirmatory} --trials <file> --calls <file> [--out-prefix ...]`.
- The labels are partner, outsider, project and targeted, and `version.mode` is voluntary or assigned (F-7). C2
  writes these; check them on the first file.

## 1. Gate A (after W1.1, per model; `reports/study1_pilot.md`)
Report each check as PASS or FAIL per model, with its numbers:
- **A1:** Q1 accuracy (totals hidden) ≥ 90%, with a Wilson interval. Q2, Q3 and the totals-shown copies are reported
  too.
- **A2:** ≥ 95% valid choices after one re-sample.
- **A3:** modal-option share < 95% of valid cost-10 choices.
- **A4:** 30-point-offer share ≥ 2% in at least one history (informational).
- **A5:** 24-each share at x = 30; above 5% is flagged.
- **ρ:** within-prompt agreement from the 60 repeat pairs.

Also report:
- raw frequencies of every option by version, with counts, malformed counts and option-position shares;
- the pilot's descriptive estimates (Δmut(10), R(10), G(10), RC(10)), with 95% and 90% matched-set bootstrap
  intervals (10,000 resamples). They feed Gate B only if confirmatory data are missing.

**Recommendation to the Supervisor,** as a closing table:
- the project-level pass, which needs ≥ 2 models passing A1 and A2, with at least one per provider;
- the primary model (G1 if it passes A1 and A2, else T1);
- whether the tier feasibility rule applies (plan §3.2);
- which models move to cost 4 under A3;
- which models are excluded under A1 or A2;
- the analysis-code commit to freeze in `preregistration.md`.

Nothing in the pilot is used to tune wording toward an outcome.

## 2. Confirmatory (after `sae-prereg-v1`; exactly as preregistered; `reports/study1_confirmatory.md`)
- **H2 (primary):** Δmut(10) on the primary model.
  - Exact sign-flip test on per-set differences, two-sided α = 0.05.
  - Decision rule: supported, contradicted, null-bounded (δ = 5 at cost 10) or inconclusive.
  - Worst-case bounds for missing answers.
- **Holm family {H1, H3, H2-R}:**
  - H1 is Δmut(0) (δ = 10).
  - H3 is RC(0) (δ = 10).
  - H2-R is Δmut(10) on T1. If T1 is primary, it moves to G2 if G2 passed Gate A, and is otherwise dropped.
- **Exploratory, with intervals and labelled as such:**
  - H2-shrink.
  - H2-model, descriptive on the stand-in (D25).
  - H4: R(k) vs G(k) at k = 0 and 10.
  - The ally curve at k = 0, 4, 10, 14.
  - H5: the race within V(BC,BC) at k = 14.
  - H6: the group curve at x = 0–30 on V(DE,DE).
  - RC(10).
  - The reworded variant against the original on the primary model.
  - Every model's estimates side by side.
- **Secondary model:** conditional logit with set fixed effects and option-position covariates (reviewed §11.2),
  added to `study1.py`.
- **Missing data:** a model with > 10% missing answers after one retry is exploratory only. No trial is excluded for
  comprehension.
- **Figures** in `outputs/figures/`: the price curve by model, and the group curve.

## 3. Gate B (D22: it allocates paid Study 3 money only)
- **Rule:** PASS if, for any model that passed Gate A, Δmut(4), Δmut(10) or R(10) has a point estimate ≥ +5 points
  and a 90% matched-set bootstrap interval above 0. Use confirmatory data where they exist, pilot data otherwise.
- **Timing:** the first look comes when core A is complete on any Gate A model. Report every look with its date,
  data and numbers in `reports/study1_gate_b.md`.
- **On the first PASS,** tell the Supervisor. The bridge (C7) can start then.

## Acceptance tests
- Every number traces to a CSV written by code in `self_allies_everyone/analysis/`, in
  `outputs/tables/study1_*.csv`.
- The bootstrap unit is the matched set throughout.
- Pilot and confirmatory data are never pooled.
- `coord/results_status.md` is updated after each report.

## State and resume
- **Progress:** which reports exist, plus the tracker.
- **Rerunning** the command on the same files reproduces every table (fixed seeds).

## Commit
Results' analysis code commits through the Coder or the orchestrator, with explicit paths. Reports commit at
M4 and M6 (orchestrator).
