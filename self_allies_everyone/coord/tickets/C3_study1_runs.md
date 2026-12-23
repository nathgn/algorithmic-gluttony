# C3 — Study 1 runs: pilot (W1.1), confirmatory (W2.1), stretch (W4)

**Status:** v1, 2026-12-23. Not started.
- **Owner:** Coder.
- **Serves:** H1–H6, H2-R, Gates A and B.
- **Depends on:** C0 wrap-up, C2 and the Reviewer's sign-off (pilot); Gate A and the `sae-prereg-v1` tag
  (confirmatory).
- **Working directory:** repo root.

## Common settings (plan §3.1)
- Temperature 1.0, `--samples 1`.
- `--pin unit --order unit-shuffle` (each matched set runs together on one variant). Pass a different
  `--shuffle-seed` per invocation.
- Gemini: thinking `high`, output 8,192. Inkling (free, else paid): 8,192. Qwen3.6: 4,096.
- `--on-daily-quota wait --max-daily-pauses 10 --sweeps 2`, so one invocation runs for days.
- **Buckets:** paid Qwen runs use the stated bucket. Paid Inkling reached by fallback uses D.
- **Background:** every run uses `nohup`, logs to `self_allies_everyone/outputs/logs/`, and gets a line in
  `coord/coder_log.md`.

```
cd /Users/nathanguan/Repos/agentswarmreplication && set -a && . ./.env && set +a
M_G1=gemini/gemini-3.1-flash-lite; M_G2=gemini/gemini-3-flash-preview
M_T1='tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free>tinker/thinkingmachines/Inkling-2-Mini'
M_T2=tinker/Qwen/Qwen3.6-35B-A3B
COMMON="--samples 1 --pin unit --order unit-shuffle --layout nested --on-daily-quota wait --max-daily-pauses 10 --sweeps 2 \
 --thinking-level-for gemini=high --max-output-tokens-for tinker=8192 --max-output-tokens-for $M_T2=4096 --fallback-bucket D"
```

## W1.1 Pilot: all four models, one invocation
```
nohup uv run python -m self_allies_everyone.harness.batch --trials self_allies_everyone/data/study1/trials_pilot.jsonl \
  --run-name study1/pilot --study S1 --stage pilot --bucket B --shuffle-seed 11 $COMMON \
  --model $M_G1 --model $M_G2 --model "$M_T1" --model $M_T2 \
  > self_allies_everyone/outputs/logs/study1_pilot.log 2>&1 &
```
- 580 requests per model. Qwen costs about 1.3 USD from B.
- **G2 at tier 4** (plan §6): stop G2's queue and rerun G2 alone on the 280 choice trials + 40 Q1 (totals hidden)
  subset, under the run name `study1/pilot-g2-reduced`. Record the reduction.
- **Hand-off:** when all four models are complete (or a model is recorded as infeasible), tell Results (R2) and
  log it.

## W2.1 Confirmatory: only after the tag exists (`git tag -l sae-prereg-v1`)
1. **Generate the files** with C2's generator and the seed in `coord/preregistration.md`. Log their SHA-256 in
   `coder_log.md` before any call.
2. **Core A, all four models** (Qwen on L):
   ```
   nohup uv run python -m self_allies_everyone.harness.batch --trials self_allies_everyone/data/study1/trials_conf_core_a.jsonl \
     --run-name study1/confirmatory/core_a --study S1 --stage confirmatory --bucket L --shuffle-seed 21 $COMMON \
     --model $M_G1 --model $M_G2 --model "$M_T1" --model $M_T2 > self_allies_everyone/outputs/logs/study1_core_a.log 2>&1 &
   ```
   - G2 below tier 2: run only the cost-10 half (6 versions + Q1), under the run name `.../core_a_k10`.
   - A model that failed Gate A1 or A2 is left out.
   - A model that failed A3 uses `trials_conf_core_a_k4.jsonl`.
3. **Core B on G1 and T1** (run name `study1/confirmatory/core_b`, shuffle seed 22). Tier 3 G1: only through set
   120. Use `--limit-trials` with the file ordered by set, or a pre-cut file `trials_conf_core_b_to120.jsonl`.
4. **Exploratory on G1 and T1** (`study1/confirmatory/exploratory`, seed 23), after core B on each.
5. **Reworded on the primary model only** (`study1/confirmatory/reworded`, seed 24).
6. **Gemini priority** (D28): if a Gemini model is running its Study 2 batch when the tag appears, stop that batch
   (`kill <PID>`; it resumes later) so the confirmatory core goes first. Log it.

## W4 Stretch (if quota remains)
Core C on G1 and T1 (`study1/confirmatory/core_c`). Exploratory or reworded runs on G2 and T2 come only from
reserve H, with a Supervisor decision.

## Acceptance tests
- **Every trial attempted on every scheduled model.** Each model has
  `outputs/raw/study1/<run>/<model-slug>/calls.jsonl`, `choices.csv` and `run_record.json`. The record holds model
  versions seen, settings, counts, ledger spend by bucket, the trial file's SHA-256 and any substitutions.
- `uv run python -m self_allies_everyone.analysis.study1 --stage pilot --trials ... --calls ...` runs on the pilot
  outputs.
- Spend stays within B, L and D. A bucket stop is escalated, never worked around.

## State and resume
- **Progress:** each run's `run_record.json` (counts by status) and `wc -l calls.jsonl`.
- **Is it alive?** `ps aux | grep harness.batch`.
- **Resume:** re-run the identical command. Finished samples are skipped. A changed prompt or setting under the same
  run name is refused by design.
- **Order of checks after an interruption:**
  1. Pilot complete?
  2. Tag present?
  3. Core A complete per model?
  4. Core B?
  5. Exploratory?
  6. Reworded?

## Outputs and commits
- Raw outputs under `outputs/raw/study1/`. Commit them if under 50 MB per file; otherwise commit the run records with
  hashes.
- M4 (pilot), M6 (confirmatory). Explicit paths. Opus 5.5 trailer.
