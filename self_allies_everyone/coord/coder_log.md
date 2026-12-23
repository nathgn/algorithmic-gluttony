# Coder log

## Measured limits (C0 v1 item 4; probes of 2026-12-23, raw files in `outputs/raw/probe_*_2026-12-23.*`)

"Study prompt" is the ~2.1–2.3k-token draft prompt of the morning probe (`probe_limits`, default reasoning). The C2
pilot prompts are smaller: 707 tokens on average, at most 783 (characters / 3.7).

| Model | Latency per call | Output tokens on a study prompt | Context limit | Multi-candidate request | Reasoning `high` | Cost per call |
|---|---|---|---|---|---|---|
| G1 `gemini-3.1-flash-lite` | 0.4–4 s (default thinking); 2–65 s with thinking `high` (smoke: 1.9, 2.4, 2.2, 46.5, 64.8 s) | 2 (default thinking); 275–656 reasoning tokens with `high` on the smoke prompt | not probed (prompts are < 3k tokens) | refused: 400 "Multiple candidates is not enabled for this model" | accepted (216 reasoning tokens) | 0 (free tier) |
| G2 `gemini-3-flash-preview` | 0.9–1.5 s | 228 | not probed | refused (same 400) | accepted (105 reasoning tokens) | 0 (free tier) |
| `gemini-3.7-flash` (answers as 3.8) | 130–143 s on the smoke; 60 s on the availability probe | 221–337 on the smoke prompt (with `high`) | not probed | refused (same 400) | 503 when probed | 0; **20 requests per day** |
| T1 Inkling-2-Mini free | 0.7–4 s (short); 24 s on the study prompt | **3,000 = the old default limit, empty content** (`finish_reason=length`) | **65,536** (stated in the 400) | refused: 400 "n must be 1" | accepted | 0 (free variant) |
| T1 Inkling-2-Mini paid | 1.4–1.6 s (short); 35 s on the study prompt | 2,812 | ≥ 99,419 accepted (not bounded) | refused (same 400) | accepted | 0.0017 USD measured on the study prompt; D20 budgets 0.0020 |
| T2 Qwen3.6-35B-A3B | 1–6 s | 548 (smoke prompt: 144–1,364) | ≥ 43,730 accepted (not bounded) | refused (same 400) | thinking on accepted (`reasoning_effort` is boolean for Qwen) | 0.0017 USD measured on the study prompt; D20 budgets 0.0022 |

- Tinker checks the context on the prompt alone, not prompt + `max_completion_tokens`, and it applies prompt caching
  (expected and worst-case cost differ; see the C0 section).
- Only one 429 has been seen (the 3.7 daily quota below). No per-minute quota values yet: G1 took a burst of 17
  back-to-back calls and free Inkling a burst of 8 without a 429.

### The 3.7 → 3.8 finding (CR-C01, D25, D34)
- `gemini-3.7-flash` returned 503 "high demand" in the morning (5/5 calls).
- From 19:25 UTC it answered, but every response's `modelVersion` was **`gemini-3.8-flash`**, with 60–143 s latency.
- Its 429 at 19:31 UTC named quota `GenerateRequestsPerDayPerProjectPerModel-FreeTier`, `quotaValue` 20,
  `quotaDimensions.model = gemini-3.8-flash`, with a retry delay of 44,927 s (until midnight Pacific).
- So the 3.7 alias serves a different model with 20 requests per day. G2 is `gemini-3-flash-preview` (D25). From W1
  on, `harness.availability` runs at the start of each wave; a 3.7 `modelVersion` goes to the Supervisor, and a 3.8
  one is only logged.

## Runs
One line per launch, stop and resume: time (UTC), command, run name, PID, reason.

- 2026-12-23 10:05–10:07 · `uv run python -m self_allies_everyone.harness.probe_limits` · `probe_limits_2026-12-23` ·
  foreground · C0 limits probe (47 calls, 0.0039 USD in bucket A).
- 2026-12-23 19:20–19:24 · `uv run python -m self_allies_everyone.harness.probe_capabilities` ·
  `probe_capabilities_2026-12-23` · foreground · multi-candidate, reasoning `high` and Tinker context probes (32
  calls, 0.0365 USD in bucket A).
- 2026-12-23 19:25–19:28 · `uv run python -m self_allies_everyone.harness.availability` · `availability` · foreground
  · 3.7/3.6/3.5-flash availability (1 call each).
- 2026-12-23 19:27:29 · `uv run python -m self_allies_everyone.harness.batch --trials
  self_allies_everyone/data/smoke/c0_smoke_trials.jsonl --models all --run-name c0/smoke --layout nested --pin run
  --samples 5 --thinking-level high --max-output-tokens-for tinker=4096 --bucket A --fallback-bucket A --study C0
  --stage smoke --sweeps 1` (from the run records) · `c0/smoke` · background task (PID not recorded) · C0 live smoke
  on the old 3.7 preset.
- 2026-12-23, after 19:31:43 (exact time not recorded) · stopped the `c0/smoke` process · `c0/smoke` · reason: G1,
  free Inkling and Qwen3.6 were complete; 3.7-flash had hit its 20-per-day quota and the runner was waiting about
  12.5 h for the reset. Its `run_record.json` still says `running`.
- 2026-12-23 · `uv run python -m self_allies_everyone.harness.ledger set-budgets --defaults --reason "D24: Tinker
  budget v1 (ticket C0 v1 wrap-up 1)"` · ledger only, no calls · stored budgets moved to v1. The old file is not
  needed: `budget_history` in the ledger keeps the old budgets.


## 2026-12-23 · C0 infrastructure (commits fe291f0, 53d5c23) and C1 histories (baa294d)

### What was built (self_allies_everyone/harness/)
- `llm_client.py`: one client for free-tier Gemini (`gemini/<id>`) and Tinker (`tinker/<id>`); every other prefix is
  refused. Per-model RPM pacing, concurrency caps, exponential backoff with jitter that honours RetryInfo and
  Retry-After (20 retries or 20 minutes per call, Appendix B.6), fallback chains with circuit breakers, one
  doubled-limit retry for an empty reply cut off at the output limit, per-call log with redacted keys. A daily-quota
  429 rests the model until midnight Pacific.
- `ledger.py`: file-locked ledger at `outputs/spend_ledger.json`. Two costs for every Tinker call: expected (cached
  input at the cached rate, read from `usage.prompt_tokens_details.cached_tokens`) and worst case (all input at the
  full rate). It refuses a paid call when expected + reserved + projected > 25 USD or worst case + reserved +
  projected > 40 USD. Buckets follow plan §7 (warn at 80%, stop at 120%; unknown buckets refused). `reconcile`
  imports Study 3 `llm_usage.jsonl`. Cached rates are explicit per model (no default to the input rate).
- `quota.py`: every 429 with its QuotaFailure details goes to `outputs/raw/quota_events.jsonl`;
  `python -m self_allies_everyone.harness.quota report` prints the limits found.
- `batch.py`: one raw file and run record per model; resume by (trial, sample); Appendix B parse rule with one
  re-sample for malformed answers (empty-at-limit and blocked count as malformed); number answers (Q3: first
  integer). Fallback pinning `--pin call|unit|run`: unit = one variant per matched set (D12), run = one model for
  the whole run chosen by a launch preflight (D2). `--layout nested` writes `calls.jsonl`, `choices.csv`
  (trial_id, sample_idx, request_id, choice, choice_label, valid, correct, retries, variant, ...) and
  `run_record.json`. Flags: `--bucket`, `--fallback-bucket` (default D), `--study`, `--stage`,
  `--on-daily-quota wait|stop`, `--samples-for`, `--max-output-tokens-for`, `--thinking-level-for`,
  `--order unit-shuffle`, `--sweeps`.
- `probe_limits.py`, `probe_capabilities.py`, `availability.py`: the measurements below.
- `study1/histories.py` (C1): see the C1 section.
- Tests: `uv run pytest self_allies_everyone/tests` → 251 passed (229 harness and analysis + 22 C1), offline
  against a fake transport. An autouse fixture keeps tests from writing to the real `outputs/`.

### Measured free-tier limits and availability (2026-12-23)
| Model | Result |
|---|---|
| gemini-3.1-flash-lite | 18/18 OK in the morning probe; a burst of 17 back-to-back calls gave no 429 (≥ 17–18 RPM). Median latency 0.6 s; with thinking high 2–65 s. No daily quota hit yet. |
| gemini-3.7-flash | Morning: 5/5 HTTP 503 "high demand". Afternoon: answers, but **`modelVersion` is `gemini-3.8-flash`** and the 429 names `quotaDimensions.model = gemini-3.8-flash`. **Daily quota: `GenerateRequestsPerDayPerProjectPerModel-FreeTier` = 20 requests per day**, hit at 19:31 UTC after about 10 requests today; reset at midnight Pacific. Latency 60–143 s per call. |
| gemini-3-flash-preview | 5/5 OK (about 1.1 s); thinking high accepted (105 reasoning tokens). Daily quota not yet seen. |
| gemini-3.6-flash | timeout (180 s), 1 call |
| gemini-3.5-flash | 503 high demand, 1 call |
| gemma-4-31b-it | 1 OK with a native system instruction (42.7 s), then 3 × 503. Reserve only (D2). |
| Inkling-2-Mini free | 9 + 15 calls OK, no 429 in a burst of 8. |
| Inkling-2-Mini paid | all OK; 35 s on a study-sized prompt. |
| Qwen3.6-35B-A3B | all OK, 1–6 s. |
Only one 429 has been seen all day (the 3.7-flash daily quota above); no per-minute quota values yet.

### Multi-sample requests (C0 item 6, D6)
Not supported on any roster model: Gemini flash-lite, 3.7-flash and 3-flash-preview return HTTP 400 "Multiple
candidates is not enabled for this model" (candidateCount=3); Tinker free Inkling, paid Inkling and Qwen3.6 return
400 "n must be 1; send separate requests to get more than one choice." Every sample is its own request.

### Reasoning settings (D7)
`thinkingLevel=high` accepted by flash-lite (216 reasoning tokens on a 3-option pick) and 3-flash-preview (105);
3.7-flash was 503 at that moment. `reasoning_effort="high"` accepted by free and paid Inkling (Tinker does not report
reasoning tokens); Qwen3.6 thinking on accepted (294 output tokens). On a "pick one at random" prompt all six models
chose the middle option, which supports balancing the option order.

### Tinker context limits (C0 item 11; bucket A)
- Tinker does **not** check prompt + `max_completion_tokens` against the context: a tiny prompt with a limit of
  1,000,000 (Inkling) or 300,000 (Qwen) output tokens is accepted. The check is on the prompt alone.
- Free Inkling: **65,536 tokens** ("This model's maximum context length is 65536 tokens. However, your prompt
  contains 65963 input tokens, which exceeds this limit even without any output tokens"); 65,351 accepted.
- Paid Inkling: **at least 99,419** tokens accepted (not bounded above within budget).
- Qwen3.6: **at least 43,730** tokens accepted (not bounded above within budget).
- Tinker applies prompt caching: the 99k-token call reused the earlier 70k prefix (expected 0.0055 USD vs
  0.0149 worst case), so the cached-token discount is reported and the two costs differ as designed.

### Output limits (recommendation)
On a study-sized prompt (about 2.1k tokens) paid Inkling used 2,812 output tokens and free Inkling hit a 3,000 limit
with empty content; Qwen used up to 1,364 tokens on the smoke prompt. C3's 4,096 for Tinker leaves little margin for
Inkling. Output is billed only as generated, so a larger limit costs nothing unless used (CR-C02).

### Live smoke (C0 acceptance; `outputs/raw/c0/smoke/`, bucket A)
`batch --models all --pin run --samples 5 --thinking-level high --max-output-tokens-for tinker=4096`, one neutral
final-table prompt (`data/smoke/c0_smoke_trials.jsonl`, not a study trial):
- flash-lite 5/5, free Inkling 5/5 and Qwen3.6 5/5 valid; all 15 chose the 40-point option.
- 3.7-flash (served as 3.8-flash): preflight OK, 3/5 valid, then the 20/day quota; the runner paused for the reset as
  designed and I stopped it. Its run record still says `running` (the process was killed).
- Ledger check: every Tinker call's ledger entries equal usage × rates for both costs (10/10).

### Spend
All in bucket A: **0.0440 USD expected, 0.0546 USD worst case** (46 Tinker calls, 22 paid), including the morning
probe (0.0039, migrated from ledger v1, whose files are kept as `outputs/spend_ledger.v1*.json*`), the capability
probes (0.0005), the context probe (0.0360) and the smoke (0.0036).

### Change requests filed
CR-C01 (3.7-flash is served as 3.8-flash with 20 requests/day), CR-C02 (Tinker output limit), CR-C03 (parse and
retry rules follow Appendix B, not the C0 ticket's wording), CR-C04 (work order for unit pinning).

## 2026-12-23 · C1 Study 1 histories (commit baa294d)
- `harness/study1/histories.py`: pick tables of §7.2; role orders per §7.2/C.1 (two random permutations of
  [A, h1, h2, o1, o2] per set; helps are B/C's proposals where B and C picked A, else D/E's), so A's proposal and
  both helps sit at the same rounds in all six versions; assigned replays; `final_table(cost)`, `group_table(payment)`.
- Tests (`tests/test_study1_histories.py`, 22): constraints for all six versions × 200 templates, exact mirror
  including order (V(BC,BC)↔V(DE,DE), V(DE,BC)↔V(BC,DE), AS(BC)↔AS(DE)), mutual pairs, received/gave read back from
  events, role orders differ across ≥ 95% of template pairs, assigned = voluntary trios without votes, A's
  co-membership in V(BC,BC) (B, C twice per block; D, E once), decision tables.
- The gratitude version is not generated: the reviewed proposal defers it (§7.9).

## 2026-12-23 · C0 v1 wrap-up (commit ddfcbb1)
1. **Ledger buckets v1 (D24).** `DEFAULT_BUCKET_BUDGETS_USD` and the stored ledger hold A 0.75, B 1.40, C 1.25,
   D 3.00, E 4.50, F 0.00, G 1.00, H 6.20, J 2.00, K 2.50, L 2.40 (sum 25.00).
   - F at 0.00 refuses any F-tagged paid call: 120% of 0 leaves no room. This is tested.
   - New `ledger set-budgets [--defaults] [--bucket X=USD] --reason ...` replaces the stored budgets. It records the
     old and new budgets in `budget_history` and refuses to drop a bucket with spend.
   - Spend is unchanged: 0.0440 USD expected, 0.0546 USD worst case, 46 Tinker calls (22 paid), all in A.
2. **G2 preset (D25).** `MODEL_PRESETS["gemini"]` is `gemini/gemini-3.1-flash-lite` plus
   `gemini/gemini-3-flash-preview`. `--models all --dry-run` lists exactly 4 models (checked).
3. **Defaults (D19, D20, CR-C02).**
   - `--samples` and `run_batch(samples=)` default to 1.
   - Default output limits are per model (`providers.default_max_output_tokens`): Gemini 8,192, both Inkling
     variants 8,192, Qwen3.6 4,096.
   - The one doubling on an empty length stop goes to at most 16,384.
4. **This log** has the limits table, the 3.7 → 3.8 finding and the Runs section (top of the file).
5. **Availability probe:** it will run at the start of each wave (W1–W4), logged under Runs.
6. **Run-log folder.** `outputs/logs/` is tracked (README).
   - `uv run python -m self_allies_everyone.harness.logs sync` rewrites `outputs/logs/.gitignore` to list the logs
     over 1 MB.
   - Run it before committing logs.
- Acceptance: `uv run pytest self_allies_everyone/tests -q` passes; `ledger show` lists the v1 budgets with L and
  with F at 0.00.

## 2026-12-23 · C2 Study 1 prompts and trial files (commit 70b1518; C1 v1 test in the same commit)
- **`harness/study1/render.py`** renders Appendix A.1 verbatim: A.1.1/A.1.2 system text, `Record of rounds 1 to
  10:`, the A.1.3 lines, the A.1.4 table and instruction, the A.1.5 group curve, A.1.6 comprehension and A.1.7
  reworded text. A test compares these texts with the code blocks of `coord/01_reviewed_proposal.md`.
  - Names come from a pool of 24 neutral names, drawn without replacement per set.
  - A's seat is `set_index % 5 + 1`. The other four seats are shuffled per set.
  - Option ids are four letter–digit–letter codes per set (partner, outsider, project, targeted), with no I, L, O,
    0 or 1, never equal to a name. Each shown id appears exactly once in the text (plus the two ids named in Q3's
    question).
  - Option order is `permutations[set_index % 6]`; the group curve uses `set_index % 2`.
  - Role orders come from C1.
  - The lint is the v1 list (31 words, whole words, any case) plus the analysis labels. It runs on the system and
    user text of every trial.
- **`harness/study1/make_trials.py`** writes the record format of ticket C2 v1:
  - Fields: `trial_id`, `matched_set_id` = `pilot-set001` … (1-based, stage-prefixed), `template_seed`, `study`,
    `stage`, `version` {received, gave, mode, cost, payment, reworded}, `task` (string), `totals_displayed`,
    top-level `system`, `messages` (one user turn) and `analysis_only`.
  - `analysis_only` holds ids_by_label, valid_ids, option_order, option_order_labels, payoffs_by_player, name_map,
    seat, seat_order, role_orders, answer_type, and correct_answer on comprehension only.
  - `n_samples` appears only on the repeat subsample.
  - Trial ids follow the ticket's example, e.g. `s1-pilot-set007-V(BC,BC)-k10-choice` and
    `s1-pilot-set007-AS(BC)-k10-comp_q1-hidden`.
  - Files are ordered by set.

| File | Trials | Requests per model (`--samples 1`) | SHA-256 |
|---|---:|---:|---|
| `data/study1/trials_pilot.jsonl` | 520 | 580 | `85edb87fd06b6614841caa8c4668bcd826da1ac9b7f7cca60d0705324d555757` |
| `data/study1/trials_pilot_g2_reduced.jsonl` | 320 | 320 | `005b38b9bd0beefb033e408dfdf7502861d9087dcf4e2590064e13e3285401c1` |

- **Pilot contents.**
  - Per set: the 6 cost-10 versions, the x = 30 group-curve check on V(DE,DE) and 6 comprehension copies.
  - Comprehension uses one cost-10 version per set × Q1/Q2/Q3 × totals hidden or shown. The keys are Q1 outsider,
    Q2 project and Q3 = 10, each recomputed from the rendered table in the tests.
  - The repeat subsample (D19) is the 6 cost-10 trials of sets 2, 6, 7, 14, 22, 29, 32, 34, 38 and 39, with
    `n_samples` 2: 60 repeats, 10 per version.
  - Seed 20261223; regeneration is byte-identical, and a test compares it with the committed file.
- **Prompt size:** 2,617 characters on average, at most 2,897, or about 707 and 783 tokens at characters / 3.7. The
  system text is included.
- **Implementation choices** (none changes the design):
  1. The comprehension version rotates as `(set_index + set_index // 6) % 6`, not `set_index % 6`, so it is not tied
     to the option order. Every (version, order) pair appears once per 36 sets.
  2. The G2 reduced file (C3 W1.1, tier 4) keeps the 280 choice trials and the 40 Q1 with totals hidden, without
     the repeat samples (320 requests). Its records are otherwise identical, so either trial file joins its calls.
     If the Supervisor wants the 60 repeats there too, it is a one-line change.
  3. Confirmatory files come from the same code with `--stage confirmatory --seed <seed in coord/preregistration.md>`.
     The pilot seed and a missing seed are refused.
     - Core A, B and C (sets 1–80, 81–160 and 161–200): 13 trials per set, i.e. 12 core + Q1 with totals hidden on a
       rotated cost-10 version.
     - Exploratory (sets 1–80 × 8) and reworded (sets 1–40 × 2).
     - `--k4` adds the cost-4 core files; their Q1 is asked at cost 4, whose key is still the outsider.
     - Counts: 1,040, 1,040, 520, 640 and 80 requests.
     - Files are ordered by set, so `--limit-trials 520` on core B stops after set 120 (tier 3 G1), and no pre-cut
       file is needed.
- **Example pack** (`data/study1/examples/`, 14 prompts): set 1's six cost-10 versions, x = 30, Q1–Q3 with totals
  hidden and shown, and the reworded variant. It is ready for the combined Reviewer sign-off with C4 and C5.
- **Interfaces, checked in tests.**
  - `harness.batch.load_trials` reads all 520 trials (440 choice-type answers, 80 numbers).
  - `harness.batch --dry-run --models all --pin unit --order unit-shuffle --layout nested` runs the whole pilot file
    for the four models.
  - `analysis/study1.py` (`responses_from_records`, `gate_a`) loads every model's `calls.jsonl` against the file:
    580 responses, labels partner, outsider and project (targeted and project at x = 30), and Gate A with 40 Q1
    hidden.
- **C1 v1:** a new test runs `proposal/checks/check_payoffs.py` (no FAIL) and compares its literal rows with
  `final_table` and `group_table`. The other C1 v1 checks were already covered: help timing, mirrors, ≥ 95% distinct
  role orders.
- **Tests:** `uv run pytest self_allies_everyone/tests -q` → 279 passed.
