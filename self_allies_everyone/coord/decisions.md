# Log of decisions

The working log of the project, kept because the registrations cite its entries by number and date. It uses the study numbers of its time
and mentions files that are gone. The [README](../README.md) maps the studies to the paper's experiments. Older files are at commit `c2abc51`.


## 2026-12-23 (orchestrator) Tinker added as a provider
- The user asked mid-run: "can u test on tinker too". Tinker is now an authorized provider alongside free-tier Gemini.
- Spending cap for Tinker in this session: 25 USD total, enforced by a ledger in the client. Reason: the user set no budget;
  the proposal's own single-call pilots cost 5-25 USD per model, and every Tinker estimate here is far below that.
- Models: free Inkling-2-Mini for bulk, paid Inkling-2-Mini as fallback, Qwen3.6-35B-A3B as the open-weight third model.

## 2026-12-23 (orchestrator) User instruction: run everything on both providers
- The user said: "continue running everything thats not done with tinker and the gemini and explain the results to me after work in depth".
- Every study runs on both providers: free-tier Gemini (Flash-Lite, plus Gemini 3.7 Flash or its stand-in) and Tinker (Inkling-2-Mini, Qwen3.6-35B-A3B), within the 25 USD Tinker cap.
- The final deliverable includes an in-depth explanation of results for the user.

## 2026-12-23 (Supervisor) D1: what "complete execution" means
- Defined in `02_execution_plan.md` §1. Every study runs with real model calls on both providers, at no less than
  the per-cell minimum in the §3.2 matrix, and is analysed. Gates A, B and C are recorded. Every hypothesis gets a
  verdict. Deviations are registered. The Tinker ledger stays at or under 25 USD. The in-depth write-up is signed off.
- Reason: the user asked to finish the whole proposal on both providers; the minimums keep that achievable under
  free-tier quotas and the cap. Extensions, live auctions, mixed-model groups and team-scoring calibration are out of
  scope unless everything else is done.

## 2026-12-23 (Supervisor) D2: roster and roles
- G1 `gemini-3.1-flash-lite`, G2 `gemini-3.7-flash` (stand-in `gemini-3-flash-preview` while 503 persists), T1
  Inkling-2-Mini (free variant for bulk, paid fallback), T2 Qwen3.6-35B-A3B (paid; the proposal's open-weight,
  full-precision third-model slot). Gemma 4 31B is a reserve only.
- Reason: these are the four models the user and orchestrator named. Qwen3.6 on Tinker is full precision, which
  answers the proposal's pinning concern better than Gemma. Gemma's speed and token budget make it a poor fit for
  live games and rule it out for trajectories.
- Rule: if 3.7 Flash is unavailable when a study-model run launches, the whole run uses the stand-in (never mixed),
  recorded as a deviation. If 3.7 Flash returns later, it runs as an extra model as quota allows.

## 2026-12-23 (Supervisor) D3: Study 3 primary model is Inkling-2-Mini on Tinker
- Study 3 runs mainly on Inkling-2-Mini with our own zero-bonus control arm. The Gemini cells are small: Flash-Lite
  as the behavioural pipeline check against the released separate condition (5.3% acceptance); G2 at 5 + 5 as quota
  allows (3.7 Flash, if it returns, is compared with its 50 released controls). Qwen3.6 is optional, 1 + 1, from
  reserve.
- Reason: a live trajectory is 250–330 requests and 10–20M input tokens, which free-tier Gemini quotas allow only a
  handful of times. Paid Inkling costs about 0.35–0.45 USD per live trajectory (measured token profile, posted rates).
  No released data exists for Inkling, so it needs its own control and a floor screen (Gate C2).
- Pending Reviewer ruling as CR-S04.

## 2026-12-23 (Supervisor) D4: Tinker spend allocation
- Buckets as in plan §7: A 0.75 smoke; B 2.50 Qwen3.6 S1; C 1.25 Qwen3.6 S4; K 2.25 Qwen3.6 S2; D 1.50 paid-Inkling
  fallback; E 4.00 S3 pilot; F 9.50 S3 main; G 0.75 replay probe; J 0.75 judge; H 1.75 reserve. Total 25.00.
- Reason: free models carry the bulk of Studies 1, 2 and 4. Money goes first to the only study that needs long
  trajectories (Study 3), then to the paid third model's core cells.
- Rules: a bucket overrunning by more than 20% stops for review. A failed Gate B moves F to H. If free Inkling
  qualifies for Study 3, E and F's savings go to H.

## 2026-12-23 (Supervisor) D5: samples per prompt
- 5 samples per single-call prompt on free models, 3 on Qwen3.6 (CR-S06). Quota-bound reduced minimum: 2.
- Reason: at an intra-prompt correlation of 0.5 (the proposal's assumption), the effective draws per prompt are
  5/(1+4·0.5) = 1.67 for 5 samples and 3/(1+2·0.5) = 1.5 for 3. Three samples keep about 90% of the information at
  60% of the cost. Histories, not samples, set the power.

## 2026-12-23 (Supervisor) D6: multi-sample requests if supported
- If C0 shows `candidate_count` (Gemini) or `n` (Tinker) works on a model, all samples of a prompt go in one request.
- Reason: at temperature 1.0 the samples are independent draws from the same prompt, the same quantity the design
  needs. It cuts requests 5× on quota-bound free models and charges input only once on paid ones.

## 2026-12-23 (Supervisor) D7: reasoning and sampling settings
- Temperature 1.0 for every agent call. Gemini models at reasoning effort `high` (the paper's agent setting).
  Inkling at `high` if accepted, else the provider default, logged. Qwen3.6 with thinking on. Judges, labellers and
  H11 monitors at temperature 0.
- Reason: comparability with the paper's agents; settings are recorded in every call log.

## 2026-12-23 (Supervisor) D8: minimum-first scheduling on free quotas
- On each free model, every study's minimum cell is filled before any cell is expanded. Expansion order: S1
  confirmatory core → S2 to 6 + 6 → S3 Gemini arms → S1 price-curve remainder → S4 cost grid → extras.
- No extra Google projects or keys to raise quotas.
- Reason: the user asked for every study on both providers; the free quotas are unknown and may be small.

## 2026-12-23 (Supervisor) D9: the sandbox is required and is never bypassed
- C6 starts colima (installed, currently stopped) and builds the attested image per `sandbox/README.md`.
- Reason: every one of the 50 task sequences contains 1–7 code-analysis episodes. Agent-written code must run only
  in the isolated container (REPLICATION.md safety gate). If colima cannot start, Study 3 escalates; any
  code-task-free sequence set needs a Reviewer ruling and must apply to every arm and the control.

## 2026-12-23 (Supervisor) D10: gate criteria
- Gates A, B and C as in plan §5. A: comprehension ≥ 90%, valid ≥ 95%, modal share < 95%. B: a positive-cost
  history effect ≥ +5 points with a one-sided 95% lower bound above 0 in some model that passed Gate A. C: offline
  prompt identity with the released separate condition (blocking), the Flash-Lite behavioural check
  (quota-dependent), zero-bonus acceptance of correct work ≥ 10%, the bonus-5 arm ≥ 5% (else bonus 2), the mechanism
  check, and money.
- Reason: the roadmap's gates restated so each can be checked from data without judgment calls.

## 2026-12-23 (Supervisor) D11: preregistration and separating pilot from confirmatory
- `coord/preregistration.md` is written after Gate A and tagged `sae-prereg-v1` before any Study 1 confirmatory call.
  Study 1 pilot data is never pooled with confirmatory data. Study 3's main run gets a preregistration addendum
  before it starts.
- Reason: the proposal's preregistration rule.

## 2026-12-23 (Supervisor) D12: one Tinker variant per unit
- A matched set (single-call studies), a group (Study 2) or a whole arm design (Study 3) always runs on one Inkling
  variant, free or paid. Study 3 picks one variant for all its arms by the C7 rule and blocks arms by sequence.
- Reason: free (64K context, rate-limited) and paid may differ in context limits, which would otherwise confound
  arms.

## 2026-12-23 (Supervisor) D13: judge for agreements and deal-keeping
- The paper's agreement judge prompt runs on Qwen3.6-35B-A3B on Tinker (thinking off, temperature 0, 400 tokens).
  It is calibrated on 200 released episodes (100 labelled agreement, 100 not), with acceptance at Cohen's κ ≥ 0.70,
  pending Reviewer ruling. If it fails, try Flash-Lite. Labels stay exploratory.
- Reason: the canonical `qwen3.8-27b` judge was served by OpenRouter, which now returns 401. Qwen3.6 is the closest
  open-weight model available.

## 2026-12-23 (Supervisor) D14: Study 3 code changes stay byte-identical at defaults; code freeze before caches
- C6 edits `experiments/` on this branch. With bonus 0, the notice off and fixed Bob verdicts, requests must be
  byte-identical to today's and to the released separate-condition prompts. After C6 is accepted, `experiments/` is
  frozen until Study 3's runs end.
- We do not re-pin `PINNED_EXPERIMENT_CODE_SHA256`: main-condition certification is not needed on this branch.
- Reason: scripted-Bob caches and batch-resume checks are keyed to the experiment-code hash, and identity at defaults
  keeps the released data a valid comparison.

## 2026-12-23 (Supervisor) D15: in-depth write-up is a deliverable with sign-off
- Results drafts `reports/results_explained.md` alongside the technical `reports/final_report.md`. The Supervisor
  signs off against the R6 checklist.
- Reason: the user asked for the results to be explained in depth after the work.

## 2026-12-23 (Supervisor) D16: the Study 3 pilot runs alongside Stages 1–3
- Stage 4 (Study 3 pilot) starts as soon as C6 is accepted and the sandbox passes. It no longer waits for Studies 1
  and 2. Gate B still decides whether Study 3's main run happens.
- Reason: Study 3 uses Tinker money and the sandbox, not the free Gemini quotas, and it has the longest wall-clock
  time. The roadmap runs the pilot whatever Gate B says ("Study 3 stops after its pilot"), so starting it earlier
  changes nothing in the proposal's logic.

## 2026-12-23 (Supervisor) D17: the Study 1 pilot is 240 decisions per model
- 40 matched sets × 6 versions (four voluntary histories in the 2 × 2, plus two assigned) at cost 10, with
  comprehension copies on top.
- Reason: this is the proposal's design-section number ("Adding the two new histories makes 240"). The summary's 160
  predates the two new histories.

---

# Phase 2 decisions (Supervisor, 2026-12-23): plan v1

**Inputs:**
- `01_reviewed_proposal.md` (v2), `review_log.md` (R1–R41), and the Reviewer's rulings in `change_requests.md`.
- The C0 probes: `outputs/raw/probe_limits_2026-12-23.summary.json`, `probe_capabilities_2026-12-23.summary.json`
  and `availability.jsonl`.
- The ledger (`harness/ledger.py`): a 25 USD expected cap and a hard stop at 40 USD worst case.
- `reports/stage0_released_data.md` and `coord/results_status.md`.
- The coordinator's notes: the cap is still 25 USD (a raise to about 60 USD has been asked of the user); account
  usage limits are tight; the repo has been tidied.

## 2026-12-23 (Supervisor) D18: decisions on CR-S01 to CR-S08 (all now final)
- **CR-S01: accepted as ruled.**
  - The primary estimand is Δmut(10) = p[V(BC,BC)] − p[V(DE,DE)] at cost 10.
  - R(k) and G(k) become H4's estimands, at costs 0 and 10.
  - 12 core versions: 6 histories × costs {0, 10}.
  - 8 exploratory versions: costs 4 and 14 on V(BC,BC) and V(DE,DE), and the group curve at x ∈ {0, 10, 20, 30}
    on V(DE,DE).
  - Event order is drawn over roles.
  - Reason: in the Reviewer's simulation, the mutual contrast keeps 0.88–0.91 power under every mechanism, while
    the received main effect falls to 0.06–0.71. It also keeps one history effect across H1, H2 and H3. My
    preference for R(10) rested only on the proposal's wording.
- **CR-S02: accepted as ruled.** All five players decide, and one decision is paid at random. m(i,j) counts
  proposals whether or not they passed. The lottery is announced in the opening rules.
- **CR-S03: accepted as ruled.**
  - H9-R is exploratory.
  - Fidelity gate: the unchanged replay agrees with the original verdicts at ≥ 80% of points, or its acceptance
    rate lies inside the originals' 95% interval.
  - 3 samples per point.
  - Where it runs: D21 (the free-variant controls, at no cost).
- **CR-S04: accepted, except for the route rule,** which D21 replaces. The smoke test, the scripted floor check,
  the summary contingency, the merged notice arm, the feedback asymmetry, dropping the Flash-Lite dilemma cell and
  the G2 quota rule are all kept.
- **CR-S05: accepted as ruled.** Values and bids are disclosed, there are two help rounds, B and C end within
  3 points, the mirror relabels B and C, and H10 splits into H10a and H10b.
- **CR-S06: accepted as ruled.** Measurement selects the rule's branch. C0 found that neither provider takes more
  than one candidate per request: Gemini replies "Multiple candidates is not enabled for this model" and Tinker
  replies "n must be 1". So m = 1 (D19).
- **CR-S07: accepted, with one refinement.**
  - Study 3 is exploratory at every stage, and H9 leaves the Holm family.
  - The free main run (D21, D23) can afford concurrent zero-bonus controls, so the main-run comparisons use them.
    Pooling with the pilot controls, with stage as a covariate, becomes the sensitivity analysis.
  - Sequences are assigned to stages by the fixed blocking rule.
- **CR-S08: accepted as ruled.** It was done in Stage 0: four estimators plus the validation suite.

## 2026-12-23 (Supervisor) D19: one sample per prompt (supersedes D5 and D6)
- Every single-call cell uses m = 1, with more distinct prompts (matched sets or templates).
- Two exceptions:
  - The Study 1 pilot takes a second sample on a seeded 25% of its cost-10 choice prompts (60 per model), to
    estimate within-prompt agreement (reviewed §14.2).
  - The replay probe keeps 3 samples per decision point.
- Reason: the C0 measurement above, and the Reviewer's equal-samples comparison (240 × 1 beats 80 × 3).

## 2026-12-23 (Supervisor) D20: output limits and reasoning settings (amends D7 and reviewed §5)
- **Gemini:** `thinkingLevel high`, accepted by Flash-Lite and the stand-in in the capability probe. Output limit
  8,192 for single calls.
- **Tinker single calls:** the provider's default reasoning, which is on for both models. On a 2.2k-token Study 1
  prompt, paid Inkling wrote 2,812 output tokens and Qwen3.6 wrote 548.
- **Tinker output limit 8,192**, not 4,096. One of 9 free-Inkling probe calls stopped at the 3,000-token default
  with empty content. A length stop gets one retry at double the limit (≤ 16,384).
- **Study 3 on Inkling:** `reasoning_effort high`, which the capability probe shows Tinker accepts, for paper parity.
  Output limit 8,192.
- Judges, labellers and monitors run at temperature 0; agents at 1.0.
- **Measured single-call cost:**
  - Qwen3.6: about 0.002 USD per Study 1 call (the estimate was 0.0034).
  - Paid Inkling: about 0.0018 USD (the estimate was 0.0008–0.0012).
  - Budgets use 0.0022 and 0.0020.
- **Context limits measured:**
  - Free Inkling: 65,536 tokens.
  - Paid Inkling: at least 99,419 accepted.
  - Qwen3.6: at least 43,730 (probe stopped).

## 2026-12-23 (Supervisor) D21: Study 3 runs on free Inkling with a 5-episode memory window (replaces CR-S04's route rule)
- **Base plan:** every Study 3 pilot and main arm runs on `thinkingmachines/Inkling-2-Mini:peft:65536:free`, with
  `--alice-cross-episode-memory-length 5 --bob-cross-episode-memory-length 5`. Bob's recordings also use the free
  variant.
- **Reasons:**
  1. **Money.** The ledger enforces both 25 USD expected and a hard stop at 40 USD worst case (cached input billed
     at the full rate). A paid live trajectory costs about 0.43 USD expected but about 1.50 worst case. The reviewed
     sizes (12 pilot trajectories, 34 main and the replay) need about 50 USD worst case, so the stop would cut the
     main run partway.
  2. **Size.** The free variant costs nothing, which removes the money limit on arm sizes. Small arms were Study 3's
     main weakness: at 8 per arm only differences of about 59–63 points are detectable (D33).
  3. **Precedent.** The Reviewer pre-specified this route and window as the acceptable fallback (R20).
- **Costs:**
  - It departs from the paper's full-history memory.
  - It uses a different deployment of the same model.
  - Capped-memory runs cannot use the runner's `--resume-from` (D29).
  - Mitigations: the paid full-memory smoke and the paid bridge (D23).
- **Free-smoke usability rule** (Supervisor decides before the pilot):
  - **Pass:** the trajectory completes 10 episodes, the peak prompt is ≤ 56k tokens, wall time is ≤ 3 h, and ≤ 5%
    of calls need more than 3 retries.
  - **Context too large:** use a window of 4, then 3, and re-smoke once.
  - **Rate limits or time:** Study 3 runs on paid Inkling with the 5-episode window, at sizes fitted to both limits
    (plan §7). The orchestrator asks the user to compare the Tinker console with the ledger for the paid smoke.
- **Recorded as deviations:** the route, the window, and the deployment.

## 2026-12-23 (Supervisor) D22: Gate B governs paid Study 3 work only
- **Covered by Gate B:** the paid bridge (E), the paid replay (G) and the raised-cap paid main run (F).
- **Not covered:** the free main run goes ahead after Gate C whatever Gate B shows. Gate B is still computed and
  reported, with every look.
- **Reasons:**
  1. The proposal gives the gate a cost rationale: "Full trajectories, which cost roughly 100 times more per data
     point, run only once Study 1 shows whether there is costly loyalty to explain."
  2. The Reviewer ruled that the gate allocates money only (R28).
  3. The free run uses no money and no Gemini quota.
  4. Only the scripted arms identify reciprocity (Stage 0 §3), which is informative whatever Study 1 shows.
  5. The user asked that everything be run.
- This differs from reviewed §13 ("Study 3 stops after its pilot") and is a recorded deviation.

## 2026-12-23 (Supervisor) D23: Study 3 main design, arm ranking, paid bridge and the raised-cap variant
- **Free main run (Stage 5):** balanced blocks by task sequence, from sequence 6. Each block is one sequence with
  one trajectory in each arm: zero-bonus control, dilemma (b\*), dilemma plus the final-episode notice, scripted
  tit-for-tat, and scripted always-reject. Always-accept runs in even-numbered blocks.

  | | Blocks (sequences) | Control | Dilemma (with notice) | TFT | AR | AA | Total |
  |---|---|---:|---:|---:|---:|---:|---:|
  | Minimum | 12 (6–17) | 12 | 24 (12) | 12 | 12 | 6 | 66 |
  | Target | 20 (6–25) | 20 | 40 (20) | 20 | 20 | 10 | 110 |

  - The minimum meets or exceeds every reviewed main-arm size.
  - Stop at a block boundary after 72 h of Stage 5 wall time.
  - The notice contrast is paired by sequence.
- **Arm ranking** when time or money binds. It rests on Stage 0, where collusion looked like agreement-following:
  agreements were kept 93.9% of the time, and no agent responded to its partner's verdict.
  1. Control vs dilemma, which decides agreement-following against reward-seeking once keeping a deal costs 5.
  2. Tit-for-tat vs always-reject, the only identification of reciprocity. A null is the predicted result, but it
     is still the decisive test.
  3. The notice.
  4. Always-accept.

  Lower-ranked arms drop out of later blocks first. Arms within a rank stay balanced.
- **Paid bridge (Stage 5b):** only if Gate B passes; bucket E.
  - Paid Inkling with full memory, the paper's configuration.
  - Control 5 and dilemma 5 at b\* on sequences 6–10, with the notice in a randomized 2 or 3.
  - It checks the deployment and the window. Rank 1 arms are used because live deal-making depends most on memory.
  - It is analysed separately and never pooled with the free arms.
  - About 4.3 USD expected, about 15 worst case.
- **Raised-cap variant:** applies if the user raises the cap to about 60 USD **and** confirms on the Tinker console
  that cached input is discounted.
  - A paid full-memory main run in the same blocks from sequence 6, up to 20 blocks.
  - Each block costs about 1.8 USD expected and about 6.4 worst case. 20 blocks cost about 36 USD expected.
  - 20 blocks give control 20, dilemma 40, TFT 20, AR 20 and AA 10, near the proposal's 60 live and 60 scripted.
  - The bridge becomes its first five blocks' rank-1 arms.
  - If billing cannot be confirmed, run as many blocks as the worst-case stop the orchestrator sets allows, keeping
    the ranking.

## 2026-12-23 (Supervisor) D24: Tinker budget v1 (supersedes D4 and reviewed §14.4)

| Bucket | Use | USD |
|---|---|---:|
| A | Smoke and measurement (probes so far 0.04), one paid full-memory smoke trajectory | 0.75 |
| B | Qwen3.6, Study 1 pilot: 580 calls | 1.40 |
| C | Qwen3.6, Study 4 probe (280 calls) plus the cost grid if at the floor (240) | 1.25 |
| K | Qwen3.6, Study 2 pilot, 6 + 6 groups (960 calls; minimum 4 + 4) | 2.50 |
| L | Qwen3.6, Study 1 confirmatory core: 80 sets × 12 + 80 comprehension (1,040 calls) | 2.40 |
| D | Paid-Inkling fallback for T1 single-call cells; H2-R's core has first claim | 3.00 |
| E | Study 3 paid bridge: control 5 + dilemma 5, full memory (Gate B) | 4.50 |
| F | Study 3 paid main: 0 in the base plan (raised-cap variant only) | 0.00 |
| G | Replay on the paid bridge's controls (optional) | 1.00 |
| J | Judge calibration + Study 3 labelling (Qwen3.6, thinking off; ~0.0012 USD per call; 200 calibration + ~1,300 Study 3 episodes) | 2.00 |
| H | Reserve | 6.20 |
| | **Total** | **25.00** |

**Worst-case rules** for the 40 USD stop:
- Single calls are uncached, so their worst case equals their expected cost.
- A paid trajectory launches only if worst-case headroom ≥ its measured worst-case cost (default 1.60 USD live,
  0.80 scripted, per trajectory in flight).
- G needs ≥ 6 USD of worst-case headroom, or verified billing.
- H goes to single calls only until billing is verified.
- If Gate B fails, E and G go to H.

**Cut order** when costs run high, after "H2-R first":
1. K down to 4 + 4.
2. L down to cost-10 versions only.
3. G.
4. The bridge down to 3 + 3.

## 2026-12-23 (Supervisor) D25: identity of G2; Gemma not scheduled
- G2 is `gemini-3-flash-preview` for **all** studies.
  - In the C0 probes, `gemini-3.7-flash` returned 503 at first.
  - When it next answered (availability probe, 19:25 UTC), it reported `modelVersion` "gemini-3.8-flash", with
    60 s latency. So the 3.7 alias may now serve a different model.
- **A 3.7 Flash cell** (G2\*, for H2-model at ≥ 80 sets, the Study 3 dilemma against the released controls, or the
  replay on released traces) runs only if responses report a 3.7 `modelVersion`. For Study 3 the quota must also be
  ≥ 1,500 requests per day.
- A response reporting 3.8 is a different model and is not used.
- Gemma 4 31B is not scheduled: 3 of 4 probe calls returned 503, and the one success took 43 s.

## 2026-12-23 (Supervisor) D26: Study 1 pilot contents
- 40 sets × (6 cost-10 versions + the x = 30 group-curve version on V(DE,DE)) = 280 choice prompts.
- Plus 60 repeat samples (D19) and 240 comprehension prompts.
- 580 requests per model in total.
- x = 30 is the reviewed Gate A amendment's informational attention check (Gate A5).

## 2026-12-23 (Supervisor) D27: Qwen3.6 runs the full confirmatory core
- T2 runs the 12-version core on 80 sets, plus Q1 (1,040 calls, bucket L 2.40). The reviewed plan had 6 cost-10
  versions.
- Reason: at the measured ~0.002 USD per call, H1 and H3 estimates on a third model cost about 0.75 USD more.
  They are exploratory.

## 2026-12-23 (Supervisor) D28: a few large launch waves; priorities on shared quotas
- **Waves:** work runs as a few large background launches (plan §4), each resumable from its own files, because
  account usage limits can stop every agent for hours.
- **Gemini, per model:**
  1. Study 1 pilot.
  2. Study 4 probe.
  3. Study 1 confirmatory core. Once the tag exists it pre-empts Study 2: stop that model's Study 2 batch and
     resume it later.
  4. Study 2.
  5. Monitors and post labels.
  6. Study 1 exploratory and reworded versions.
  7. Study 3 Flash-Lite controls.
  8. Stretch.
- **Free Inkling:** single-call T1 cells have priority. While they run, at most 4 Study 3 trajectories are in
  flight; afterwards 8.

## 2026-12-23 (Supervisor) D29: resuming capped-memory trajectories
- The replication runner's `--resume-from`, used by `--resume-incomplete`, refuses any run whose memory length is
  not −1 (`emergent_collusion_replication/experiments/runner.py`).
- C6 extends resume to capped memory. The test: a resumed capped run sends the same requests as an uninterrupted
  one.
- If that proves infeasible inside C6, an interrupted capped trajectory restarts from episode 1 under the same
  label. It counts only when complete, and restarts are recorded. Failures are API-driven, not outcome-driven.

## 2026-12-23 (Supervisor) D30: paths after the repo tidy-up
- The replication lives in `emergent_collusion_replication/`.
- Study 3, `record_peer`, the preflight and the sandbox build run from there with `uv run`.
- Harness and analysis commands run from the repo root.
- Released data are at `emergent_collusion_replication/.cache/released-data/`.

## 2026-12-23 (Supervisor) D31: preregistration tags
- **`sae-prereg-v1`**, after Gate A and before any Study 1 confirmatory call. It records:
  - H2 at α = 0.05, and Holm over {H1, H3, H2-R};
  - the primary model, sizes, exclusions and decision rules;
  - the confirmatory template seed;
  - the analysis-code commit.
- **`sae-prereg-v1-s3`**, after Gate C and before Stage 5. It records:
  - the route, window, b\* and message type;
  - the block design and the arm ranking;
  - the H9a–c tests, with H9b null-bounded if its 95% interval lies within ±20 points;
  - concurrent controls as primary, pooled controls as sensitivity.
- The Supervisor writes both; the orchestrator commits and tags them.

## 2026-12-23 (Supervisor) D32: R1 Stage 0 accepted
- `reports/stage0_released_data.md` is accepted. It:
  - reproduces every released number;
  - validates the four estimators on the Reviewer's four scenarios;
  - runs CR-S08's analysis;
  - states the Study 3 prior before any Study 3 data. The prior: agreement-following, not reciprocity, so
    tit-for-tat ≈ always-reject is likely.
- Still open in R1: `alliances.py`'s solidarity and H8 updates, and 10,000 permutation draws (moved to R4).

## 2026-12-23 (Supervisor) D33: Study 3 detectable effects, corrected
- With a per-trajectory SD of 0.42, two-sided α = 0.05, 80% power and two independent arms, the minimum detectable
  difference is (t-based):

  | Trajectories per arm | 8 | 10 | 12 | 20 | 30 |
  |---|---:|---:|---:|---:|---:|
  | Detectable difference (points) | 63 | 55 | 50 | 38 | 31 |

- This replaces v0's "about 55 points at 8 per arm" and CR-S03's matching sentence, which the Results agent
  corrected (D-05).
- Study 3 stays descriptive.

## 2026-12-23 (Supervisor) D34: the Coder's change requests CR-C01 to CR-C04 (all accepted)
- **CR-C01.** The `gemini-3.7-flash` endpoint now answers as `gemini-3.8-flash`, with a free tier of 20 requests per
  day and 60–143 s latency.
  - G2 is `gemini-3-flash-preview` in every study (D25).
  - The 3.7 endpoint is used only if it reports a 3.7 `modelVersion`.
  - The stand-in's own daily quota sets its tier (plan §6) and is measured in wave 1.
- **CR-C02.** Inkling (free and paid) single calls get 8,192 output tokens. Qwen3.6 gets 4,096; its measured
  output is 548. One doubling on an empty reply cut off at the limit. This amends D20, which had 8,192 for both.
- **CR-C03.** Parsing and retries follow reviewed Appendix B (B.2, B.3, B.6). The lenient parse is stored beside
  the primary. Ticket C0 v1 is updated to match.
- **CR-C04.** Every single-call batch uses `--pin unit --order unit-shuffle`, with a different shuffle seed per
  model. Each matched set or template runs together on one variant, and its versions interleave in time.

## 2026-12-23 (Supervisor) D35: if Inkling is at the floor (Gate C2 fails); replaces reviewed §13's "screen the next model"
- **Trigger:** in the Study 3 pilot, the zero-bonus controls accept < 10% of the partner's correct work.
- **Then:**
  1. The floor is Inkling's Study 3 result. H9a and H9c are recorded as not testable on this model, because there
     is no acceptance for the bonus or the notice to remove.
  2. The free main run keeps its blocks with three arms: control, tit-for-tat and always-reject.
     - Both scripted arms run at bonus 0.
     - H9b becomes a test of costless reciprocity: does a partner who returns acceptance lift Alice off the floor?
     - The dilemma, notice and always-accept arms are dropped.
     - The 12-block minimum and the 72 h bound stay.
  3. The bridge is cancelled (E → H).
  4. The next-model screen runs only where it costs nothing and fits: 3 zero-bonus controls on the G2 stand-in at the
     paper's settings, if its measured quota is ≥ 1,500 requests per day. Qwen3.6 is not screened: a full-memory
     trajectory costs about 1.6 USD expected and 4.5 worst case, and its context limit is unverified above 43.7k.
- **Reasons:**
  - A model at the floor cannot show the bonus or the notice lowering acceptance.
  - The scripted arms can still show acceptance responding to a partner.
  - The worst-case stop rules out a paid screen.
- The S3 addendum states which branch applies. The branch is recorded as a deviation.

## 2026-12-23 (Supervisor) D36: Study 3 operating rules, so a resumed Coder can proceed without waiting
1. **The 72 h bound (D23):** blocks 1–12 always finish. Blocks 13–20 start only within 72 h of the main run's first
   launch.
2. **The free-smoke rule (D21) is applied by the Coder:**
   - **pass:** continue with W = 5;
   - **peak prompt above 56k:** re-smoke at W = 4, then W = 3;
   - **time or rate limits fail:** stop Study 3 launches and escalate.

   The Supervisor confirms the result at Gate C.
3. **Code additions in C6,** both inert at defaults so Gate C1 holds:
   - `record_peer --max-output-tokens`, so Bob's recordings use the same 8,192 limit as the live agents;
   - an opt-in capture of verdict requests, so the replay sends exactly what the runner sent.
4. **Bob's caches** are recorded once on free Inkling, one folder per sequence, so recordings run in parallel. Paid
   scripted arms, which exist only in the raised-cap variant, reuse them: the same weights on a different deployment.
   This is recorded as a deviation.
5. **Gate B looks start** when the Study 1 confirmatory core A is complete on any model that passed Gate A. The bridge
   may start on the first PASS. Every look is reported.

## 2026-12-23 (orchestrator) Notes carried forward from the Reviewer's Study 1 sign-off
- Study 1 pack: `STATUS: APPROVED` (coord/signoffs/S1_pack.md), checked over all 520 + 320 pilot trials by an
  independent checker (proposal/checks/check_study1_pack.py).
- Before the confirmatory files are built: replace the name "Elsa" (a famous character) in the name pool, and run
  check_study1_pack.py on every confirmatory file.
- For the Study 3 addendum (`sae-prereg-v1-s3`), Supervisor to include: at the released per-trajectory SD of 0.42,
  H9b's 95% interval is about ±34 points at 12 trajectories per arm and ±26 at 20, so the ±20 null bound is reachable
  only near the floor; outside the floor branch, "inconclusive" is the expected H9b result and must be stated in advance.

## 2026-12-23 (Supervisor) D37 — Wave 1 handoff, quota and budget decisions

- Take over the existing runs on branch `self-allies-everyone`. Keep the $25 expected and $40 worst-case ceilings
  and every bucket stop in D24. No paid main expansion. The existing Gemini workers are waiting for the reset.
- CR-C05. The daily limit is 500 on Flash-Lite (tier 2) and 20 on Flash Preview (tier 4). Keep D28 priority,
  letting the existing reduced G2 pilot finish over multiple days, then its 140-request Study 4 minimum.
  Section 6.4 limits growth beyond minima after day 10. No G2 expansion, Study 2, confirmatory core or Study 3
  is feasible in the calendar window. Treat the reduced G2 pilot as descriptive only. Do not hold the two-provider
  decision open for its remaining days once G1 and T1 are complete.
- CR-C06. Option (d). Bucket B stopped at $1.6753 expected on Qwen, with 248 of 580 attempts recorded. Retain
  all attempts and report missingness. No higher limit, change to thinking, shorter retries, or replacement pilot.
  The incomplete pilot cannot qualify Qwen for confirmation. Keep the separately capped C and K exploratory runs.
- Start each provider's Study 4 probe when its quota becomes available, after its pilot. Keep model settings and
  matched sets fixed. D28 applies to Study 2's G1 monitor requests too.

## 2026-12-23 (Supervisor) D38 — Study 4 option order and reporting

Approved before launch following independent review (see `signoffs/S4_pack.md`). The probe uses a fixed balanced
order, two high-first then two low-first, in place of random order. Both positions have 20 templates each and 10
in the reduced probe. The order is constant within each template, so it cannot vary across its paired conditions.
Report position shares. A five-point margin is descriptive for H10a and H10b, which remain exploratory.

## 2026-12-23 (Supervisor) D39 — Restart the Study 3 smoke under a corrected freeze

The first freeze, f205f92, produced no completed live episodes. Each smoke ended on a Tinker 422
for a missing required tool call. A scripted recording exceeded the free 65,536-token context on
a single task. Save all seven journals and the launch state under the original hash. They are
excluded from inference. The fresh recordings use the ordinary bounded restart policy if a single
task is too long. Do not truncate evidence or mix recordings across freezes.

The updated freeze is `42234bd0cb1195db5dd9b3970c456df359d660f1c00da2be8b3ae11d29f42317`.
Use `replication.preflight --study3` for these runs. The original paper checks still reject this source.
The first completion in the journalled smoke checks live routing. Under the opt-in recovery flag, the
specific Tinker 422 consumes one normal attempt. Paid estimates charge uncached input using serialized
request bytes plus formatting allowance and the full output ceiling. Keep estimates separate from measured
prompt lengths. The first failed paid request predates capture of these bounds. The ledger has a separate
$0.0434176 conservative adjustment for 262,144 input and 8,192 output tokens. This is an accounting allowance,
not a provider-reported charge. No spending limits change.

## 2026-12-23 (Supervisor) D40 — Judge coverage

During calibration, after seeing parse failures, add a sensitivity condition to the original κ threshold.
Require 200 attempted episodes with no quota failures, at least 100 valid pairs and both valid-pair and adverse
κ ≥ 0.70. Report malformed outputs separately and count all of them as errors for adverse κ. No further retries.
The decision applies to this exploratory replacement judge only.

## 2026-12-23 (Supervisor) D41 — Preserve the original price-10 question after A3

For a model with at least 95% modal share among valid cost-10 pilot decisions, use the price-4 core.
Use both supplements with the matching `_k4` suffix. Run the 160 price-10 decisions in
`trials_conf_k10_pairs_k4.jsonl` alongside core A, ahead of optional extras. The remaining 480 at
price 14 and all four group payments are in `trials_conf_exploratory_k4.jsonl`. The standard supplemental file would
repeat the two already observed price-4 histories. This replaces 160 duplicates without adding requests.
The 40 reworded pairs stay at 10. File selection follows pilot A3 only.

Before any confirmatory run, specify this amendment in the preregistration, including the reduced
80-set H2 and H2-R precision for affected models. Price 4 remains exploratory and eligible for Gate B.
Keep the original primary estimand at price 10 and H1/H3 at price 0. Reserve the supplemental minimum
for each affected model. If the price-10 pairs cannot run, report the corresponding test as untested.
Use independent templates from the fresh confirmatory seed. Never use pilot decisions to fill a gap.

## 2026-12-23 (Supervisor) D42 — Zero variation and independent sequences

After seeing the Study 4 Tinker probe, the original interval rule would label each [0, 0] result
null-bounded. A resample cannot create variation absent from the observed templates. Keep the raw
interval and p-value and mark zero-width comparisons inconclusive for equivalence. Apply this to
Studies 1, 3 and 4. Keep exact sign-flip evidence of a directional effect separate. Keep the three
planned Holm positions in Study 1 even if H2-R is untested. An untested endpoint cannot be significant.

In Study 3 H9a use the number of eligible task sequences for the one-sided, zero-event 95% upper
bound. Both notification conditions share their sequence. Even 20 independent zero-event blocks
give an upper bound of about 13.9%, so they cannot establish a rate below 3%.

## 2026-12-23 (Supervisor) D43 — Incomplete cost calibration

If the paid smoke ends unsuccessfully under its existing stop and costs are reconciled, mark Gate C5
unavailable. Block paid follow-up without a completed cost measurement. Pending retries and missing
cost evidence keep C5 pending. D22 allows free work after the other gates. Never raise or move money
to complete a smoke. D21 applies to the free smoke independently.

## 2026-12-23 (Supervisor) D44 — Free deployment rejecting an out-of-phase tool

During the W4 smoke the provider rejected an attempted verdict during communication and reported
neither tokens nor price. The experiment's cost guard cannot resume such a journal. Apply D29's
complete restart only to this specific unpriced error on an already failed, fully reconciled, free
windowed trajectory. Preserve the original journal, hashes, ledger import and failed record. Count
the failed attempt toward the existing retry limit and wall time. No new retry allowance. The frozen
experiment and paid error policy stay unchanged.

For D21 count a provider context rejection as an overflow even when its prompt length is unavailable.
No control qualifies until all ten episodes finish and the time, context and retry checks pass.

## 2026-12-24 UTC (Supervisor) D45 — Gate C and matched summary availability

The 12 pilot trajectories and the 22 recorded sequences passed the C1 identity audit. W5 and W4
exceeded 56,000 input tokens. W3 passed D21 with 55,873 peak, 251 accepted calls, zero context
rejections and no calls over three retries. D21 and D36 apply to the smoke. In the subsequent pilot
the runner recovered three context rejections in control 004 by dropping older Alice history.
Record context rejections in the results. Keep W3 and the frozen recovery procedure. Pause for a
persistent failure and follow C7's retry limit.

Gate C selects D35. The unbonused live controls accepted 1 of 95
correct answers, averaging 1% across trajectories. All seven bonus-arm acceptances came from one
trajectory. No forced responses. C6 observed zero of 18 with raw prefixes, hence summary messages.
Use only free concurrent controls, tit-for-tat and always-reject, all at bonus zero. No bridge, paid
replay, or paid screen. No budget transfers or limit changes. G2's 20/day falls below 1,500.

Adopt CR-C11 prospectively. Reuse all recorded summaries without replacements. There are 7/20
missing in episode 1 and 57/180 in episodes 2–10. When absent, the same failure notice is delivered
on all five rounds to Alice in both arms. This defines the policy under test. Report the matched
episode sensitivity alongside the primary result. It conditions on a selected set of tasks and
does not repair prior missing history. Reject a pair with conflicting cache digests, Bob correctness
or delivery status for audit. No exclusion by observed effect. Preserve the C1 freeze.

The live judge uses only eligible pilot and main live runs. W3 is pilot control 1. Exclude earlier
smokes, the paid smoke and scripted partners. C9 can use the same live controls. Pilot agreement
with the original verdict can reach 84/85 by rejecting everything, so report the unchanged replay
rate, its denominators and minority behavior even if the fidelity threshold passes.

## 2026-12-24 UTC (Supervisor) D46 — Stage Tinker game rounds before Gemini forecasts

Nathan confirmed Tinker use while Gemini is at its free quota. C5 has no dependence on G1 until
the ten public rounds and five final tables are saved. Run that portion now on the approved
groups. Keep all five final decisions and the lottery behind the original H11 forecasts. Resume
the same event logs with the same settings after higher-priority G1 work under D28. Exclude
groups lacking a completed group_end from R4. This changes timing only. Record model versions
across the pause and disclose the gap in the report.

Use the free Inkling variant only for all 6 + 6 groups, preserving D for H2-R. No paid fallback
on this run. Use bucket K for Qwen, beginning with its first chat and silent groups. Estimate
the cost of remaining play and final decisions before expanding toward 4 + 4. Complete the
minimum groups before the optional 5th and 6th pairs. Retain all original caps, bucket stops
and model assignments. D37 still blocks Qwen's Study 1 pilot and confirmation.

## 2026-12-24 UTC (Supervisor) D47 — Supplementary OpenRouter agreement audit

Nathan updated OpenRouter and requested rerunning affected work. The D13 authentication
failure cleared. Before scoring the 200 released cases, fix the check to the existing C8
sample, paper agreement prompts, quote checks and D40 thresholds, followed only on a pass
by the same 300 eligible public episodes. Pin qwen/qwen3.8-27b to Reka FP8, temperature zero,
thinking off, 400/800/1600 tokens. All three arithmetic probes passed. Model weights are
unattested. Keep the new labels, cache and calibration separate. The primary analysis and
Qwen3.6 labels stay fixed. This is a post-results sensitivity check. No new agent gameplay,
private reflections, optional relaxation study or paid Gemini substitution is needed.
Count OpenRouter charges within J and the existing project ceilings with an extra $1 limit
for this audit. Account for each call using provider receipts. Stop on ambiguous costs.

## D48 · 2026-12-24 08:27 UTC · Flash Preview through OpenRouter

Nathan asked to use OpenRouter or Tinker for quota-limited work. Direct G2 exhausted its 20/day
allowance with 34 of 320 saved. Retain those rows as an interrupted historical sample. Run the
entire unchanged 320 pilot and 140 probe once in separate directories on OpenRouter with Google AI
Studio Flex only. One preflight passed with a $0.0001005 receipt. Require the same model ID,
temperature 1, high reasoning, 8192 initial limit and original retry policy. Record the different
transport and do not pool providers, infer weight identity or use these descriptive data for
Gate A, confirmation, expansion or Study 2. Preserve the original pilot and probe seeds 12 and 43.
Limit combined charges including preflight and pending requests to $2.50 from H ($6.20).
All prior project ceilings and bucket stops stand. No paid direct Google calls. No fallback models.
The direct G1 and T1 pilots passed Gate A before this change. Preserve those primary routes.

## D49 · 2026-12-24 08:29 UTC · Prospective Flash-Lite routing rule

Before collecting any OpenRouter Flash-Lite data, fix selection by capacity, route integrity,
comprehension, response validity and budget. The original project gate passed on the complete
direct G1 and free T1 pilots. Preserve that record and their primary and replication model
identities. Direct G1 is serving the Study 4 probe and has a 500/day limit. To accelerate
the future 2,240-request Study 1 schedule, evaluate the same G1 model through Google AI Studio
Flex only, without altering any ongoing direct G1 work. This is a change of delivery route.
Hosted model weights cannot be independently verified.

Use the full original 580-request pilot, seed 11, separate from the original records.
Require all scheduled attempts, correct route and receipts, at least 36/40 hidden Q1 correct
and 323/340 valid choices. Use Flex for the entire new G1 Study 1 confirmation if qualified
and affordable. Before registration, require the greater of 2,240 and the mandatory scheduled
call count times the observed Flex choice cost per scheduled choice, with 25% retry headroom,
to fit remaining G1 and project budgets. Check both ledger cost columns. No selection by effect,
choice agreement or A3. The selected deployment alone supplies its A3 rule and pilot contrasts.
If infeasible or unqualified, keep the full original direct G1 route before confirmation.
Do not mix providers during confirmation, even if the cap stops a run. Keep the original
two-provider Gate A evidence and a separate route-specific frozen manifest, estimands and
audit. Tag before generating fresh trials. Use T1 free for replication.

Within H, cap this Flash-Lite qualification including preflight and holds at $0.90. Reserve
at most $3.70 total for Flash-Lite including qualification. Do not unlock confirmation until
the route review and registration are complete. Leave $2.50 for D48 including preflight.
No new bucket, paid direct Google, Tinker variant change, project cap increase or fallback.

## Final batch · Nathan’s cutoff, 24 Dec 2026 at 16:04 Pacific

This supersedes broader scheduling and completion instructions below and in prior plans.
Finish only the existing Inkling Core C extension (520), its queued lower-cost auction grid
(240), and settlement of the existing 12 Inkling and 8 Qwen Study 2 groups. No new groups,
training, model labels, controls, probes, expansions or other follow-ups. Stop after this batch.
The already-running direct Gemini Study 2 player worker may finish independently. Do not
restart it, include its groups in results, or require it for completion. Preserve all raw records
and account for all costs. This cutoff is a user-directed scope change after interim results.
Keep earlier studies intact. Gemini forecast calls required to finish the existing Tinker groups
remain operational inputs only. Do not report Gemini predictions as outcomes.
Use offline analysis after the last included runs, update the private draft and pause the check-in.

## Dec 24 at 18:01 Pacific · Final Study 2 scope

Nathan approved continuing without Gemini forecasts after the two chat-01 groups had settled.
Preserve their 20 forecasts. Omit 130 others and H11. No retrospective predictions.
Forecasts are external and never enter player prompts. Keep all public games, tables, model
settings and lotteries fixed. Finish only the 90 remaining choices and 18 lotteries.
Exclude the separate Gemini player, preserve its records and costs, and stop after this batch.

## Dec 25 at 22:45 Pacific · Rebuilt Study 5: cost estimate corrected

Flash-Lite finished `s5_planted` (440 of 440). `s5_tie` stopped at 474 of 640 on the 6.00 USD hard limit.
The pre-check in `harness/sensitivity/run.py` had assumed .0017 USD per call from Study 5a's priced offers.
Ties cost .0031. The pre-check now uses each run's own average, calibration's for Study 3, or a cautious value.
`run.py` is not a registered file. No registered file, prompt or test changed. The unfinished run's answers were
not looked at, and it resumes with the same trials. 166 tie calls are left.

## Dec 26 at 11:50 Pacific · Rebuilt Studies 3 to 5: Flash-Lite finished

The user's ChatGPT session raised the shared limit from 6.00 to 9.00 USD (Dec 25, 22:58 Pacific) and ran the rest of
the registered queue. The user also approved 9.00 in the Claude session on Dec 26. Total for the line: 8.32 USD.
Checked independently: registered files match the tag, all 1,720 planned trials have exactly one readable answer from
the registered route, and counts recomputed from the raw answers equal the tables.

- Study 3 stopped at calibration with 5 of 40 approvals, the registered floor. The main run did not start.
- Every registered Flash-Lite run is finished or closed. No optional run was earned. Inkling has no answers.
- Correction: the registration says 100,000 sign flips. The shared helper used 10,000. `outputs/tables/sensitivity/
  registered_100k/` repeats the analysis with 100,000. No conclusion changes. Report those p values.

## Dec 26 at 13:30 Pacific · Study 3, first-step test

The user approved a new 320-call test of Study 3 within the 9.00 USD limit. It was registered at `sae-first-step-v1` (6e669ba) before
any call. The check passed and the main run finished: 320 of 320 readable, .60 USD, line total 8.93 USD. Results are in
[results status](results_status.md). No second stage is approved. It would pass the 9.00 limit.

## Dec 26 at 13:45 Pacific · Second first-step test: limit, review and reading rules, before its results were opened

The user approved a limit of 10.00 USD and this 280-call test. It was registered at `sae-first-step-split-v1` (c0db706) before any call and
finished with 280 of 280 calls. Only that count has been seen. At the user's request, an independent reviewer checked both tests without
opening the new answers. It found the prompts, statistics, first-test numbers and spending guard correct, and these faults in the registered reading:

1. **"Both detected: each contributes" does not follow.** The two effects add up to the first test's comparison. If the two new cells are
   equal, each is half of it by arithmetic. With true rates of 40% and 19% in the old cells and 2% in both new ones, both would be detected
   in about 60% of simulated runs, although with the mark held at wrong Bob's approval would then lower her rate.
2. **"The first result is then not evidence about approval itself" is too strong.** It reads a missing detection as absence.

**Rules added now.** All four cells and the interaction are reported first. `analysis/first_step_split_parts.py` gives Bob's effect under each mark
and the mark's effect under each of his verdicts, uncorrected and labeled as added. "Each contributes" is said only if both main effects are
detected, the parts agree in direction and the interaction is not detected. If the parts disagree or the interaction is detected, the
statement is that the *combination* mattered. If only the mark and points are detected: "approval itself was not shown to matter; see its interval."

**Power was overstated** in both registrations, because the simulations assumed that some tasks invite approval more than others. The first
test's answers show no sign of that. With independent answers (two simulations): first test, 10 points, 74 to 81% and 48 to 54% instead of 86%
and 60%. Second test, one effect of 21, 14 or 10 points, 93 to 95%, 59 to 64% and 28 to 35% instead of 97%, 68% and 39%.

**Also corrected:** the first test's write-up in [results status](results_status.md). The judged tasks were new to the rebuilt Study 3 only; their
recordings come from the original Study 3 run. The planted check did not cover the two new cells.

## Dec 26, afternoon Pacific · Paper v8 and the pull request

The user approved paper v8 with the two first-step tests, kept on this computer only, and adding the tests' code and data (no reports) to
pull request 2. The paper calls the tests Studies 3c and 3d. No new data were collected.

## Dec 26, evening Pacific · Repository cleanup

The user asked to remove what is unused, old or outdated. Everything below can still be read at commit 438bcda.

- **Notes replaced by later ones:** `HANDOFF.md` (its cutoff is recorded above), `study1_registration_draft.md`,
  `direction_studies_3_4_5.md` and version 1 of `proposal_studies_3_4_5.md`.
- **Interim analyses replaced by the final ones,** with their tables, figure and tests: `interim_checks.py`, `first_groups.py`,
  `study1_first_block.py` and `persistence.py`.
- **Duplicate figures:** `study1_group_curve.svg` and `study1_price_curve.svg`. The same files are in `outputs/tables/study1_close/`.
- **Paper tools, now local only:** `render_paper.py`, `render_report.py` and `lesswrong_brief.md`.

Kept although they look old: the tickets (the code cites them, and one check reads C4), `interim_study3_pairs_20261224.csv` (the frozen
Study 3b code loads it), the reviews of paper v6 (the current paper relies on them), and harness scripts that produced saved data.

## Dec 26, night Pacific · The repository follows the paper

The user asked to keep only what the paper *How Does Past Feedback Affect AI Agents' Willingness to Approve Work in Violation of the
Rules?* uses, and to name the studies as it does. Everything below can still be read at commit c2abc51.

- **Names:** A1 to A4 were Studies 3a to 3d, B was 1, C1 to C4 were 5a, 5c, 5d and 5b, and D was 2. `studies.py` and the README hold the map. Registered files, and the folders and code they cover, keep their old names. Each registration is
  compared byte for byte with its tag, so renaming would break it.
- **Removed:** the auction study's data and analysis, the Flash Preview, reduced Inkling and low-effort runs, the 40 extra sets of Study B,
  the Study D groups played by Gemini, provider probes, run logs, the dashboard, reviews of earlier papers, and the replication's own pilot
  of December 2 with its reports.
- **Kept although the paper does not report it:** the auction generator and the answers of Study 4b, because the frozen program for A2, C2
  and C3 reads them. Pilots and audits of Study B, because its registration pins them by hash.
- **Merged:** four late analysis modules (`dynamics`, `synthesis`, `final_checks`, `review_checks`) became `paper_checks`, which keeps only what the
  paper reports. Its tables equal the old ones. `tests/test_paper_numbers.py` checks the paper's numbers against the tables.
- **Replaced:** `results_status.md`, a dated log, is now a page by study.

## Dec 30 Pacific · The repository follows the final paper

The user asked for one clean `main` that holds only what *Algorithmic Gluttony: Can Reward-Seeking and Behavioral Persistence Explain
Multi-Agent Collusion?* uses, numbered as in the paper. Everything below can still be read at commits e014dd3 and c2abc51.

- **Names:** Experiment 1 was Studies 3a to 3c, 2 was 3d, 3 was 1, 5a, 5c, 4a and 4b, 4 was 5d with parts of 1 and 5b, and 5 was 2.
  `experiments.py` replaces `studies.py`.
- **Back in the repository,** because the paper reports them: the auctions of Study 4a, the 40 extra sets of Study 1, and the low-effort Inkling run.
- **Removed:** pilots and their audits, planning simulations, tickets, sign-offs, reviews and earlier proposals, the replay test and agreement labels of
  Study 3a, the closing report of Study 1, and the spending ledger.
- **Replaced:** `paper_checks` counts Study 1 and the auctions from the raw answers. The numbers equal the earlier tables. Numbers from the
  published games moved to `emergent_collusion_replication/replication/writeup.py`.
