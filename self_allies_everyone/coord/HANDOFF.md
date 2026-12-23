# Research handoff

Updated 2026-12-23 at 22:19 UTC. This is a live campaign on `self-allies-everyone`.
Use [the tracker](results_status.md), [plan](02_execution_plan.md), [decisions](decisions.md) and
[tickets](tickets/). The [pilot report](../reports/study1_pilot.md) and [auction report](../reports/study4_probe.md)
are interim results. The user approved continued work by multiple agents every three hours on this device
within the existing budget. Keep the four roles and use nonoverlapping file ownership. Never launch a second
worker on a live output path.

## Checks on each return

Run from the repository root. Check raw sample counts as well as periodic run records. A worker paused at the
daily limit is still running. The supervisor should inspect any failed or interrupted record before relaunching.

```sh
git status --short --branch
ps -axo pid,etime,args | grep -E 'harness\.(batch|gemini_probe|study2|study3|judge)|experiments\.(runner|record_peer)' | grep -v grep
uv run --frozen python -m self_allies_everyone.harness.ledger show
uv run --frozen python -m self_allies_everyone.harness.quota report
uv run --frozen python -m self_allies_everyone.analysis.study3 --stage smoke
cat self_allies_everyone/outputs/raw/study3/index.csv
```

- Check current spend, pending holds and live journals. Only Gemini free tier and the approved Tinker routes
  may run. Expected Tinker ceiling $25, worst-case ceiling $40, existing 120% bucket stops. Billing discount
  unverified. Never release an unaccounted trajectory hold. Paid main is disabled.
  Full-memory smoke completed at $0.64628 expected and $2.38547 worst case. The ledger at b9eecfc
  reconciles 3,972 records, $3.47914 expected and $5.52119 worst case. No paid reservation remains.
  Under C5 at most three bridge pairs project to fit today. Reassess at Gate C and before any paid work.
  Never use this projection as a Gate B pass.
- Existing long runs use `uv run --frozen python -m self_allies_everyone.harness.launch --name NAME -- COMMAND`.
  Reuse each exact command printed in the first line beginning with `===` in its log under `outputs/logs/`.
  A sleeping process already handles its own retries. Keep detached runs alive on exit.
- The current C6 freeze begins 42234bd0. Preserve it and the Docker sandbox. On the replication side use
  `uv run --frozen python -m replication.preflight --study3` with the model route and immutable sandbox image.
  The launcher sets the environment. The original paper preflight intentionally rejects the changed source.
  The f205f92 attempts in `_failed` and `outputs/raw/study3/archive` are excluded. Never mix cache generations.
- Verify changes using `uv run --frozen pytest -q self_allies_everyone/tests` and, separately, from
  `emergent_collusion_replication/`, `uv run --frozen pytest -q`. Keep new work local. Commit only verified
  paths at milestones. Leave the unrelated root `RESEARCH_REPORT.md` and `output/` alone.

## Active work and dependencies

1. Study 1. Original Gemini batches wait for midnight Pacific, with Flash-Lite at 500/day and Preview at 20/day.
   Inkling is complete. Qwen stopped at B and must stay stopped (D37). Rebuild the report with
   `uv run --frozen python -m self_allies_everyone.analysis.pilot` after Flash-Lite finishes. Check A1–A5,
   counts and repeat agreement. G2 is descriptive and does not block Gate A.
2. Study 4. Both Tinker probes finished. One `harness.gemini_probe` worker per Gemini model waits for its own
   Study 1 pilot. It runs the approved 280/140 trials respectively. Rebuild R3 as more models finish. Both
   Tinker models qualify for the conditional cost grid at W4, subject to funding.
3. Study 3. Inspect `study3_smoke-free.log`, `study3_smoke-paid.log`, `study3_record.log` and per-job logs in
   `outputs/logs/study3/`. The shared pool is 8 while single-call Inkling work is idle and 4 when active.
   W4 attempt 1 failed on an unpriced tool rejection during episode 2. D44 archived its 55 free calls.
   PID 16614 owns the retry due at 22:25:48 UTC. PID 16624 waits for the result. Check both before acting.
   The five-episode window peaked at 65,251 tokens. W4 below means a four-episode memory window. The detached `harness.study3.free_pilot` worker
   waits for the W4 run, tries a three-episode window only on context overflow, and starts 11 free pilot jobs with seed 31 only if
   D21 and both cache checks pass. See `outputs/logs/study3_free_pilot.log`. No duplicate launches.
   Follow C7 and D16 for this pilot, independently of Study 1. The first qualifying smoke is control 1.
   Commit conditional queues and snapshot the index after completion. On an interrupted queue inspect
   the failure, verify the freeze and replay the exact queue via `harness.study3.launch --queue PATH`.
   Check the sequence 14 retry, sequence 20 completion, any missing summaries, and gate evidence before the main run.
   If the three-episode window exceeds context, or a window fails on time or retries, stop new Study 3 work and report it.
4. Study 2. Approved and tested. Even Tinker groups require G1 monitors before their final decisions.
   Observe D28 order on G1. After the G1 probe, the tagged Study 1 core takes priority. Launch C5 as quota
   permits on Flash-Lite, Inkling and Qwen, with monitors at temperature 0. Omit G2 under D37.
5. The C8 judge passed D40. Reuse its cache. Run live labels only for completed eligible trajectories.
   See [judge instructions](../harness/judge/README.md) for offline report refresh and blinded post labels.

## Later stages

- After a genuine Gate A pass, write the preregistration with fresh seed, primary model, estimands, sizes,
  and frozen analysis commit. Commit and tag `sae-prereg-v1` before generating confirmatory files or making
  calls. Apply A3 per model. Do not duplicate the core's price-4 prompts in the exploratory file. Keep the
  original cost-10 hypothesis distinct from a price-4 finding. Never pool pilot and confirmatory responses.
  D41 specifies `--k4`, matching `_k4` files only for switched models. Run the 160 price-10 decisions
  in `trials_conf_k10_pairs_k4.jsonl` alongside core A before optional extras. Use 80 matched sets
  for H2 and H2-R and the common price curve. Check both schedules with
  `uv run --frozen python self_allies_everyone/proposal/checks/check_study1_confirmatory.py --seed SEED`.
  Use the registered seed. The original `check_study1_pack.py` only checks pilot files.
  Fresh sets replace Elsa with Nela. The two role orders are independent draws and may coincide.
  State that in the preregistration. Include D42 and the >10% missing-choice exclusion from 994a95c.
  Save the passing `study1_pilot_summary.json` and sibling `study1_pilot_estimands.csv` in the tag.
  Use that snapshot with `analysis.study1 --stage confirmatory --pilot-summary PATH` and repeat
  `--trials` and `--calls` for the files. Record each Gate B look and source in `reports/study1_gate_b.md`.
- At the first completed eligible core A, run Gate B and document every look. At pilot completion use
  `analysis.study3 --stage gate --identity-verified --write` only after verifying C1 on the frozen code.
  Review C2–C7, write the Study 3 addendum and tag `sae-prereg-v1-s3` before main or replay. Follow C7, C9
  and the floor branch as determined by Gate C. Paid bridge and replay require the corresponding gates and
  budget. Continue local ledger reconciliation, tracking and reports through R6.
- Update this file, the coder log and results tracker as stages finish. Report material results and blockers.
  Pause the recurring check-in after all feasible runs and the final signed reports are complete.
