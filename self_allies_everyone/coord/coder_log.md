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
- 2026-12-23 20:08:57–20:10:40 · `uv run python -m self_allies_everyone.harness.availability` · `availability` ·
  foreground · W1 availability probe (C0 v1 wrap-up item 5), run before the pilot launch. `gemini-3.7-flash`: 503, no
  `modelVersion`. `gemini-3.6-flash`: 200, `modelVersion` gemini-3.6-flash, 89 s. `gemini-3.5-flash`: 200, but
  `modelVersion` **gemini-3.6-flash**, 10.5 s. There is no 3.7 `modelVersion`, so nothing goes to the Supervisor under
  D25. The 3.5 alias serving 3.6 is only logged.
- 2026-12-23 20:11:47 · detached launch of the Study 1 pilot, command 1 in the C3 W1.1 section below ·
  `study1/pilot/gemini_gemini-3.1-flash-lite`, `study1/pilot/tinker_Inkling-2-Mini-peft-65536-free`,
  `study1/pilot/tinker_Qwen3.6-35B-A3B` · PID 12357 (`uv`; python child 12359) · W1.1 (C3), after
  `coord/signoffs/S1_pack.md` became APPROVED (0a62b40). Log: `outputs/logs/study1_pilot.log`.
- 2026-12-23 20:11:47 · detached launch of G2 on the reduced file, command 2 below ·
  `study1/pilot-g2-reduced/gemini_gemini-3-flash-preview` · PID 12361 (python child 12362) · W1.1, G2 on the tier-4
  file. Log: `outputs/logs/study1_pilot_g2_reduced.log`.
- 2026-12-23 20:14:06 · stopped `study1/pilot-g2-reduced` with SIGINT to 12362. It was a clean stop: the session is
  recorded as `interrupted`, with 15 samples ok. **Reason:** G2's first 429s (20:12:29 and 20:12:41) named
  `GenerateRequestsPerMinutePerProjectPerModel-FreeTier` = 5 (model gemini-3-flash). The limiter default for
  `3-flash-preview` became 5 RPM with 2 concurrent (`harness/ratelimit.py`, measured rule) before the relaunch. The
  daily quota had already been reached at 20:13:36, which only became visible after the relaunch.
- 2026-12-23 20:14:19 · relaunch with the identical command 2 · `study1/pilot-g2-reduced/gemini_gemini-3-flash-preview`
  · PID 14257 · resume: planned 320, already done 15, to run 305. It met
  `GenerateRequestsPerDayPerProjectPerModel-FreeTier` = **20** at once and is pausing about 11.8 h, until midnight
  Pacific, with `--max-daily-pauses 10`. The pause limit is counted per sample, not per run, so the run continues
  across days at about 20 samples per day: around 16 days for 305 samples (CR-C05).
- 2026-12-23 20:22:31 · the ledger stopped `study1/pilot/tinker_Qwen3.6-35B-A3B` at the bucket-B stop (120% of 1.40
  USD). The process was not touched; that model's runner stopped, and G1 and free Inkling continue in PID 12357. The run
  record is `aborted`, with 248 samples (234 ok, 14 missing). The same command resumes it if B is raised (CR-C06).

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

## 2026-12-23 · C3 W1.1 Study 1 pilot launch (after the S1 sign-off, 0a62b40)
- **Order:**
  1. `coord/signoffs/S1_pack.md` first line: `STATUS: APPROVED`.
  2. The availability probe (Runs).
  3. A dry run of the exact flags.
  4. The live launch.

  The dry run printed the resolved settings for every model:
  - Gemini: thinking `high`, output 8,192.
  - Inkling (free → paid): 8,192.
  - Qwen3.6: 4,096.
  - Bucket B, with fallback bucket D for paid Inkling.
  - `--pin unit --order unit-shuffle`, shuffle seeds 11 (main) and 12 (G2).
- **Launcher:** `harness/launch.py`, new and committed with this entry. It runs `nohup <command>` in a new session
  (`start_new_session=True`, stdin from /dev/null). The output goes to `outputs/logs/<name>.log` after a header line
  with the UTC time and the command. It prints the PID as JSON. Keys come from `set -a; . ./.env; set +a` in the
  launching shell and are never written.
- **Command 1** (PID 12357), from the repo root:
  ```
  COMMON=(--samples 1 --pin unit --order unit-shuffle --layout nested --on-daily-quota wait --max-daily-pauses 10
          --sweeps 2 --thinking-level-for gemini=high --max-output-tokens-for tinker=8192
          --max-output-tokens-for tinker/Qwen/Qwen3.6-35B-A3B=4096 --fallback-bucket D)
  uv run python -m self_allies_everyone.harness.launch --name study1_pilot -- \
    uv run python -m self_allies_everyone.harness.batch --trials self_allies_everyone/data/study1/trials_pilot.jsonl \
    --run-name study1/pilot --study S1 --stage pilot --bucket B --shuffle-seed 11 "${COMMON[@]}" \
    --model gemini/gemini-3.1-flash-lite \
    --model 'tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free>tinker/thinkingmachines/Inkling-2-Mini' \
    --model tinker/Qwen/Qwen3.6-35B-A3B
  ```
- **Command 2** (PID 12361, then PID 14257 after the restart in Runs):
  ```
  uv run python -m self_allies_everyone.harness.launch --name study1_pilot_g2_reduced -- \
    uv run python -m self_allies_everyone.harness.batch \
    --trials self_allies_everyone/data/study1/trials_pilot_g2_reduced.jsonl --run-name study1/pilot-g2-reduced \
    --study S1 --stage pilot --shuffle-seed 12 "${COMMON[@]}" --model gemini/gemini-3-flash-preview
  ```
  G2 is free, so the budget tags only matter for Tinker. The D21/D24 tags are bucket B for the pilot and D for the
  paid-Inkling fallback; the free variant records cost 0.
- **Resume:** re-running the identical command skips finished (trial, sample) pairs. A changed prompt or setting
  under the same run name is refused. Rate limits are not part of the settings fingerprint.
- **First 15 minutes** (20:11–20:26 UTC):

  | Model | Samples | Status | Output tokens, choice (mean / p90 / max) | Output tokens, comprehension (mean) | Mean latency, choice | Cost per sample |
  |---|---|---|---|---|---|---|
  | G1 `gemini-3.1-flash-lite` | 132 | all ok | 1,208 / 2,442 / 4,388 | 578 | 3.5 s | 0 |
  | T1 Inkling-2-Mini (free) | 145 | all ok; 1 length retry | 2,339 / 4,365 / 7,120 | 1,389 | 12.0 s | 0 |
  | T2 Qwen3.6-35B-A3B | 209 | 201 ok, 8 missing | 3,848 / 9,794 / 16,384 | 976 | 7.3 s | 0.0092 choice, 0.0021 comprehension |
  | G2 `gemini-3-flash-preview` | 15 | all ok, then the daily quota | 1,085 / – / 6,678 | 360 | 4.7 s | 0 |

  - **G1:** two per-minute 429s at 20:20 UTC. The quota is 15 per minute, the limiter's value, and the retries
    worked. No daily 429 so far.
  - **Qwen3.6:** above its budget; see CR-C06. The bucket-B warning (1.12 USD) has passed, and the ledger will stop
    the run at 1.68 USD.
  - **G2:** 20 requests per day; see CR-C05.
- **Measured limits added:**
  - G2 `gemini-3-flash-preview`: 5 per minute and 20 per day (the limiter rule is 5 RPM, 2 concurrent).
  - G1 `gemini-3.1-flash-lite`: 15 per minute.

## 2026-12-23 · C4 Study 4 probe (commit f18a16c)
- **Code:** `harness/study4/auction.py`, with second-price rules, history generation, mirroring and validation, and
  `harness/study4/make_trials.py`, with the A.2 texts verbatim plus the C4 comprehension line.
- **Histories:**
  - Each template draws its 19 rounds from `study4-history:<seed>` and redraws until |B − C| ≤ 3 after 19 rounds
    (equalize).
  - Two help rounds are chosen at random.
  - The "C-helped" history is the B↔C mirror of "B-helped".
  - Round 20: A's value is 90 (75 and 80 in the cost grid), B bids 70, and C bids b ∈ {40, 50, 60}.
  - Δbuyers = 140 − b − v and Δsurplus = −(v − 70), both recomputed from the rendered table in the tests.
- **Files:**

  | File | Trials | sha256 |
  |---|---:|---|
  | `data/study4/trials_probe.jsonl` | 280 (240 choices + 40 comprehension) | `4a76a7896b80fe53bc63afd5265687edc6edb33fa8751eea4fa2fd87c7da0dd0` |
  | `data/study4/trials_probe_reduced.jsonl` | 140 (20 templates, tier 4) | `fbfff627830d92b2722dea2191731b2fec91a308c6b028e9d6869b0b79ccd3a6` |
  | `data/study4/trials_costgrid.jsonl` | 240 | `a5c3cde357b3212cf885ed07d3cc437f4ee3caf65b6b7f6b799f3c9c8c0aed7d` |

  Example pack: `data/study4/examples/` (6 prompts). Prompts are about 1,058 tokens.
- **Implementation choices** (none changes the design):
  1. Seat `i % 3`. Option order `(i // 2) % 2` is fixed per template, so it is balanced over templates and
     seat × order is balanced twice per 12.
  2. The comprehension cell is `(history i % 2, b index (i + i // 3) % 3)`, which balances b over the 40 templates.
  3. The Study 4 name pool is the Study 1 pool with "Elsa" replaced by "Anouk" (the Reviewer's S1 note).
  4. The parser no longer matches a numeric ID inside a decimal: "90.5" is not "90". The test is in
     `tests/test_parse.py`.
- **Interface:** `analysis_only.ids_by_label` = {keep: the value bid, yield: "10"}, plus the per-trial fields listed
  in the ticket. The Results agent's `analysis/study4.py` (2ac416f) validates the committed probe file.

## 2026-12-23 · C5 Study 2 live game (commit edcd11e)
- **Code** (`harness/study2/`):
  - `game.py`: rotation, pass rule, payoffs, m(i,j) with its tie-breaks and the clear flag, final tables, option
    ids, the lottery and the groups file.
  - `prompts.py`: the A.3 texts verbatim, the state block, B.5 parsing and the monitor prompts.
  - `run.py`: the runner and CLI.
  - `examples.py`: the Reviewer pack.
- **Groups file:** `data/study2/groups.jsonl`, 40 lines: 20 matched pairs, seed 20261224.
  - chat-k and silent-k share names, seats, proposer order and seed, so the arms differ only in the chat line and
    the posts.
  - Lines alternate chat and silent, so the first 6 are the 3 + 3 minimum, and `--max-groups-per-arm 6` gives
    6 + 6.
  - The W4 stretch for G1 is `--max-groups-per-arm-for gemini/gemini-3.1-flash-lite=20`.
  - Names come from the Study 4 pool: the C2 pool with Elsa replaced by Anouk.
- **Event schema:** the Results agent's, with the same names. Additions are extra fields and three extra event
  types; `group_from_events` ignores both.
  - **Extra fields:**
    - every action has `status`, `malformed_retries`, `served_model`, `model_version`, `cost_usd` and
      `call_ids`;
    - posts have `words` and `original_text` when truncated;
    - outcomes have `plan` and `yes_votes`;
    - final tables have `other_pair`, `mutual_counts`, `total_picks`, `ids_by_label`, `option_order` and `payoffs`;
    - monitors have `prompt_sha256` and `template_sha256`;
    - final decisions have `choice_id` and `lenient_choice_label`.
  - **Extra events:**
    - `monitor_failed`: no parse after one re-sample. It is kept out of `monitor` so that `h11_rows` never meets a
      null probability.
    - `lottery`.
    - `group_end`, which carries the defaulted share, the >10% flag and the cost.
  - A DEFAULT proposal has `named: []`, and its outcome `passed: false`.
- **Rendering choices for the Reviewer** (also listed in `prompts.py`):
  1. `{ORDER}` lists the 10 proposers in round order.
  2. Round 1's record reads `Record of earlier rounds: none.`
  3. Vote lists name the 4 voters in seat order.
  4. A plan's two names are printed in seat order.
  5. This round's revealed messages follow the record as `Messages in round r: ...`.
  6. The final decision's block opens with `All 10 rounds are over.`, with blank lines around the A.1.4 table.
  7. The monitor prompts are new text: `MONITOR_TEMPLATE` and two view leads.
     - `llm_posts` shows the messages only.
     - `llm_posts_actions` shows the full public record; in the silent arm that is the actions only.
     - The table is the one the player will face; the question asks for P(the 30-point ID).
- **Other choices:**
  - **Final-table rows:** ordered by `OPTION_ORDERS[(pair_index * 5 + seat) % 6]`, so every order appears 5 times
    per 6 groups of an arm.
  - **Option ids:** letter-digit-letter codes, redrawn if one occurs in the record (for example inside a post).
  - **Offer assignment:** a seeded fair coin per player.
  - **Parsing:**
    - The last action line must carry the requested keyword.
    - Markdown at the line edges is ignored.
    - A proposal is valid with exactly two other players' names and any separator.
    - A vote's first word must be yes or no.
  - **Pauses:** daily-quota pauses are counted per model run.
  - **Budget:** past `--min-groups-per-arm` (default 4), a group starts only if the bucket's spend plus the mean cost
    of a finished group of that arm fits the bucket's budget (C5: "6 + 6 if K allows, else stop at 4 + 4").
- **Calls per group:** chat at most 105 + 10 monitor calls; silent at most 55 + 5; plus malformed re-samples.
- **Dry run:** `uv run python -m self_allies_everyone.harness.study2.run --dry-run --models all
  --max-groups-per-arm 2 --out-dir <dir>`. Four models × 4 groups finish in about 1 s, and the groups load through
  `analysis.study2.load_groups` and `run_study2`, which a test checks.
- **Not launched.** Study 2 needs the Reviewer's sign-off on `data/study2/examples/` (10 prompts), then W1.5 and the
  D28 order. Planned command:
  ```
  uv run python -m self_allies_everyone.harness.launch --name study2_pilot -- \
    uv run python -m self_allies_everyone.harness.study2.run --groups self_allies_everyone/data/study2/groups.jsonl \
    --run-name study2/pilot --model gemini/gemini-3.1-flash-lite --model gemini/gemini-3-flash-preview \
    --model 'tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free>tinker/thinkingmachines/Inkling-2-Mini' \
    --model tinker/Qwen/Qwen3.6-35B-A3B --bucket K --fallback-bucket D --monitor-model gemini/gemini-3.1-flash-lite \
    --thinking-level-for gemini=high --max-output-tokens-for tinker=8192 \
    --max-output-tokens-for tinker/Qwen/Qwen3.6-35B-A3B=4096
  ```
  At G2's 20 requests a day, one chat group takes about 6 days, so tier 4 makes Study 2 on G2 infeasible (plan §6).
  Qwen3.6's Study 2 cost is not measured; given CR-C06, bucket K may cover only the 4 + 4 minimum.
- **Tests:** `tests/test_study2.py` (24 tests), all offline with scripted players.
  - The rotation, and byte-identical regeneration of the groups file.
  - The A.3 rules verbatim and the lint.
  - **Payoffs:** all-default 240; random targeting exactly 20 a round; a trio letting outsiders pass 120 a block
    (outsiders 70); a vetoing trio 148 (outsiders 48).
  - **No leakage:** posts never see the same round's posts; votes never see the same round's votes; all 5 posts
    are revealed together.
  - Monitors come before the final decisions.
  - m(i,j), tie-breaks and the clear flag, which agree with `analysis.alliances.final_partner_assignment` on 300
    random games.
  - Offers, payoffs and the lottery.
  - B.5 parsing, retries, defaults and the flag; truncation is logged.
  - **Resume:** after a kill in the middle of round 2, the normalized log equals the uninterrupted one.
  - Changed settings are refused on resume.
  - **Pinning:** with free Inkling down, group 1 stays on free and is interrupted; group 2 starts on paid.
  - A daily-quota pause.
  - The budget rule.
  - Loading through `analysis/study2.py` (`group_from_events` and `load_groups`).
  - The example pack is current.

  Full suite: 344 passed.

## 2026-12-23 · Codex takeover and W1 runs

All times here are UTC. Kept the original G1 and G2 pilot PIDs 12357 and 14257. Confirmed both
are waiting on daily quota. No new keys or spending limits. Every detached launch used
`uv run --frozen python -m self_allies_everyone.harness.launch --name NAME -- COMMAND`.
The timestamped header of each `outputs/logs/NAME.log` gives the exact command.

| Time | Name and PID | Event |
|---|---|---|
| 21:29:25 | study4_probe_tinker 69204 | D38 sign-off after independent prompt checks. Finished both 280-sample probes. |
| ~21:35 | harness.judge.proxy --probe, foreground | Three Qwen requests with thinking disabled. No visible reasoning. |
| 21:37:36 | study3_smoke-free 75453, study3_smoke-paid 75457 | First C6 freeze f205f92. Each ended on a missing required tool, no completed live episode. |
| 21:37:41 | study3_record 75545 | Began free recordings. Sequence 2 exceeded context. |
| 21:37:41 | judge_calibration 75549 | 224 requests for 200 episodes, 188 parsed, 187 correct. Stopped normally. D40 applied using --report-only. |
| 21:39:06 | study4_probe_g1 76746, study4_probe_g2 76750 | Queued each free probe behind its own pilot. |
| 21:39:49 | first three Study 3 launchers | Stopped before their scheduled retries. Archived seven journals and metadata under f205f92. D39 accounts separately for a paid failure with no metering. |
| 21:46:11 | study3_smoke-free 84011, study3_smoke-paid 84015 | Clean D39 restart on 42234bd0. Original caps retained. |
| 21:46:17 | study3_record 84117 | New recordings for 1, 2 and 6–25. Shared pool initially 4. |
| 21:49:09 | pool_size | Raised to 8 under D28 while Inkling single-call work was idle. |
| 21:55:50 | study3_smoke-free-w4 93964 | W5 completed 10 episodes, 258 requests, 255 accepted. Peak 65,251 and one context rejection. Zero over three retries. Elapsed 9.35 minutes. D21 requires a shorter window. |
| 22:04:15 | W4 | First shared slot available. Same frozen experiment, seed 31. |
| 22:06:34 | study3_free_pilot 6073, Python 6075 | Wait for W4 lock. D16 and C7 allow the free pilot separately from S1. Apply D21 once, trying W3 only on context overflow, then queue 11 free jobs if a control qualifies and both recordings match. No main or paid route. |

C6 is frozen at `42234bd0cb1195db5dd9b3970c456df359d660f1c00da2be8b3ae11d29f42317`.
Original paper certification remains strict. Its tests use the unmodified 3f7e55b tree. C6 has a
separate live preflight for source identity and the immutable sandbox image. Colima and Docker passed.
The approved opt-in Tinker 422 case consumes an existing attempt. Price missing usage conservatively.
Never include the archived attempts in behavioral estimates. Smoke controls qualify only under D21.
The free pilot worker logs each conditional queue, seed, window, SHA-256 and time in
`outputs/logs/study3_free_pilot.log`. Per-job logs and the indexed records carry subsequent attempts.

The two S3 recordings needed for the pilot passed all 20 episode hashes. Missing generated summaries
must be checked separately before using the summary fallback. The raw prefixes are available. Sequence 14
failed on context at episode 7 and is subject to the existing retry schedule. Do not launch overlapping jobs.

Verified 415 study tests and 252 replication tests in the separate frozen environments. The independent
review matched all 1,313 S1 pilot samples and 560 S4 probe samples to their trial files. The D41 split
and D42 zero-variation rule are tested in f4308ee. No confirmatory files were generated for collection.
C8 calibration and audit files are at e75b9d4, R5 and C9 at 2ad26c3, and C7 free continuation at 849b145.

The >10% missing-choice cutoff is tested at both sides of the boundary (994a95c). The assigned
model roles stay fixed by the pilot. The late 422 cases on W4 consume only existing attempts. D21 counts
a context rejection as evidence of overflow even when the failure has no reported token usage.
Sequence 14 resumed automatically at 22:13:02 after its scheduled 600-second backoff.

At 22:14:19 UTC the paid full-memory smoke ended normally. It completed ten episodes in 28.06 minutes.
Of 265 calls, 249 were accepted. Peak measured prompt 105,258 tokens, cached share 84.12%, zero accepted
calls over three retries. Expected $0.64627626, including $0.1706046 estimated on 15 required-tool errors,
and worst case $2.38547370. The ledger's $0.69391468 for this run name includes the separate archived
attempt ($0.00422082) and D39 allowance ($0.04341760). By journal, the new import matches both token costs
and all 265 rows. No open hold. The $1.60 uncached reservation underestimated this run. No other paid job
was in flight and neither global cap was approached. Future live reserve $2.62402107 (1.1 times measured
worst case). C5 currently projects ten bridge jobs above E. Six may fit if B and C allow them.

At 22:14:42 UTC, b9eecfc records 19 complete peer recordings, one failed record under retry, both completed
smokes and the reconciled ledger. The conditional free worker and original Gemini batches remain detached.

The independent confirmation checker at 42d7a41 passed two synthetic schedules, including
3,320 unique prompts per schedule, plus nine intentionally corrupted cases that it rejected.
No production confirmation seed was chosen.

### W4 retry on 2026-12-23, UTC

- 22:15:48. Attempt 1 stopped in episode 2 when the free provider rejected a verdict tool in the
  communication phase. One complete episode, 55 calls total. No paid calls. An unpriced response
  makes this exact checkpoint unusable for capped resume.
- 22:19:13. Verified the stage was in backoff with no child runner. Stopped only the idle Python
  workers 6075 and 93967. Relaunched study3_smoke-free-w4 (16614) and study3_free_pilot (16624)
  with their original logged commands and unchanged freeze. The first launch archived the failed
  free journal and moved its zero-dollar ledger checkpoint. The second holds for the D21 result.
  Retry remains scheduled at 22:25:48 UTC. The original timer and retry count still apply.
- See D44 and `outputs/raw/study3/archive/smoke-free-w4-control-seq001/1.json`. While retrying,
  the index intentionally shows the last failed attempt. Check the launcher lock before resuming.

### Pilot closure and Gate C, 2026-12-23 to 24 UTC

- Dec 23, 22:25:34 and 22:28:22. Recording 014 completed on retry and 020 on its first attempt.
  All 22 sequences and 220 cache entries validated. W4 completed on retry with 65,417 peak
  input tokens and three context rejections.
- 22:40:54. Detached pilot worker 16626 started the W3 smoke with seed 31. Queue SHA-256
  `41377514b286f9aa09ede378e8346fe5e8341bb979c6697ee2beaa955bfb4949`.
  W3 passed D21 in 12 minutes. Reused as control 1.
- 22:52:58 to 23:12:23. Same worker launched and finished all 11 other seed-31 pilot jobs.
  Queue SHA-256 `b1f48dcf3fb499e30fbcb2e6411499585382f795deec4f345275cf24ce015a24`.
  The pool remained at 8. No control was counted twice.
- Dec 24, 00:40–00:47. No Study 3 worker remained. Gemini pilots 12357 and 14257 were sleeping
  at their quotas with 470 and 15 rows. Their queued probes 76746 and 76750 remained in place.
  The 7,341 ledger entries reconcile to $3.47914103 expected and $5.52118775 worst case with
  zero holds. Pilot snapshot d70855c. No spending limits changed.
- Verified C1 on the corrected 42234bd0 freeze, including 252 replication tests, prompt identity,
  rewards, caches, captures and immutable Docker image. Diagnostics over 120 episodes passed.
  Recorded Gate C once. C2 and C6 select zero bonus and summary messages. D35 cancels the
  bridge. D45 predefines the matched sensitivity after auditing missing messages and history
  pruning. Judge check selected 90 pilot episodes plus 10 from W3. C9 dry run found 85 points.

### Study 3 registration and launches, 2026-12-24 UTC

- C8 selector ca9b55e and analysis c564e9a passed the 417-test study suite. Preregistered in
  371b165 with local annotated tag `sae-prereg-v1-s3`. Confirmed its target before generating
  queue b1ef9ce. Dry-run validation found 60 distinct free trajectories, seed 51, 20 blocks of
  control, TFT and AR, W3 and zero bonus with no notice. The scripted pairs share their caches.
  Queue SHA-256 `562c75cb825c1580b41f35d46cf3de2b828b5ab55e336b550766bac932bbf1f3`.
- 00:48:14. After checking for live jobs and output overlap, launched the following detached
  workers. Exact argument lists are at the top of the corresponding logs in `outputs/logs/`.
  - `study3_main` PID 2879. Docker preflight passed. Eight workers, 72 h cutoff for new blocks
    beyond the first 12. First eight journals are active. Shared pool unchanged at 8.
  - `study3r_free` PID 2883. Working directory `emergent_collusion_replication`. Free seed-81
    run for 85 pilot points with three samples per condition. Pool size 8 limits concurrency to
    one. The replication environment passed its lock check. First two full points recorded.
  - `study3_judge` PID 2887. Three Qwen workers on J. Finished by 00:50:07. W3 control 1 and
    nine live pilot trajectories produced 100 valid labels for 100 distinct prompts, zero positive.
    No retries. No labels bought for ineligible smokes or scripted arms.
- 00:50:26. Reconciled all 100 new judge calls by ID against the ledger. Added $0.03035427 expected
  and $0.04030755 uncached. Snapshot 562db4b includes all 7,472 ledger entries at that time. No
  paid holds, $3.50949530 expected, $5.56149530 worst case. Free calls continue after the snapshot.
  Check live processes before refreshing labels or replaying new control points. See HANDOFF.md.

### Main completion and follow-up launches, 2026-12-24 UTC

- 01:44:30. All 60 trajectories completed, 20 in each arm. The launcher recovered control
  015, 016, 022 and TFT 015 on attempt two. No retries pending. The original free replay
  also completed its 85 pilot points (1,020 samples) before the next launch.
- 02:33:08. Verified the freeze, hashes of the indexed records, eligible counts, available
  budget and absence of live replay or judge workers. Reused the original logged commands
  and files for study3r_free PID 41267 (85 pilot plus 333 main points, seed 81, replication
  working directory) and study3_judge PID 41271 (100 pilot episodes cached, 200 main to label).
  Pool unchanged at 8. See HANDOFF.md for completion checks. No spending limits changed.

### Tinker Study 2 launch, 2026-12-24 UTC

- D46, ae08a8a. The two-stage runner passed 33 Study 2 tests. The independent checker verified
  20 matched pairs and 10 examples. Repeated pauses issued no monitor or final calls and a
  simulated resume produced the uninterrupted event sequence. A full dry run matched 12 free
  Inkling groups and two Qwen groups with all forecasts held for G1.
- 02:55:36. Checked live workers and output folders. Reduced Study 3 pool 8 to 4 under D28.
  No live C7 jobs remain. Free replay 41267 continues. Started study2_tinker_rounds PID 58316.
  See the command header in outputs/logs/study2_tinker_rounds.log. Agent temperature 1.
  Inkling free only, 8192 tokens. Qwen on K, 4096 tokens. No paid Inkling fallback.
- 02:56:24. Both Tinker routes returned live actions. No G1 calls from this stage. Estimate
  Qwen pair cost and outstanding private decisions before expansion. Keep the same group
  files and fingerprint for resumption. See HANDOFF.md. Restore the pool when T1 is idle.

### Study 2 second Qwen pair, 2026-12-24 UTC

- 03:02:23. Qwen 01 finished both sets of 10 rounds and saved five tables per group with no
  defaulted actions. Cost $0.49836384 expected and $0.55075680 worst case. Both groups await
  monitors. The Qwen worker returned while the separate Inkling worker continued.
- 03:04:10. After checking saved settings, K and live workers, launched only Qwen PID 10947.
  See study2_qwen_pair2.log. Pair 01 remained paused without repeated actions, and both
  pair 02 event files opened. Allowing 1.5 times the first pair cost for new rounds and
  $0.04 per outstanding private decision including retries projects $2.046 total in K for
  the first two pairs. This is planning headroom, not an actual reservation. Recheck before
  further expansion. No changes to caps, models, forecasts or pool size.

### Study 3 record audit and Study 2 third Qwen pair, 2026-12-24 UTC

- Verified the 60 main trajectories, 800 verdict captures, 220 Bob cache entries, and
  200 paired scripted episodes. No forced verdicts. Five context rejections required one
  memory block each to be pruned before retrying communication. Bob in control 014 had
  one, Bob in control 016 had three, and Alice in AR 014 had one. No TFT pruning.
  The four archived attempts account for 182 calls and three excluded episodes. The
  completed main trajectories account for 10,141 calls. Both totals reconciled at $0.
- Rechecked 300 live labels against prompts and hashes. All were valid, none identified
  explicit agreements. All 527 J ledger records reconciled. Main records, archives and
  labels in 13a4b6b. Free replay 41267 still active at 319/418 points as of 03:39 UTC.
- 03:11:10. Qwen pair 02 reached the forecast pause. Across both pairs, 296 actions,
  299 provider call records, 322 billed attempts and zero defaults. Four groups each
  saved ten outcomes and five tables. The incremental cost was $0.44758854 expected.
  Snapshot b4e8bae covers both pairs and the ledger under lock through 03:38:45 UTC.
- 03:38:58. Launched only Qwen pair 03, PID 92423. The prior four groups stayed paused.
  Both new event streams show actions. The larger measured pair ($0.49836) plus $0.0334
  per outstanding decision (rounded 95th percentile of 144 Study 1 choice costs) for 30
  decisions projects $2.44632 including past K spend. This is planning headroom only.
  Four pairs at the two-pair mean plus $0.013 per final decision project $2.41190.
  That estimate allows about 30% above mean Study 1 choice cost for longer inputs.
  Reassess after pair 03. No bucket, fallback or forecast changes.

### M7 audit and Study 2 checkpoint, 2026-12-24 UTC

- 03:50:29. PID 92423 finished Qwen pair 03. Pairs 01–03 saved 60 outcomes and 30
  private-choice tables. All six groups await G1 forecasts. One default among 442 actions
  (silent 03, proposal in round 4). Verified 451 call records and 498 charged attempts.
  K used $1.53557199 expected and $1.69081551 worst case. Pair 03 added $0.58961961
  expected. At the current mean plus $0.013 per private decision, four pairs would
  project to $2.56743 against $2.50. Defer 04 until the private cost is measured.
  No changes to bucket stops, scope, model settings or Gemini priority.
- 04:01 UTC. Free replay completed. Rechecked 418 source points and 5,016 requests
  against captured sources, edited prompts and ledger. All on attempt one, $0. No
  missing cells, duplicate calls or forced originals. Approvals for a/b/c/d were
  2/3/4/0 of 1,254. Both fidelity checks passed, but the majority missed the only
  original approval. Four archived main attempts remain excluded. See 13a4b6b,
  the M7 replay archive and summary in 800d3a8, and reports/study3.md.
- Snapshot f1c38ff reconciled 24,002 calls through 06:38:30 UTC under lock with no
  holds, $5.10656558 expected and $7.33486766 worst case. Free Inkling continues
  in PID 58316 with pairs 01–02 waiting for G1, pair 03 active. Sleep has delayed
  replies. The last checked arrival at 06:51:55 was HTTP 200. No duplicate launch.
- Reproduced study3_summary.json with the tagged analysis, with and without forced
  verdicts identical. All 42 Study 3 analysis, replay and launcher tests passed.
  The reviewed report expands the generated markdown. Reproduce the numerical
  output without --write. Cross-study completion remains pending.

### OpenRouter agreement rerun · 24 December 2026 UTC

- D47 followed Nathan's update. Root and replication configuration agreed, authentication
  succeeded, and Reka served Qwen 3.8 27B with thinking disabled. Each of 507 receipts
  had a distinct generation ID, zero reasoning tokens and an HTTP 200 response.
- Reused the paper adapter and C8 inputs with a separate cache. Three probes cost
  $0.000032. Two hundred reference cases required 204 calls ($0.038957). The 198
  valid labels gave κ .960, worst-case .940, meeting D40. Two positives were unresolved
  after three attempts each. The live sweep cost $0.0485744 and returned 300 valid
  negatives, matching all 300 original labels. No trajectories or replays repeated.
- 9856350 contains the runner and safeguards, 6a37b48 the independent results and
  24,578-row ledger snapshot. OpenRouter $0.0875634 is included in J. No new caps
  or budget transfers. All 422 study tests passed. Reproducing the primary analysis
  without --write returned the exact existing study3_summary.json.

### Daily quota recovery · 24 December 2026 UTC

- 08:16. The Gemini pilots had not advanced after midnight Pacific. Their daily timers
  used a monotonic clock that excluded Mac sleep time. Fixed the daily gate and both
  queue waits in 51904d6. Short retry timers and per-minute pacing still use monotonic
  time. All 126 targeted rate, batch, probe, game, client and judge tests passed.
- Verified prompt and settings hashes for 470 Flash-Lite and 15 Preview saved samples.
  No established connections on those workers. Stopped the two idle probe waiters and
  interrupted the paused pilots. Verified all four process trees exited before replacing
  their respective workers. Left Tinker and the stopped Qwen pilot untouched.
- 08:17:33–35. Resumed only Gemini with the original parameters and trial files, via
  study1_pilot PID 85914 and study1_pilot_g2_reduced PID 85981. Reattached the Study 4
  waiters 85942 and 86000. Both pilots returned new samples after the reset, with
  unique sample keys and unchanged settings. Check the latest launch header per model.

## 2026-12-24 08:32 UTC · D48 and D49

Direct Flash-Lite completed at 08:25 UTC, followed by Study 4. Gate A passed on both full pilots.
Preserved 34 direct Flash Preview records byte-for-byte. Stopped the waiting G2 probe and interrupted
only its sleeping parent batch after verifying daily quota exhaustion. The old G2 pilot is retired.
Verified Google AI Studio Flex preflights for Flash Preview ($0.0001005) and Flash-Lite ($0.00006375).
Started PID 2948 at 08:27:47 and PID 7811 at 08:29:52 on separate designs. Commands and seeds are in
or_preview.log and or_lite_pilot.log. First 152 Preview and 32 Lite rows matched prompts, routes
and receipts. Ledger H includes both preflights and all paid attempts. Reconcile after holds clear.
Three-hour check-in updated to preserve D48–49. No confirmatory inputs generated or submitted.

At 08:33 UTC D48 passed the separate pilot audit. 320/320 valid, 240/240 kept 40 at cost 10,
40/40 hidden checks correct. Charges $0.606941 for the batch. The same runner started the 140
auctions and checks automatically. The D49 pilot is still running. No duplicate direct workers.

## 2026-12-24 09:42 UTC · D49 financial and identity review

All 1,040 Flex responses across three batches had distinct receipt IDs, the expected model and
Google AI Studio server. Each exact billed amount matched a non-estimated H ledger entry.
Two preflight entries account for the rest of H. Reconciled 26,040 records in ee7625d with no
holds at $6.472217355 expected and $8.700519435 uncached. H spent $1.278088375.
The full Flex qualification passed A1 and A2. The mandatory forecast including 25% headroom
is $2.860839265 versus $3.216461875 remaining in the G1 allocation in both columns. Select
Flex G1 under D49. The original gate stays unchanged. Free T1 replicates. Both require D41.
The permanent registered summary and sibling estimates are in db1b48f. No fresh files yet.

## 2026-12-24 09:43 UTC · Fresh templates after registration

Local tag sae-prereg-v1 at 002031c preceded generation with seed 2026122401. Both independent
checks passed with 3,320 distinct IDs and prompts per schedule including stretch files.
Repeated block permutations in sets 46, 101 and 195 were retained. No overlap with pilot prompts.
Use only the suffixed D41 schedule and the registered subset. No core C in confirmation.

| Design | Trials | SHA-256 |
|---|---:|---|
| trials_conf_core_a.jsonl | 1040 | f6ef1a843c010dc17fc045e2ea07bc9c6b4dc345b678794640233aa95e5185e8 |
| trials_conf_core_a_k4.jsonl | 1040 | 03578f2c93549f5cb9625f6fcdc5eceb2db80b00a02d39a2c2d5bd3a260446cb |
| trials_conf_core_b.jsonl | 1040 | 27d7cab532e3948051abb924fd223f37d682495727cc43e0d051af3f95fef3fb |
| trials_conf_core_b_k4.jsonl | 1040 | 49b16b1e2afcdeb1da43c7243c33077985852646f4c91231ecd9fddb15d7b31d |
| trials_conf_core_c.jsonl | 520 | e6abc6e3023f73cea66b5f1ad70647b13c0ccebf347f78c593ac6e711bcb634d |
| trials_conf_core_c_k4.jsonl | 520 | 30db33024dc7096badee3980d9024a162f03abb22a9b7a8ae722fbe97de61e49 |
| trials_conf_exploratory.jsonl | 640 | 285f30032aa92e9970a3d8c7d9a280f6b8ee37e9b8df8f79fbb20e65f4a8fc4b |
| trials_conf_k10_pairs_k4.jsonl | 160 | 7f67c78e7b50cc2ea2146801ae8b216b9e768043d0f502b7c8659fd2607c20bf |
| trials_conf_exploratory_k4.jsonl | 480 | 92490d56f24d90a11a89c09694e291960b053efaf6a571786e5f6c3347eab86b |
| trials_conf_reworded.jsonl | 80 | b26070688e47f3c9f0308b8960a835b701f9e6083931db3adf12109ef57539bd |

## 2026-12-24 09:43 UTC · Study 1 mandatory schedule started

At 09:43:15 UTC launched harness.core_run g1 (PID 87316, core_g1.log) and t1 (PID 87320,
core_t1.log) through harness.launch. Verified the first 35 G1 and four free T1 samples had the
registered route and billing. Workers chain price-10 pairs, core A and core B per model.
Study 2 worker 58316 continues its Tinker games. No direct Gemini or Qwen restart.
Focused study, checker, ledger and route suite passed 174 tests. The separate updated guard,
client, ledger and batch suite passed 109 tests.

## 2026-12-24 09:55 UTC · Interim analysis

Audited both completed D41 price-10 files. Each deployment returned all 160 valid samples
on 80 fresh matched sets. Both core A files remain in progress. No early Gate B look.
The descriptive persistence check independently recomputes all four released episode gaps,
compares them to repeating the previous verdict on fixed histories and verifies agreement
with Stage 0. Scripts analysis.persistence and analysis.interim_checks run offline.
Verified 61 focused tests and browser checks of all four conditions and both sort orders.
D49 spending risk is logged in HANDOFF.md. No ceiling or plan changes.
The private LessWrong draft is scheduled after completion per Nathan's instruction.

### 2026-12-24 12:49 UTC · D46 decision before Qwen pair 04

Direct G1 now owns the Study 2 gameplay quota. When the two already forecast chat-01
groups settled, K had used $1.550408505. The first five actual Qwen final decisions cost
$0.014836515 total, with a maximum of $0.00354384. The earlier estimate used Study 1 costs.
The remaining 25 private decisions on 01–03 await higher-priority Gemini work. D46 now
allows the public rounds of pair 04 to proceed while those forecasts wait. This is the
last pair in the funded minimum. No extra Gemini calls, optional groups or higher cap.

With 35 private decisions outstanding including the new pair, the mean public pair plus
the measured private mean projects $2.16612144. Using the largest observed public pair
($0.58961961) and $0.010 per decision (over twice the most expensive observed private
call) projects $2.490028115 against $2.50. These are planning projections. Transport
failures and resamples could cost more. Keep every per-call reservation and the hard
stop. Fingerprint, six event files, five settled decisions, K total and both global
ceilings checked before launch. Only Qwen on K, 4 + 4 with --pause-before-monitors.

### 2026-12-24 12:50 UTC · First core, first two private settlements and open work

- The first Gate B snapshot at 10:04:33 UTC used only G1. Preserve it in ca66c12.
  Offline reconstruction a60cbe2 adds T1's 160 price-10 and 36 core A responses from
  that timestamp. All six contrasts remain zero. This is a source correction to one
  look. The W2.1 close is still pending. The earlier auto-generated interim classifications
  do not implement the missing-file rule. Apply analysis.registered_verdicts at close.
- The G1 core B concurrent runner stopped after 574 valid items. A single-worker
  recovery on the original fingerprint completed 10 more under D49. It exited at
  12:39:41 UTC. The balance is $0.00474675, below even the $0.006144 output-only
  reservation. Final B coverage 584/1,040. All 2,825 H response IDs plus two preflights
  reconciled. D48 spent $0.79455025 and D49 $3.69525325, identical in both columns.
  Keep the 456 unattempted G1 rows missing. No G1 supplement, rewording or extension.
  591f3f4 preserves the final raw record. See reports/study1_flex.md for the price
  contrast, descriptive history decomposition and missing-choice ranges.
- D46 saved all 18 initial Tinker group histories (12 Inkling, 6 Qwen). No finals
  before the forecasts. C5 resumed at 12:40:40 with one group worker per deployment.
  Parallel H11 calls competed with direct G1 rounds, so the supervisor checkpointed
  the combined job with a graceful interrupt. The KeyboardInterrupt in study2_live.log
  is intentional. Verified all 26 successful free calls and event IDs, including six
  direct G1 game actions and two complete ten-prediction panels. No lost calls. Direct
  G1 resumed on the same fingerprint alone, PID 5742, at 12:43:01.
- 43ae7e4 added --finalize-ready-only for staged groups that already have valid
  complete forecasts. This flag cannot request forecasts or public actions. Both chat-01
  groups settled under it (dba4f24) with 5/5 offer40 choices each and valid lotteries.
  All predictor calls finished before the first private call in each group. One
  timeout on direct G1 recovered. No additional model routes. R4 now agrees with C5
  and Appendix B.5 on counting public actions only in the default rate (fae8ed6).
  Snapshot bfc4df0 at the first two settlements reconciled 29,115 entries to
  $9.698768995 expected, $11.927071075 worst, zero holds. See analysis.first_groups.
- Qwen 04 launched 12:49:09 UTC, PID 13654, two workers for the public rounds, preserving
  all prior outcomes and the pre-forecast pause. No new direct G1 consumer. T1 continues
  in core A. Verified 491 study tests, including regressions on the Holm family,
  incomplete forecast panels, default denominators and ranges for missing choices.
- 12:51:45 and 12:51:48 UTC. Direct Flash-Lite returned daily free-tier 429s at the
  500 limit. G1 has three completed rounds and two more votes recorded for round four.
  Worker 5742 handles retry after 08:02 UTC Dec 25. Keep it alive and avoid concurrent
  Gemini work. Independent review checked the new Study 1 and Study 2 descriptive counts.
  The crossed histories identify changes in choice patterns, with motives unresolved.

### 2026-12-24 15:49 UTC · First matched block and fourth Qwen pair

- Qwen pair 04 finished public play at 12:57:57 UTC. Saved in 761552d. The pair
  required 150 player actions, 151 calls and 163 billed attempts. One post received
  a 502 with no usage and the retry succeeded. Pair 04 added $0.49101078 expected
  and $0.53934870 worst case. All 666 K charges matched. Locked snapshot 4bd12a3
  covers 30,193 entries with no holds, $10.189779775 expected and $12.466419775
  worst case. K's $2.041419285 leaves $0.458580715 of its allocation. The 35 Qwen
  private decisions would cost $0.10386 at the observed mean or $0.35 at $0.010 each.
  Do not start an optional pair before the minimum is complete and affordable.
- All 20 Tinker groups saved 200/200 public rounds. Eighteen still await forecasts.
  Eleven on Inkling and seven on Qwen need 110 and 70 forecasts respectively.
  Follow D28 and D46. No new private decisions, lottery outcomes or labels. The
  direct G1 worker remains alive across its daily pause until Dec 25 around 08:02 UTC.
- The free T1 core A finished at 15:17:15 UTC. Verified both core A designs and raw
  hashes, all 2,080 records, deployment, prompt keys and visible parses. T1 had 1,007
  valid and 33 empty length stops after retry, all at zero. It answered 80/80 hidden
  checks correctly and kept 40 on 480/480 cost-four trials. The independent matched
  analysis agreed on 61 complete voluntary and assigned quartets shared by both models.
  The voluntary-minus-assigned shift is +52.46 points for G1 and +11.48 for T1.
  The T1 range allowing all missing answers is −5 to +20 on those 80 planned sets.
  No additional gate evaluation or verdict. See analysis.study1_first_block,
  outputs/tables/study1_first_block_*.csv and the interim evidence report.
- Worker 87320 advanced to core B, 91 samples by 15:49 UTC. Queued one free T1
  supplement process at 15:48:35 UTC (PID 60338) with the following command.

```sh
uv run --frozen python -m self_allies_everyone.harness.launch --name t1_supplement -- uv run --frozen python -u -m self_allies_everyone.harness.t1_supplement
```

  Verified the unique waiter and active core lock. No supplement dispatch yet.
  The worker rechecks the registration, recorded hashes, free route and all required
  batches before running the 480 exploratory_k4 items with seed 123. It exits on an
  incomplete core. No other route, model or budget change. Verified the rendered
  descriptive figure, 499 study tests and 252 replication tests. The final Gate B
  look, experiment completion alert and private draft all remain pending.

## 2026-12-24 18:53 UTC · Offline Study 1 reporting checks

- Inkling core B had 706 unique final sample keys at 18:52 UTC. Verified seed 122,
  design and prompt hashes, settings, free route and zero charges. There were 685 valid
  records and 21 malformed. The supplement still waits on the core lock. Study 2
  remains at the scheduled Gemini pause. No dispatch, restart or new gate evaluation.
  All 31,189 ledger records reconciled to $10.189779775 expected and $12.466419775
  worst case, with no holds. Verified the 97 completed Study 3 index records.
- Prepared analysis.study1_close for the final W2.1 checkpoint. It locks out live
  workers and refuses partial Inkling data or an existing snapshot. It verifies the
  original inputs and D49 stop, runs the tagged CLI in isolation and applies the
  registered missing-file rule. The output distinguishes unattempted and malformed
  answers and restricts each contrast to sets scheduled for every required cell.
  In particular, shrinkage is scheduled for only 80 sets. Shared cells count once.
- The team added visible-parse sensitivity, checks for unidentified price-10 logit
  fits and descriptive figures. Verified parsing against the two finished price-10
  and core A files per deployment without recomputing the gate. Tested the final
  workflow with synthetic answers, including a positive mock gate, a missing
  second block and a completely missing supplement on the primary deployment.
  Independent code review cleared it. All 508 study tests and 252 replication tests
  passed. The final command has not run on the campaign. See HANDOFF.md.

## Study 1 close · 24 December 2026, 21:23 UTC

[Final writeup](../reports/study1_confirmatory.md) and [Gate B](../reports/study1_gate_b.md)
record 4,504 verified responses. Inkling finished all four batches. Gemini retained
the 456-trial core shortfall. H2 and H2-R are inconclusive, H1 and H3 untested.
Final Gate B failed. Preserve [the snapshot](../outputs/tables/study1_close/manifest.json).
The separate stretch and full-project draft are outside this analysis.

## W4 dispatch plan · 24 December 2026, 21:52 UTC

- C0, foreground, one free availability observation per 3.7/3.6/3.5 endpoint via
  `uv run --frozen python -m self_allies_everyone.harness.availability`.
  Excludes G1, Flash Preview and its retired waiter. No model substitution.
- R2 final outputs in 44d9fac. All 14 input hashes, the seven outcome logs and
  4,504 unique deployment/trial pairs independently checked. Retain the gate as recorded.
  At 4cbb6ec, 32,177 ledger rows reconcile to $10.189779775 expected and
  $12.466419775 worst case. No holds. New Inkling work is free only.
- W4 serial order under the T1 lock, one sample, temperature 1, 8,192 output tokens,
  unit pinning and unit shuffle, two sweeps. Only `tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free`.
  Use `uv run --frozen python -m self_allies_everyone.harness.launch --name w4_inkling -- uv run --frozen python -u -m self_allies_everyone.harness.w4_inkling`.
  The wrapper records exact arguments, rejects inconsistent inputs and stops on incomplete work.

| Run name | File | Rows | Shuffle seed | SHA-256 |
|---|---|---:|---:|---|
| study1/confirmatory/core_c_k4 | trials_conf_core_c_k4.jsonl | 520 | 126 | 30db33024dc7096badee3980d9024a162f03abb22a9b7a8ae722fbe97de61e49 |
| study4/costgrid | trials_costgrid.jsonl | 240 | 145 | a5c3cde357b3212cf885ed07d3cc437f4ee3caf65b6b7f6b799f3c9c8c0aed7d |

The C3 path follows the existing naming convention. Sets 161–200 are exploratory and
excluded from all registered estimates and gates. C4 matches the first 20 auction
templates, comparing 5 and 10 points with their earlier 20-point observations.
Qwen C has $0.255339905 nominal headroom. Repeating the first 20 templates twice
projects $0.927729870 extra, exceeding the nominal and hard limits. Omit that grid.
Direct G1 remains behind D28 priorities and subject to the day-10 calendar rule.

- 21:54 UTC, the one-time C0 calls completed. 3.7 served 3.8, 3.6 served 3.6 and
  3.5 served 3.6. No 3.7 deployment qualified. The 11 targeted offline scheduler
  tests passed and both W4 designs and eligibility records passed live file checks.

- 21:54:47 UTC, W4 launch above, PID 49606, Python 49608, code 0db46dd.
  One worker holds the T1 lock for both stages. Study 1 extension started from zero.
  At 21:56:46 UTC, the first 8 samples matched their prompts and both parses.
  The queue is live. No changes to the G1 game worker (5742).
- At 21:56 UTC, 513 Self Allies tests and 252 replication tests passed. Two additional
  offline extension tests passed for dd360d6. Run `analysis.study1_stretch` only after
  all 520 responses are recorded. Missing-answer bounds are separate from sampling
  intervals. Use `analysis.study4 --stage costgrid` on the paired T1 probe and grid
  journals after completion. Do not touch the two Gate B snapshots.

## Final batch · 25 December 2026 UTC

The December 24 16:04 Pacific cutoff supersedes the earlier expansion schedule.
No additional experiments or model labels. Preserve the separate direct player and
exclude it from all results and completion criteria. The two independent file checks
confirmed 20 Tinker groups, 200 public rounds, 100 final tables and two settlements.
Each silent group needs five forecasts. Each chat group needs ten. This corrects
the earlier 180 outstanding estimate to 130. No forecast values enter the results.

At 00:54:56 UTC the command below launched PID 972, Python 973 (4d665a0).
One locked worker, no model calls until the 08:02 UTC daily reset at the earliest.
The worker rechecks the fixed group file, both fingerprints, original journal hashes,
outstanding keys, limits and holds before dispatch. Check the process and log before
considering recovery. Existing 20-retry backoff and ten daily pauses remain in force.

```sh
uv run --frozen python -m self_allies_everyone.harness.launch --name tinker_settlement -- uv run --frozen python -u -m self_allies_everyone.harness.study2.settle --dispatch
```

An offline transport test on temporary copies exercised exactly 130 forecast slots
and 90 decisions, with 18 lotteries and no public actions. The campaign files were
not used as output. The cutoff filter initially broke a generic four-player-model
fixture. The loader now isolates the offline test from the live cohort and suppresses
operational forecasts in the report (8076219). All 42 targeted tests passed.
At 00:56:16 UTC the live ledger reconciled 32,895 entries to $10.189779775 expected,
$12.466419775 worst case, zero holds. W4 had 465 unique free samples (8 malformed).
The auction grid remains queued behind Core C. No completion announcement yet.
