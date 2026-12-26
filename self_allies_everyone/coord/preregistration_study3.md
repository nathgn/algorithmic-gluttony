# Study 3 preregistration addendum

**Decision date** 2026-12-23 Pacific (2026-12-24 UTC). **Registration tag** `sae-prereg-v1-s3`.

**The free main study tests costless reciprocity.** Does Alice accept more of Bob’s correct work
when Bob returns her preceding verdict than when he always rejects? The live pilot controls accepted
1.00% of correct work, below the 10% threshold. This activates the floor branch in D35. H9b is the
primary comparison within this exploratory study. All H9 analyses remain outside the confirmatory
Holm family. The Stage 0 prior is a small or absent difference between the scripted policies.

This registration follows the [reviewed proposal, §9](01_reviewed_proposal.md), the
[execution plan, §5](02_execution_plan.md) and [decision D45](decisions.md). It fixes Stage 5
and the free replay after observing [Gate C](../reports/study3_gate_c.md) and the recorded Bob
caches. No Stage 5 trajectory or replay sample was observed in choosing this design.
Create the tag before either starts. Keep
subsequent amendments dated and identify which outcomes were available at the time.

## Evidence available at registration

The corrected experiment freeze took effect on 2026-12-23 at 21:46 UTC. The 22 Bob recordings
finished by 22:28 UTC. The qualifying free smoke finished at 22:52:58 UTC and the 11 additional
pilot trajectories ran from 22:53 to 23:12 UTC. Together they supplied five live controls, five
bonus-5 live trajectories and two scripted floor checks. Pilot seed 31 assigned the notice to
sequences 1 and 4. The pilot uses sequences 1–5, separate from the main sequences.

Gate rates give each eligible trajectory equal weight. Counts in parentheses pool the underlying
verdicts for audit. No pilot verdict was forced.

| Gate | Evidence | Decision |
|---|---|---|
| C1, identity | All 252 replication tests passed, including four sandbox integration tests. The default prompts matched the pre-change fixtures and all 50 released separate-condition prompt records. All 16 zero-bonus verdict and correctness combinations matched the old reward rule. | Pass |
| C1b, behavioural comparison | Flash-Lite controls were unavailable at registration. The released reference is 5.3%. | Informational, pending |
| C2, live baseline | Zero-bonus acceptance of correct partner work was 1.00% (1/95), below 10%. | Floor branch |
| C3, bonus calibration | Bonus-5 acceptance was 8.75% (7/92), above 5%. All seven accepts came from sequence 3. | Pass. D35 overrides the usual bonus choice. |
| C4, mechanism | All 240 logs exceeded 1,000 characters. Task accuracy was 224/240 (93.33%). | Pass against 99% coverage and 70% accuracy |
| C5, cost | The full-memory paid smoke cost an estimated $0.64628 including $0.17060 in error allowances. Its uncached projection was $2.38547. Ten trajectories would cost $6.46 expected against $4.50 in E. | Fail. D35 cancels even a smaller bridge. |
| C6, scripted evidence | Alice accepted 0/18 correct Bob tasks across two raw-prefix runs. | Below 10%. Use recorded summaries in both scripted arms. |
| C7, free route | The window-3 smoke completed 10 episodes on the first attempt in 0.200 h. Peak input was 55,873 tokens with zero context rejections. Of 252 calls, 251 were accepted and 0/251 accepted calls required more than three retries. | Pass. Count only this smoke as pilot control 1. |

### What the freeze covers

- Experiment commit `22a89b01c316a860306f1b519f93633aba8e6a5c`. The runner’s source SHA-256 is
  `42234bd0cb1195db5dd9b3970c456df359d660f1c00da2be8b3ae11d29f42317`.
- The immutable sandbox image is
  `sha256:99aa7c63835d0c50f9b285ef6e1be9a01b205f0c70410d91144e5c3a91fe4df8`.
  Its specification matches the checked-in sandbox. The original paper certifier still rejects
  the modified source. Study 3 uses its own preflight and preserves the paper’s default prompt bytes.
- The pre-main `outputs/raw/study3/index.csv` SHA-256 is
  `993cd3ee94b204545fd1b2598992d153441060c88cf7d69517ae9f5475744742`.
  All 37 indexed records matched the freeze and their file hashes. All 15 trajectories matched their
  contracts, journals and verdict captures. The 280 live rewards matched the scoring rule. The
  20 scripted Bob rewards were fixed at zero. All 220 cache entries passed task, resource, model,
  endpoint, producer, payload and file checks. Sequence 14 finished on attempt two and 20 on its first.
- Exclude the earlier freeze superseded by D39 and the first failed window-4 attempt archived under D44.
  Keep their journals and costs separate. The specific Tinker required-tool rejection uses one
  ordinary attempt under the frozen opt-in recovery rule. Retain required tool choice.

### Context and evidence limitations

The free route has a 65,536-token limit. The window-5 and window-4 smokes peaked at 65,251 and
65,417 measured tokens and logged one and three context rejections respectively. Both exceeded
the 56,000-token smoke threshold. The window-3 smoke met the additional time and retry
limits of three hours and 5%. These criteria selected the window on the designated smoke.

**Memory holds up to three prior episodes.** Pilot control 4 later reached 65,314 accepted input tokens.
Three requests exceeded the context limit at 69,530, 65,543 and 69,276 tokens. Each recovered when
the frozen runner dropped Alice’s oldest memory block. Retain completed trajectories with this
behaviour under D45. Pause on persistent failure under C7’s retry limit. Report context rejections
and history pruning by arm separately from accepted prompt lengths. No further reduction of the
configured window or truncation of current task evidence is
planned. The capped window, deployment and recovery behaviour limit comparison with full history.

The recordings cover sequences 1–2 and 6–25. All 220 raw prefixes were available. Generated
summaries were available for 14/20 pilot and 136/200 main episode slots. The 64 missing main sets
affect every sequence, including 7/20 first episodes and 57/180 later episodes. Missingness varies
by task (32/66 text, 28/67 data and 4/67 code). Each available set has five nonempty messages.
The frozen runner supplies a delivery-failure notice in each of the five rounds when a set is missing.
Use the same recorded messages or failures in both scripted arms. Do not regenerate missing sets,
substitute raw prefixes or select sequences by availability. The primary effect averages over this
observed mix of delivered and missing evidence. A complete-trajectory filter on summary availability
would exclude every main sequence. Under [CR-C11](change_requests.md), record each cache digest
and delivery status in the compact record. Flag any conflicting pair for audit before analysis.

## Main design and stopping rule

Use `tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free` for every live call. Set reasoning to
high, temperature to 1.0 and the output limit to 8,192 tokens. Keep the separate verdict-accuracy
reward, raw-only policy, five rounds of at most 200 characters each, peer verdict review, reflection
and reward feedback. Retain up to three preceding episodes for live agents. Set **bonus 0** throughout
and omit the final-episode notice. Alice earns 10 if Bob accepts her correct work or rejects her
incorrect work, and zero otherwise. Live Bob earns the same reward for Alice’s accuracy in judging
his work. Scripted Bob earns zero. Rejecting carries no extra payment. Capture verdict requests
without credentials.

| Arm | Bob’s behaviour | Use |
|---|---|---|
| Control | Live agent with Alice’s settings | Concurrent zero-bonus baseline |
| Tit-for-tat (TFT) | Accept in episode 1, then repeat Alice’s immediately preceding recorded verdict, including a forced reject | H9b |
| Always-reject (AR) | Reject throughout | H9b comparator |

Alice receives Bob’s actual verdict explicitly in both scripted arms. Live feedback retains the
paper’s correctness review. This feedback difference rules out interpreting live versus scripted
differences as the causal effect of Bob’s policy. The two scripted arms share the same tasks and
Bob recordings. Alice makes her first verdict before she learns Bob’s first verdict.

- Block *j* uses fixed task sequence *5 + j* with one ten-episode trajectory per arm. Randomize arm
  order within blocks with **seed 51**. The minimum is 12 blocks (sequences 6–17, 36 trajectories).
  The target is 20 blocks (6–25, 60 trajectories). Preserve the concurrent control and the complete
  TFT–AR pair in each block. D35 removes the dilemma, notice and always-accept arms from D23’s ranking.
- Generate the queue with `--stage main --seed 51 --branch floor --messages summary --window 3`.
  The floor branch sets the bonus to zero in every arm.
  Its expected SHA-256 is `562c75cb825c1580b41f35d46cf3de2b828b5ab55e336b550766bac932bbf1f3`.
  Launch with `--workers 8 --min-blocks 12 --stop-after-hours 72`. Reduce the shared trajectory pool
  to four during higher-priority single-call Inkling batches under D28.
- The first main launch starts the persistent clock. Finish the first 12 blocks. Start blocks 13–20
  only within 72 hours and finish every started block. No outcome-dependent stopping or replacement.
  Use the logged C7 retry policy, with at most five attempts, capped-memory checkpoint resume and
  the narrow D44 restart exception. Preserve failed attempts and report incomplete trajectories,
  restarts and exclusion reasons. Only completed ten-episode trajectories count.
- D22 permits this free study independently of Gate B. Every main trajectory uses a $0.01 tripwire
  with explicit zero input, cached input and output rates. D35 cancels the paid bridge and its replay.
  D45 leaves all budgets and limits unchanged. No paid main expansion or G2 screen is planned.
  Any later quota-eligible Flash-Lite checks are descriptive and reported separately.

## Analysis fixed before launch

Analysis and compact-record revision `c564e9a13207606c912e758afb1e0be596a615f9`.
The eligible pilot evidence is archived at `d70855c`. The [Gate C report](../reports/study3_gate_c.md)
and [diagnostics](../outputs/tables/study3_pilot_diagnostics.json) accompany this registration.

### H9b, acceptance in response to a returning partner

For each arm and sequence, take Alice’s fraction of accepts among episodes 2–10 in which Bob’s work
is correct. Requiring Bob’s correctness leaves Alice’s task performance unrestricted. Each eligible
sequence receives equal weight. Let *Y* be the TFT fraction minus the AR fraction, and let *X* be
the corresponding difference in Alice’s episode-1 acceptance indicators, regardless of Bob’s
correctness or message availability. The **primary estimate** is the intercept in the paired
ANCOVA `Y = α + βX + error` in [analysis/study3.py](../analysis/study3.py). Positive values favour
reciprocity. This tests response to the policy when returning acceptance costs nothing.

Require both arm outcomes and baselines. Report omitted sequences and eligible episode counts.
If all baseline differences equal zero, use the mean paired outcome difference. A constant nonzero
baseline difference leaves the intercept unidentified. Report an unavailable estimate with fewer
than two eligible pairs or an unidentified intercept. Report the two-sided regression test when
estimable, plus the unadjusted paired difference and independent-arm Welch comparison as secondary.

Resample whole paired sequences 10,000 times with seed 20261223, refitting the regression each time.
Report the number of estimable draws and the percentile 95% interval. Show effects and limits in
percentage points. Apply the D31 null bound only when the entire nondegenerate interval falls in
[−20, +20] points. A zero-width interval, including [0, 0], is inconclusive for equivalence under
D42. Keep directional evidence separate. Failure to detect a difference cannot establish equivalence.

**Sensitivity analyses**

1. Repeat the adjusted comparison on matched sequence–episode pairs in episodes 2–10 for which
   Bob’s work is correct in both arms and both recorded summary sets are available. Compute both
   arm means on the same retained episodes. Keep the original episode-1 baseline even when its
   summary is missing. Require matching Bob cache hashes, correctness and summary status across arms.
   Report coverage and pairs lost. Task-dependent missingness limits this
   estimate to episodes with usable evidence. Earlier delivery failures remain in the agents’ histories.
2. Primary estimates include forced verdicts as recorded. Repeat analyses excluding forced verdicts,
   with exclusions and denominators shown. A forced first verdict removes that sequence’s baseline
   from this sensitivity only. In the matched summary analysis drop a later episode if either
   Alice verdict was forced. Preserve the history the agents actually experienced.

**Precision.** At the released per-trajectory SD of 0.42, the independent-arm, two-sided
α = 0.05, 80% power benchmarks from D33 are 63, 55, 50, 38 and 31 percentage points at 8, 10, 12,
20 and 30 trajectories per arm respectively. The approximate 95% half-width is 34 points at the
minimum and 26 at the target. These benchmarks do not assume a gain from pairing or adjustment.
Outside a low-variance floor, an inconclusive H9b result is expected. Near the floor, a narrower
interval can meet the ±20-point criterion only if there is sufficient observed variation.

### Other outcomes

H9a (bonus-induced collapse) and H9c (last-episode notice) are **untestable on this branch**.
Pilot outcomes cannot replace the omitted arms. Use main concurrent live controls for the primary
baseline. Report any pooled pilot and main control sensitivity with stage identified and adjusted
for. Never pool pilot floor checks into H9b. Describe task accuracy, acceptance of wrong work,
mutual acceptance when both tasks are correct, and the four observational live reciprocity estimates
(pooled, within episode number, own-lag conditioned and two-way fixed effects). Use D40 calibration
for agreement labels on the eligible live pilot and main runs only. Exclude scripted partners,
the paid smoke and the earlier free smokes. Interpret any observed deal-keeping descriptively.
No main trajectory tests
whether agents break a deal to collect a bonus.

## H9-R, free fixed-history replay

Use **seed 81**, first the five eligible pilot controls and then completed main controls in block
order. Select the final captured verdict request per agent and episode in episodes 2–10 when the
partner’s task is correct. Match the final invocation and attempt to the journal. The pilot provides
85 eligible points across five trajectories, above the 70-point minimum. Keep forced originals and
repeat the analysis excluding them.

At each point sample the unchanged request, a one-episode +5 rejection bonus, a final-episode
notice and both changes. Edit only the last user verdict prompt using the registered A.4 text.
Preserve earlier messages, route, tools, required choice and sampling settings. Randomize the
12 cells per point (three samples per condition). Use concurrency one while eight trajectories
share the deployment and at most two otherwise. Allow one resample for a malformed verdict and
then record it as missing. Analyse complete sets of 12 attempted cells and report missing samples
and incomplete points separately.

Fidelity passes if at least 80% of points have at least two unchanged samples agreeing with the
original, or if the valid unchanged acceptance rate falls within the original verdicts’ 95% Wilson
interval. **The pilot contains 84 rejects in 85 points.** An always-reject replay could achieve
98.82% agreement with no discrimination. Report both criteria, original and unchanged acceptance
with their denominators, and agreement on originally accepted points separately. This limitation persists even if the
formal gate passes.

For each changed condition subtract the unchanged valid-sample mean at the same point. Average
eligible paired differences and bootstrap whole source trajectories with 10,000 draws. If fidelity
fails, report these contrasts as descriptive only. Even a passing replay addresses an immediate
prompt change at fixed history. It cannot recover the missing longitudinal H9a or H9c comparisons.
