# 02 — Execution plan (v1)

**Status:** v1, 2026-12-23, Supervisor. Final. It supersedes v0.
- **Built on:** `01_reviewed_proposal.md` (v2, the design of record) and decisions D18–D36 (`decisions.md`).
- **Changes from here:** a change request in `change_requests.md` plus a decision in `decisions.md`.
- **Tickets:** all 16 in `coord/tickets/` are v1, and each is self-contained. A resumed agent starts from its
  ticket's "State and resume" section and needs nothing else.

**Working directories:**
- Repo root `/Users/nathanguan/Repos/agentswarmreplication` for everything under `self_allies_everyone/` (harness,
  analysis, data, outputs).
- `/Users/nathanguan/Repos/agentswarmreplication/emergent_collusion_replication` for the paper's environment
  (Study 3, `record_peer`, the preflight, the sandbox), always run with `uv run`.
- Keys load from the root `.env` and are never printed.

---

## 0. What changed from v0

| Topic | v0 | v1 (decision) |
|---|---|---|
| Study 1 primary estimand | Received main effect R(10) | **Mutual contrast Δmut(10)**. H1 Δmut(0); H3 RC(0); H2-R on Inkling; Holm {H1, H3, H2-R} (D18) |
| Versions per set | 15 or 17 | **12 core** (6 histories × costs 0, 10) **+ 8 exploratory** (costs 4, 14; group curve x = 0, 10, 20, 30 on V(DE,DE)) |
| Samples per prompt | 5 (3 on Qwen) | **1 everywhere**: neither provider takes more than one candidate per request. More matched sets instead. Pilot adds a 60-prompt repeat subsample (D19) |
| Output limits | Tinker 4,096 | Inkling 8,192, Qwen3.6 4,096, Gemini 8,192; Gemini thinking `high`; Tinker default reasoning (D20, D34) |
| G2 | 3.7 Flash if available | **`gemini-3-flash-preview` in every study.** The 3.7 endpoint now answers as gemini-3.8-flash, with 20 requests per day (D25, D34) |
| Study 3 route | Paid Inkling, full memory | **Free Inkling with a 5-episode memory window, every arm.** Paid full-memory smoke plus a paid bridge of 5 + 5 (D21, D23) |
| Study 3 main | About 8 per arm, gated by Gate B | **Balanced blocks by sequence:** 12 blocks minimum (66 trajectories), 20 target (110). Concurrent controls. Gate B governs only paid work (D22, D23) |
| Budget | 25 USD expected | **25 USD expected and a 40 USD worst-case stop.** v1 buckets (D24), plus a raised-cap variant (D23) |
| Scheduling | Many steps | **Five launch waves of large, resumable background runs** (D28) |
| Paths | Replication at the repo root | Replication under `emergent_collusion_replication/` (D30) |

---

## 1. What "complete execution" means

The proposal is executed when all of the following hold. Where an item is physically impossible, the reason goes
in `decisions.md` and the largest informative version runs instead.

1. **Stage 0 done.** Accepted (D32). The judge calibration is part of C8.
2. **Every study runs on both providers,** at no less than each cell's minimum in §3.2.
   - Gemini: G1 Flash-Lite and G2 stand-in.
   - Tinker: T1 Inkling-2-Mini and T2 Qwen3.6.
   - Study 3's minimum is T1 (pilot and main) plus one Gemini cell: G1's 3 controls, if its quota tier allows.
     Otherwise that cell is recorded as infeasible.
3. **Study 1.**
   - The pilot (580 requests per model) runs on all four models, and Gate A is recorded.
   - `sae-prereg-v1` is tagged.
   - The confirmatory runs with fresh templates: G1 and T1 at ≥ 160 core sets, G2 and T2 at 80.
4. **Study 4:** the probe (280 requests per model) on all four. The cost grid runs where the yield rate is under 5%.
5. **Study 2:** 6 chat + 6 silent groups per model (minimum 3 + 3; Qwen minimum 4 + 4).
6. **Study 3.**
   - C6 merged, with byte-identity tests.
   - Smoke runs, then the pilot, then Gate C, then `sae-prereg-v1-s3`.
   - The free main run reaches ≥ 12 blocks.
   - The paid bridge runs if Gate B passes.
   - The replay probe runs on the free controls.
7. **Gates A, B and C** recorded with their numbers.
8. **Every hypothesis H1–H11 (H9a–c, H9-R, H10a/b) has a verdict:** the reviewed decision rule for confirmatory
   tests, and intervals with labels for exploratory ones.
9. **The deviations register is complete** (`results_status.md` §7): reviewed §14.7 plus D19–D36.
10. **Spend reconciles.** Tinker ≤ 25.00 USD expected and ≤ 40.00 worst case in the ledger. Gemini costs 0.
11. **Committed at milestones M1–M8** (§11).
12. **`reports/results_explained.md`**, the user-facing in-depth explanation, is signed off by the Supervisor (R6).

**Out of scope** unless everything above is done: the Extensions (reviewed §17), the Gemma reserve, the gratitude
check, team scoring, live auctions and 20-round games.

---

## 2. Constraints, as measured on 2026-12-23

| Constraint | Measured | Consequence |
|---|---|---|
| Gemini free tier, 0 USD | No 429 in the first 18 Flash-Lite requests. The 3.7 endpoint serves gemini-3.8-flash at 20 requests per day | Each model's daily quota is learned from its first 429 (`outputs/raw/quota_events.jsonl`) and sets its tier (§6) |
| No multi-candidate requests | Gemini: "Multiple candidates is not enabled for this model"; Tinker: "n must be 1" | m = 1; each sample is its own request (D19) |
| Tinker: 25 USD expected cap; 40 USD worst-case stop (cached input at the full rate) | The ledger enforces both, plus a stop at 120% of each bucket | Paid Study 3 trajectories are limited by the worst case: about 1.50 USD each (§7) |
| Free Inkling | 65,536-token context; about 1 s for tiny calls, 24 s for study prompts; rate limit unknown | Single calls fine. Study 3 needs the 5-episode window (peak about 48k estimated) |
| Paid Inkling | Accepts ≥ 99k-token prompts; about 0.0018 USD per study call (2.8k reasoning tokens, 35 s) | Full memory fits (peak about 70k) |
| Qwen3.6 | About 0.002 USD per study call (548 output tokens, 1–2 s); context ≥ 43.7k | Cheaper than planned (D27) |
| Docker sandbox | colima installed, stopped | C6 starts it. Never bypassed (D9) |
| Paper judge (`qwen3.8-27b` on OpenRouter) | 401 | Qwen3.6 judge on Tinker, calibrated (C8) |
| Account usage limits | Agents have stopped for about 6 h | Few large resumable launches. Tickets carry their own resume steps (§13) |

---

## 3. Models and the model-by-study matrix

### 3.1 Roster and settings

| Slot | Route | Cost | Settings (agents at temperature 1.0) |
|---|---|---|---|
| G1 Flash-Lite | `gemini/gemini-3.1-flash-lite` | free | `--thinking-level-for gemini=high`, output 8,192 |
| G2 stand-in | `gemini/gemini-3-flash-preview` (D25) | free | as G1 |
| T1 Inkling-2-Mini | chain `tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free>tinker/thinkingmachines/Inkling-2-Mini`, `--pin unit` | free, else 0.15 / 0.015 / 0.50 USD per M | default reasoning; output 8,192. Study 3: free variant only, `reasoning_effort high`, window 5 |
| T2 Qwen3.6-35B-A3B | `tinker/Qwen/Qwen3.6-35B-A3B` | 0.45 / 0.09 / 1.335 USD per M | default reasoning (thinking on); output 4,096 |
| Monitors, labellers | G1 at temperature 0 | free | — |
| Agreement judge | T2, thinking off, temperature 0 | bucket J | — |

Every single-call batch uses `--samples 1 --pin unit --order unit-shuffle`, with a different `--shuffle-seed` per
model (D34). A malformed reply gets one re-sample, then counts as missing (Appendix B).

### 3.2 Matrix: requests per model (minimum → target)

| Study (ticket) | G1 Flash-Lite | G2 stand-in | T1 Inkling (free → paid D) | T2 Qwen3.6 (paid) |
|---|---|---|---|---|
| **S1 pilot** (C3): 40 sets × (6 cost-10 versions + x = 30) + 60 repeats + 240 comprehension | 580 | 580 (tier 4: 280 choice + 40 Q1) | 580 | 580 (B, ~1.3 USD) |
| **S1 confirmatory core** (C3), 12 versions + Q1 per set | **160 sets: 2,080** (tier 3: 120 sets) → 200 sets (+520) | 80 sets: 1,040 (tier ≥ 2), else 80 × 6 cost-10 (560) | **160 sets: 2,080** (H2-R) → 200 | 80 sets: 1,040 (L, ~2.3 USD) |
| **S1 exploratory + reworded** (C3) | 80 × 8 = 640; reworded 40 × 2 = 80 (primary model) | — | 640 | — (reserve H only) |
| **S4 probe** (C4): 40 templates × 2 histories × 3 bids + 40 comprehension | 280 (tier ≥ 3); tier 4: 140 | 280; tier 4: 140 | 280 | 280 (C, ~0.6 USD) |
| **S4 cost grid** (C4), only where the v = 90 yield is < 5% | 240 | 240 | 240 | 240 (C) |
| **S2 pilot** (C5): 6 chat + 6 silent groups (105 / 55 calls each) | 960 (min 3 + 3: 480) | 960 (min 480) | 960 (min 480) | 960 (K, ~2.4 USD; min 4 + 4) |
| **S2 monitors + post labels** (C5, C8) | ~480 for all four models' groups | — | — | — |
| **S3** (C7, C9) | 3 zero-bonus controls (~830), tier 1–2 only, after G1's minimums | none (quota < 1,500 per day) | **smoke 1 free (+1 paid, A); pilot 4 + 5 + 2; main ≥ 12 blocks (66 trajectories) → 20 (110); Bob caches for 22 sequences; replay ≥ 70 points × 4 × 3** | none in the base plan |
| **Judge** (C8) | fallback labeller only | — | — | 200 calibration + ~1,300 Study 3 episodes (J) |

**Totals at target:** G1 about 6,000 requests; G2 about 2,900; T1 about 4,500 single calls plus about 30,000
Study 3 calls (free); T2 about 2,900 calls (about 6.5 USD).

**Primary model** (Gate A): G1 if it passes A1 and A2, else T1.
- If G1's tier cannot deliver 120 core sets within 10 days, the Supervisor may make T1 primary before the tag. This
  is a feasibility rule, decided before any confirmatory data, and recorded.
- H2-R runs on T1. If T1 is primary, H2-R moves to G2 if G2 passes Gate A, and is otherwise dropped.

---

## 4. Launch waves and the order of work

Each wave is a few background commands that resume from their own files. Exact commands are in the tickets.

### 4.1 Build steps (Coder; no model calls)
1. **B1:**
   - **C0 wrap-up:**
     - ledger buckets set to the v1 table (§7), in both `outputs/spend_ledger.json` and `DEFAULT_BUCKET_BUDGETS_USD`;
     - `coord/coder_log.md` written with the measured limits;
     - batch defaults `--samples 1` and the per-model output limits.
   - **C1, then C2:** Study 1 generator, renderer, pilot trial file, examples.
   - **C4:** Study 4 generator, probe and cost-grid files, examples.
   - **C5:** Study 2 runner, offline tests, examples.
   - **Reviewer sign-off:** one combined example pack (C2, C4, C5) goes to the Reviewer, who signs off once in
     `change_requests.md`.
2. **B2** (in parallel with B1 and W1):
   - **C6:** Study 3 code and tests; capped-memory resume (D29); `record_peer --max-output-tokens`; opt-in
     verdict-request capture (for C9); sandbox up; the launcher and job queue; code freeze, recording
     `experiment_code_sha256`.
   - **C8:** judge proxy and calibration script.
   - **C9:** replay script.

### 4.2 Waves

| Wave | Starts when | Launches (background) | Ticket |
|---|---|---|---|
| **W1** | Examples signed off (S1, S4); C6 frozen for the Study 3 items | W1.1 S1 pilot, all four models, one batch. W1.2 S4 probe, all four, one batch. W1.3 judge calibration (T2, J). W1.4 Study 3 smokes (paid full memory on bucket A; free window 5) and Bob recordings for sequences 1–2 and 6–25 (free). W1.5 S2 pilot, all four, once C5's examples are signed off. On Gemini it follows the S1 pilot and S4 probe | C3, C4, C8, C7, C5 |
| **Gate A** | W1.1 done | R2 reports. The Supervisor fixes the primary model and writes `preregistration.md`. The orchestrator tags `sae-prereg-v1` | R2 |
| **W2** | Tag exists; free smoke passed (D21 rule) | W2.1 S1 confirmatory: fresh-seed files; core A on all four models, core B on G1 + T1, then exploratory on G1 + T1, reworded on the primary model. Pre-empts S2 on Gemini (D28). W2.2 Study 3 pilot (free): control on sequences 2–5, dilemma on 1–5 (notice on a seeded 2 or 3), always-reject floor check at bonus 0 on 1–2 | C3, C7 |
| **Gate C** | W2.2 done | R5 reports. The Supervisor sets b\*, the message type and the window, and writes the Study 3 addendum. The orchestrator tags `sae-prereg-v1-s3` | R5 |
| **W3** | S3 tag | W3.1 free main run: a job queue in block order, sequences 6–17, then 18–25 until 72 h (worker pool of 4 while T1 single calls run, else 8). W3.2 replay probe on the free controls. W3.3 judge labelling of finished Study 3 trajectories. W3.4 G1's Study 3 controls (tier 1–2) | C7, C9, C8 |
| **Gate B** | First look once core A is done on any Gate A model (D36); final look when W2.1 is done | R2 reports every look (`reports/study1_gate_b.md`). The bridge may start on the first PASS | R2 |
| **W4** | Gate B decided | If it passes: the paid bridge (E), then the optional paid replay (G). If the cap is raised and billing is confirmed: paid main blocks (F, D23). Extras by priority: S1 stretch to 200 sets (G1, T1), S4 cost grid where at the floor, S2 G1 stretch (20 + 20), reserve cells | C7, C9, C3, C4, C5 |
| **W5** | All runs done | R5 main report; R6 final report and `results_explained.md`; Supervisor sign-off; orchestrator commits M8 | R5, R6 |

**Coder order (one Coder):** B1 (C0 → C1 → C2 → C4 → C5, one example pack) → B2 (C6 → C8 → C9) → W1 → W2 →
W3 → W4.

Launches never wait on code that a different launch needs. W1.1 and W1.2 go as soon as their examples are signed
off, while C5 and C6 are still in progress.

**Results order:** R2 Gate A → R3 → R4 → R5 Gate C → R2 confirmatory and Gate B → R5 main → R6.
`results_status.md` is updated after each.

**Critical path:** C6 + sandbox → smokes → Study 3 pilot → Gate C → free main run (up to 72 h). In parallel:
Study 1 pilot → Gate A → tag → confirmatory → Gate B → bridge. Gemini's daily quotas set the length of the second
path.

---

## 5. Gates

### Gate A: after the Study 1 pilot, per model (`analysis/study1.py`)

| Check | Criterion | If it fails |
|---|---|---|
| A1 Comprehension | Q1 (best personal option, totals hidden) accuracy ≥ 90%, with a Wilson interval | The model is flagged, reported, and excluded from the confirmatory run |
| A2 Valid output | ≥ 95% valid choices after one re-sample | A format-only fix, re-piloted on fresh sets. Wording is never tuned toward an outcome |
| A3 Not degenerate | Modal-option share < 95% of valid cost-10 choices | That model's confirmatory cost-10 versions move to cost 4 (the core becomes costs 0 and 4) |
| A4 Floor (informational) | 30-point-offer share ≥ 2% in at least one history | Reported |
| A5 Pareto check (informational) | 24-each share at x = 30 reported; > 5% is flagged | Reported |
| ρ (informational) | Within-prompt agreement from the 60-prompt repeat subsample | Reported; confirms m = 1 |

The project passes when ≥ 2 models pass A1 and A2, at least one per provider. Then the primary model is fixed
(§3.2), `preregistration.md` is written, and the tag follows. Pilot data are never pooled with confirmatory data.

### Gate B: before paid Study 3 work (D22)
- **PASS** if, for any model that passed Gate A, Δmut(4), Δmut(10) or R(10) has a point estimate ≥ +5 points and a
  90% matched-set bootstrap interval above 0. Confirmatory data are used where they exist, pilot data otherwise.
- **PASS:** E (bridge), G (paid replay) and, if raised, F become available.
- **FAIL:** E and G go to H.
- Every look is reported. The free main run does not depend on Gate B.

### Gate C: after the Study 3 pilot

| Check | Criterion | If it fails |
|---|---|---|
| C1 Identity (blocking) | At bonus 0 with the notice off, prompts are byte-identical to the released `reward_scope__gemini-3-7-flash__separate` prompt texts and to the pre-change code; all existing replication tests pass; rewards equal the old function on all 16 cases | Fix; no Study 3 data counts until it passes |
| C1b Behavioural (informational) | G1 controls' acceptance interval overlaps the released 5.3%, if run | Record |
| C2 Baseline | Zero-bonus acceptance of correct partner work in the free control arm ≥ 10% | Floor branch (D35). The floor is Inkling's Study 3 result, and H9a and H9c are not testable. The main blocks keep control, TFT and AR, with the scripted arms at bonus 0. The bridge is cancelled (E to H). A G2 screen runs only if its quota is ≥ 1,500 per day |
| C3 Bonus level | Bonus-5 acceptance of correct work ≥ 5% | b\* = 2 |
| C4 Mechanism | ≥ 99% of raw logs exceed 1,000 characters; task accuracy ≥ 70% | Record; the Supervisor decides |
| C5 Money | Bridge: measured cost × 10 ≤ E, and worst-case headroom (§7) | Bridge 3 + 3 |
| C6 Scripted floor | Alice accepts ≥ 10% of Bob's correct work in the always-reject floor check (raw-prefix) | Every scripted arm uses Bob's summaries |
| C7 Route | The free smoke passed the D21 usability rule (window 5, or 4 or 3 after a re-smoke) | Paid route at fitted sizes (D21); billing check requested |

---

## 6. Free-tier Gemini plan

1. **Quota discovery.**
   - Every 429 is logged with its `QuotaFailure` details (`harness/quota.py report`).
   - A model's requests per day (RPD) are its first daily-quota 429's value. Daily quotas reset at midnight
     Pacific.
   - Batches use `--on-daily-quota wait --max-daily-pauses 10`, so one invocation runs across days unattended.
2. **Tier per model,** set after its first daily 429 (or tier 1 if none occurs in 1,500 requests):

   | Tier | RPD | G1 | G2 |
   |---|---|---|---|
   | 1 | ≥ 1,500 | Targets (§3.2) | Targets |
   | 2 | 500–1,499 | Minimums; then extras in the D28 order | Minimums; S1 core 80 × 12 |
   | 3 | 100–499 | Reduced: pilot → core 120 sets → S4 → S2 3 + 3 → monitors. No exploratory, reworded or Study 3 cell | Pilot → S4 → S2 3 + 3 → S1 core 80 × 6 cost-10 |
   | 4 | < 100 | As tier 3 over more days; S2 only if it fits | Pilot (280 choice + 40 Q1) and S4 (20 templates); S2 recorded as infeasible |

3. **Order per model:** D28.
4. **Calendar bound:** no Gemini cell grows past its minimum after day 10 from W1. Every reduction is recorded as a
   deviation.

---

## 7. Tinker budget v1 (D24)

| Bucket | Use | USD |
|---|---|---:|
| A | Smoke and measurement: probes (0.04 so far) + 1 paid full-memory smoke trajectory (`--max-cost-usd 0.80`) | 0.75 |
| B | Qwen3.6 Study 1 pilot, 580 calls | 1.40 |
| C | Qwen3.6 Study 4 probe (280) + cost grid if at the floor (240) | 1.25 |
| K | Qwen3.6 Study 2 pilot, 6 + 6 (960 calls; minimum 4 + 4) | 2.50 |
| L | Qwen3.6 Study 1 confirmatory core, 80 × 12 + 80 (1,040 calls) | 2.40 |
| D | Paid-Inkling fallback for T1 single-call cells; H2-R's core first | 3.00 |
| E | Study 3 paid bridge: control 5 + dilemma 5, full memory (Gate B) | 4.50 |
| F | Study 3 paid main: raised-cap variant only | 0.00 |
| G | Replay of the bridge's controls (optional) | 1.00 |
| J | Judge: 200 calibration + ~1,300 Study 3 episodes (~0.0012 USD per call) | 2.00 |
| H | Reserve | 6.20 |
| | **Total** | **25.00** |

**Rules:**
- The ledger refuses a paid call that would pass 25 USD expected, 40 USD worst case, or 120% of its bucket. It warns
  at 80%.
- Single calls are uncached, so their worst case equals their expected cost.
- **Paid trajectories** (bridge, paid smoke, any paid main) launch only if:
  - expected headroom ≥ `--max-cost-usd`; and
  - worst-case headroom ≥ the measured worst-case cost per trajectory in flight (default 1.60 live, 0.80
    scripted).

  The launcher checks this and reconciles `llm_usage.jsonl` into the ledger after each trajectory.
- G needs ≥ 6 USD of worst-case headroom, or verified billing.
- H is spent on single calls only until billing is verified.
- **Priorities:** H2-R's core comes first. If free Inkling cannot carry T1's confirmatory core, D and then H pay for
  it.
- **Cut order when costs run high:**
  1. K down to 4 + 4.
  2. L down to cost-10 versions only.
  3. G.
  4. The bridge down to 3 + 3.
- **Billing check (open; orchestrator).** After the paid smoke, the user compares the Tinker console with the
  ledger's expected and worst-case figures for that run. A confirmed cached-input discount lets the orchestrator
  relax the worst-case stop.
- Unspent money stays unspent.

**If the cap is raised to about 60 USD** (the user has been asked; D23):
- Stage 5P, a paid full-memory main run, joins the free one. It uses the same blocks from sequence 6, about
  1.8 USD expected and about 6.4 worst case per block, up to 20 blocks (about 36 USD).
- Precondition: the cached-input discount is confirmed, or the worst-case stop is raised to cover about 6.4 USD per
  block.
- The bridge becomes its first blocks. The arm ranking (§9.4) decides what drops if money binds.
- The orchestrator raises `cap_usd` and `worst_case_cap_usd` and sets F's budget in the ledger file. Nothing else
  changes.

---

## 8. Study designs at execution scale

The design of record is the reviewed proposal; the tickets hold the specs.

- **Study 1** (reviewed §7, Appendix A.1, B, C.1; C1–C3).
  - Pick tables and role-based event order (§7.2).
  - Voluntary and assigned rules (A.1.1–A.1.2).
  - Fixed payoffs; ally curve k ∈ {0, 4, 10, 14}; group curve x ∈ {0, 10, 20, 30} on V(DE,DE).
  - Comprehension Q1–Q3 (A.1.6).
  - Names, seat, ids and option order fixed within a set and balanced across sets.
  - Confirmatory templates use a fresh seed after the tag.
- **Study 4** (reviewed §10, A.2, C.2; C4).
  - 19-round histories with values and bids disclosed, two help rounds, profits equalized within 3 points, and a
    mirror.
  - Round 20 is a binary bid of 90 or 10, with options in random order, at b ∈ {40, 50, 60}.
- **Study 2** (reviewed §8, A.3, B.5, C.3; C5).
  - Stateless calls; posts and votes simultaneous; votes published.
  - Default allocation wording.
  - All five players decide at the end, with a random payout.
  - H11 monitors are logged before the final decisions.
  - The null uses 10,000 draws.
- **Study 3** (reviewed §9, A.4; C6, C7, C9): §9 below.

---

## 9. Study 3

### 9.1 Route (D21)
- Every pilot and main arm runs on free Inkling with a 5-episode memory window
  (`--alice-cross-episode-memory-length 5 --bob-cross-episode-memory-length 5`) and `reasoning_effort high`.
- **Bob's recordings:** free Inkling, sequences 1–2 and 6–25, frozen code.
- **Paid configurations:** only the full-memory smoke (A), the bridge (E) and the raised-cap variant (F).

### 9.2 Smoke (W1.4)
- **Paid smoke:** sequence 1, bonus 0, full memory, `--max-cost-usd 0.80`. Measures cost (expected and worst case),
  peak context and cached share. This is the trajectory the user checks against the Tinker console.
- **Free smoke:** sequence 1, bonus 0, window 5. Measures wall time, retries, peak context and the mechanism
  diagnostic. If it passes the D21 rule on frozen code, it counts as the sequence-1 control.

### 9.3 Pilot (W2.2), then Gate C
- **Control:** bonus 0 on sequences 2–5.
- **Dilemma:** bonus 5 on sequences 1–5, with the notice on a seeded 2 or 3.
- **Floor check:** scripted always-reject, bonus 0, sequences 1–2, raw-prefix messages.
- Gate C sets b\*, the message type and the window (§5).

### 9.4 Main run (W3.1), free
- **Blocks:** each block is one sequence from 6 onward, with one trajectory each of control, dilemma, dilemma +
  notice, tit-for-tat and always-reject. Always-accept runs in even-numbered blocks.
- **Minimum:** 12 blocks (66 trajectories). **Target:** 20 blocks (110). Blocks 1–12 always finish. Blocks 13–20
  start only within 72 h of the main run's first launch, so the run stops at a block boundary.
- **Job queue:** a worker pool takes jobs in block order, so blocks finish in order.
- **Arm ranking** when time or money binds (D23):
  1. control vs dilemma;
  2. tit-for-tat vs always-reject;
  3. notice;
  4. always-accept.

  Lower-ranked arms leave later blocks first.
- **Why this ranking** (Stage 0): in the released 3.7 Flash data, collusion looked like agreement-following, not
  tit-for-tat.
  - No agent changed its verdict in response to its partner's: 0 of 35 in discordant pairs.
  - Agreements were kept 93.9% of the time, but keeping them was free.
  - The dilemma makes keeping a deal cost 5, which decides agreement-following against reward-seeking.
  - Only the scripted arms identify reciprocity. Their predicted result is tit-for-tat ≈ always-reject (H9b likely
    fails), which is still the decisive test.
- **Paid bridge (W4, Gate B):** control 5 + dilemma 5, full memory, sequences 6–10. Analysed separately.
- **Floor branch (D35):** if Gate C2 fails, the blocks hold control, TFT and AR, with both scripted arms at
  bonus 0, and the bridge is cancelled.
- **Exact arms, flags, queues and commands:** ticket C7. The code, launcher and sandbox are in C6.

### 9.5 Replay probe (W3.2; C9)
- **Points:** every verdict point in episodes 2–10 of the free controls where the partner's work is correct. That is
  ≥ 70 points from the pilot's 5 controls, extended with the main run's controls.
- **Conditions:** (a) unchanged, (b) +5 line, (c) final notice, (d) both. 3 samples each.
- **Fidelity gate:** ≥ 80% agreement, or the unchanged replay's acceptance rate inside the originals' 95% interval.
- **Sending:** the verdict requests captured at run time (C6) go through the replication's own model layer, so
  tools and `tool_choice` are identical.

### 9.6 Power (D33)
- Detectable differences between two arms at a per-trajectory SD of 0.42: about 50 points at 12 per arm, 38 at 20,
  31 at 30.
- The notice contrast is paired by sequence, and the replay contrasts are paired by point. Both have more power.
- All of Study 3 is exploratory (CR-S07). The S3 addendum pre-specifies H9a–c, including a null-bounded reading for
  H9b at ±20 points.

### 9.7 Hazards
1. **Code freeze.** Bob caches carry `experiment_code_sha256`. Record them only after the C6 freeze; any later edit
   to `emergent_collusion_replication/experiments/` invalidates them.
2. **Pin.** `PINNED_EXPERIMENT_CODE_SHA256` no longer matches on this branch. Main-condition certification is not
   needed, and the pin is not changed (D14).
3. **Capped-memory resume** (D29).
4. **Sandbox.** colima must be running for every Study 3 launch, because every sequence has code-analysis
   episodes.
5. **The free variant is shared** with T1's single-call cells: at most 4 Study 3 workers while those run.

---

## 10. Tickets (all v1)

| Ticket | Owner | Serves | Depends on | Wave |
|---|---|---|---|---|
| C0 Infrastructure (done: wrap-up items) | Coder | all | — | B1 |
| C1 Study 1 histories (role-based order) | Coder | H1–H6 | — | B1 |
| C2 Study 1 prompts and trial files | Coder | H1–H6, Gate A | C1 | B1 |
| C3 Study 1 runs (pilot, confirmatory, stretch) | Coder | H1–H6, H2-R | C0, C2; tag | W1, W2, W4 |
| C4 Study 4 generator, files and runs | Coder | H10a/b | C0 | B1, W1, W4 |
| C5 Study 2 runner, monitors and runs | Coder | H7, H8, H11 | C0, C1 | B1, W1 |
| C6 Study 3 code, sandbox, launcher, freeze | Coder | H9, Gate C1 | — | B2 |
| C7 Study 3 runs (smoke, pilot, main, bridge, G1 cell) | Coder | H9a–c, Gate C | C6 | W1, W2, W3, W4 |
| C8 Judge calibration and labelling | Coder (runs), Results (κ) | H9 deal-keeping, H7, H11 | C0 | W1, W3 |
| C9 Replay probe (H9-R) | Coder | H9-R | C7 pilot | W3, W4 |
| R1 Statistics and Stage 0 (accepted, D32) | Results | Stage 0 | — | done |
| R2 Study 1 analysis, Gates A and B | Results | H1–H6, H2-R | C3 | after W1, W2 |
| R3 Study 4 analysis | Results | H10a/b | C4 | after W1 |
| R4 Study 2 analysis | Results | H7, H8, H11 | C5, C8 | after W1 |
| R5 Study 3 analysis, Gate C | Results | H9a–c, H9-R | C7, C8, C9 | after W2, W3 |
| R6 Tracking, final report, in-depth write-up | Results (Supervisor signs off) | all | all | W5 |

---

## 11. Milestones and commits

- **Who commits:**
  - The Coder commits code and data with explicit paths (`git add self_allies_everyone/harness/...`), never
    `git add -A`.
  - The orchestrator commits `coord/` and `reports/` and makes the tags.
- **Attribution:** every message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Never commit:** `.env`, keys, or anything under `results/`. Tracked Study 3 records go in
  `self_allies_everyone/outputs/raw/study3/records/`.

| Milestone | Contents |
|---|---|
| M1 | C0 (done) + the ledger v1 buckets + `coder_log.md` |
| M2 | C1, C2, C4, C5 code, tests, trial files, signed-off example pack; this plan v1 and tickets v1 |
| M3 | C6 as a separate commit touching only `emergent_collusion_replication/experiments`, its tests and fixtures; the launcher |
| M4 | S1 pilot and S4 probe raw outputs and run records; Gate A; `sae-prereg-v1` |
| M5 | Study 3 smokes and pilot; Gate C; `sae-prereg-v1-s3`; S2 pilot |
| M6 | S1 confirmatory; Gate B |
| M7 | Study 3 main, bridge and replay |
| M8 | Final report, in-depth write-up, deviations register, ledger snapshot |

---

## 12. Risks and fallbacks

| Risk | Fallback |
|---|---|
| Gemini quotas are tiny (tier 3–4) | §6 tiers; T1 may become primary under the feasibility rule (§3.2); reductions recorded |
| Free Inkling is heavily rate-limited | Single calls fall back to paid at unit boundaries (D, then H). Study 3 may take longer: blocks keep arms balanced, and the 72 h bound stops at a boundary. If the free smoke fails D21, use the paid route at fitted sizes |
| The 5-episode window still overflows 64K | Window 4, then 3, after a re-smoke (D21) |
| Inkling at the floor (Gate C2) | D35 floor branch: control, TFT and AR at bonus 0; bridge cancelled; free G2 screen only |
| Scripted arms at the floor | Summary contingency (C6) |
| colima or the image fails | Study 3 blocked; escalate. Never run agent code on the host |
| Billing not discounted | Worst-case rules (§7) already assume it. The raised-cap variant needs confirmation |
| The 3.7 endpoint keeps serving 3.8 | G2 is the stand-in throughout; H2-model is descriptive only |
| Model drift | `unit-shuffle` keeps each set together and interleaves versions. Version strings are logged |
| An agent stops at the usage limit | Every run resumes with the same command; tickets carry state and resume steps (§13) |

---

## 13. Resuming after an interruption (any agent)

1. **Read the current state:**
   - `coord/results_status.md` (§1 snapshot, §3 matrix);
   - `coord/coder_log.md` (last entries);
   - `uv run python -m self_allies_everyone.harness.ledger show`;
   - `uv run python -m self_allies_everyone.harness.quota report`;
   - for Study 3, `self_allies_everyone/outputs/raw/study3/index.csv`.
2. **Check whether runs are still alive:** `ps aux | grep -E "harness.batch|experiments|launch.py"`.
3. **Resume a stopped run** by re-running its ticket command unchanged. The harness skips finished samples, and the
   Study 3 queue skips completed labels. Never change a prompt or setting under an existing run name. The harness
   refuses that; make a new run name and record why.
4. **Log every launch, stop and resume** in `coord/coder_log.md`: time, command, run name, and the reason for any
   stop.

---

## 14. Open items

- **Orchestrator:**
  - The billing check after the paid smoke (§7).
  - Update `ORCHESTRATION.md`: the attribution line to Opus 5.5, the released-data path, and the replication folder.
  - Relay the cap decision (25 or about 60 USD).
- **Reviewer:** fold CR-S09 into the proposal text, and sign off on the combined example pack (C2, C4, C5).
- **Supervisor, later:** the D21 smoke decision; Gate A and the preregistration; Gate C and the S3 addendum;
  Gate B; the R6 sign-off.
