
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
