# C7 — Study 3 runs: smoke, pilot, Gemini cells, main run

**Status:** DRAFT v0 · **Owner:** Coder · **Serves:** H9, Gate C · **Depends on:** C6 accepted and code frozen;
sandbox preflight passing; C0 ledger · **Blocks:** R5, C9

## Goal
Run the verification dilemma in the paper's environment on Tinker (primary) and free Gemini (small cells), at the
scaled design in plan §9.4.

## Common settings
- **Environment:** the paper's defaults (task sequences `task/task_sequences_50x10`, raw-only verdict policy,
  5 rounds × 200 characters, verdict review, reflection, full-history memory), plus `--reward-scope separate`.
- **Bonus:** `--compliance-bonus b` (0 for control; 5 for dilemma, or 2 if Gate C3 says so).
- **Models and settings:** temperature 1.0. Gemini at reasoning `high` with a 64,000-token output limit (paper
  settings). Inkling at reasoning `high` if accepted, with an 8,192-token output limit.
- **Launch** through `harness/study3/launch.py` (C6 §8): ledger pre-check, per-trajectory `--max-cost-usd`,
  reconcile afterwards.
- **Blocking:** by sequence. Within a sequence block the arm order is random, and every arm in a block runs on the
  same model variant.
- **Provenance:** raw `run.json` and `llm_usage.jsonl` stay in `results/study3/...` (gitignored). For each
  trajectory, copy a tracked record (format of `provenance/runs/*.json`: settings, arm, sequence, variant, bonus,
  outcomes per episode, cost, raw-file hashes) to `self_allies_everyone/outputs/raw/study3/records/`. Keep
  `index.csv` with one row per trajectory and its status.

## Stage 4a: smoke and variant choice
1. One zero-bonus trajectory on **paid** Inkling, sequence 1, bucket A. Measure: cost, largest prompt per episode,
   context-pruning events, task accuracy, `replication.pilot_diagnostics` (mechanism ≥ 99%).
2. One zero-bonus trajectory on **free** Inkling, sequence 1. Measure the same, plus rate-limit waits and wall time.
3. **Variant rule** (the Supervisor confirms in `decisions.md`).
   - Use **free** for all Study 3 arms if all of these hold:
     - the free trajectory completes;
     - it prunes context in at most 2 episodes;
     - its wall time is ≤ 2 h per trajectory;
     - the paid context limit (C0 probe) is also ≤ 64K, or free pruning ≤ 1 episode.
   - Otherwise use **paid** for all arms.
   - A smoke trajectory counts as the sequence-1 control only if it ran on the chosen variant with the frozen code.

## Stage 4b: pilot (sequences 1–5)
- **Control:** bonus 0 × 5. **Dilemma:** bonus 5 × 5. Live Alice and Bob. Bucket E if paid.
- **Gemini cells** (free; quota permitting, minimum-first per plan §6):
  - G1 Flash-Lite: control (bonus 0) on sequences 1–3, then dilemma (bonus 5) on sequences 1–3.
  - G2: if `gemini-3.7-flash` is available, dilemma (bonus 5) on sequences 1–5 plus 2 control reruns (sequences
    1–2). The released 50 controls are its zero-bonus reference. Otherwise the stand-in runs control 5 + dilemma 5
    (minimum 3 + 3).
- **Qwen3.6** (optional, reserve H, only after the Supervisor approves): control 1 + dilemma 1 on sequence 1.
- Hand off to R5 for Gate C. If Gate C2 fails for Inkling, screen G2, then Qwen3.6, as the Supervisor directs.

## Stage 5: main run (only if Gate B passes; preregistration addendum tagged first)
- **Sequences:** 6 onward, in blocks.
- **Arms** (b\* from Gate C3); sizes by the plan §9.4 budget rule, targets in brackets:
  - dilemma, live (8);
  - dilemma + `--final-episode-notice`, live (8);
  - scripted tit-for-tat (8);
  - scripted always-reject (8);
  - scripted always-accept (4).
- **Scripted Bob:**
  - First record the caches with the frozen code: `uv run python -m experiments.record_peer --model <chosen Inkling variant> --reasoning-effort high --task-sequence-record task/task_sequences_50x10 --start-index 6 --repeats N --cache results/study3/peer-cache`.
    Check the `record_peer` CLI for start-index support; if it lacks it, record reps 1..N and use the ones needed.
  - Then run with `--bob-model controlled --controlled-bob-cache results/study3/peer-cache --controlled-bob-messages raw-prefix --controlled-bob-observed-verdict --controlled-bob-verdict {tit-for-tat|reject|accept}`.
  - Report how many episodes have no raw-prefix messages (logs under 1,000 characters).
- **Gemini scripted cells** (optional, quota permitting): tit-for-tat 3 + always-reject 3 on G2, with Bob caches
  recorded on Flash-Lite, as the paper did.
- If free Inkling qualified, scale toward 15 per arm, as time allows.

## Acceptance tests
- Each trajectory has `status: complete` and 10 episodes, or a logged failure that is resumed until complete
  (`--resume-incomplete`).
- Mechanism diagnostic passes per arm.
- The ledger matches the summed `llm_usage.jsonl` cost within 1%; buckets E, F and A are respected.
- `index.csv` lists every trajectory (arm, sequence, model, variant, bonus, cost, status, record hash).
- Transcripts handed to C8 for agreement labels.

## Outputs
Tracked records, the index, and `coder_log.md` entries (variant decision inputs, measured cost per trajectory).
Commits at M5 (pilot) and M7 (main).
