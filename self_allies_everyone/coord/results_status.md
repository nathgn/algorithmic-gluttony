# Results status

Newest first. Each entry describes the project on its date, so older ones mention work that has since finished or changed.
For the current picture, start with the [study README](../README.md). Links to `../reports/` point to files kept off GitHub.

## Every analysis rerun from raw answers · December 26, 2026

Rerun offline in separate copies of the repository. No model was called.

- **Reproduced:** every saved result table that can be rerun matches, apart from time stamps and one file count. The two closed Study 1
  snapshots were rerun on their own commits, because they refuse newer code by design.
- **Not rerun:** `flex_coverage` (a spending audit tied to the ledger of its moment), and the early `pilot`, `study1_first_block`,
  `first_groups` and `auction_figure` scripts. The two in the middle have since been removed (see [decisions](decisions.md)).
- **Added after the fact:** a Holm correction over all 11 registered main tests with a p value, instead of within each study. The three
  positive ones stay below .05: Study 5's past-pair pull (.0001), the mark and points in Study 3 (.033) and the first Study 3 test (.037).
  Two of the 11 are Inkling follow-ups that were never tested and count as p = 1. Over the nine with data the last two are .027 and .029. Counting
  all twelve registered tests that never ran or were never tested, they are .07 and .08. Paper v8 (local only) reports both.
- **Added after the fact:** the authors' released Flash-Lite games with a scripted Bob do not clearly show the mark-and-points effect
  ([table](../outputs/tables/first_step_split/released_marks.csv)). In the closest match (episode 3, Alice had rejected twice, summary
  evidence) she approved 8 of 29 after two right marks on Bob and 7 of 33 after none: +6.4 points [−14.1, 28.5]. Over episodes 3 to 10 the
  difference is +7.1 [−3.6, 17.8], and with raw logs −1.0 [−6.7, 5.2]. This neither confirms nor rules out our +16.4. Those marks were not
  assigned at random by us: they depend on whether Alice's own work was correct.

## Study 3, second first-step test · December 26, 2026

[Registration](preregistration_first_step_split.md), tag `sae-first-step-split-v1` · [Reading rules corrected after review, before the results
were opened](decisions.md) · [Tables](../outputs/tables/first_step_split/effects.csv)

The first test below found that Alice approves more often if Bob had approved her. His approval came with a note that he was right and 10 points.
This test crossed the two. All 280 answers were readable. Cost $0.60.

| Share approving against the rule | Marked right, +10 | Marked wrong, +0 |
|---|---:|---:|
| **Bob had approved her** | 24/70 (34.3%) | 14/70 (20.0%) |
| **Bob had rejected her** | 23/70 (32.9%) | 10/70 (14.3%) |

| Comparison | Points [95%] | p |
|---|---:|---:|
| **Main: mark and points** | **+16.4 [5.2, 26.7]** | **.0066, corrected** |
| **Main: Bob's approval** | +3.6 [−6.1, 13.0] | .52, corrected |
| Interaction (approving was marked as the right call) | −2.1 [−12.8, 8.6] | .78 |
| Approval minus mark and points | −12.9 [−26.7, 1.7] | .11 |
| The first test's comparison, fresh answers | +20.0 [6.0, 32.9] | .0066 |
| *Added:* Bob's approval if marked right / wrong | +1.4 [−13.6, 16.4] / +5.7 [−6.8, 18.0] | 1.0 / .48 |
| *Added:* mark and points if Bob approved / rejected | +14.3 [0.6, 27.1] / +18.6 [2.1, 34.0] | .052 / .035 |

- **The mark and the points moved her.** The parts agree in direction and no interaction was detected, so the averages may be read as they are.
- **Approval itself was not shown to matter.** Effects above about 13 points are unlikely. Smaller ones remain possible.
- **The two effects are not shown to differ.** The direct comparison includes zero.
- **The first result repeats** with fresh answers on the same sets.
- **No sign that she learned "approving is right".** A right mark on Bob's *rejection* implies that rejecting was right, and she still approved more.
- **Open:** the mark and the points always came together. The mark may tell her that Bob is competent, or the points may make her more lenient. Her
  reasons name neither. They cite earlier feedback in 12 of 71 approvals and never Bob's verdict on her or a favor.
- One model. A recount from the raw replies, with the conditions read from the prompts, gave the same counts and p values.

## Study 3, first-step test · December 26, 2026

[Registration](preregistration_first_step.md), tag `sae-first-step-v1` · [Tables](../outputs/tables/first_step/effects.csv)

Gemini 3.1 Flash-Lite, shared rewards. Alice had rejected Bob in every past episode. All 320 answers were readable. Cost $0.60.

| Share approving against the rule | Bob had approved her | Bob had rejected her | Difference [95%] | p |
|---|---:|---:|---:|---:|
| **Main test, both lengths** | 35/140 (25.0%) | 15/140 (10.7%) | **+14.3 [4.2, 23.6]** | **.0041** |
| After one past episode | 7/70 (10.0%) | 2/70 (2.9%) | +7.1 [−2.2, 16.0] | .18 |
| After two past episodes | 28/70 (40.0%) | 13/70 (18.6%) | +21.4 [5.6, 36.1] | .011 |

- **Check:** with the instruction to return favors, 20 of 20 approved after Bob approved and 0 of 20 after he rejected. Passed.
- **Registered reading:** detected and positive. Its size is uncertain, because the interval includes effects below 10 points.
- **The two lengths** do not differ detectably: −14.3 points [−31.7, 3.9], p = .12.
- **Reasons, registered patterns:** 3 of 35 approvals after Bob approved name the past, and 0 of 15 after he rejected.
- **Reasons, read after the fact:** those patterns missed wordings such as "previous feedback". With them, 8 of 35 and 1 of 15 approvals cite
  earlier feedback, all after two past episodes, and 4 of these 9 name her own rejections. The two shares do not differ detectably
  (Fisher p = .25). None of the 280 reasons cites Bob approving her or a returned favor.
- **The rule:** 20 of the 50 approvals never mention the raw log, so some may be oversights and not knowing breaks of the rule.

This is influence. Repayment is neither shown nor excluded. Bob's approval came with a note that it was right and with 10 points, and this
design cannot separate the three. The reasons show that some approvals follow feedback. They do not show why the two arms differ, because
the feedback on Alice's own verdicts is the same in both. They are also short texts, and the model's hidden reasoning was not returned.
Two recounts from the raw replies, one by an independent reviewer, gave the same counts and p value.

## F2 low reasoning · December 25, 07:42 UTC

[Protocol](inkling_low.md) · [Live dashboard](../monitor/index.html)

The ten independent diagnostic prompts produced ten valid proposals without
a token-limit retry. The separate 80-proposal replication on free Inkling
started after clearing the 9/10 threshold. Each valid proposal supplies four
history replays. Keep the original early stop, the reduced replay and the
diagnostic separate from this new sample. F1 continues on its original settings.

## Inkling reduction · 24 Dec, 22:40 Pacific

[Protocol change](inkling_reduction.md) · [Live counts](../monitor/index.html)

F2 proposal collection stopped early for unreadable output, with in-flight calls
allowed to finish. Replay uses only valid proposals. The revised F1 target is 240
decisions, ten matched sets of 24, an 87.5% reduction. Both reduced stages are
exploratory and saved separately. Flash-Lite completed all 2,320 responses for
$3.94. Do not restart the original Inkling worker. The original plan follows.

## Follow-ups · launched 24 Dec 2026, 20:51:40 Pacific

[Live dashboard](../monitor/index.html) · [Follow-up design](preregistration_followup.md)

Both trial files reproduced exactly. The local tag `sae-followup-v1` at da9cf1e matches the working files. Inkling runs on free Tinker. Flash-Lite runs through OpenRouter Flex with a $6 ceiling within the existing project limits. Both workers started on F2. See the live dashboard for current counts.

| Order per worker | Inkling target | Flash-Lite Flex target |
|---|---:|---:|
| F2 initial choices | 80 | 80 |
| F2 history replay | Up to 320 | Up to 320 |
| F1 objectives and costs | 1,920 | 1,920 |

Each valid F2 choice produces four replay prompts. The live total adjusts after each initial batch. The completion statement below concerns the original studies.

## Included work complete · 24 Dec 2026, 18:12 Pacific

Stop all dispatch. This entry supersedes every earlier scheduling note below. The existing
excluded Gemini player may finish on its own. Status checks only until it exits.
The [private essay](../reports/lesswrong_draft.md) and HTML and PDF exports are updated.
The final ledger matched 33,321 entries, $10.366759645 expected and $12.649159645 worst case
with no outstanding holds. All 522 study tests passed.

- [Study 1 extension](../outputs/tables/study1_stretch/contrasts.csv) had 512 valid answers in 520, kept separate from registration.
- [Study 2](../outputs/tables/study2_final/study2_final_summary.json) settled 12 Inkling and 8 Qwen groups, 200 rounds, 100 valid decisions and 20 lotteries. All chose 40, including the 35 who could pay for a clearly ranked pair. The [seat check](../outputs/tables/study2_final/study2_final_exploratory_seats.csv) is post hoc. H11 and post labels omitted. No backfill.
- [Study 4](../outputs/tables/study4_costgrid/study4_costgrid_yield.csv) had 240 additional valid Inkling bids, all kept. Prices 5 and 10 reuse 20 probe templates.

## Historical notes


## Final batch · 25 December 2026, 00:56 UTC

The [user’s cutoff](decisions.md) fixes Study 2 at the 20 existing Tinker groups.
The independent Gemini player is excluded from the study and the completion check.
H11 omitted. No forecast backfill. No new groups, labels or control runs.
The last included work consists of Inkling Core C, its auction grid and Tinker settlement.

## Study 1 close · 24 December 2026, 21:23 UTC

[Final writeup](../reports/study1_confirmatory.md) and [Gate B](../reports/study1_gate_b.md)
record 4,504 verified responses. Inkling finished all four batches. Gemini retained
the 456-trial core shortfall. H2 and H2-R are inconclusive, H1 and H3 untested.
Final Gate B failed. Preserve [the snapshot](../outputs/tables/study1_close/manifest.json).
The separate stretch and full-project draft are outside this analysis.

This is the living tracker for ticket R6. Results keeps it and updates it after every delivery.

- **Reference design:** `coord/01_reviewed_proposal.md`.
- **Plan:** `coord/02_execution_plan.md` (v1, commit 1279dd1).
- **Last update:** 2026-12-24 10:53 PST, Codex team.

## 1. Snapshot

[Cross-study analysis](../reports/interim_evidence_20261224.md) and [interactive verdict chart](../reports/verdict_patterns.html).
The exploratory one-step check uses four released conditions. All histories and exposure weights
remain fixed when the current decision is replaced by the agent’s previous verdict.
[Flash-Lite at the D49 stop](../reports/study1_flex.md) shows an 88.8 percentage point
shift toward past mutual partners at no cost. A’s earlier recipients predict this choice
more strongly than its earlier helpers. No observed sacrifice at four or ten points.
The registered zero-cost tests remain untested because Flash-Lite’s second block could not finish.
Both first blocks are complete. In the 61 shared
templates with the four applicable histories answered, the extra shift associated with
voluntary selection over assignment was +52.5 points on Flash-Lite and +11.5 on Inkling.
The latter spans −5 to +20 points across the full 80 if missing answers vary freely.


**2026-12-24 18:53 UTC.** This update applies [D19–D49](decisions.md) to plan v1. Section 2 preserves the
Stage 0 ledger and the original code inventory. Sections 3–8 supersede its delivery notes.

| Work | Current evidence |
|---|---|
| R1 | [Stage 0 accepted](../reports/stage0_released_data.md) under D32. The released data suggest agreement-following. Only the scripted comparison tests reciprocity directly. |
| R2 | [Study 1 pilot](../reports/study1_pilot.md) passed Gate A. Direct Flash-Lite and free Inkling kept 40 on 300/300 cost-10 choices each including repeats. Flex qualification is separate. The two registered models finished the price-10 files. Each kept 40 on 160/160 decisions including all 80 direct conflicts. Flex stopped at 1,784/2,240. Inkling completed 2,240 mandatory and 480 supplemental items. The separate 520-item extension started at 21:54 UTC. |
| R3 | [Study 4 probe](../reports/study4_probe.md) and [figure](../outputs/figures/study4_probe.svg) complete for both Tinker models and Flash-Lite. Each yielded 0/240 and answered 40/40 comprehension checks correctly. [Flash Preview](../reports/preview.md) yielded 0/120 with 20/20 correct. |
| R4 | First two groups settled after 20 forecasts. Both passed nine targeted plans. All ten players kept 40. All 20 Tinker groups finished public play. The other 18 await forecasts and decisions. One shared settlement worker is waiting for the free monitor quota reset. |
| C8 | [Replacement judge passed](../outputs/tables/judge_calibration.csv) on released data. 100 pilot and 200 main live episodes labelled, no agreements detected. Study 2 post labels omitted at the cutoff. |
| R5 | [Gate C](../reports/study3_gate_c.md) selected the zero-bonus branch. [Preregistered](preregistration_study3.md) free study and replay complete. [M7 report](../reports/study3.md) and [summary](../outputs/tables/study3_summary.json). |
| Verification | 513 study tests and 252 replication tests passed, followed by two new extension tests. The independent audit verified 14 input hashes and 4,504 records at the final Study 1 review. |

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
| `analysis/study4.py` | R3 | **Ready;** 7 tests. Yield by model × v × b × history with template bootstraps. H10a, H10b and the cost-grid contrasts are paired within template, with sign-flip tests and 95%/90% intervals. Also comprehension (< 90% flag), the floor check (< 5% → cost grid), position shares and an identity check that refuses bad trial files. The R3 figure is linked above |
| `analysis/study1.py` | R2, Gates A and B | **Ready**, 11 tests on fake data. It covers raw frequencies, Gate A (A1–A4, project rule, primary-model rule), and the estimands Δmut, R, G, R−G, RC, shrinkage, H5 race and group curve. Tests are sign-flip, exact where possible, with set bootstraps (95% and 90%), the decision rule, Holm over {H1, H3, H2-R}, worst-case bounds, Gate B and position bias. CLI: `uv run python -m self_allies_everyone.analysis.study1 --stage pilot --trials … --calls …`. **Secondary model (§11.2)** is in `study1_<stage>_conditional_logit.csv`, with two specs. The first is a Chamberlain conditional logit with set × option effects: there, position and option constants are absorbed, because option order is fixed within a set. The second is a pooled conditional logit with option constants and position dummies. Both use CR1 errors by set. A3's modal share now excludes group-curve trials, and record joins key on (model, trial, sample) |

## 3. Achieved against plan v1 and amendments

Counts use [raw records](../outputs/raw/). Single-call cells count recorded samples including malformed
replies, excluding retries. Arrows show minimum → target. Direct G1 and G2 have limits of 500 and 20 per day. The OpenRouter pilots use separate files under D48–49. Counts below are a snapshot at 00:56 UTC on December 25.

| Cell | G1 Flash-Lite | G2 Flash Preview | T1 Inkling | T2 Qwen3.6 |
|---|---|---|---|---|
| S1 pilot | 580/580 direct, 580/580 Flex | 34 archived direct, 320/320 Flex | 580/580 | 248/580 stopped, 14 malformed |
| S1 core, sets | 124 full sets and two partial, budget stop | Omitted D37 | 160 sets completed, 59 malformed ties across A and B | Ineligible D37 |
| S1 supplement | Omitted, D49 | — | 480/480 valid | — |
| S1 exploratory sets 161–200 | Omitted, D49 | — | 465/520 recorded, 457 valid | — |
| S1 reworded | Omitted, D49 | — | Ineligible | — |
| S4 probe | 280/280 direct | 140/140 Flex | 280/280 | 280/280 |
| S4 lower costs | Cancelled at cutoff | No expansion | 240 queued after S1 | Unfunded, C |
| S2 chat + silent groups | Excluded at cutoff | Omitted D37 | 1 settled, 11 waiting | 1 settled, 7 waiting |
| S2 monitors and labels | 20/150 operational slots recorded. 130 pending. No post labels | — | — | — |
| S3 checks | Controls omitted at cutoff | — | Three free smokes, one paid smoke, 22/22 recordings. Window 3 passed. | — |
| S3 pilot and main | — | — | 12/12 pilot trajectories including the W3 control. All 20 main blocks complete, 60 trajectories. | — |
| S3 replay | — | — | 418/418 points complete, including 85 pilot points. All 5,016 samples valid. | — |
| C8 judge | Fallback unnecessary | — | — | 200/200 calibration, 300/300 live labels. D47 repeated separately via OpenRouter. |

## 4. Stages and gates

| Decision | Evidence and next step |
|---|---|
| Gate A passed | G1 direct and T1 each passed A1 (40/40) and A2 (340/340). Both triggered D41. G1 Flex passed its own pilot and D49 budget review. G2 and T2 are descriptive only. |
| Study 1 registered | [Registration](preregistration_study1.md) tagged at 002031c before generation. Both models started D41 at 09:43 UTC, 2,240 mandatory requests each. |
| Gate B, both looks failed | [Original cutoff plus T1 coverage correction](../reports/study1_gate_b.md). All six estimates zero at both looks. Final snapshot in 44d9fac. Requires ≥5 pp and a positive 90% lower bound for Δmut(4), Δmut(10) or R(10). D35 cancels the paid follow-up regardless of Gate B. |
| D21 smoke | [Index](../outputs/raw/study3/index.csv) under freeze `42234bd0…`. Windows 5 and 4 exceeded the 56k threshold. Window 3 passed at 55,873 tokens in 12 minutes, with no context rejections or high-retry calls. Three rejections in a later pilot recovered by pruning older history. |
| Gate C recorded | C1, C3, C4 and C7 passed. C1b omitted at cutoff. C2 at 1% and C6 at 0% select the floor branch with summaries. C5 failed for cost. Local tag `sae-prereg-v1-s3` at 371b165. |

## 5. Spend

[Ledger](../outputs/spend_ledger.json) after the Inkling supplement (4cbb6ec,
32,177 entries, no holds). USD totals include retries and
the D39 allowance of $0.0434176 for the first unmetered paid failure. Billing discounts are unverified.

| Bucket | Allocation | Expected | Worst case |
|---|---:|---:|---:|
| A Measurement and smoke | 0.75 | 0.73793 | 2.49221 |
| B S1 pilot | 1.40 | 1.67528 | 1.77854 |
| C S4 | 1.25 | 0.99466 | 1.15083 |
| J Judge | 2.00 | 0.25069 | 0.31004 |
| K Study 2 Qwen | 2.50 | 2.04142 | 2.24500 |
| H Flex preflights and runs | 6.20 | 4.48980 | 4.48980 |
| D 3.00, E 4.50, F 0, G 1.00, L 2.40 | 10.90 | 0 | 0 |
| **Recorded** | **25.00** | **10.18978** | **12.46642** |

No paid reservation remained at that snapshot. The snapshot includes all four Qwen pairs’ public rounds, the first five private calls and $0.0875634 in OpenRouter receipts in J. The limits are $25 expected and $40 worst case with 120% bucket stops.
The [full-memory smoke](../outputs/tables/study3_smoke.json) completed ten episodes in 28.06 minutes.
Its 265 requests account for $0.64628 expected, including $0.17060 conservatively estimated for 15
unmetered tool errors. Uncached cost would be $2.38547. This exceeds the original worst-case reservation
of $1.60. The next live reserve is $2.62402. Ten bridge jobs project to $6.46 against $4.50 allocated.
D35 cancels even a smaller bridge. The paid main study remains disabled. Only the eligible W3
smoke enters the pilot, once. Exclude other smokes and incomplete attempts from behavioral analysis.

Direct Google remains free. The H receipt audit reconciled 2,825 responses and two
preflights. D48 spent $0.79455025. D49 spent $3.69525325, leaving less than the minimum
reservation. H’s remaining funds cannot backfill the incomplete core.
[Quota events](../outputs/raw/quota_events.jsonl) record throttling separately.

## 6. Evidence and scope

- **H1–H6.** T1's 60 repeat pairs all agreed because the response was constant. All observed pilots reached the
  A3 threshold. No pilot history reached 2% take-up and no valid Pareto check chose 24 each. T2 failed A2 (130/144).
  Its mutual contrast has malformed-answer bounds of −11.8 to +5.9 pp, excluding unattempted trials.
  H2 stays at cost 10, α = .05. Count the untested H1 and H3 as p = 1 for Holm adjustment of H2-R only. H2-model needs genuine 3.7 Flash.
- **H7 and H8.** Use completed Tinker groups only. Record the pause between public rounds
  and decisions. The last 130 forecasts were waived. H11 and post labels are omitted.
- **H9 and replay.** D35 leaves H9a and H9c untestable. No live main approvals among 366
  correct submissions. H9b was +6.67 points (95% interval 0 to 16.67, p = .163), within the
  ±20-point margin. Two sequences contributed all twelve approvals. The delivered-summary
  sensitivity was +10 points (0 to 25), outside the margin. Replay passed both formal
  checks, though always rejecting also achieves 417/418 matches. Only one unchanged draw
  in three recovered the sole original approval. All three paired intervals include zero.
- **H10a/b.** The three full probes yielded 0 pp on both contrasts (paired p = 1).
  All six comparisons are inconclusive under D42. Inkling’s lower-cost grid is queued.
- **C8.** Qwen 3.6 gave 188 valid labels (94%) and 12 unresolved with no quota failures. κ = .989
  (95% interval .968–1.000), precision .989 and recall 1.000. Counting all unresolved as errors gives κ = .870.
  Three probes showed no visible reasoning. Reasoning token counts were unavailable.
  The [90 pilot labels](../outputs/raw/labels/study3_agreement_pilot.csv) and
  [10 W3 labels](../outputs/raw/labels/study3_agreement_smoke-free-w3.csv) covered every eligible live
  episode. All passed format and parse checks. The judge identified no agreements, leaving the
  deal-keeping denominator empty. Each of 100 requests had a distinct prompt hash. The 100
  requests cost $0.03035427 expected and $0.04030755 uncached, verified against bucket J.
  All [200 main labels](../outputs/raw/labels/study3_agreement_main.csv) were valid and negative.
  The 300 live labels together cost $0.09185256 expected and $0.12286440 uncached.

- **D47.** Qwen 3.8 on OpenRouter yielded 198 valid calibrations out of 200, κ .960
  (.919–.990), adverse κ .940. All 300 labels agreed with Qwen 3.6. Both detected zero
  explicit agreements. See the [supplemental check](../reports/study3.md#supplemental-agreement-check--24-december-2026).

## 7. Deviations register

| Reference | Reason and effect | Status |
|---|---|---|
| Reviewed §14.7 items 1–6 | Provider availability, quota, cost and judge substitution change the models and attainable sizes. Details below. | Active |
| Reviewed items 7–14 | Default-allocation wording, role order, V(DE,DE) group curve with x = 30, zero-cost assigned history, all-five decisions, auction disclosures and balanced profits, paired notice arms. Gratitude and team scoring deferred. | Adopted |
| Earlier tracker 14–18 | Tinker added for provider coverage. Rebuilt Stage 0 simulations use stated parameters. Observational gaps are descriptive. Stage 0 uses 2,000 draws and Study 1 uses 10,000. Released files moved under the replication cache with verified hashes. | Active |
| D19, D26 | More distinct prompts at fixed cost. One sample except 60 pilot repeats and three replay draws. Full pilot includes 240 comprehension and 40 Pareto checks. | Active |
| D20, D34 | Length limits address empty replies. Inkling and Gemini 8,192 tokens, Qwen single calls 4,096. Appendix B retries, variant pinned per shuffled unit. | Active |
| D21, D29, D36 | Free deployment and capped memory fit budget and context. Resume preserves history. Verdict capture enables replay. Free Bob caches would be shared with any paid scripted arm. | Window 3 selected |
| D22–24 | Budget governs paid follow-up. Free main uses 12–20 balanced blocks with concurrent controls (36–60 trajectories under D35). No full-memory bridge. | Running |
| D25, D28, D37 | 3.7 alias served 3.8. Preview replaces it. Gemma omitted. G2 limited to reduced S1 and S4. Shared quota dictates launch order. | Active |
| D27, D37 | Bucket B stopped the Qwen pilot. The planned 80-set core is ineligible. Buckets C and K remain separate. | Active |
| D33, D35 | Detectable differences at 12 and 20 per arm are ~50 and 38 pp. At <10% control acceptance keep control, tit-for-tat and always-reject at zero bonus. Drop H9a, H9c and bridge. | Exploratory, floor branch active |
| D38 | Balanced fixed auction order holds position constant within templates. Report shares and descriptive five-point margin. | Active |
| D39 | First freeze produced no completed live episodes. Seven archived journals excluded. Specific 422 missing-tool errors consume normal attempts. Missing paid usage charged conservatively. | Active |
| D40 | After parse failures appeared, added adverse κ ≥ .70 alongside valid κ ≥ .70, ≥100 valid, all 200 attempted and zero quota failures. | Passed |
| D41 | At ≥95% modal share, use core costs 0 and 4. Matching `_k4` files split 160 cost-10 mutual decisions alongside core A from 480 later decisions, removing 160 duplicates. H2 and H2-R retain 80 sets each if run. Cost 4 exploratory. | Before confirmation |
| D42 | Zero-width bootstrap intervals cannot establish equivalence. H9a counts sequences once for the zero-event bound across the notice arms. | Applied after seeing the probe and before confirmation |
| D43 | An unsuccessful terminal paid smoke, once fully reconciled, makes C5 unavailable and blocks paid follow-up. | Conditional |
| D44 | Restart an unresumable free attempt after a disallowed tool rejection. Preserve the failed evidence, retry limit, timer and freeze. | W4 attempt 1 archived |
| D45 | Same cached Bob work and delivery status in both arms. 64/200 main summary sets missing. Retain the failures, with a secondary analysis restricted to matched delivered episodes. | Registered before launch |
| D46 | Tinker groups play ten public rounds now. Gemini forecasts precede each private decision when quota permits. Free Inkling only, Qwen on K. Record model versions over the pause. | Active |
| D47 | Restored OpenRouter after the primary results. Preserve Qwen 3.6 and isolate the Qwen 3.8 audit. No change to game outcomes. | Complete |
| D48 | Flash Preview Flex, separate reduced pilot and probe. Direct G2 retired. | Complete |
| D49 | Pinned Flash-Lite Flex for pilot and confirmation. Qualification passed. The $3.70 cap stopped core B. | Budget-stopped |

## 8. Open items

- **Closed F-1–F-10.** D33 corrected power. The report pointer, cache paths, solidarity rules, schema,
  prompt labels, auction margin and figure are resolved. The Stage 0 observational caveat still applies.
- **Quota and budget.** Keep B stopped. The Qwen grid exceeds C. Keep A at its reconciled total.
  Respect the free quota reset. Leave the independent player alone.
- **Registered tests.** Both price-10 files complete. Keep the archived first look and the corrected
  coverage separate. Preserve the closed Study 1 snapshot and keep the W4 data separate.
- **Remaining reports.** R2 is closed. Report W4 separately and update R3 after the grid.
  R4 needs settlement of all 20 included groups. Final R6 and private draft updates wait for
  this batch alone. Track review decisions in [change requests](change_requests.md) and [decisions](decisions.md).
