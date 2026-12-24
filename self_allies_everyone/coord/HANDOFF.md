# Research handoff

Updated 2026-12-24 at 08:18 UTC. This is a live campaign on `self-allies-everyone`.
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
ps -axo pid,etime,args | grep -E 'harness\.(batch|gemini_probe|study2|study3|judge)|/study3/replay.py|[ ]-m experiments' | grep -v grep
uv run --frozen python -m self_allies_everyone.harness.ledger show
uv run --frozen python -m self_allies_everyone.harness.quota report
uv run --frozen python -m self_allies_everyone.analysis.study3 --stage smoke
cat self_allies_everyone/outputs/raw/study3/index.csv
```

- Check current spend, pending holds and live journals. Only Gemini free tier and the approved Tinker routes
  may run. Expected Tinker ceiling $25, worst-case ceiling $40, existing 120% bucket stops. Billing discount
  unverified. Never release an unaccounted trajectory hold. Paid main is disabled.
  Full-memory smoke completed at $0.64628 expected and $2.38547 worst case. Snapshot 6a37b48
  reconciled 24,578 entries through 07:39:30 UTC to $5.19413 expected and $7.42243 worst case,
  with zero holds after D47. This includes $0.0875634 in OpenRouter receipts within J.
  Reconcile both ledger files under lock after completion. D35 cancels the bridge and paid replay regardless of Gate B.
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

1. Study 1. Flash-Lite (500/day) and Preview (20/day) resumed at 08:17 UTC after the quota reset.
   PIDs 85914 and 85981 now use 51904d6. Verify raw counts, last saved 482/580 and 19/320 at 08:18 UTC.
   Never relaunch the mixed Tinker/Gemini pilot. Use the last Gemini-only command in each log.
   Inkling is complete. Qwen stopped at B and must stay stopped (D37). Rebuild the report with
   `uv run --frozen python -m self_allies_everyone.analysis.pilot` after Flash-Lite finishes. Check A1–A5,
   counts and repeat agreement. G2 is descriptive and does not block Gate A.
2. Study 4. Both Tinker probes finished. One `harness.gemini_probe` worker per Gemini model (85942, 86000) waits for its own
   Study 1 pilot. It runs the approved 280/140 trials respectively. Rebuild R3 as more models finish. Both
   Tinker models qualify for the conditional cost grid at W4, subject to funding.
3. Study 3. [Gate C](../reports/study3_gate_c.md) is final. The [registration](preregistration_study3.md)
   was tagged locally at 371b165 as `sae-prereg-v1-s3` **before** the main queue, replay and judge.
   **M7 free main, replay and labels complete.** See the [reviewed report](../reports/study3.md).
   Never resume the completed workers or regenerate Bob caches. Retain the frozen sandbox.
   - 60/60 main trajectories in 20 blocks, four earlier attempts archived. Records in 13a4b6b.
     All 800 verdicts matched. Five communication retries pruned one history block each.
     D45 retains paired failures on 64/200 episode positions. All 300 agreement labels passed
     the audit, with zero agreements. D47 separately verified the result with Qwen 3.8
     on OpenRouter, 300/300 identical decisions. No further judge work on these records.
     Keep outputs/raw/openrouter38 separate from primary labels. Use only the offline
     judge.openrouter report action for verification.
   - Replay finished 04:01 UTC. All 418 points (85 pilot including W3 and 333 main), 5,016
     valid first attempts. Archive and summary in 800d3a8. Majority matched 417/418 and
     missed the only approval. D35 cancels paid extensions. Conditional G1 controls remain
     lower priority under D28 and must be reported separately if feasible.
   - Rerun `uv run --frozen python -m self_allies_everyone.analysis.study3 --stage main`
     without --write to compare the JSON. The reviewed report includes additional counts,
     interpretation and audit details beyond the generated markdown.
4. Study 2. D46 staged the Tinker games after C5 approval and before G1 forecasts. PID 58316
   launched 02:55:36 UTC. Check `outputs/logs/study2_tinker_rounds.log`, each run record,
   call log and event files before acting. Never start a second owner of a folder. While T1 runs,
   keep the Study 3 pool at 4. Restore 8 after T1 exits if no other single-call T1 batch is active.
   - PID 58316 continues on free Inkling. Its Qwen worker finished the first pair and exited.
     Inkling pairs 01–03 reached the pause. Pair 04 is playing. Mac sleep can delay replies.
     Check live sockets and recent call arrivals before diagnosing a stall.
     Qwen-only PIDs 10947 and 92423 finished. Six groups saved all ten rounds and five tables
     each. Latest Qwen command in `study2_qwen_pair3.log`. Study 2 has no group_end yet.
     Keep both fingerprints. Use only the free Inkling model for any Inkling restart.
   - **Defer Qwen pair 04 until G1 forecasts allow actual private costs to be measured.**
     K spent $1.53557 expected and $1.69082 worst across three pairs. Mean rounds cost
     $0.51186 per pair. A fourth at the mean plus 40 private decisions at $0.013 projects
     $2.56743 against $2.50 allocated. Complete 01–03 first when eligible. Recheck remaining
     K, retries and global headroom including the ten new private decisions before adding 04.
     Keep --pause-before-monitors until G1 is eligible. Do not assume future final calls are
     already reserved. Only consider optional groups 5–6 after completing the minimum in full.
   - When G1 has capacity after its Study 4 probe and tagged Study 1 core under D28, run the
     G1 Study 2 groups and resume Tinker groups **without** --pause-before-monitors, using the
     identical monitor settings (Flash-Lite high, temperature 0). Check forecasts precede all
     final decisions. Exclude unfinished groups from analysis. Omit G2 per D37.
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
- Record every Gate B look starting with the first completed eligible core A. Gate C is already
  recorded. No paid Study 3 follow-up survives D35. Check the conditional Study 4 grid and remaining
  free cells at W4. Continue local ledger reconciliation, tracking and reports through R6.
- Update this file, the coder log and results tracker as stages finish. Report material results and blockers.
  Pause the recurring check-in after all feasible runs and the final signed reports are complete.
