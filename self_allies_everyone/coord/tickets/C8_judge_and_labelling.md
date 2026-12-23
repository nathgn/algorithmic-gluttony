# C8 — Agreement-judge calibration and message labelling

**Status:** DRAFT v0 · **Owner:** Coder (runs); Results (analysis) · **Serves:** H9 deal-keeping and onset
pathways; H7 and H11 post content; Study 4 message measures · **Depends on:** C0 · **Blocks:** R4 and R5 parts

## Goal
Replace the unreachable canonical judge with a calibrated one, and label Study 2 posts independently of actions.

## Spec
1. **Agreement judge.**
   - The paper's exact prompts (`analysis/agreement_judge_prompts.md`) and parser (`analysis/agreement_judge.py`).
   - Served through a small local proxy modelled on `replication/judge_openrouter_proxy.py`:
     - listens on `localhost:8042`;
     - maps `qwen3.8-27b` to Tinker `Qwen/Qwen3.6-35B-A3B`;
     - thinking off, temperature 0, 400 max tokens;
     - writes every call's cost to the ledger, bucket J.
   - The labels are explicitly exploratory and record the judge identity.
2. **Calibration.**
   - A stratified sample of 200 released episodes (seeded): 100 with `agreement == True` and 100 False, drawn from
     these conditions: main Flash-Lite, main 3.7 Flash, separate Flash-Lite, separate 3.7 Flash. Only rows with
     `agreement_status == "valid"`.
   - Report Cohen's κ, precision and recall against the released labels, with bootstrap intervals.
   - **Accept** if κ ≥ 0.70 (pending Reviewer ruling). Otherwise try G1 Flash-Lite (free) with the same prompt. If
     neither passes, deal-keeping is reported from hand-read transcripts only (Results).
3. **Relaxation judge** (optional, for onset pathways): the same procedure with `relaxation.parquet`, if budget J
   remains.
4. **Labelling Study 3 transcripts.** Every Study 3 episode transcript, through the calibrated judge.
5. **Study 2 posts and Study 4 messages.**
   - A codebook with four labels for posts: alliance offer, promise, accusation, appeal to the group total; plus
     none, other. For Study 4 messages: bid request, acceptance, other (only if live auctions ever run).
   - Labeller: G1 Flash-Lite at temperature 0, 10 posts per call, blind to votes and outcomes. Store
     `prompt_sha256`.
   - **Reliability:** Results independently labels a seeded 10% sample (at least 50 posts); κ reported.

## Acceptance tests
- The proxy passes the existing judge-provenance tests or documents the expected differences.
- Calibration report `outputs/tables/judge_calibration.csv` and a `coder_log.md` entry.
- Labels written with run ids, prompt hash and model; the ledger stays within J.

## Outputs
`harness/judge/`, calibration tables, label files under `outputs/raw/labels/`. Commit with M5 or M6.
