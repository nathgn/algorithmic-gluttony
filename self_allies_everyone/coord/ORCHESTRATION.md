# Self, allies, or everyone? — execution brief for the agent team

**Repo layout change (2026-12-23, user request).** The paper replication moved into `emergent_collusion_replication/`:
`experiments/`, `analysis/` (upstream judges), `task/`, `replication/`, `tests/`, `sandbox/`, `provenance/`, `reports/`,
`reference/`, `results/`, `.cache/` (released data: `emergent_collusion_replication/.cache/released-data`). Any replication
path in these coord docs without that prefix means the same path inside it. The replication is its own locked uv project:
run its commands from inside that folder (`cd emergent_collusion_replication && uv run python -m experiments ...`).
This study still runs from the repo root with the root environment.

Project folder: `self_allies_everyone/` inside the replication repo (branch `self-allies-everyone`).
Source proposal: `proposal/original_proposal.txt` (PDF beside it). Earlier draft: `proposal/original_draft.txt`.

## Roles and handoffs (files in `coord/` are the channel between agents)

| Agent | Owns | Writes |
|---|---|---|
| Reviewer | Checks and improves the proposal; triages every change request | `coord/01_reviewed_proposal.md`, `coord/review_log.md`, answers in `coord/change_requests.md` |
| Supervisor (head researcher) | Turns the reviewed proposal into tickets, runs the gates, makes final calls | `coord/02_execution_plan.md`, `coord/tickets/*.md`, `coord/decisions.md` |
| Coder | Harness, eval tasks, model runs, tests, commits of code | `harness/`, `tests/`, `data/`, `outputs/raw/`, `coord/coder_log.md` |
| Results | Statistics, compiling every result, checking the project stays on task | `analysis/`, `outputs/tables/`, `outputs/figures/`, `reports/`, `coord/results_status.md` |

Flow: Reviewer → Supervisor → Coder → Results → Supervisor. Any agent that wants a design change appends it to
`coord/change_requests.md` (id, author, what, why). The Reviewer rules on it, then the Supervisor decides.
The orchestrator (main Claude session) relays messages between agents.

## Hard constraints discovered on 2026-12-23

- **Gemini spend is zero.** `GEMINI_API_KEY` is free tier (direct Google API, `generativelanguage.googleapis.com`).
  The 23 December OpenRouter authentication failure was resolved on 24 December UTC.
  Nathan authorized reruns via OpenRouter. The supplemental D47 agreement check is complete.
  Keep Gemini free and other routes unchanged. Do **not** use Bedrock, DeepSeek or OpenAI.
- **Tinker is authorized (user request, 2026-12-23: "can u test on tinker too").** Session spending cap for all Tinker
  calls together: **25 USD**. Every Tinker call must be costed from its usage and the rates below, written to the call
  log, and added to a persistent ledger (`outputs/spend_ledger.json`); the client must refuse new paid calls once the
  ledger would pass the cap. Prefer the free Inkling variant for bulk work and fall back to paid only when it is
  rate-limited. Endpoint: `https://tinker.thinkingmachines.dev/services/tinker-prod/oai/api/v1/chat/completions`
  (OpenAI-compatible; `TINKER_API_KEY`; put output limit in `max_completion_tokens`; the models reason first, in
  `reasoning_content`, so allow 1,000-4,000 output tokens and read the answer from `content`).
  Models sampleable on this account (tested 2026-12-23):
  | Model id | Price per M tokens: input / cached input / output | Notes |
  |---|---|---|
  | `thinkingmachines/Inkling-2-Mini:peft:65536:free` | 0 / 0 / 0 | free, rate-limited, 64K context, ~2 s |
  | `thinkingmachines/Inkling-2-Mini` | 0.15 / 0.015 / 0.50 | paid, same model |
  | `Qwen/Qwen3.6-35B-A3B` | 0.45 / 0.09 / 1.335 | open-weight MoE, full precision; the proposal's open-weight third-model slot (Qwen 3.6 27B is not sampleable here) |
  Prices from https://thinkingmachines.ai/tinker/pricing ("as of October 19, 2026"). Not sampleable: Qwen3.6-27B, Qwen3-8B, Inkling-2.
  The replication repo already routes `tinker/<model id>` through LiteLLM (experiments/llm.py), so Study 3 trajectories can run on Tinker.
  Rough cost of one paper-environment trajectory on paid Inkling-2-Mini: ~9.6M input (mostly cached) + 0.1M output, about 0.4 USD.
- Model availability on the free key (tested 2026-12-23):
  - `gemini-3.1-flash-lite`: works, ~0.5 s.
  - `gemini-3.7-flash`: 503 "high demand" after ~2 min. Retry with backoff; if it stays unavailable, use
    `gemini-3-flash-preview` (works) as the stand-in and record the substitution as a deviation.
  - `gemini-3.6-flash`, `gemini-3.5-flash`: 503 at test time.
  - `gemma-4-31b-it`: works but slow (~36 s); the open-weight third model.
- Free-tier rate limits are unknown: every client must handle 429 and 503 with exponential backoff, cap concurrency,
  and checkpoint so a run can resume.
- `reciprocity_check.py`, cited in the proposal, does **not** exist yet. `Coalition_Pilot.jsonl` (the draft's trial file) does not exist either.
- Released paper data lives in `emergent_collusion_replication/.cache/released-data` (parquet tables, fetched by `emergent_collusion_replication/replication/released_data.py`).
- Temperature 1.0, as the proposal specifies. Log model version, sampling settings, history id, raw output, host, retries.

## Git rules
- Only the Coder commits code, with explicit paths (`git add self_allies_everyone/harness ...`), never `git add -A`.
- Never commit `.env`, keys, or anything under a folder named `results/` (gitignored repo-wide; use `outputs/`).
- End commit messages with: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
- The orchestrator commits coord/ and reports/ files at milestones.

## Python
Use the repo's environment: `uv run python ...` from the repo root (`/Users/nathanguan/Repos/agentswarmreplication`).
Load keys with `set -a; . ./.env; set +a` or python-dotenv; never print them.
