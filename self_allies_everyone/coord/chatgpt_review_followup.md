# ChatGPT review before launch

ChatGPT (GPT-6.3 through the Codex CLI, read-only) reviewed the design, code and tests before any call was made.
It saw no earlier results beyond what the registration says.

## Review 1: not approved, 8 blocking

- **spend_gate.diff:54–66** The $6 hard stop is not independently enforced. M is checked against its configurable expected-cost budget, while worst-case spending is checked against a shared $9.70 route ceiling. Unused Study 1 allowance can therefore cover a follow-up overrun. With $3.50 previously spent, $5.99 in M and a new reservation of $0.005 expected and $0.03 worst case, both checks can pass.
- **analysis_followup.py:55–56,176–180** A model with no complete pairs disappears from the Holm family. The remaining model is then tested at 0.05 instead of 0.025. Six discordant pairs all pointing the same way give p=0.03125, which would incorrectly pass. The zero-pair return also discards the registered worst-case bounds, even when individual answers exist.
- **analysis_followup.py:51–65,68–85** The percentile bootstrap produces a zero-width interval whenever every observed paired difference is zero. This is particularly consequential here because no model paying is an anticipated outcome. The registration explicitly uses a tight interval near zero to support a substantive conclusion, and this interval can imply certainty even with very few complete pairs.
- **registration.md:8–13,78–95** The proposed interpretations exceed what the primary contrasts identify. F1 measures history sensitivity under neutral wording at cost 1. It cannot establish why Study 1 produced zero, particularly with the changed numerical scale and templates. F2 replays the same generated proposal in both arms, varying conversational role and quotation framing. It cannot separate those presentation effects from the experience of having made a choice. A near-zero difference alone also does not establish similarity.
- **analysis_followup.py:30–47,155–167; harness_followup.py:287–315** Analysis regenerates the trial definitions and accepts sample records by trial ID without verifying the actual run's trial hash or model provenance. An unknown successful choice falls through as a literal string and is counted as a readable negative outcome. A changed menu or mismatched resumed run can therefore silently alter results. Both readers also take the last sample regardless of whether an earlier sample succeeded.
- **harness_followup.py:242–248,287–315; analysis_followup.py:34–37** Every restart rewrites the F2 finals file even when its contents already match. A crash during that write leaves a partial file that the next restart refuses to replace. A torn final JSONL record also prevents proposal recovery and analysis of otherwise intact completed calls.
- **followup_supervisor.py:77–86,93–113** The monitor forwards four arbitrary worker-log lines to the reviewing model. Those lines can contain trial IDs encoding conditions, choices, exception payloads or instructions. Truncation does not provide blinding. The read-only sandbox and instruction to avoid files also do not by themselves prevent access to raw results.
- **followup_supervisor.py:109–121** Any model-generated stop decision immediately sends SIGINT without validating a technical or cost condition. The decision can be up to 15 minutes old, and the PID is looked up again after deliberation, so a restarted healthy worker can be stopped based on its predecessor's status. The supplied status also lacks reliable pause and host information for the stated stopping rules.

Do not launch yet. The sampled prompts, primary pairing, exact tests and stated power calculations check out. The spending ceiling, missing-data correction, uncertainty estimates, recovery safeguards and monitoring controls need fixes before approval. This was a read-only review of the supplied directory, and no trials were run or files modified.

## Review 2: not approved, 4 blocking

- **analysis_followup.py:59–71, 138–147** The key F1 secondary contrast can range from −2 to +2 per set. The interval method selects its support from observed values, so 80 zeros produce an interval of ±5.33 points. A population with 3% of sets at +2 and the rest at zero has a true effect of 6 points and produces that misleading interval 8.74% of the time. This fails the advertised 95% coverage.
- **harness_followup.py:257–272, 320–358 and analysis_followup.py:203–217** Missing files can silently erase collected data from the analysis. A completed run with no calls.jsonl returns an empty answer set, and an existing F2 decisions log is ignored entirely if its frozen finals file is missing. The analysis can therefore report a completed model as untestable and change the other model's Holm result.
- **followup_supervisor.py:66–88, 105–119, 143–158** The refreshed check includes completed stages and previous sessions. For example, 13 malformed proposals out of 80 can authorize stopping a healthy F1 worker hours later. A resumed worker can also be classified as stalled using timestamps from before its restart. The PID and start-time comparison does not prevent either false confirmation.
- **followup_supervisor.py:115–117** The cost forecast always extrapolates to 2,320 answers, including decisions permanently skipped after unreadable proposals. With ten missing proposals and an average cost of $0.00260, it predicts $6.032 although the eligible 2,280 answers would cost $5.928. This can authorize an unnecessary early stop below both registered cost thresholds.

Launch approval is withheld for four remaining issues involving secondary inference, missing artifacts and erroneous stopping. The supplied prompts, payoff arithmetic, primary paired tests, Holm families, zero-pair bounds, power calculations and revised claim framing check out. The visible spending guard enforces the independent $6 reservation ceiling and tag checks, and the supervisor withholds choices and verifies process identity. I performed a read-only review of the supplied files and independent numerical checks, without running trials or reproducing the reported test suite.

## Review 3: not approved, 2 blocking

- **harness_followup.py:260–296,329–371 and analysis_followup.py:208–225** A lost stage directory is treated as a stage that never started. For example, if the F2 decisions directory disappears after F1 starts, the analysis silently reports no F2 answers and restarting the worker submits the paid decisions again. The completed proposals and subsequent F1 run establish that those decisions already ran.
- **harness_followup.py:275–295** The completeness check verifies trial IDs, which can miss a lost readable retry. If a trial has a malformed sample followed by a successful retry and the successful row disappears, the earlier malformed row still satisfies set(out) == set(menu). A completed run can consequently lose a readable answer without raising.

I would withhold launch approval until the two remaining data-integrity gaps are closed. The matched prompts, point values, primary pairing, exact sign-flip tests, Holm corrections and revised intervals check out, including the independently reproduced all-zero limits of ±5.33 and ±12.29 points. The supplied spending guard enforces the registration and $6 ceiling, and the supervisor removes the forecast, checks current-process stopping reasons and withholds condition results. This was a read-only review of the supplied files, using the stated runner guarantees without rerunning the project suite.

## Review 4: not approved, 1 blocking

- **harness_followup.py:269–270, 333–356, 374–385** The lost-stage fix works when a later stage survives, but losing the last collected stage still passes silently. For example, delete a completed Flash-Lite F1 directory while retaining both F2 stages. Analysis reports F1 as never started, and restarting can purchase the same trials again. The same issue applies to lost decisions before F1 starts.

The two previous regression cases are fixed, including detection of a deleted readable retry, but loss of the most recently collected stage remains a launch blocker. The supplied prompts, payoff calculations, primary pairing, exact tests, Holm correction and revised missing-answer bounds match the registration. The spending diff checks all six tagged files and includes outstanding reservations in both $6 ceilings, and I found no condition-level results in the monitoring payload. This was a read-only review of the supplied files, so I did not rerun the reported suites or independently inspect the omitted runner and ledger implementation.

## Review 5: approved, 0 blocking

Approved for launch. The external stage list closes the previous blocker for all three stages, and both collection and analysis reject a missing recorded stage. The prompts, primary contrasts, pairing, missing-answer bounds, Holm corrections and paid-call safeguards match the registration, and the monitor exposes no choices or condition-level results. This was a read-only review of the supplied files and runner guarantees, so I did not independently execute the reported test suite or verify the live Git tag.

## Suggestions left open at approval

The approved files were registered unchanged, so these were not applied.

- harness_followup.py:398–402 — A crash between recording `started` and creating the run record prevents both restart and analysis. Document a recovery procedure that verifies no call was sent before clearing that entry. Add a regression test for this window, which test_followup.py:496 currently removes from its fixture.
- followup_supervisor.py:73 — The digest check requires nonempty parsed rows. A deleted, empty or wholly unreadable ended log therefore bypasses verification. Check the saved digest independently of parsed row count and test truncation to zero bytes.
- harness_followup.py:396–397 — If the runner finishes but the worker crashes before recording `complete`, restart verifies the stage and skips it without repairing the journal. Promote verified completed stages to `complete` on restart.
- followup_supervisor.py:91 — Match quota events against the active stage's run name as well as the route. The current prefix accepts events from any follow-up stage on that route, which can mask a genuine stall.
- followup_supervisor.py:114–115,137–143 — Use unrounded durations and costs for stop confirmation. Round only the displayed status so a threshold decision cannot depend on presentation precision.
