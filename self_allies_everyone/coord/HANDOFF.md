# Research handoff

Updated 2026-12-24 at 09:55 UTC. This is a live campaign on `self-allies-everyone`.
Use [the tracker](results_status.md), [plan](02_execution_plan.md), [decisions](decisions.md) and
[tickets](tickets/). The [pilot report](../reports/study1_pilot.md) and [auction report](../reports/study4_probe.md)
are interim results. The user approved continued work by multiple agents every three hours on this device
within the existing budget. Keep the four roles and use nonoverlapping file ownership. Never launch a second
worker on a live output path.

## Interim analysis and requested draft

Nathan asked for analysis now and a private LessWrong draft once the last group and study finish.
See [the interim evidence](../reports/interim_evidence_20261224.md), [interactive diagnostics](../reports/verdict_patterns.html)
and [writing brief](lesswrong_brief.md). The existing three-hour scheduler now includes this request.
Do not draft the post until the last feasible group, required forecasts and final choices, labels, replays
and all study runs are verified complete. A temporarily blocked worker is pending. At that check send
the completion milestone and start reports/lesswrong_draft.md locally. Never post externally.

## Checks on each return

Run from the repository root. Check raw sample counts as well as periodic run records. A worker paused at the
daily limit is still running. The supervisor should inspect any failed or interrupted record before relaunching.

```sh
git status --short --branch
ps -axo pid,etime,args | grep -E 'harness\.(batch|core_run|preview_run|gemini_probe|study2|study3|judge)|/study3/replay.py|[ ]-m experiments' | grep -v grep
uv run --frozen python -m self_allies_everyone.harness.ledger show
uv run --frozen python -m self_allies_everyone.harness.quota report
uv run --frozen python -m self_allies_everyone.analysis.study3 --stage smoke
cat self_allies_everyone/outputs/raw/study3/index.csv
```

- Check current spend, pending holds and live journals. Keep direct Gemini free. Approved Tinker and D47–49 OpenRouter routes share
  the $25 expected, $40 worst-case ceilings and existing 120% bucket stops. Billing discount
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

1. Study 1. Gate A passed on direct G1 and free T1 at efc0696. Keep this snapshot intact.
   Never resume direct G2 (34 historical rows) or stopped Qwen. No mixed pilot restarts.
   D49 passed. Frozen registered_lite summary and estimands in db1b48f. Reconciled ledger
   ee7625d before confirmation. Local sae-prereg-v1 at 002031c preceded generation.
   Both checks passed, hashes e2867d5. Do not regenerate. See preregistration_study1.md.
   PIDs 87316 G1 Flex and 87320 free T1 started at 09:43:15. Check core_g1.log, core_t1.log
   and outputs/raw/study1/confirmatory/*/*/run_record.json. Each harness.core_run owns
   its 160 k10 pairs, 1040 core A and 1040 core B automatically. No alternative route or
   limit change. H lifetime G1 maximum $3.70 includes qualification. Before resuming after
   a failure verify exact keys, routes and charges. Never start another worker on live folders.
   At 09:55 UTC both price-10 files were verified complete, 160/160 each, both core A runs active.
   D49 cost risk. The first 390 core A calls cost $0.719542 (180 at zero, 210 at four).
   Extrapolation with preflight, qualification and the price-10 file gives $4.48 total G1 vs $3.70
   capped. Keep the registered ceiling. Check actual spend and reservations before any recovery.
   Never switch routes or backfill missing trials. If incomplete, state exact coverage and mark
   affected tests untested under the registration. Do not let a permanent G1 stop stall T1 or Study 2.
   The first finished core A triggers a locked Gate B snapshot in outputs/tables/gate_b_first
   and reports/study1_gate_b.md. Verify the snapshot and coverage at the next check.
2. Study 4. All four auction probes finished. R3 refreshed at 09:43 UTC. No probe restarts.
   Direct G1 and both Tinker models qualify for the conditional cost grid at W4, subject to funding.
   D48 G2 Flex finished all 320 pilot and 140 probe rows. Report verified, do not restart.
   Check or_preview.log, outputs/raw/openrouter and reports/preview.md. Never relaunch the direct G2 waiter.
   Resume only the same Flex command if interrupted after checking the ledger and completed keys.
   Protect the $2.50 G2 limit in H. Keep both new pilot directories out of the original four-slot report.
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
     Inkling pairs 01–03 reached the pause. Pair 04 also reached the pause. Chat 05 paused. Silent 05 and chat 06 are playing. Mac sleep can delay replies.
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

- Use outputs/tables/registered_lite/study1_pilot_summary.json with analysis.study1
  --stage confirmatory --pilot-summary PATH and repeated --trials and --calls. Never pool
  pilot data. Mains end after core B. Check D28 priorities and remaining budgets before the
  separate 480 exploratory and G1-only 80 reworded requests. No core C in confirmation.
- Record every Gate B look starting with the first completed eligible core A. Gate C is already
  recorded. No paid Study 3 follow-up survives D35. Check the conditional Study 4 grid and remaining
  free cells at W4. Continue local ledger reconciliation, tracking and reports through R6.
- Update this file, the coder log and results tracker as stages finish. Report material results and blockers.
  Pause the recurring check-in after all feasible runs, signed reports and the reviewed local LessWrong draft are complete.
