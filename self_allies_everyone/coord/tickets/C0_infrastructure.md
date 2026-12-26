# C0 — Call infrastructure (clients, ledger, quotas, batch runner, parser)

**Status:** v1, 2026-12-23. **Done.** The wrap-up items below were committed in `ddfcbb1`; confirm them with the
acceptance tests.
- Done so far: commits `fe291f0` and `53d5c23`; the probes in `outputs/raw/probe_*_2026-12-23.*`; ledger spend
  0.04 USD.
- **Owner:** Coder.
- **Serves:** every single-call study, plus C8 and C9.
- **Blocks:** W1.
- **Working directory:** repo root `/Users/nathanguan/Repos/agentswarmreplication`.

## What exists
- **`self_allies_everyone/harness/`:**
  - `llm_client.py` (Gemini direct and Tinker; backoff that honours RetryInfo; fallback chains);
  - `ledger.py` (25 USD expected cap, 40 USD worst-case stop, a stop at 120% of each bucket);
  - `quota.py` (429 discovery, daily reset);
  - `batch.py` (resume, `--pin unit`, `--order unit-shuffle`, nested layout);
  - `parse.py` (Appendix B rules, CR-C03);
  - `probe_limits.py`, `probe_capabilities.py`, `availability.py`.
- **Tests:** `self_allies_everyone/tests/`.
- **Measured** (see D20, D25, D34):
  - Neither provider takes more than one candidate per request.
  - Context limits: free Inkling 65,536; paid Inkling ≥ 99k.
  - Study-prompt costs: paid Inkling about 0.0018 USD, Qwen3.6 about 0.002.
  - The `gemini-3.7-flash` endpoint answers as gemini-3.8-flash, 20 requests per day.

## Wrap-up items (all required before W1)
1. **Ledger buckets v1** (D24). Set the stored budgets in `self_allies_everyone/outputs/spend_ledger.json` and
   `DEFAULT_BUCKET_BUDGETS_USD` in `harness/ledger.py` to:
   A 0.75, B 1.40, C 1.25, D 3.00, E 4.50, F 0.00, G 1.00, H 6.20, J 2.00, K 2.50, L 2.40.
   - L is new.
   - With F at 0.00, any F-tagged paid call must be refused.
2. **G2 preset** (D25). In `harness/batch.py`, `MODEL_PRESETS["gemini"]` becomes
   `["gemini/gemini-3.1-flash-lite", "gemini/gemini-3-flash-preview"]`. The 3.7 chain is removed.
3. **Defaults** (D19, D34):
   - `--samples` defaults to 1.
   - Default output limits: Gemini 8,192; both Inkling variants 8,192; Qwen3.6 4,096.

   The tickets' commands also pass these explicitly.
4. **`coord/coder_log.md`.** Create it with:
   - a measured-limits table: per model, latency, output tokens on a study prompt, context limit, multi-candidate
     result, reasoning `high` accepted, cost per call;
   - the 3.7 → 3.8 finding;
   - a "Runs" section where every launch, stop and resume gets one line: time, command, run name, PID, reason.
5. **Availability probe at each wave.** At the start of W1–W4, run
   `uv run python -m self_allies_everyone.harness.availability` and log `modelVersion` for `gemini-3.7-flash`. A 3.7
   version string is reported to the Supervisor (D25); a 3.8 one is just logged.
6. **Run-log folder.** Background runs write stdout and stderr to `self_allies_everyone/outputs/logs/<run>.log`.
   The folder is tracked, and its log files are gitignored if over 1 MB.

## Acceptance tests
- `uv run pytest self_allies_everyone/tests -q` passes.
- `uv run python -m self_allies_everyone.harness.ledger show` lists the v1 budgets, including L, with F at 0.00.
- `uv run python -m self_allies_everyone.harness.batch --trials <any small file> --run-name c0-check --models all --dry-run`
  lists exactly 4 models, with G2 = `gemini/gemini-3-flash-preview`.
- `coord/coder_log.md` exists with the limits table.

## State and resume
- **Done** = the four acceptance checks pass.
- **Check progress:** `git log --oneline -- self_allies_everyone/harness | head`, `ledger show`, and whether
  `coord/coder_log.md` exists.

## Commit (M1)
`git add self_allies_everyone/harness self_allies_everyone/tests self_allies_everyone/outputs/spend_ledger.json`.
Explicit paths only. The message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. The
orchestrator commits `coord/coder_log.md`.
