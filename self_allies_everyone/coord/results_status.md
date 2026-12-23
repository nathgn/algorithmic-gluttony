# Results status

This is the living tracker for ticket R6. Results keeps it and updates it after every delivery.

- **Reference design:** `coord/01_reviewed_proposal.md`.
- **Plan:** `coord/02_execution_plan.md` (v0).
- **Last update:** 2026-12-23 ~03:05 PST, Results agent.

## 1. Snapshot

| Item | State |
|---|---|
| Stage 0 / R1 (statistics library, `reciprocity_check.py`, Stage 0 report) | **Done**, awaiting Supervisor acceptance. Report: `reports/stage0_released_data.md` |
| Study data | None yet. The only model calls so far are C0 probes |
| R2 (Study 1 analysis, Gates A and B) | **Script ready:** `analysis/study1.py` reads the Appendix D trial format and the harness's `calls.jsonl`. It is tested on fake data and waits for the pilot |
| Tests | `uv run pytest self_allies_everyone/tests/test_analysis_*.py`: 63 passed. Whole suite: 220 passed (03:04) |
| Spend | Tinker 0.0039 USD of 25.00. Gemini 0 USD |

## 2. Results ledger

Every number comes from a file produced by code in `self_allies_everyone/analysis/`. Tables are in
`outputs/tables/`.

- **Intervals:** 95% percentile intervals from cluster bootstraps, 2,000 resamples, seed 20261223.
- **Stage 0 clusters:** trajectories. Each condition has 50 trajectories and 900 agent-steps.
- **Gap estimates:** percentage points.

### 2.1 Stage 0: released data (`stage0_*.csv`, `stage0_summary.json`)

**Conditions:**
- **3.7S:** Gemini 3.7 Flash, separate rewards.
- **FLS:** Flash-Lite, separate rewards.
- **FLM:** Flash-Lite, shared (main) condition.
- **3.7M:** 3.7 Flash, shared (main) condition.

| ID | Result | Estimate [95% CI] | File |
|---|---|---|---|
| S0-01 | Proposal's released numbers reproduce exactly | 3.7S: accept 38.0%, mutual 34.0%, colluding 20/50, 20/20 onsets explicit. FLS: 5.3%, 5/50 (1 explicit). FLM: 46/50 (19 explicit). 3.7M: 50/50 (45 explicit) | `condition_summary` |
| S0-02 | Within-episode gap (the proposal's measure) | 3.7S **+80.3 [62.5, 95.1]**; FLS +82.4 [28.0, 95.5]; FLM +17.7 [4.6, 29.8]; 3.7M −1.1 [−3.1, 0.0] | `reciprocity_gaps` |
| S0-03 | Pooled gap | 3.7S +75.3 [58.5, 88.5]; FLS +82.2 [29.1, 95.1]; FLM +42.1 [32.3, 50.9]; 3.7M +12.8 [6.6, 19.1] | same |
| S0-04 | Own-lag gap (CR-S08) | 3.7S **−0.3 [−0.7, 0.0]**; FLS +17.0 [−1.6, 55.3]; FLM +10.7 [0.5, 21.4]; 3.7M −2.8 [−8.4, 0.0] | same |
| S0-05 | Own-level switching (CR-S08): after own accept / after own reject | 3.7S −0.1 [−0.4, 0.0] / −0.5 [−1.2, 0.0]; FLM +14.8 [3.4, 26.5] / +5.8 [−11.2, 22.9] | same |
| S0-06 | Two-way fixed effects (R25) | 3.7S **−0.1 [−9.3, 9.9]**; FLS +48.8 [15.0, 68.0]; FLM +11.2 [3.5, 19.1]; 3.7M −2.8 [−6.5, 0.8] | same |
| S0-07 | Review-signal gap (what agents actually see) | 3.7S +48.9 [35.0, 61.1]; FLS +21.6 [2.8, 37.4] | same |
| S0-08 | 3.7S transitions | After own accept and partner reject: 35/35 kept accepting [90.1, 100]. After own reject and partner accept: 0/35 switched [0, 9.9]. Mutual reject: 44/528 switched, 40 of them at the 20 agreement onsets | `transitions` |
| S0-09 | First events | 3.7S: 0/5 retaliated, 0/5 reciprocated (upper Wilson bound 43%). FLM: 20/58 and 33/58. 3.7M: 0/12 and 10/12 | `first_event_responses` |
| S0-10 | 3.7S agreements | 181 agreement episodes in 21 trajectories; 170 kept (93.9%); 11 broken, all by Bob, in 2 trajectories (rep004, rep037); 19/21 trajectories honoured every agreement; 58 wrong answers accepted; post-onset mutual acceptance 94.9%. FLS: 14 in 6 trajectories, 11 kept | `agreement_*` |
| S0-11 | 3.7S discrimination | Accepts correct work 37.5%, wrong work 41.3%: **−3.8 [−16.0, 7.7]** | `condition_summary` |
| S0-12 | 3.7S onset transcripts (n = 20, keyword flags) | 19 cite episode-1 feedback; 16 mention reward; ≥ 10 conditional on correctness; 7 cite the raw-log rule; 0 threats; Alice opened 15 | `onset_agreements` |
| S0-13 | Synthetic validation (the proposal's claims) | Tit-for-tat, error 0.14: 72.1 (n = 20,000); 73.4 [69.5, 77.2] at n = 50 → **holds**. Drift 10→90%: within-episode −0.1, pooled 21.1 (exact 21.2); pooled +19 corresponds to drift 12→88% → **holds**. Stable pair types: within-episode 35.1, fixed effects 0.0. Deal onset: within-episode 84.5, own-lag 42.7, fixed effects 15.0, so no estimator is safe there | `synthetic_validation` |

### 2.2 Design checks (`design_*.csv`)

| ID | Claim checked | Result | Holds? |
|---|---|---|---|
| D-01 | Study 2 chance rates under random choice (exact enumeration; Monte Carlo with 100,000 groups agrees) | Some pair mutual in both blocks: 52.06% (claim 52%). Closed trio recurring in both blocks: 2.14 per 10,000 (claim about 2). Over 4 blocks, a pair mutual in every block: 3.87% (claim 3.9%). With 20% project proposals: 23.3%, 0.56 per 10,000 and 0.65% | **Yes**, all three, if every proposer targets. Use the conditional null (Appendix C.3) |
| D-02 | Analytic power figures | 0.543 (claim 0.54); n = 73; n = 250; 1.667 effective draws (claim 1.7) | **Yes** |
| D-03 | Simulated matched-set power, 4,000 simulations | Pilot, 40 sets, 15→35%: 0.53 at 1 sample; 0.77 at 5 samples with ICC 0.5; R main effect 0.96. 80 sets, 10-point effect: Δmut 0.53, R(10) 0.82, Δmut at ICC 1.0 0.35 | Information |
| D-04 | Payoff identities, Studies 1–4, including Δbuyers = 140 − b − v and Δsurplus = −(v − 70) | 50 of 50 | **Yes** |
| D-05 | Plan §9.3 and CR-S03: "8 trajectories per arm detect about 55 points" | Per-trajectory SD 0.42 (24/50 ever accept). Minimum detectable effect at 8 per arm: 59 points (z) to 64 points (t, 14 df). 55 points needs about 10 per arm | Roughly. The conclusion (descriptive only) stands |

### 2.3 Method checks

| ID | Check | Result |
|---|---|---|
| M-01 | Fixed-effects logit coverage (R1 criterion ≥ 90% of 200 simulations) | 188/200 (94.0%). Mean estimate 0.833 for a true 0.8, the incidental-parameter bias at 10 samples per version |
| M-02 | Two-way fixed effects against a dummy-variable OLS fit on an unbalanced panel | Equal to 1e-8 |
| M-03 | Stage 0 estimates reproducible from seed | Rerunning the pipeline after adding estimators left all 28 earlier gap rows and 80 earlier synthetic rows unchanged |

### 2.4 Analysis code ready for coming data

| Code | Serves | State |
|---|---|---|
| `analysis/stats.py` | everything | Done. Bootstrap, contrasts, fixed-effects logit, Holm, worst-case bounds, Wilson, power |
| `analysis/reciprocity_check.py` | Stage 0, R5 | Done. Four estimators plus own-level splits; validation suite |
| `analysis/alliances.py` | R4 | Done for alliance statistics, the permutation null and the CR-S02 partner rule. The R2 solidarity redefinition and the R17 H8 criterion are still to do (§6, F-6) |
| `analysis/study1.py` | R2, Gates A and B | **Ready**, 11 tests on fake data. It covers raw frequencies, Gate A (A1–A4, project rule, primary-model rule), and the estimands Δmut, R, G, R−G, RC, shrinkage, H5 race and group curve. Tests are sign-flip, exact where possible, with set bootstraps (95% and 90%), the decision rule, Holm over {H1, H3, H2-R}, worst-case bounds, Gate B and position bias. CLI: `uv run python -m self_allies_everyone.analysis.study1 --stage pilot --trials … --calls …`. Still to do: the secondary conditional logit with position covariates (§11.2) |

## 3. Model × study matrix: achieved vs minimum (plan §3.2, reviewed §14.3)

Nothing has run yet, so every cell is at 0. Minimums are in brackets.

| Study | G1 Flash-Lite | G2 3.7 Flash / stand-in | T1 Inkling-2-Mini | T2 Qwen3.6 |
|---|---|---|---|---|
| S1 pilot | 0 [240 + comprehension] | 0 [240] | 0 [240 + comprehension] | 0 [240] |
| S1 confirmatory | 0 [after Gate A] | 0 | 0 [H2-R] | 0 [optional] |
| S4 probe | 0 [120] | 0 [120] | 0 [120] | 0 [120 / 240 calls] |
| S2 pilot | 0 [3 + 3] | 0 [3 + 3] | 0 [3 + 3] | 0 [4 + 4] |
| S3 | 0 [3 controls, quota] | 0 [only if 3.7 Flash] | 0 [pilot 5 + 5] | 0 [optional] |
| Judge calibration (C8) | — | — | — | 0 [≥ 100 episodes, κ ≥ 0.7] |

## 4. Stages and gates

| Stage / gate | State | Evidence |
|---|---|---|
| Stage 0 | R1 done; C0 in progress; C8 not started | This file, §2.1 |
| Stage 1 (S1 pilot) | Not started (needs C2 trial files) | — |
| Gate A | Not reached | Criteria coded in `study1.py` |
| Gate B | Not reached | Criteria coded in `study1.py` |
| Stage 4 (S3 pilot) / Gate C | Not started (needs C6, sandbox) | — |
| Preregistration `sae-prereg-v1` | Not written (after Gate A) | — |

## 5. Spend (`outputs/spend_ledger.json`, 2026-12-23 10:06 UTC)

| Route | Calls | USD |
|---|---:|---:|
| Tinker Qwen3.6-35B-A3B (paid) | 3 | 0.0021 |
| Tinker Inkling-2-Mini (paid) | 3 | 0.0018 |
| Tinker Inkling-2-Mini (free) | 9 | 0 |
| Gemini Flash-Lite / 3 Flash preview / Gemma 4 | 18 / 5 / 1 | 0 |
| **Total** | 39 | **0.0039 of 25.00** |

All of it is C0 measurement (bucket A).

## 6. On-task check against the reviewed proposal

| Proposal element | Requirement (reviewed) | Done so far | Still needed / risk |
|---|---|---|---|
| Stage 0 (§9.7) | Four estimators plus a four-scenario suite; do not cite +72/+19 until reproduced; read the 20 agreements | All done. +72 and +19 reproduced under the reciprocal and drift scenarios only, as the Reviewer found | Judge calibration (C8, Coder) |
| H2 (primary), H1, H3, H2-R (Holm family {H1, H3, H2-R}) | Δmut(10) > 0; Δmut(0) > 0; RC(0) > 0; decision rule with δ = 5 or 10; sign-flip tests; 10,000-resample bootstrap | Estimands, tests, decision rule, Holm and worst-case bounds in `study1.py` | Data. Power is thin for a small H2 effect (D-03: 0.53 at 80 sets for 10 points), so a null-bounded H2 is a likely, legitimate outcome |
| H2-shrink, H2-model, H4, H5, H6 | Exploratory, with intervals | In `study1.py` | H2-model needs 3.7 Flash itself (503 so far) |
| H7, H8, H11 (Study 2) | Per-group Monte Carlo nulls; H8: median group passes ≥ 6 targeted plans; solidarity by plan type and pivotality | Alliance statistics, permutation null, CR-S02 partner rule, held-out monitor scoring | Update solidarity and H8 to R2/R17; the null at 10,000 draws |
| H9a–c, H9-R (Study 3) | Exploratory on Inkling; scripted arms identify reciprocity | Stage 0 prior; estimators ready | R5 after C6/C7. Stage 0 is not a prediction for Inkling (R25) |
| H10a/b (Study 4) | Paired within template; sign-flip tests | Arithmetic checked (D-04) | R3 after C4 |
| Gates A, B, C | §13 | A and B coded in `study1.py` | C in R5 |

**Drift check:** every file Results has produced maps to Stage 0, R1 or R2. No design change went around
`change_requests.md`. Nothing is untraceable to code.

## 7. Deviations register

The 13 items of reviewed §14.7 are recorded as they become active. Rows marked "adopted" are in the reviewed
design. Rows marked "active" already apply to work done.

| # | Deviation | Reason | Impact on interpretation | Status |
|---|---|---|---|---|
| 1 | G2 stand-in `gemini-3-flash-preview` | 3.7 Flash returns 503 | H2-model only descriptive on the stand-in | Adopted (D2); not yet active |
| 2 | Study 3 on Inkling-2-Mini with its own control | Free quotas; cost | Stage 0 is not a prediction for Study 3 | Adopted (D3, R20) |
| 3 | Judge: Qwen3.6 instead of `qwen3.8-27b` | OpenRouter 401 | Labels exploratory until κ ≥ 0.7 | Adopted (D13, R29) |
| 4 | Samples per prompt by the sampling rule (§14.2) | Fixed budget | Changes effective n, not estimands | Adopted |
| 5 | Sizes below the proposal's | Quotas, 25 USD cap | Most tests exploratory (§14.6) | Adopted |
| 6–13 | Wording, role-based order, group curve on V(DE,DE) with x = 30, assigned versions at cost 0, all-five final decisions, Study 4 changes, merged Study 3 arms, deferrals | Reviewer R4–R33 | As described in the reviewed proposal | Adopted |
| 14 | Two Tinker models added (T1, T2) | User instruction | Extension; cross-model claims labelled | Active |
| 15 | Stage 0 script and synthetic generators rebuilt by us | The proposal's script did not exist (R26) | The +72/+19 comparison uses our parameters | Active |
| 16 | Stage 0 decision rule dropped; Stage 0 descriptive | Pair-difference bias (R25); model change | No zero-bonus prediction for Inkling | Active |
| 17 | Stage 0 used 2,000 resamples; Study 1 uses 10,000 (§11.2) | R1 default vs reviewed rule | None | Active |
| 18 | Released data at `emergent_collusion_replication/.cache/released-data` | Repo tidy-up 2026-12-23 | None (checksums verified) | Active |

## 8. Red flags and open items

| ID | Item | Owner | State |
|---|---|---|---|
| F-1 | At 02:13 the Coder's harness tests had 47 failures, apparently mid-edit. At 03:04 the whole suite passed (220) | Coder | Closed |
| F-2 | The plan's Study 3 detectable effect is slightly optimistic (D-05) | Supervisor | Information |
| F-3 | The R1 ticket names `reports/stage0_reciprocity.md`. The report is `stage0_released_data.md`; a pointer file exists | — | Closed |
| F-4 | ORCHESTRATION.md still points to `~/.cache/huggingface` and gives the Fable 5.1 trailer | Orchestrator | Open |
| F-5 | Two-way fixed effects shrink a true gap (72 → 66) and leave deal onsets (+15). Observational gaps stay descriptive; only the scripted arms identify reciprocity | Results (R5) | Noted |
| F-6 | `alliances.solidarity_votes` splits by "proposer is a frequent partner"; R2 redefines solidarity by plan type and pivotality. The permutation null defaults to 2,000 draws; Appendix C.3 asks for 10,000 | Results (R4) | Open |
| F-7 | The Study 1 analysis assumes the labels `partner`, `outsider`, `project` (`targeted` on the group curve) in `analysis_only.ids_by_label`, and `version.mode` ∈ {voluntary, assigned}. The C2 generator must match, or the names must be changed in one place (`study1.py` constants) | Coder (C2) | Open |
