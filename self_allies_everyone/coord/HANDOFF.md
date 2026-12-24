# Research handoff

Updated 2026-12-24 at 03:39 UTC. This is a live campaign on `self-allies-everyone`.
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
  Full-memory smoke completed at $0.64628 expected and $2.38547 worst case. Snapshot b4e8bae
  reconciled 22,252 entries to $4.51695 expected and $6.69009 worst case at 03:38:45 UTC,
  with zero holds before Qwen pair 03. Reconcile both ledger files under lock after completion. The free main journals
  import at trajectory boundaries. D35 cancels the bridge and paid replay regardless of Gate B.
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
3. Study 3. [Gate C](../reports/study3_gate_c.md) is final. The [registration](preregistration_study3.md)
   was tagged locally at 371b165 as `sae-prereg-v1-s3` **before** the main queue, replay and judge.
   W3 passed its own smoke and is pilot control 1. D45 discloses subsequent pilot context recovery
   and frozen summaries missing in 64/200 main episodes. Preserve both arms' matched failures.
   No retries of completed jobs and no regeneration of Bob caches. Three launches at 00:48:14 UTC
   on Dec 24, with command headers in `outputs/logs/`. Check each PID, lock and latest launch
   before a restart. Updated Dec 24 at 03:39 UTC.
   - **Main** PID 2879 finished all 60 trajectories and 20 blocks by 01:44:30 UTC. No outstanding
     retries. Verified records and four archived attempts in 13a4b6b. The 800 verdicts all matched.
     Report five context retries with history pruning (four control and one AR). See coder_log.md.
   - **Free replay** PID 2883 completed 85 pilot points. PID 41267 resumed the same files at
     02:33:08 UTC with 418 eligible points including 333 from main controls. At 03:39 UTC
     319 points were saved. Check
     `outputs/raw/study3r/free/{run_record.json,calls.jsonl,decisions.csv}` and `study3r_free.log`.
     The logged command must run from the replication directory. Use
     `--cwd "$PWD/emergent_collusion_replication"` before the detached launcher separator.
   - **Judge** PID 2887 completed the 100 pilot labels. PID 41271 started at 02:33:08 UTC
     using the existing cache for all pilot labels and judging 200 main control episodes in J.
     Finished with 200 distinct valid labels, zero positives. All 300 live labels and all 527
     J charges verified. Reuse 13a4b6b. No new judge calls needed for this stage.
   - Once C7, C8 and C9 are complete, audit all records and exclusions and run
     `uv run --frozen python -m self_allies_everyone.analysis.study3 --stage main --write`.
     Include D45 coverage, history pruning, original-accept replay results, and D42 limits.
     Commit verified raw records, manifest, ledger, labels, decisions and report at M7.
4. Study 2. D46 staged the Tinker games after C5 approval and before G1 forecasts. PID 58316
   launched 02:55:36 UTC. Check `outputs/logs/study2_tinker_rounds.log`, each run record,
   call log and event files before acting. Never start a second owner of a folder. While T1 runs,
   keep the Study 3 pool at 4. Restore 8 after T1 exits if no other single-call T1 batch is active.
   - PID 58316 continues on free Inkling. Its Qwen worker finished the first pair and exited.
     Qwen PID 10947 finished the second pair at 03:11 UTC. Pairs 01–02 have no defaulted
     actions and cost $0.94595 expected, $1.04604 worst case before the final decisions.
     Qwen-only PID 92423 started pair 03 at 03:38:58 UTC. Use `study2_qwen_pair3.log` for
     Qwen and `study2_tinker_rounds.log` with only the free Inkling model for T1. Check both
     launches and keep existing per-model fingerprints.
     `partial` with `awaiting_monitors` means all ten rounds and five final tables are saved.
     Interrupted rounds resume in place with the same command and flags. Keep Inkling free-only
     on this run. For a single model repeat just its own --model flag and retain its settings.
   - Measure actual Qwen pair spend against K, allowing for outstanding private decisions,
     resamples, the group's remaining rounds and full global headroom. If affordable, expand
     Qwen toward four per arm in matched pairs via its --max-groups-per-arm-for setting.
     Before pair 04 recheck the round cost and the projected cost of 40 private decisions.
     At $0.013 each, three pairs must average at most $0.495 for four to fit K at that mean.
     If headroom is doubtful, measure actual private costs when G1 becomes available first.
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
