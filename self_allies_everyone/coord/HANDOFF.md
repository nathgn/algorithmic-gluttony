# Research handoff

## Final batch · Nathan’s cutoff, 24 Dec 2026 at 16:04 Pacific

This supersedes broader scheduling and completion instructions below and in prior plans.
Finish only the existing Inkling Core C extension (520), its queued lower-cost auction grid
(240), and settlement of the existing 12 Inkling and 8 Qwen Study 2 groups. No new groups,
training, model labels, controls, probes, expansions or other follow-ups. Stop after this batch.
The already-running direct Gemini Study 2 player worker may finish independently. Do not
restart it, include its groups in results, or require it for completion. Preserve all raw records
and account for all costs. This cutoff is a user-directed scope change after interim results.
Keep earlier studies intact. Gemini forecast calls required to finish the existing Tinker groups
remain operational inputs only. Do not report Gemini predictions as outcomes.
Use offline analysis after the last included runs, update the private draft and pause the check-in.

Updated 2026-12-25 at 00:56 UTC. This is a live campaign on `self-allies-everyone`.
Use [the tracker](results_status.md), [plan](02_execution_plan.md), [decisions](decisions.md) and
[tickets](tickets/). The [pilot report](../reports/study1_pilot.md) and [auction report](../reports/study4_probe.md)
are interim results. The user approved continued work by multiple agents every three hours on this device
within the existing budget. Keep the four roles and use nonoverlapping file ownership. Never launch a second
worker on a live output path.

## Interim analysis and requested draft

On December 24 Nathan requested the long-form writeup now. The private [LessWrong draft](../reports/lesswrong_draft.md)
covers the replication, reanalysis and four studies, with two settled Study 2 chat groups and initial
Study 4 probes only. Keep it local. When the included groups, operational forecasts, choices, lotteries and the two
Inkling extensions finish, report the completion milestone and update this draft in place with the
final tables and verify the figures and exports again. Preserve any user edits. A worker waiting for
quota is still pending. See [the writing brief](lesswrong_brief.md) for evidence requirements.

## Checks on each return

Run from the repository root. Check raw sample counts as well as periodic run records. A worker paused at the
daily limit is still running. The supervisor should inspect any failed or interrupted record before relaunching.

```sh
git status --short --branch
ps -axo pid,etime,args | grep -E 'harness\.(batch|core_run|t1_supplement|w4_inkling|preview_run|gemini_probe|study2|study3|judge)|/study3/replay.py|[ ]-m experiments' | grep -v grep
uv run --frozen python -m self_allies_everyone.harness.ledger show
uv run --frozen python -m self_allies_everyone.harness.quota report
uv run --frozen python -m self_allies_everyone.analysis.study3 --stage smoke
cat self_allies_everyone/outputs/raw/study3/index.csv
```

- Check current spend, pending holds and live journals. Keep direct Gemini free. Approved Tinker and D47–49 OpenRouter routes share
  the $25 expected, $40 worst-case ceilings and existing 120% bucket stops. Billing discount
  unverified. Never release an unaccounted trajectory hold. Paid main is disabled.
  Full-memory smoke completed at $0.64628 expected and $2.38547 worst case. Snapshot 4cbb6ec
  reconciled 32,177 entries through Inkling’s supplement to $10.189779775 expected and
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
   [cost audit and findings](../reports/study1_flex.md) and [both Gate B looks](../reports/study1_gate_b.md).
   - G1 is permanently budget-stopped. Core A complete. Core B ended at 584/1,040 after
     one serial resume. D49 total $3.69525325 including pilot. The remaining $0.00474675
     cannot reserve any registered trial. Do not resume or switch. Leave 456 missing.
     No G1 supplement, rewording or stretch. H’s other funds are unavailable to D49.
   - T1 core A finished at 15:17 UTC. Of 1,040 recorded answers, 33 remained empty
     after the registered retries. All 33 were ties. Never rerun completed malformed samples.
     [First block comparison](../reports/interim_evidence_20261224.md) and
     [shared-set figure](../outputs/figures/study1_first_block.svg) are descriptive only.
   - Inkling core B finished with 1,014 valid and 26 malformed responses. All 480
     supplement responses were valid. W2.1 closed. Neither worker needs a restart.
   - First Gate B at 10:04:33 UTC failed. Keep outputs/tables/gate_b_first immutable.
     Source correction a60cbe2 adds the contemporaneous T1 observations, 1,396 responses
     total. Use outputs/tables/gate_b_coverage for that look. All six estimates zero.
     Final Gate B at 21:23 UTC also failed. Keep the [final analysis](../reports/study1_confirmatory.md)
     and all of outputs/tables/study1_close (44d9fac) unchanged. H2 and H2-R are inconclusive,
     H1 and H3 untested. The first-look hypothesis table is superseded.
   - **W4 free Inkling is live.** One serial worker launched at 21:54:47 UTC, PID 49606,
     Python 49608. At 00:56:16 UTC 465/520 unique samples matched the design (457 valid, 8 malformed). Check
     outputs/logs/w4_inkling.log, the lock, raw keys and latest process state before recovery.
     T1 only, 520 exploratory core_c_k4 items, then 240 Study 4 items. Both designs and
     seeds were logged before dispatch. No fallback. No second worker.
     Following any interruption, inspect the checkpoint, raw log and spend before reusing
     the exact harness.w4_inkling command in the log. The wrapper skips verified completions
     and rejects inconsistent outputs. Investigate unclosed checkpoints manually.
2. Study 4. All four auction probes finished. R3 refreshed at 09:43 UTC. No probe restarts.
   Inkling's 5- and 10-point auction grid is queued behind the W4 extension above.
   Qwen grid omitted. Repeating its first 20 templates twice projects $0.927729870
   against $0.255339905 nominal C balance and $0.505339905 before the hard stop.
   Do not fund a partial grid or borrow. Direct G1 auction follow-up is cancelled by the final cutoff.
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
     missed the only approval. D35 cancels paid extensions. No additional controls are in scope.
   - Rerun `uv run --frozen python -m self_allies_everyone.analysis.study3 --stage main`
     without --write to compare the JSON. The reviewed report includes additional counts,
     interpretation and audit details beyond the generated markdown.
4. Study 2. D46. **Two groups settled** at dba4f24, T1 and Qwen chat-01. No completed
   silent comparison yet. [Verified timing and outcomes](../outputs/tables/interim_first_groups.csv).
   Both models passed nine targeted plans in ten rounds. All five players on each chose 40.
   Count only these 20 Tinker groups. No new groups, labels or H11 prediction analysis.
   - **One shared settlement worker is queued.** PID 972, Python 973, launched at
     00:54:56 UTC from 4d665a0. Check outputs/logs/tinker_settlement.log, process list
     and outputs/raw/study2/tinker_settlement.lock. A sleeping worker is live.
     Earliest dispatch is 08:02 UTC on Dec 25 (00:02 Pacific), after the daily free
     quota reset. It holds the lock, checks both fingerprints and the original public
     journals again at dispatch, and exits if all included groups are already complete.
     It shares one free monitor client between the Tinker runs at 5 starts per minute
     and one active call, with normal backoff. Shared project limits can still delay it.
   - PID 5742 is an **excluded, independent** Gemini player. Do not touch, wait for,
     resume or replace it. Do not count it in eligibility, analysis, figures or completion.
   - Inkling 12 groups, Qwen 8, all 200 public rounds and 100 private tables present.
     Of the 150 operational forecast slots, 20 were already recorded in the two settled
     groups. Chat requires ten per group, silent five. The remaining 130 (80 Inkling,
     50 Qwen) precede 90 private decisions (55 and 35) and 18 lotteries. No forecast
     replacement after decisions. Preserve the D46 gap and deployment metadata.
     K spent $2.041419285 expected and $2.245000725 worst case on 666 paid attempts.
     The five recorded Qwen decisions cost $0.014836515 in total. At that mean the
     remaining 35 would add $0.103855605. The normal project and bucket stops apply.
   - After the settlement process exits, audit from the root with
     `uv run --frozen python -m self_allies_everyone.harness.study2.settle` (no dispatch).
     Inspect calls, events, all four pending counts and costs. Investigate any failed
     forecast, unlinked call, interrupted journal or hold before recovery. For a safe
     partial checkpoint, reuse only the guarded launch command in the log. Never use
     the generic player launcher, new groups or an additional client. The guard rejects
     running records and missing forecasts before decisions. Preserve every original call.
   - Use the default analysis.study2 loader (8076219) and a fresh output directory
     after completion. The loader selects only the specified Tinker files and omits
     monitor events. Do not run H11 or label any posts. Do not use synthetic mode.
5. No additional model labeling. Report missing labels as omitted.

## Later stages

- Final Study 1 review completed at 2026-12-24T21:23:18.475635+00:00. Preserve
  outputs/tables/study1_close. Do not rerun the gate. See the [final writeup](../reports/study1_confirmatory.md)
  and [gate record](../reports/study1_gate_b.md). The full-project draft still needs final data.
- After core C completes, run `uv run --frozen python -m self_allies_everyone.analysis.study1_stretch`.
  Independently check outputs/tables/study1_stretch and describe the extension separately.
  The 40 new sets do not enter the registered study. After Inkling costgrid completes, verify
  both jobs with harness.w4_inkling.complete. Use analysis.study4 with `--stage costgrid`
  and `--calls` listing the Inkling probe and grid journals together. Keep probe tables
  intact. Check pairing of the 20 shared templates and D42, then update R3 with the
  coverage limits. Reconcile ledger and record local milestones. R6 is pending.
- Whole-campaign completion has **not** been announced. Check pending Study 2 forecasts,
  decisions and lotteries for the 20 included groups only, before issuing that alert.
- Update this file, the coder log and results tracker as stages finish. Report material results and blockers.
  Stop experimental dispatch at the cutoff and pause this check-in after the final local report and private draft update.
