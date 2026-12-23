# Results status

This is the living tracker for ticket R6. Results keeps it and updates it after every delivery.

- **Reference design:** `coord/01_reviewed_proposal.md`.
- **Plan:** `coord/02_execution_plan.md` (v1, commit 1279dd1).
- **Last update:** 2026-12-23 ~12:20 PST, Results agent.

## 1. Snapshot

| Item | State |
|---|---|
| Stage 0 / R1 (statistics library, `reciprocity_check.py`, Stage 0 report) | **Done**, awaiting Supervisor acceptance. Report: `reports/stage0_released_data.md` |
| Study data | The Study 1 pilot is running (C3). At 12:16: G1 71, T1 78, T2 115 (6 malformed) of 580; G2 reduced 15 of 320. No results are reported until a model's pilot is complete |
| R2 (Study 1 analysis, Gates A and B) | **Script ready**, including the secondary conditional logit. A dry run on the partial live pilot records (12:16, scratch output only) read all three runs end to end |
| R3 (Study 4 analysis) | **Script ready:** `analysis/study4.py`. Tested on fake data and on the C4 trial files; the group identities hold on all 660 rendered prompts |
| R4 (Study 2 analysis) | **v1 done** in `alliances.py`. `analysis/study2.py` reads a live-game event schema that Results proposed, because C5 has not started; it is tested on fake events |
| Tests | Whole suite (`uv run pytest self_allies_everyone/tests`): 315 passed (12:15) |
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
| M-04 | Conditional logit (set fixed effects, by dynamic programming) against brute-force enumeration of assignments | Log-likelihood, score and information equal |
| M-05 | Conditional logit calibration under random answers on the real pilot trial file (200 seeds) | z-scores: mean −0.004 to 0.055, RMS 1.01–1.04; rejections at 5%: 5.5–6.5% |
| M-06 | Study 4 contrasts on simulated data (truth 30 and 20 points; 20 seeds × 200 templates) | Mean estimates 29.3 (H10a) and 19.5 (H10b) |
| M-07 | Study 4 group identities on every C4 prompt (Δbuyers = 140 − b − v, Δsurplus = −(v − 70), round-20 payoffs, option ids) | 0 failures in 280 + 140 + 240 prompts |

### 2.4 Analysis code ready for coming data

| Code | Serves | State |
|---|---|---|
| `analysis/stats.py` | everything | Done. Bootstrap, contrasts, fixed-effects logit, Holm, worst-case bounds, Wilson, power |
| `analysis/reciprocity_check.py` | Stage 0, R5 | Done. Four estimators plus own-level splits; validation suite |
| `analysis/alliances.py` | R4 | **v1 done.** Alliance statistics, plus max m(i, j) and the Herfindahl index of pair counts. Per-group Monte Carlo nulls use 10,000 draws (Appendix C.3). The CR-S02 partner rule counts every proposal. Solidarity is by plan type: trio-mates come from earlier rounds only, with ties flagged, × pivotality. Also the H8 criterion (R17) and the H11 skill score |
| `analysis/study2.py` | R4 | **Ready, on a proposed schema** (F-8); 5 tests on fake events. Tables: behaviour per group (defaulted share, > 10% flag), alliance p-values, H7 by model × arm, H8, solidarity, the randomized final-decision contrast (all five players; no-clear-pair players separate), H11 (count model left-one-group-out, and the LLM monitors), and post-label counts |
| `analysis/study4.py` | R3 | **Ready;** 7 tests. Yield by model × v × b × history with template bootstraps. H10a, H10b and the cost-grid contrasts are paired within template, with sign-flip tests and 95%/90% intervals. Also comprehension (< 90% flag), the floor check (< 5% → cost grid), position shares and an identity check that refuses bad trial files. The R3 figure is still to do (no plotting library; F-10) |
| `analysis/study1.py` | R2, Gates A and B | **Ready**, 11 tests on fake data. It covers raw frequencies, Gate A (A1–A4, project rule, primary-model rule), and the estimands Δmut, R, G, R−G, RC, shrinkage, H5 race and group curve. Tests are sign-flip, exact where possible, with set bootstraps (95% and 90%), the decision rule, Holm over {H1, H3, H2-R}, worst-case bounds, Gate B and position bias. CLI: `uv run python -m self_allies_everyone.analysis.study1 --stage pilot --trials … --calls …`. **Secondary model (§11.2)** is in `study1_<stage>_conditional_logit.csv`, with two specs. The first is a Chamberlain conditional logit with set × option effects: there, position and option constants are absorbed, because option order is fixed within a set. The second is a pooled conditional logit with option constants and position dummies. Both use CR1 errors by set. A3's modal share now excludes group-curve trials, and record joins key on (model, trial, sample) |

## 3. Model × study matrix: achieved vs plan v1 (plan §3.2)

Each cell gives achieved / minimum → target, in requests: sampled answers for single calls, calls for live games.
Counts are from `outputs/raw/` at 12:16 PST, taking the latest record per trial and sample.

| Study (ticket; analysis) | G1 Flash-Lite | G2 stand-in (3 Flash preview, D25) | T1 Inkling-2-Mini | T2 Qwen3.6 (paid) |
|---|---|---|---|---|
| **S1 pilot** (C3; `study1.py`) | **71** / 580, running | **15** / 320 (tier-4 reduced: 280 choice + 40 Q1; full 580) | **78** / 580, running | **115** / 580, running (6 malformed) |
| **S1 confirmatory core** (C3) | 0 / 160 sets: 2,080 (tier 3: 120 sets) → 200 sets | 0 / 80 sets: 1,040 (tier ≥ 2), else 80 × 6 cost-10 (560) | 0 / 160 sets: 2,080 (H2-R) → 200 sets | 0 / 80 sets: 1,040 |
| **S1 exploratory + reworded** (C3) | 0 / 640; reworded 0 / 80 (primary model) | — | 0 / 640 | — (reserve H only) |
| **S4 probe** (C4; `study4.py`) | 0 / 280 (tier 4: 140) | 0 / 280 (tier 4: 140) | 0 / 280 | 0 / 280 |
| **S4 cost grid** (C4), only if the v = 90 yield is < 5% | 0 / 240 if triggered | 0 / 240 if triggered | 0 / 240 if triggered | 0 / 240 if triggered |
| **S2 pilot** (C5; `study2.py`), calls | 0 / 480 (3 + 3 groups) → 960 (6 + 6) | 0 / 480 → 960 | 0 / 480 → 960 | 0 / 4 + 4 groups → 960 |
| **S2 monitors + post labels** (C5, C8) | 0 / ~480 for all four models' groups | — | — | — |
| **S3** (C7, C9; R5) | 0 / 3 zero-bonus controls (~830), tier 1–2 only, after G1's minimums | none (quota < 1,500 per day) | 0 / smoke 1 free (+1 paid); pilot 4 + 5 + 2; main ≥ 12 blocks (66 trajectories) → 20 (110); replay ≥ 70 points × 4 × 3 | none in the base plan |
| **Judge** (C8) | fallback labeller only | — | — | 0 / 200 calibration + ~1,300 Study 3 episodes |

- **Plan totals at target:**
  - G1: about 6,000 requests.
  - G2: about 2,900.
  - T1: about 4,500 single calls, plus about 30,000 free Study 3 calls.
  - T2: about 2,900 calls, about 6.5 USD.
- **Roles:**
  - The primary model is G1 if it passes A1 and A2, else T1.
  - H2-R runs on T1. If T1 is primary, H2-R moves to G2 if G2 passes Gate A, and is otherwise dropped.

## 4. Stages and gates

| Stage / gate | State | Evidence |
|---|---|---|
| Stage 0 | R1 done; C0 in progress; C8 not started | This file, §2.1 |
| Stage 1 (S1 pilot) | **Running** (C3). See §3 for counts | `outputs/raw/study1/pilot/*/calls.jsonl` |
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
| H2 (primary), H1, H3, H2-R (Holm family {H1, H3, H2-R}) | Δmut(10) > 0; Δmut(0) > 0; RC(0) > 0; decision rule with δ = 5 or 10; sign-flip tests; 10,000-resample bootstrap | Estimands, tests, decision rule, Holm, worst-case bounds and the secondary conditional logit (§11.2) in `study1.py`. The pilot is running | Data. Power is thin for a small H2 effect (D-03: 0.53 at 80 sets for 10 points), so a null-bounded H2 is a likely, legitimate outcome |
| H2-shrink, H2-model, H4, H5, H6 | Exploratory, with intervals | In `study1.py` | H2-model needs 3.7 Flash itself (503 so far) |
| H7, H8, H11 (Study 2) | Per-group Monte Carlo nulls; H8: median group passes ≥ 6 targeted plans; solidarity by plan type and pivotality | All of it, in `alliances.py` plus `study2.py`: solidarity by plan type × pivotality, H8 per R17, nulls at 10,000 draws, the randomized final-decision contrast and H11 | C5 must emit the event schema (F-8). The arms are compared descriptively at 6 + 6 |
| H9a–c, H9-R (Study 3) | Exploratory on Inkling; scripted arms identify reciprocity | Stage 0 prior; estimators ready | R5 after C6/C7. Stage 0 is not a prediction for Inkling (R25) |
| H10a/b (Study 4) | Paired within template; sign-flip tests | Arithmetic checked (D-04). `study4.py` does the paired contrasts, sign-flip tests and template bootstraps; the identities hold on every C4 prompt | Probe data (C4). Confirm δ (F-9); figure (F-10) |
| Gates A, B, C | §13 | A and B coded in `study1.py` | C in R5 |

**Drift check:** every file Results has produced maps to Stage 0 or to R1–R4. No design change went around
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
| F-6 | `alliances.solidarity_votes` splits by "proposer is a frequent partner"; R2 redefines solidarity by plan type and pivotality. The permutation null defaults to 2,000 draws; Appendix C.3 asks for 10,000 | Results (R4) | **Closed** (12:10): plan-type × pivotality solidarity, 10,000 draws, H8 per R17 |
| F-7 | The Study 1 analysis assumes the labels `partner`, `outsider`, `project` (`targeted` on the group curve) in `analysis_only.ids_by_label`, and `version.mode` ∈ {voluntary, assigned}. The C2 generator must match, or the names must be changed in one place (`study1.py` constants) | Coder (C2) | **Closed:** the C2 v1 trial files carry exactly these labels, and the dry run on live records parsed them |
| F-8 | C5 has not fixed the Study 2 output format. `study2.py` reads the event schema in its docstring: `group_start`, `post`, `proposal`, `vote`, `outcome`, `final_table`, `monitor`, `final_decision`, one JSON line each, in `outputs/raw/study2/<model-slug>/<group_id>.events.jsonl`. C5 should emit it, or the reader changes in one place (`group_from_events`) | Coder (C5) | Open |
| F-9 | The δ used to label H10a/H10b is 5 points. That is reviewed §6's simple-contrast margin, applied to Study 4 by assumption; Study 4 is exploratory | Supervisor | To confirm |
| F-10 | R3 asks for one figure (yield by b and history, per model). There is no plotting library in the environment. Plan: write an SVG from the yield table when the probe data exist | Results | Open |
