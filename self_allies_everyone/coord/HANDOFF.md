# Research handoff

Updated 2026-12-24 at 18:53 UTC. This is a live campaign on `self-allies-everyone`.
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
ps -axo pid,etime,args | grep -E 'harness\.(batch|core_run|t1_supplement|preview_run|gemini_probe|study2|study3|judge)|/study3/replay.py|[ ]-m experiments' | grep -v grep
uv run --frozen python -m self_allies_everyone.harness.ledger show
uv run --frozen python -m self_allies_everyone.harness.quota report
uv run --frozen python -m self_allies_everyone.analysis.study3 --stage smoke
cat self_allies_everyone/outputs/raw/study3/index.csv
```

- Check current spend, pending holds and live journals. Keep direct Gemini free. Approved Tinker and D47–49 OpenRouter routes share
  the $25 expected, $40 worst-case ceilings and existing 120% bucket stops. Billing discount
  unverified. Never release an unaccounted trajectory hold. Paid main is disabled.
  Full-memory smoke completed at $0.64628 expected and $2.38547 worst case. Snapshot 4bd12a3
  reconciled 30,193 entries including Qwen pair 04 to $10.189779775 expected and
  $12.466419775 worst case with no holds. This includes D47’s $0.0875634 in J
  and H’s $4.48980350. Active free T1 adds zero-dollar receipts. Check ledger and holds.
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
   Both models completed all 160 price-10 choices. Each kept 40 every time. See the
   [cost audit and findings](../reports/study1_flex.md) and [first Gate B look](../reports/study1_gate_b.md).
   - G1 is permanently budget-stopped. Core A complete. Core B ended at 584/1,040 after
     one serial resume. D49 total $3.69525325 including pilot. The remaining $0.00474675
     cannot reserve any registered trial. Do not resume or switch. Leave 456 missing.
     No G1 supplement, rewording or stretch. H’s other funds are unavailable to D49.
   - T1 core A finished at 15:17 UTC. Of 1,040 recorded answers, 33 remained empty
     after the registered retries. All 33 were ties. Never rerun completed malformed samples.
     [First block comparison](../reports/interim_evidence_20261224.md) and
     [shared-set figure](../outputs/figures/study1_first_block.svg) are descriptive only.
     No new Gate B look. PID 87320 free Inkling is in core B. At 18:52 UTC we
     verified 706/1,040 distinct keys including 21 malformed answers, all free.
     Check outputs/logs/core_t1.log and raw status before any recovery.
   - **A single supplement worker is already queued.** PID 60338 started 15:48:35 UTC,
     outputs/logs/t1_supplement.log, implementation 45afc09. It owns t1_supplement.lock
     and waits on the same t1.lock as the core. It verifies the tag, files, settings,
     model identity and all three mandatory batches before dispatch. It exits if the
     core is incomplete. Expect 480 exploratory_k4 items with seed 123, T1 free only.
     No T1 rewording. Do not start a competing worker or bypass the locks.
     If an interruption leaves B incomplete and neither process remains, inspect keys and
     charges, restore harness.core_run t1 and then the guarded harness.t1_supplement
     command from its log. For an interrupted supplement inspect output consistency
     before resuming. An empty queue or an exited waiter is not evidence of completion.
   - First Gate B at 10:04:33 UTC failed. Keep outputs/tables/gate_b_first immutable.
     Source correction a60cbe2 adds the contemporaneous T1 observations, 1,396 responses
     total. Use outputs/tables/gate_b_coverage for that look. All six estimates zero.
     Do not treat the first-look hypothesis table as final. Final look after W2.1.
2. Study 4. All four auction probes finished. R3 refreshed at 09:43 UTC. No probe restarts.
   Direct G1 and both Tinker models qualify for the conditional cost grid at W4, subject to funding.
   Qwen spent $0.87941568 on 240 probe choices alone. Its $0.255339905 nominal C balance
   cannot fund a similar 240-choice run at that rate. Reassess at W4, preserve the stop,
   prioritize free eligible cells and report any unfunded coverage.
   D48 G2 Flex finished all 320 pilot and 140 probe rows. Report verified, do not restart.
   Check or_preview.log, outputs/raw/openrouter and reports/preview.md. Never relaunch the direct G2 waiter.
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
4. Study 2. D46. **Two groups settled** at dba4f24, T1 and Qwen chat-01. No completed
   silent comparison yet. [Verified timing and outcomes](../outputs/tables/interim_first_groups.csv).
   Both models passed nine targeted plans in ten rounds. All five players on each chose 40.
   The remaining groups are pending. No H7, H8 or H11 finding yet.
   - Check outputs/logs/study2_g1.log and study2_qwen_pair4.log. PID 5742 runs **direct
     free G1 only**, chat 01 through three rounds plus part of round four. Two free-tier daily
     429s at 12:51 UTC. The worker is sleeping until about 08:02 UTC on Dec 25. Keep it alive.
     A 180-second timeout recovered automatically. Read quota events, sessions and
     active sockets before diagnosing a stall. G1 targets 6 + 6, minimum 3 + 3.
     The earlier combined PID 686 checkpointed intentionally because the H11 panels
     competed with direct rounds. Its KeyboardInterrupt is accounted for. Do not relaunch it.
   - T1 has all 12 groups through 10 rounds and five tables each. Eleven await forecasts.
     The Qwen public worker completed pair 04 at 12:57 UTC and exited. All eight have
     ten outcomes and five private tables each. Seven await forecasts. The 20 Tinker
     groups have 200/200 public rounds, but only 2 group_end events. The other 18 require
     180 G1 forecast slots (110 for Inkling and 70 for Qwen), then 90 private decisions
     and 18 lotteries. Recheck K before resuming. All 666 paid attempts reconciled
     at $2.041419285 expected and $2.245000725 worst case. At $0.010 each the 35
     remaining Qwen decisions would add $0.35. No expansion before the minimum is
     fully settled. A fifth pair projects above K’s $2.50 allocation at the measured mean.
   - After the higher-priority G1 games under D28, resume the waiting Tinker forecasts, finals
     and lotteries. Use the same T1 and Qwen commands as study2_inkling_ready.log and
     study2_qwen_ready.log with **--finalize-ready-only removed** and Qwen’s group count
     changed from 3 to 4 after the staging check. Keep the original group file, same
     fingerprints, G1 monitor at high thinking and temperature 0, T1 free only, T2 on K. No duplicate
     Gemini clients. Use one shared C5 run for the Tinker models if both need monitors.
     Do not restart a worker that is waiting for quota. If fully forecast groups are left
     on a stopped route, --finalize-ready-only can settle them without new G1 calls.
     All H11 predictions must precede finals. Never replace forecasts after choices.
     Exclude unfinished groups. Report the D46 interval and model versions.
5. C8. Study 3 labels complete. After freezing all completed Study 2 pilot groups,
   follow [judge instructions](../harness/judge/README.md). Create the seeded blind worksheet
   once, use an independent reviewer and the G1 temperature-zero label batches, then
   calculate agreement and join R4. The worksheet sample changes if groups are added.

## Later stages

- **Only after W2.1 closes** verify T1 finished all four files including the 480-item
  supplement and both workers exited. If outputs/tables/study1_close is absent, run
  `uv run --frozen python -m self_allies_everyone.analysis.study1_close` once at repo root.
  This checks the D49 stop, hashes, tag and frozen pilot sources, runs the tagged
  confirmatory CLI privately and applies the registered coverage and verdict rules.
  H1 and H3 are untested, with their Holm slots retained. Price-10 R uses each
  deployment’s own pilot only for Gate B. Keep the original gate snapshots unchanged.
  Record the manifest timestamp and all six rows in reports/study1_gate_b.md,
  copy the two SVGs to outputs/figures and write reports/study1_confirmatory.md.
  Preserve any existing final snapshot. Investigate discrepancies before rerunning.
- At W4 after final Gate B, check free T1 stretch first (trials_conf_core_c_k4.jsonl,
  520 items on sets 161–200, separate exploratory output). Keep it out of the gate
  and confirmation. Then check the conditional Study 4 grid. Log distinct shuffle
  seeds before dispatch. Honor D28 and the Gemini calendar rule. Gate C is already
  recorded. No paid Study 3 follow-up survives D35. Continue reconciliation through R6.
- Update this file, the coder log and results tracker as stages finish. Report material results and blockers.
  Pause the recurring check-in after all feasible runs, signed reports and the reviewed local LessWrong draft are complete.
