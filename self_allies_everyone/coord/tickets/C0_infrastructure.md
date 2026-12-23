# C0 — API infrastructure: clients, ledger, quota discovery, batch runner, option parser

**Status:** DRAFT v0 (in progress; the orchestrator assigned it before this plan). This file lists the acceptance
criteria the Supervisor needs.
**Owner:** Coder · **Serves:** every single-call study (S1, S2, S4), C8, C9 · **Blocks:** C3, C4, C5, C8, C9

## Goal
One tested call layer for free-tier Gemini and Tinker that never loses work, never overspends, and tells us the free
quotas.

## Spec
1. **Providers.**
   - Gemini direct (`generativelanguage.googleapis.com`, `GEMINI_API_KEY`).
   - Tinker OpenAI-compatible chat endpoint (`TINKER_API_KEY`; output limit in `max_completion_tokens`; answer read
     from `content`; `reasoning_content` stored separately).
   - Model ids as in plan §3.1.
2. **Retries.**
   - 429, 503 and 5xx: exponential backoff with jitter, honouring `RetryInfo` and `Retry-After`.
   - A daily-quota 429 pauses that model's queue until the reset (midnight Pacific) instead of burning retries.
   - Concurrency is capped per model (configurable).
3. **Quota discovery.** Every 429 appends its `QuotaFailure` violations (quota id, metric, value, dimensions) to
   `outputs/raw/quota_events.jsonl`. A helper prints the discovered limits per model.
4. **Tinker ledger** (`outputs/spend_ledger.json`).
   - Persistent, atomic writes, file lock.
   - One entry per paid call: time, model, variant, input, cached and output tokens, rate card, cost, bucket tag
     (A–K per plan §7), study, trial or trajectory id.
   - Refuse a paid call when spent + projected cost (input at the uncached rate + `max_completion_tokens` at the
     output rate) > 25.00.
   - Warn at 80% of a bucket; stop the bucket at 120%.
   - A `reconcile` entry point imports Study 3 `llm_usage.jsonl` files (C7) so all Tinker spend is in one place.
5. **Free → paid Inkling fallback.** Only at unit boundaries (a matched set, group or trajectory), never mid-unit.
   The variant is logged per call.
6. **Multi-sample test.** For each roster model, test `candidate_count` (Gemini) or `n` (Tinker) with 3 samples.
   Record in `coord/coder_log.md` whether it is supported and whether the samples differ. When supported, the runner
   sends one request per prompt; each sample gets its own row (`sample_idx`, shared `request_id`).
7. **Call log** (`calls.jsonl`, one row per sample):
   - when and where: timestamp, provider, endpoint host;
   - which model: requested model, returned model or version (Gemini `modelVersion`);
   - settings: temperature, output limit, reasoning setting;
   - what was asked: prompt SHA-256, study, stage, trial id, history or template id, sample index;
   - what came back: raw content, reasoning (separate field), finish reason, token usage;
   - how it went: latency, retries, error class, cost (Tinker).
8. **Checkpoint and resume.** Append-only JSONL with fsync. A rerun skips completed `(model, trial_id, sample_idx)`
   keys. Safe to kill at any point.
9. **Option parser.** Extracts one option id from the content. It accepts surrounding whitespace, quotes or
   backticks, a trailing period, and the forms "Option X" and "ID: X". It rejects zero ids or two different ids as
   malformed. The runner makes one retry (a fresh sample of the same prompt) and then records the sample as missing.
   A numeric parser handles the comprehension Q3 answer.
10. **Availability probe.** One minimal call each to `gemini-3.7-flash`, `gemini-3.6-flash` and `gemini-3.5-flash`,
    schedulable (about every 2 h), logged to `outputs/raw/availability.jsonl`.
11. **Context-limit probe.** Find the maximum accepted prompt for paid Inkling and Qwen3.6 on Tinker (filler prompt,
    binary search, ≤ 0.05 USD, bucket A). Record it in `coder_log.md`.
12. **Secrets.** Never print keys. Tests run offline against a fake transport.

## Acceptance tests
- Fake-transport tests:
  - a 429 with `RetryInfo` waits for the stated delay;
  - a daily-quota 429 pauses the queue;
  - a 503 retries with backoff;
  - the ledger refuses the call that would pass the cap and warns or stops by bucket;
  - resume skips completed keys after a simulated crash;
  - every parser case (valid, decorated, empty, two ids, unknown id).
- Live smoke: 5 calls per roster model (Tinker total ≤ 0.05 USD), with ledger entries matching usage × rates.
- `coder_log.md` records the multi-sample support table, the context limits and any quota values seen.

## Outputs
`self_allies_everyone/harness/` (client, ledger, runner, parser), `self_allies_everyone/tests/`,
`outputs/spend_ledger.json`, `outputs/raw/quota_events.jsonl`, `outputs/raw/availability.jsonl`, `coord/coder_log.md`.
Commit at M1 with explicit paths. End the message with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
