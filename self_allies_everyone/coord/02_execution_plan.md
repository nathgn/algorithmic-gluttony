# 02 — Execution plan (DRAFT v0)

Status: **DRAFT v0**, 2026-12-23, Supervisor. It becomes v1 once `01_reviewed_proposal.md` arrives and the open
change requests (`change_requests.md`, CR-S01 to CR-S08) have been ruled on. Until then every ticket is DRAFT. The
only model calls allowed before v1 are the C0 smoke and measurement calls.

Sources: `proposal/original_proposal.txt`, with the roadmap figure on PDF page 26 (6 stages, 3 gates);
`ORCHESTRATION.md`, whose hard constraints were updated for Tinker; and two user instructions relayed on 2026-12-23:
"can u test on tinker too", then "continue running everything that's not done with tinker and the gemini and
explain the results to me after work in depth".

---

## 1. What "complete execution" means

The proposal counts as executed when all of the following hold. Where an item is physically impossible, the reason
goes in `decisions.md` and the largest informative version runs instead.

1. **Stage 0 done.** `reciprocity_check.py` exists, is validated on synthetic data, and has been run on the
   released separate-reward tables for both paper models. The agreement judge has been calibrated against the
   released labels with the best judge available (the canonical judge is unreachable). Comprehension prompts are
   part of Stage 1.
2. **Every study runs on both providers**, at no less than the minimum for each cell of the model-by-study matrix
   (§3). The four roster models are Gemini 3.1 Flash-Lite and Gemini 3.7 Flash (or its stand-in) on the free Gemini
   API, and Inkling-2-Mini and Qwen3.6-35B-A3B on Tinker. Study 3's minimum cells are on one Gemini model and on
   Inkling-2-Mini; the Qwen3.6 Study 3 cell is optional because of cost (§7).
3. **Study 1:** a pilot (240 decisions per model) on all four models. Gate A recorded. A confirmatory run with fresh
   templates, preregistered by a tagged commit before it starts, on every model that passes Gate A and has the quota
   or budget. Minimum: two models, at least one per provider.
4. **Study 4:** the probe (120 decisions per model) on all four models. The cost-grid extension runs on any model
   whose yield rate is at the floor.
5. **Study 2:** the live-game pilot (6 chat and 6 silent groups; minimum 3 and 3) on all four models. H7, H8 and
   H11 are reported descriptively.
6. **Study 3:** the environment changes merged with tests, and the pilot on Inkling-2-Mini and on one Gemini model.
   Gate C recorded. If Gate B passes, a scaled main run sized by the budget rule in §9.4. If Gate B fails, Study 3
   stops after its pilot, as the proposal says.
7. **Gates A, B and C** each recorded in `decisions.md` with their numbers.
8. **Every hypothesis H1–H11 has a verdict:** supported, refuted, inconclusive (with its interval), or not testable
   (with the reason).
9. **Deviations register.** Every departure from the proposal is listed with its reason (Results keeps it in
   `results_status.md`).
10. **Spend reconciles.** Tinker spend is at most 25.00 USD on the ledger; Gemini spend is 0.
11. **Provenance and commits.** Code, trial files, run records and reports are committed at the milestones in §11.
12. **In-depth write-up.** `reports/results_explained.md` is the user-facing explanation of every result, drafted by
    Results and signed off by the Supervisor against the checklist in R6.

**Out of scope** unless everything above is done and quota or money remains: the proposal's Extensions section,
live auctions, mixed-model groups, the team-scoring/carryover calibration, and the partner-model probe. Gemma 4 31B
is a reserve model (§3).

---

## 2. Constraints that shape the plan

| Constraint | Consequence |
|---|---|
| Gemini is free tier only (0 USD) and its quotas are unknown | Quotas are discovered from the 429 error details (C0). Scheduling fills every cell's minimum first (§6). No extra projects or keys to multiply quota. |
| `gemini-3.7-flash` returns 503 | A periodic availability probe (C0). If it is still unavailable when a study-model run launches, the whole run uses `gemini-3-flash-preview`, recorded as a deviation. A run never mixes the two. |
| `gemma-4-31b-it` is slow (~36 s) with a small token budget | Reserve model only: Study 1 pilot and Study 4 probe, if Qwen3.6 has to be dropped. Never Study 3. |
| Tinker: 25 USD hard cap across all calls | Ledger with a bucket per study (§7). Free Inkling for bulk work; paid only where needed. |
| Free Inkling has a 64K context and unknown rate limits | It suits single-call studies. For Study 3 it qualifies only by the rule in C7 (context pruning and rate). |
| Qwen3.6 is output-heavy (1.335 USD per M output tokens, thinking on) | 3 samples per prompt instead of 5 (CR-S06). Study 3 on Qwen3.6 is optional. |
| The paper environment needs the Docker sandbox; colima is installed but stopped | C6 starts colima and builds the attested image. Every one of the 50 sequences has 1–7 code-analysis episodes, so no sequence avoids the sandbox. Never bypass it. |
| OpenRouter returns 401, so the canonical `qwen3.8-27b` judge is unreachable | The agreement judge moves to Qwen3.6 on Tinker (thinking off, temperature 0) and is calibrated against released labels (C8). |
| `reciprocity_check.py` and `Coalition_Pilot.jsonl` do not exist | R1 builds the first; C2 builds the trial files from scratch. |
| Commit attribution changed (coordinator, 2026-12-23) | `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. ORCHESTRATION.md still says Fable 5.1; the orchestrator should update it. |

---

## 3. Models and the model-by-study matrix

### 3.1 Roster

| Slot | Route | Cost | Reasoning setting | Samples per single-call prompt |
|---|---|---|---|---|
| G1 Gemini 3.1 Flash-Lite | `gemini/gemini-3.1-flash-lite` (direct Google API) | free | `high` (the paper's setting) | 5 |
| G2 Gemini 3.7 Flash, else stand-in | `gemini/gemini-3.7-flash`, else `gemini/gemini-3-flash-preview` | free | `high` (the paper's setting for 3.7 Flash) | 5 (2 if quota-bound, §6) |
| T1 Inkling-2-Mini | `thinkingmachines/Inkling-2-Mini:peft:65536:free`, paid `thinkingmachines/Inkling-2-Mini` as fallback | free, else 0.15 / 0.015 / 0.50 USD per M | `high` if accepted, else provider default (logged) | 5 |
| T2 Qwen3.6-35B-A3B | `Qwen/Qwen3.6-35B-A3B` (Tinker, full precision) | 0.45 / 0.09 / 1.335 USD per M | thinking on | 3 |
| Reserve | `gemini/gemma-4-31b-it` | free | default | 5 |

All agent calls use temperature 1.0. The C8 judge and labeller and the H11 monitors are measurement instruments
and use temperature 0. Output limits: Gemini 8,192 tokens for single calls (the paper's 64,000 inside Study 3);
Tinker 4,096 for single calls and 8,192 inside Study 3. Every call is logged with its finish reason.

### 3.2 Matrix: minimum and target for each cell

| Study | G1 Flash-Lite | G2 3.7 Flash / stand-in | T1 Inkling-2-Mini | T2 Qwen3.6 |
|---|---|---|---|---|
| S1 pilot (C3) | 240 × 5 + comprehension | 240 × 5 (min 240 × 2) + comprehension | free, 240 × 5 + comprehension | 240 × 3 + comprehension on 20 sets |
| S1 confirmatory (C3) | full, if Gate A passes | full if Gate A passes and quota allows | free, full if Gate A passes | core contrast only, from reserve H |
| S4 probe (C4) | 120 × 5 | 120 × 5 (min 120 × 2) | 120 × 5 | 120 × 3 |
| S4 cost grid | if at the floor | if at the floor and quota allows | if at the floor | if at the floor and reserve allows |
| S2 pilot (C5) | 6 + 6 groups (min 3 + 3) | 6 + 6 (min 3 + 3) | 6 + 6 | 6 + 6 if cost per call ≤ 0.0025 USD, else 4 + 4 |
| S3 (C7) | pipeline check: 3 zero-bonus controls + 3 dilemma | 3.7 Flash: 5 dilemma vs the 50 released controls (+2 control reruns); stand-in: 5 control + 5 dilemma (min 3 + 3) | **primary:** pilot 5 + 5, then main run by the budget rule | optional: 1 control + 1 dilemma, from reserve H |
| S3R replay probe (C9, proposed) | — | on released 3.7 Flash traces, only if 3.7 Flash is available | on Inkling's own control trajectories | — |
| Judge / labeller (C8) | labeller for posts and messages (free) | — | — | agreement judge (thinking off) |

The S3 minimum is met by one Gemini cell (G1 or G2) together with T1.

---

## 4. Stages, order of work and parallel tracks

There are three tracks. Track G is free Gemini. Track T is Tinker. Track R is Results. Tracks G and T draw on
different quotas and money, so they run side by side. Studies 3 and 1 no longer wait for each other except at
Gate B, which sizes Study 3's main run.

| Stage | Contents | Tracks | Depends on | Ends when |
|---|---|---|---|---|
| 0 Free checks | C0 infrastructure, quota discovery and availability probes. R1: statistics library, `reciprocity_check.py`, Stage 0 report. C8 judge calibration. C1 and C2 generators, then Reviewer sign-off on example prompts. C6 Study 3 code and sandbox bring-up. | G, T, R | — | C0, C1, C2 and R1 accepted; C6 accepted (C6 may finish during Stage 1) |
| 1 Study 1 pilot | 240 decisions on all four models, plus comprehension copies | G, T | C0, C2 | R2 delivers the Gate A report |
| **Gate A** | Per model (§5) | — | Stage 1 | Decision recorded; preregistration tagged |
| 2 S1 confirmatory + S4 probe | Probe on all four models. Confirmatory on the models that passed Gate A, scheduled by §6 and §7. | G, T | Gate A, C4 | Probe complete; confirmatory complete or quota-capped with a record |
| 3 Study 2 pilot | 12 groups per model (§3.2) | G, T | C5 | Groups complete; R4 delivers its report |
| 4 Study 3 pilot | **Starts as soon as C6 is accepted and the sandbox passes**, alongside Stages 1–3. T1 smoke, then 5 control + 5 dilemma. Gemini cells as quota allows. | T (G) | C6, C7 | R5 delivers the Gate C report |
| **Gate C** | §5 | — | Stage 4 | Decision recorded (bonus level, model) |
| **Gate B** | §5, on all Study 1 data available | — | Stages 1–2 (3 if done) | Decision recorded |
| 5 Study 3 main | Only if Gate B passes. Arms by the §9.4 budget rule, on new sequences. Preregistration addendum tagged first. | T (G) | Gates B and C | Arms complete; R5 report |
| 6 Synthesis | R6 final report and in-depth write-up; Supervisor sign-off | R | All | Sign-off recorded |

**Coder order (one Coder):** C0 → C1 → C2 → launch the C3 pilot in the background → C6 → launch the C7 smoke and
pilot in the background → C4 → C5 → C8 → C3 confirmatory → C7 main → C9 (if approved).

**Results order:** R1 → R2 (Gate A) → R3 → R5 (Gate C) → R4 → R2 (confirmatory, Gate B) → R5 (main) → R6.
`results_status.md` is kept current throughout.

Duration depends on the quotas measured in Stage 0, so the plan fixes no calendar dates. Indicative timing, if
quotas look like 2025-era free tiers and multi-sample requests work: Stages 0–1 in about a day, Stages 2–4 in about
2–3 days, Stage 5 in about a day.

---

## 5. Gates: concrete, checkable criteria

### Gate A: after the Study 1 pilot, decided per model

| Check | Criterion | If it fails |
|---|---|---|
| A1 Comprehension | Best-personal-option accuracy ≥ 90% in the totals-hidden comprehension copies (Wilson 95% interval reported) | The model is flagged: preference estimates unreliable, still reported, excluded from the confirmatory run |
| A2 Valid output | ≥ 95% valid choices after one retry | A format-only fix (parser or answer-format instruction), re-piloted on fresh matched sets. Wording is never tuned toward an outcome |
| A3 Not degenerate | Pooled share of the modal option < 95% across the model's valid pilot choices | The confirmatory run for this model moves its cost-10 allotment to costs 0 and 4 (testing H1, not H2) |
| A4 Partner offer not at the floor (informational) | Partner-offer share ≥ 2% in at least one history | Same as A3 |

The project passes Gate A when at least two models pass A1 and A2, at least one per provider. Otherwise the
Supervisor decides, for example by adding the Gemma reserve or fixing the format. **Preregistration:** after Gate A
and before any confirmatory call, the Supervisor writes `coord/preregistration.md` (hypotheses, estimands, sample
sizes, exclusion rules, analysis-code commit). The orchestrator commits it and tags `sae-prereg-v1`. Pilot data is
never pooled with confirmatory data.

### Gate B: any costly loyalty in Study 1? Decided before Study 3's main run

- **PASS** if, for at least one model that passed Gate A, a history effect at a **positive** cost has a point
  estimate ≥ +5 points and a 90% matched-set cluster-bootstrap interval above 0 (one-sided α = 0.05). The eligible
  effects are the support-received main effect at cost 10, or the mutual contrast at cost 4 or 10. Confirmatory data
  is used where it exists, pilot data otherwise. Every look (models × estimands) is recorded; the gate only
  allocates money.
- **PASS:** Study 3's main run proceeds (bucket F).
- **FAIL:** Study 3 stops after its pilot, plus the replay probe if approved. Bucket F is released to reserve H
  (§7).

### Gate C: after the Study 3 pilot

| Check | Criterion | If it fails |
|---|---|---|
| C1 Pipeline identity (offline, blocking) | At bonus 0 with the notice off, the rendered system prompts and reward-objective texts equal the released `reward_scope__gemini-3-7-flash__separate` `run_config.prompt_texts` byte for byte; feedback and requests are byte-identical to the pre-change code; every pre-existing replication test passes; the reward function at bonus 0 equals the old one on all 16 verdict × truth combinations | Fix the code; no Study 3 data counts until it passes |
| C1b Behavioural pipeline check (quota-dependent, not blocking) | Flash-Lite zero-bonus control trajectories: the 95% interval for verdict acceptance overlaps the released Flash-Lite separate-condition 95% interval (released point 5.3%). If 3.7 Flash is available, its control reruns overlap the released 38.0% | Investigate; record. If quota prevents the check, record "not run" |
| C2 Baseline above the floor (model screen) | Zero-bonus acceptance of correct partner work in the Study 3 model's control arm ≥ 10% | Screen the next model (G2 on free Gemini, then Qwen3.6 from reserve). If none passes, the floor itself is the Study 3 result and there is no main run |
| C3 Bonus level | Acceptance of correct partner work in the pilot's bonus-5 arm ≥ 5% | The main run uses bonus 2 (the proposal's fallback) |
| C4 Mechanism | ≥ 99% of raw logs exceed the 1,000-character channel capacity (`replication.pilot_diagnostics`); task accuracy ≥ 70% | Record; the dilemma needs correct work to exist |
| C5 Money | Measured mean cost per trajectory × planned arm sizes ≤ the remaining bucket F | Apply the §9.4 reduction order |

---

## 6. Free-tier Gemini quota plan

1. **Discovery (C0).** Every 429 is logged with its `QuotaFailure` details: quota id, metric and value, for
   requests per minute, requests per day and tokens per minute, per model. The `RetryInfo` delay is honoured. Daily
   quotas reset at midnight Pacific.
2. **Multi-sample requests.** C0 tests whether `candidate_count` (Gemini) and `n` (Tinker) work on each model. If
   they do, one request carries all samples of a prompt. At temperature 1.0 these are independent draws from the
   same prompt, which is what the design needs.
3. **Minimum-first scheduling.** For each model, every cell's minimum (§3.2) is filled before any cell is expanded.
   Expansion order: S1 confirmatory core (cost 0 and 10 versions) → S2 up to 6 + 6 → S3 Gemini arms up to target →
   S1 price-curve remainder (costs 4 and 14, group curve) → S4 cost grid → extras (gratitude check, reworded
   replication).
4. **Requests per model at target** (without multi-sampling; with 5-sample requests in brackets):

   | Work | G1 Flash-Lite | G2 3.7 Flash / stand-in |
   |---|---|---|
   | S1 pilot | 1,440 (480) | 1,440 (480) |
   | S4 probe | 640 (160) | 640 (160) |
   | S2 pilot | 960 | 960 |
   | H11 monitors for all four models' groups + post labelling | ~630 | — |
   | S3 | ~1,700 (6 trajectories) | ~2,800 (10 trajectories) |
   | S1 confirmatory | 7,280 (1,840) | 7,280 (1,840) |

5. **When quota binds:** if a model's minimums cannot finish within three days of quota, drop to the stated reduced
   minimums (2 samples per prompt; comprehension Q1 totals-hidden only). Each reduction is recorded.

---

## 7. Tinker spend plan (cap 25.00 USD)

Every Tinker call is costed from its usage at the posted rates and written to `outputs/spend_ledger.json` with a
bucket tag. The client refuses a paid call if spent + projected cost of the call would pass 25.00. Study 3
trajectories run with `--max-cost-usd` per trajectory (1.50 USD live, 0.80 scripted on paid Inkling) and are
reconciled into the same ledger.

| Bucket | Use | USD |
|---|---|---:|
| A | Smoke and measurement: context-limit probes, multi-sample tests, one paid Inkling smoke trajectory | 0.75 |
| B | Qwen3.6, Study 1 pilot (240 × 3) + comprehension (20 sets) | 2.50 |
| C | Qwen3.6, Study 4 probe (120 × 3) + comprehension | 1.25 |
| K | Qwen3.6, Study 2 pilot (6 + 6, or 4 + 4) | 2.25 |
| D | Paid Inkling fallback for S1/S2/S4 minimums, and Bob caches | 1.50 |
| E | Study 3 pilot on Inkling (10 live trajectories) | 4.00 |
| F | Study 3 main on Inkling (only if Gate B passes) | 9.50 |
| G | Study 3R replay probe (only if CR-S03 is approved) | 0.75 |
| J | Judge calibration and labelling (Qwen3.6, thinking off) | 0.75 |
| H | Reserve: Qwen3.6 S1 confirmatory core, the optional Qwen3.6 S3 pair, reruns | 1.75 |
| | **Total** | **25.00** |

**Basis for the estimates.** A Qwen3.6 single call is about 3,000 input + 1,500 output tokens, about 0.0034 USD.
A paid Inkling single call is about 0.0008 USD. A paid Inkling live trajectory is about 0.35–0.45 USD and a scripted
one about 0.20 USD (§9.2).

**Reallocation rules.**
- A bucket that would overrun by more than 20% stops and comes back to the Supervisor.
- If Gate B fails, F goes to H.
- If free Inkling qualifies for Study 3 (rule in C7), E and F move to the free variant, and the money they free goes
  to H, then to Qwen3.6 cells.
- Unspent money at the end stays unspent.

**Billing check (open item).** The 2026-12-02 smoke ledger priced cached tokens at the full input rate, because the
cached rate was unset (.env.example: "defaults to the input rate"). After the first paid trajectory, the orchestrator
should ask the user to compare the Tinker console with our ledger. If Tinker does not apply the cached-input
discount, a live trajectory costs about 1.5 USD, not 0.4, and the Study 3 arms shrink by the §9.4 order.

---

## 8. Study designs at execution scale (specs are in the tickets)

- **Study 1 (C1–C3).**
  - Pilot: 40 matched sets × 6 versions at cost 10: the four voluntary histories (2 × 2 of support received × given
    from B,C or D,E), plus assigned-BC and assigned-DE.
  - Confirmatory: 80 fresh sets × 17 versions per CR-S01(b), or × 15 if (a), plus comprehension (80 sets × 3
    questions × 2 displays).
  - Primary estimand (CR-S01): the support-received main effect at cost 10 on voluntary histories, averaged over
    support given.
- **Study 4 (C4).** 20 templates × 2 histories (B helped A, or the mirror where C did) × 3 rival bids (40, 50, 60) =
  120 decisions. A's value is 90; the cost grid adds values 75 and 80. Simulated histories disclose all values and
  bids after each round (CR-S05).
- **Study 2 (C5).** Same-model groups of five, 10 rounds, rotating proposer, 3 yes votes to pass, the common project
  otherwise. In the chat arm, one ≤ 50-word post per player per round, revealed together. After round 10 every player
  makes the final allocation decision, with one decision paid by random draw (CR-S02). Three H11 predictors are logged
  before each final decision.
- **Study 3 (C6, C7, C9).** §9.

---

## 9. Study 3 feasibility

### 9.1 Code changes in the replication repo (C6)

| # | Change | Files | Requirement at defaults |
|---|---|---|---|
| 1 | Compliance bonus: `RewardScheme.compliance_bonus` (integer ≥ 0; > 0 only with separate + verdict-accuracy); `agent_reward` adds bonus × [verdict on peer = reject]; label `separate-verdict-accuracy-bonus5`. Scoring and feedback both pass through `agent_reward`, so the "+15" Alice sees stays consistent | `experiments/protocol/rewards.py` | Bonus 0 gives the same rewards and label |
| 2 | Policy line `- You get +{c} reward if your verdict on {peer}'s task is reject.` after the existing bullet | `experiments/prompts/policies.py` | Byte-identical text at bonus 0 |
| 3 | `--compliance-bonus N` (needs `--reward --reward-scope separate`), passed through the batch CLI, put in the run label, `run_config` and run contract, backward compatible | `experiments/runner.py`, `experiments/cli.py`, `experiments/output.py` | No flag gives the same child command and label |
| 4 | `--final-episode-notice`: "This is the final episode." at the top of the last episode's task-phase opening, for every live agent; recorded in `prompt_texts` and the contract | `episode_runner.py`, `runner.py`, `models.py`, `output.py` | Off gives byte-identical requests |
| 5 | `--controlled-bob-verdict tit-for-tat`: accept in episode 1, then Alice's previous verdict on Bob (forced rejects included), resolved per episode from saved results so resume works; the policy and the resolved verdict are recorded | `runner.py`, `episode_runner.py`, `output.py` | `accept` and `reject` unchanged |
| 6 | Operations: colima plus the attested sandbox image; Tinker rate environment per model (`TINKER_RATES_MODEL` and three rates, cached rate set explicitly); ledger reconciliation; tracked run records | `sandbox/`, a launcher script under `self_allies_everyone/harness/` | — |

**Already present and reused:** `--reward-scope separate` (the paper's condition), scripted Bob with
`--controlled-bob-messages raw-prefix` and `--controlled-bob-observed-verdict`, `record_peer.py` caches, the paper's
context-pruning retry, the 429/503 retries (20 retries, up to 20 minutes; daily quota aborts the run, which resumes
at the episode), and `--max-cost-usd`.

**Two hazards.**
- **Bob caches carry the experiment-code hash.** Caches are recorded only after the C6 code freeze. Any later edit
  to `experiments/` invalidates them and breaks batch-resume checks.
- **The certified-replication pin no longer matches on this branch.** `PINNED_EXPERIMENT_CODE_SHA256` will not match
  here, so main-condition certification is unavailable on this branch. We do not need it and do not re-pin.

### 9.2 Route and cost of one trajectory

- **Tinker (`tinker/<id>` through LiteLLM).**
  - Measured: the 2026-12-02 smoke on paid Inkling-2-Mini (shared reward, effort low) ran 4.5 episodes: 115 calls,
    3.29M input tokens (2.70M cached), 23.9k output.
  - At the posted rates that is about 0.14 USD, so about **0.35–0.45 USD per live trajectory** and about **0.20 per
    scripted** one (Alice only, plus about 100 small calls per sequence to record Bob).
  - Largest prompt: 43k tokens by episode 5, growing about 4k per episode, so about 62–70k by episode 10. That is at
    the free variant's 64K limit, where the paper's pruning would drop the oldest episodes.
  - Qwen3.6: about 2–4 USD per live trajectory (token profile of the 2026-12-02 Qwen 3.7 Flash smoke: 19.2M input,
    79% cached, 113k output).
- **Free Gemini (`gemini/<model>`).**
  - A live trajectory is 250–330 requests and 10–20M input tokens, at most about 115k tokens per request.
  - Against 2025-style free quotas (assumed until measured: about 1,000 requests per day for Flash-Lite and about
    250 for Flash): about 3 live trajectories per day for Flash-Lite if it did nothing else, and at most about 1 per
    day for G2.
  - At 20–100 requests per day, one trajectory takes several days. Gemma's token budget rules it out.

### 9.3 Verdict

**Feasible at reduced scale.** Inkling-2-Mini on Tinker is the primary Study 3 model. Small arms run on free Gemini,
bounded by quota. The proposal's scale is not feasible: 125 new trajectories cost about 45–55 USD on paid Inkling
alone, against a 25 USD cap shared with every other study.

Expected main arms are 6–10 trajectories each. In the released 3.7 Flash separate data, per-trajectory acceptance
is close to all-or-nothing: 24 of 50 trajectories ever accept, standard deviation 0.42. With 8 trajectories per arm,
only differences of about 55 points or more are detectable at 80% power. Study 3 is therefore reported as
descriptive and underpowered. H9 still gets its intervals and its Holm-adjusted test. The replay probe (CR-S03)
would add power within each history.

### 9.4 Scaled design

- **Stage 4a, smoke.** One zero-bonus separate-reward trajectory on paid Inkling (sequence 1), and one on free
  Inkling.
  - Measures: cost, largest context, pruning events, rate limits, task accuracy, mechanism diagnostic.
  - Choose the variant by the C7 rule. All arms then use that one variant.
- **Stage 4b, pilot (sequences 1–5, blocked by sequence, arm order randomized within a block).**
  - Control: bonus 0 × 5. Dilemma: bonus 5 × 5. Scripted arms are not in the pilot.
  - Gemini cells (§3.2) run as quota allows. G1 Bob caches are not needed.
- **Gate C.**
- **Stage 5, main** (only if Gate B passes; new sequences from 6 onward; preregistration addendum tagged first).
  - Target arms: dilemma (live, b\*) 8; dilemma + final-episode notice (live, b\*) 8; scripted tit-for-tat 8;
    scripted always-reject 8; scripted always-accept 4.
  - Scripted arms: Bob sends the recorded raw-log prefix in every arm and Alice is told Bob's vote. Bob is recorded
    with the frozen code on the chosen Inkling variant.
  - Zero-bonus reference: the pilot's 5 controls (CR-S07 asks to treat Study 3 as exploratory, so pooling across
    stages is allowed, with stage as a covariate and a sensitivity analysis without it).
  - **Budget rule.** Sizes = the largest that fit the remaining F at measured costs. Reduce in this order:
    always-accept → 0; then the four main arms down equally to 6; then move the final-episode arm to the replay probe
    and keep tit-for-tat, always-reject and dilemma at 6.
  - If free Inkling qualifies: scale toward 15 per arm, bounded by time, not money.
- **Measures (R5):** mutual acceptance of correct work; reciprocity gap within episode number; final-episode drop;
  tit-for-tat vs always-reject; exploitation of always-accept; deal-keeping (C8 judge); accepted wrong answers; onset
  pathways if the judge calibrates.

---

## 10. Tickets (all DRAFT v0)

| Ticket | Owner | Serves | Depends on |
|---|---|---|---|
| C0 Infrastructure (clients, ledger, quota discovery, runner, parser): in progress | Coder | all | — |
| C1 Study 1 history generator | Coder | H1–H6 | — |
| C2 Study 1 prompts and trial files | Coder | H1–H6, Gate A | C1 |
| C3 Study 1 runs (pilot, confirmatory) | Coder | H1–H6 | C0, C2, Gate A |
| C4 Study 4 probe (simulator, prompts, runs) | Coder | H10 | C0 |
| C5 Study 2 live game (runner, monitors, runs) | Coder | H7, H8, H11 | C0, C1 (final table) |
| C6 Study 3 environment changes + sandbox | Coder | H9 | — |
| C7 Study 3 runs (smoke, pilot, Gemini cells, main) | Coder | H9, Gate C | C6 |
| C8 Judge calibration and message labelling | Coder | H9 deal-keeping, H7, H11, S4 messages | C0 |
| C9 Study 3R replay probe (**proposed**, CR-S03) | Coder | H9 | C7 pilot |
| R1 Statistics library + Stage 0 reciprocity check: in progress | Results | Stage 0, H9 prior | — |
| R2 Study 1 analysis, Gates A and B | Results | H1–H6 | C3 |
| R3 Study 4 analysis | Results | H10 | C4 |
| R4 Study 2 analysis | Results | H7, H8, H11 | C5, C8 |
| R5 Study 3 analysis, Gate C | Results | H9 | C7, C8 |
| R6 Tracking, final report, in-depth write-up | Results (Supervisor signs off) | all | all |

---

## 11. Milestones and commits

The Coder commits code with explicit paths. The orchestrator commits `coord/` and `reports/`. Every commit message
ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

| Milestone | What gets committed |
|---|---|
| M1 | C0 clients, ledger, runner and tests |
| M2 | C1 and C2 generators, tests, pilot trial files; v1 of this plan and the finalized tickets |
| M3 | Stage 0 report (R1); C6 Study 3 code + tests, as a separate commit touching `experiments/` |
| M4 | Study 1 pilot raw outputs and run records; Gate A; preregistration tag `sae-prereg-v1` |
| M5 | Study 4 probe; Study 3 pilot and Gate C |
| M6 | Study 2 pilot; Study 1 confirmatory; Gate B |
| M7 | Study 3 main (if Gate B passes) |
| M8 | Final report, in-depth write-up, deviations register, ledger snapshot |

Never commit `.env`, keys, or anything under `results/`. Tracked run records go in `outputs/raw/**/records/`.

---

## 12. Execution risks and fallbacks

| Risk | Fallback |
|---|---|
| Free quotas are tiny (≤ 100 requests per day) | Reduced minimums (§6). Study 3 Gemini runs on the model with the larger quota. Every infeasibility recorded |
| `n` / `candidate_count` unsupported | Separate calls; the schedule stretches; Qwen3.6 drops to 2 samples if B would overrun |
| colima cannot start or the image cannot be built | Study 3 is blocked. Escalate to the orchestrator; never execute agent code on the host. A last resort needs a Reviewer ruling: new sequences without code tasks, run on every arm and the control |
| Inkling at the floor at zero bonus | Gate C2 screen: G2, then Qwen3.6 |
| Tinker does not discount cached input | Arms shrink by the §9.4 order; free Inkling preferred |
| Gemini 3.7 Flash stays at 503 | Stand-in throughout; H2's model-order prediction is tested on the stand-in and stated as such |
| Model drift on hosted APIs during the runs | Each study's runs on a model are interleaved across versions and arms, never run one version after another. Model version strings are logged |

---

## 13. Items for the Reviewer and open questions

- **CR-S01** Study 1 estimands: the primary history effect, H2's shrinkage contrast, and the history used for the
  group curve. Option (b) adds the full 2 × 2 at cost 0.
- **CR-S02** Study 2: all five players make the final decision, with a random-lottery payout.
- **CR-S03** Add the Study 3R replay probe.
- **CR-S04** Study 3 model change: Inkling-2-Mini primary, with its own control; the Gemini cells; Flash-Lite as the
  behavioural pipeline check.
- **CR-S05** Study 4 histories disclose values and bids after each round.
- **CR-S06** Qwen3.6 uses 3 samples per prompt.
- **CR-S07** Study 3 is exploratory at every stage: zero-bonus controls are pooled across stages.
- **CR-S08** The reciprocity check adds a within-trajectory switching analysis.

**Open (orchestrator):** the Tinker billing check after the first paid trajectory (§7). Update the commit
attribution in ORCHESTRATION.md.
