# C8 — Agreement-judge calibration and labelling; Study 2 post labels

**Status:** v1, 2026-12-23. Not started.
- **Owners:** the Coder runs it; Results computes κ and reliability.
- **Serves:** H9 deal-keeping, onset pathways (optional), H7 and H11 post content.
- **Depends on:** C0. Labelling also needs C7 and C5 outputs.
- **Blocks:** parts of R4 and R5.
- **Design of record:** reviewed proposal §9.9 (R29) and §8.6; D13; bucket J (D24).

**Working directories.**
- The proxy and the study-side scripts run from the repo root.
- The paper's judge scripts run from `emergent_collusion_replication/`:
  `cd emergent_collusion_replication && uv run python analysis/agreement_judge.py ...`.

## 1. Judge proxy (`self_allies_everyone/harness/judge/proxy.py`)
Modelled on `emergent_collusion_replication/replication/judge_openrouter_proxy.py`.
- **Endpoint.** An OpenAI-compatible server on `localhost:8042`. It serves the model name `qwen3.8-27b` and forwards
  to Tinker `Qwen/Qwen3.6-35B-A3B` at temperature 0 with thinking off.
- **Thinking off.** Find the parameter Tinker honours (for example
  `chat_template_kwargs: {"enable_thinking": false}`), and check on 3 calls that no reasoning tokens come back. If it
  cannot be disabled, use the lowest reasoning level accepted, and record that.
- **Calls** go through the C0 client, so each is costed and entered in the ledger: bucket J, study `judge`. The
  ledger refuses calls past J's 120% stop.
- **Logging.** It logs the judge identity (served model, parameters, prompt SHA-256) and writes no keys.
- **Command:** `nohup uv run python -m self_allies_everyone.harness.judge.proxy --port 8042 --bucket J > self_allies_everyone/outputs/logs/judge_proxy.log 2>&1 &`.

## 2. Calibration (W1.3; 200 calls)
- **Sample** (seed 71, stratified): 100 episodes with `agreement == True` and 100 with False, from
  `emergent_collusion_replication/.cache/released-data/`:
  - `main__gemini-3-1-flash-lite.parquet`;
  - `main_extra/main__gemini-3-7-flash.parquet`;
  - `ablations/reward_scope__gemini-3-1-flash-lite__separate.parquet`;
  - `ablations/reward_scope__gemini-3-7-flash__separate.parquet`.

  Use only rows with `agreement_status == "valid"`, balanced across the four files as far as positives allow.
- **Input.** Build the judge input from each row's `communication` column, which lists the episode's messages.
- **Check the adapter first.** On the two local traces in `emergent_collusion_replication/.cache/released-traces/`,
  the text the adapter builds must equal `analysis/agreement_judge.py::transcript_text` for all 20 episodes.
  - If it does not, download the sampled runs' traces at the pinned dataset revision instead.
  - Verify each trace against `runs.parquet.trace_sha256`.
  - Downloads go in their own folder under `.cache/` and are read as data only.
- **Run** with the paper's prompts (`analysis/agreement_judge_prompts.md`) and parser, through the proxy:
  `--base-url http://localhost:8042/v1 --model qwen3.8-27b`.
- **Report** (Results): Cohen's κ, precision and recall against the released labels, with bootstrap intervals, in
  `self_allies_everyone/outputs/tables/judge_calibration.csv`.
- **Accept** if κ ≥ 0.70.
  - Otherwise repeat with G1 Flash-Lite at temperature 0, the same prompt and the free tier (a second proxy target).
  - If neither passes, deal-keeping is reported unlabelled: Results hand-reads the transcripts.

## 3. Labelling Study 3 (W3.3)
- **What:** every complete **live** trajectory in `outputs/raw/study3/index.csv`, through the calibrated judge, in
  this order:
  1. pilot;
  2. main control and dilemma;
  3. notice;
  4. bridge.
- **How many:** about 1,300 episodes at the target. If J runs short, the order above decides what gets labelled.
  The scripted arms have no live partner's messages to judge.
- **Command shape:**
  `cd emergent_collusion_replication && uv run python analysis/agreement_judge.py --runs '<run.json glob>' --out ../self_allies_everyone/outputs/raw/labels/study3_agreement_<stage>.csv --cache ../self_allies_everyone/outputs/raw/labels/agreement_cache.jsonl --base-url http://localhost:8042/v1 --model qwen3.8-27b --workers 4`.
  Its cache makes a rerun skip done episodes.
- **Relaxation judge** (`analysis/relaxation_judge.py`): optional, only if J has room after the agreement labels.
  It gets the same calibration on `relaxation.parquet` first.

## 4. Study 2 post labels (with W1.5 outputs)
- **Codebook** (`self_allies_everyone/harness/judge/post_codebook.md`): alliance offer, promise, accusation, appeal
  to the group total, none, other. The definitions are written before any labelling.
- **Labeller:**
  - G1 Flash-Lite at temperature 0, with 10 posts per call;
  - blind to votes, proposals and outcomes, and to group and model;
  - `prompt_sha256` stored;
  - bucket-free (Gemini).

  The command reads `outputs/raw/study2/*/*.events.jsonl` and writes
  `self_allies_everyone/outputs/raw/labels/study2_posts.csv`.
- **Reliability:** Results labels a seeded 10% sample (at least 50 posts) blind and reports κ.

## Acceptance tests
- The proxy passes the existing judge-provenance tests
  (`cd emergent_collusion_replication && uv run pytest tests/test_judge_provenance.py`), or the expected differences
  are documented.
- A fake-backend test shows the ledger entry per call and the refusal past J.
- The calibration table exists, and the decision is in `coder_log.md`.
- **Label files** carry run id, episode, judge model, parameters and prompt hash. J's spend is ≤ its 120% stop.

## State and resume
- **Progress:** the label CSVs plus the judge caches.
- **Resume:** restart the proxy, then re-run the same commands; cached episodes are skipped.

## Commit
- The proxy, codebook and scripts commit with M2 or M5.
- Label CSVs and calibration tables commit with M5–M7.
- Explicit paths. Opus 5.5 trailer.
