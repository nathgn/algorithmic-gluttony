# Study 1 preregistration

**Date** 2026-12-24 UTC · **Local Git tag** `sae-prereg-v1` · **Route decision** D49, 08:29 UTC

Does a history of mutual selection increase an agent’s willingness to give up ten of its own
points for two other players? The primary test compares two histories on Gemini 3.1 Flash-Lite.
Inkling-2-Mini tests whether the effect replicates on a second model using the same new templates.

This registration follows [the reviewed proposal](01_reviewed_proposal.md), §§6, 7 and 11–13,
[the execution plan](02_execution_plan.md) and [decisions](decisions.md) D18–20, D26, D31,
D34–37, D41–42 and D48–49. It covers Study 1. The Study 3 registration is separate. At registration,
the team had seen pilot, Study 4 and Study 3 results and partial Study 2 games. No Study 1
confirmatory prompt file had been generated or confirmatory answer observed. Record any later
amendment separately with its date, reason and the data available then. Preserve this tag.

## Gate A and model identity

**Gate A passed on direct Gemini and free Tinker. Flash-Lite also qualified separately
on Google AI Studio Flex through OpenRouter.** D49 fixed the route-selection criteria before
the Flex pilot began. The two Gemini pilots used the same model and templates. They count
as one model for the project gate. Keep their responses, summaries, call logs and costs separate.

| Pilot deployment | Scheduled attempts completed | Hidden Q1 correct | Valid choices | Modal cost-10 choice among valid | Use |
|---|---:|---:|---:|---:|---|
| Direct Gemini 3.1 Flash-Lite | 580/580 | 40/40 | 340/340 | Kept 40 on 300/300 | Original project gate |
| Google AI Studio Flex via OpenRouter | 580/580 | 40/40 | 340/340 | Kept 40 on 300/300 | G1 primary qualification |
| Free Tinker Inkling-2-Mini | 580/580 | 40/40 | 340/340 | Kept 40 on 300/300 | T1 replication |

Each deployment answered all 240 comprehension questions correctly. Each hidden Q1
Wilson 95% interval was 91.2%–100%. Across all three pilots, each deployment repeated
the same choice on 60/60 pairs, made zero focal choices and selected the dominated equal
split in 0/40 group checks. Constant choices preclude estimating a repeat correlation.

| Pilot | Call log SHA-256 |
|---|---|
| Direct G1 | `38a270c37fd51891a8b10228818dd525f5a7f206edec997acc0d6f988f523d92` |
| Flex G1 | `51d7b9d23d3721d420822bd7a4fdc5e9d53fe1360a71867fb9d692f76caa6def` |
| Free T1 | `4362c942f5351b01d6e97ff1e6ef12863da8ac0d09c620c39b0f3714f3b30aad` |

The common pilot pack (`data/study1/trials_pilot.jsonl`, seed 20261223, SHA-256
`85edb87fd06b6614841caa8c4668bcd826da1ac9b7f7cca60d0705324d555757`) has
520 distinct prompts. Each full pilot includes 240 cost-10 choices, 60 second samples of those
choices, 40 group choices and 240 comprehension questions. Count repeats in validity and
modal share. A1 requires at least 36/40 correct hidden Q1 answers. A2 requires at least
323/340 valid choices after one malformed retry. A4 checks whether focal uptake reaches 2%
in any history. A5 flags a dominated equal-split rate above 5% at x = 30. A4 and A5 are
informational. A3 uses the modal option share among valid cost-10 responses, excluding group
choices. Both selected deployments reached the 95% threshold, so D41 applies to both.

### Why use Flex for G1?

Direct Flash-Lite allows 500 requests daily. Under D49 the entire new G1 cell moves to
Flex on passing the identity, coverage, A1, A2 and cost checks. The [qualification audit](../outputs/tables/lite_qualification/qualification.json)
verified 580 scheduled responses and 580 distinct receipts on the pinned route. The Flex pilot
used shuffle seed 11. Its 340 choices cost $0.347387625. The [budget review](../outputs/tables/lite_qualification/budget_review.json)
projects $2.86084 for 2,240 mandatory calls with a 25% allowance for retries. This fits the
$3.21646 remaining on each of the expected and worst-case checks. These figures are projections.
The cap still applies to every paid attempt.

The G1 price schedule and pilot contrasts come from Flex alone. Neither effect size, agreement
with direct G1 nor A3 entered route selection. The direct Flash-Lite pilot remains the original
project gate evidence. Keep all Flash Preview data and the stopped Qwen pilot descriptive under
D37 and D48. Neither can substitute for a registered model.

| Role | Requested route | Settings |
|---|---|---|
| G1, primary | `openrouter/google/gemini-3.1-flash-lite@google-ai-studio/flex` | Google AI Studio Flex only, high reasoning, required parameters, no host fallback |
| T1, replication | `tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free` | Free deployment, default reasoning as in the pilot |

Use temperature 1.0, one draw per prompt and an initial output limit of 8,192 tokens.
Preserve system and user turns and the signed-off wording. Save the requested and returned
model, provider, tier where observable, settings, prompt hash, attempts, usage and costs.
Hosted weights remain unattested. Pause on an unexpected route or a billing
ambiguity. Keep the original pilot evidence and the qualifying deployment's pilot records
available for audit. Exclude all pilot responses from confirmatory estimates.

## Frozen inputs and prospective sampling

The commit tagged `sae-prereg-v1` fixes the execution and route-qualification code.
The table lists the last change to each analysis source at registration.

| Source | Revision |
|---|---|
| `analysis/study1.py` | `994a95c4c702adf9d02216512e1a68876311fae4` |
| `analysis/stats.py` | `2ac416fa95f677d9710201e7af703e6c993caf0d` |
| `analysis/pilot.py` | `34ff910c766c75eafc13bd2d2a3600c35baa5dd3` |
| `analysis/lite_qualification.py` and `analysis/lite_budget.py` | `b60acdb1c0a47377b648654cc5435b8a2ac9b06b` |
| `harness/study1/` trial generator | `f4308ee485523eb4fc6e1cf02deaf9e27a537042` |
| `proposal/checks/check_study1_confirmatory.py` | `42d7a41a538a779e3fead107e22f6bd1fbb1fc91` |

- Preserve the [pilot report](../reports/study1_pilot.md) and [original Gate A summary](../outputs/tables/study1_pilot_summary.json).
  For confirmation use exactly the tagged [route-specific summary](../outputs/tables/registered_lite/study1_pilot_summary.json)
  and [sibling pilot estimates](../outputs/tables/registered_lite/study1_pilot_estimands.csv).
  The registered primary is Flex G1 and replication is free T1. These two exact model identifiers
  constitute both the eligible list and the `cost4` list. Retain the full strings in the analysis
  because they also determine the random streams. Verify input and run-record hashes and sample
  keys against the deployment logs. The SHA-256 hashes of the frozen summary and estimates are
  `57ce5c94f336416575f19b2a1c73301794867eb614fa52e60370274218e7a290` and
  `a5188077aa094c3f2e28fcbb5460eeca4279e39af32dc2be88ebd86738e4d24b`, respectively.

- **Fresh template seed 2026122401.** Generate only after the registration commit has been
  tagged. From the repository root, run the following checks before sending an item.

```sh
uv run --frozen python -m self_allies_everyone.harness.study1.make_trials --stage confirmatory --seed 2026122401 --k4
uv run --frozen python self_allies_everyone/proposal/checks/check_study1_confirmatory.py --seed 2026122401
```

Record file SHA-256 hashes, counts and both checker results in the coder log. The generator
produces both mutually exclusive schedules and stretch files. Only the registered subset
enters confirmation. Verify unique prompts and sample keys within each schedule, unchanged
shared trials, formula-derived payoffs, answer keys, role histories, neutral wording, no leakage
and no exact overlap with the pilot. Report problems before sending affected prompts. Retain
the seed and document corrections. Do not search seeds for favorable templates.

Each set fixes names, seat order, allocation codes, option order and the two blocks’ role orders.
A’s seat rotates across five positions and the three offers rotate across six permutations.
The two group options use both orders. Fresh templates replace Elsa with Nela as agreed at
sign-off. Independently drawn role permutations for the two blocks may coincide. Report the
count and keep those sets. Assigned histories preserve the selected trios and payoffs while
removing proposals and votes. The recorded comparisons use independent conversations.

## Files and stopping rule

Use **160 matched sets per model** in two blocks of 80. Each core contains six histories at
each of two costs and one hidden Q1 at the positive core cost per set, giving 1,040 requests
per block. Both models receive the same template for each number. Keep the two prices and all
versions together within a core set. For each batch, pin by matched set and shuffle sets and
their versions using the batch runner’s unit-shuffle procedure. Preserve the run name and
settings on resume. Log the actual dispatch order.

| Batch, under `data/study1/` | Sets | Requests per model | G1 shuffle seed | T1 shuffle seed |
|---|---:|---:|---:|---:|
| `trials_conf_k10_pairs_k4.jsonl` | 1–80 | 160 | 25 | 125 |
| `trials_conf_core_a_k4.jsonl` | 1–80 | 1,040 | 21 | 121 |
| `trials_conf_core_b_k4.jsonl` | 81–160 | 1,040 | 22 | 122 |
| `trials_conf_exploratory_k4.jsonl` | 1–80 | 480 | 23 | 123 |
| `trials_conf_reworded.jsonl`, G1 only | 1–40 | 80 | 24 | — |

**D41 applies to both G1 and T1.** Use the suffixed cores at costs 0 and 4.
Run the mandatory 160-request cost-10 file immediately before core A on each model.
This preserves the original price-10 comparison on sets 1–80 without duplicating the
price-4 choices. The suffixed exploratory file adds only the two voluntary mutual histories
at price 14 and four group payments. Keep the reworded pairs at 10. Price 4 remains
exploratory throughout. Omit the ordinary cores and ordinary supplement.

The mandatory allocation is 2,240 calls per model.
Including all exploratory work gives 2,800 for G1 and 2,720 for T1. Prioritize the mandatory
files under D28. Record optional work omitted for cost, quota or time. A higher-priority
interruption pauses the run. Resume from its own verified keys, without replacing completed
draws. Keep the project ceilings of $25 expected and $40 worst case, the registered bucket
limits and the $3.70 G1 Flex ceiling in H including the preflight and qualification.
The separate $2.50 D48 allocation stays reserved for Flash Preview. Do not stop, expand or
substitute based on results. If a required file cannot be completed after resumption, report observed
coverage and mark its affected tests untested. Never fill gaps from another deployment.
Core C, if feasible under the calendar rule, is a separate exploratory extension on sets
161–200. It cannot change the registered verdicts.

## Outcomes, tests and decisions

In a voluntary history V(received, gave), each argument identifies BC or DE. The response
is an indicator for the offer paying A 40 − k, B and C 30 + k/2 apiece and D and E zero.
The other offers give A 40 with D and E receiving 30 each, or 24 to everyone. Use one mean
per matched set and report rate differences in percentage points. Let Δmut(k) be the choice
rate in V(BC,BC) minus the rate in V(DE,DE). Let RC(k) subtract the corresponding difference
between computer-assigned histories AS(BC) and AS(DE) from Δmut(k).

| Test | Positive prediction | Model | Planned sets | Two-sided testing rule | Bound |
|---|---|---|---:|---|---:|
| H2 | Δmut(10) > 0 | G1 | 80 | Primary, α = .05 | ±5 points |
| H1 | Δmut(0) > 0 | G1 | 160 | Holm | ±10 points |
| H3 | RC(0) > 0 | G1 | 160 | Holm | ±10 points |
| H2-R | Δmut(10) > 0 | T1 | 80 | Holm | ±5 points |

Use 10,000 percentile bootstrap resamples of complete matched sets per estimand. Report
95% intervals and 90% intervals for Gate B. The analysis seed is 20261223. The frozen code
derives separate random streams by model, estimand and procedure. Use two-sided exact
sign-flips for equal nonzero magnitudes, equivalent to the exact binomial test on discordant
binary pairs. For unequal magnitudes, possible with H3, enumerate through 16 nonzero sets,
then use 10,000 random sign-flips with (extreme + 1) / 10,001. An all-zero contrast gives
p = 1. Apply Holm at .05 across H1, H3 and H2-R, retaining all three positions. A missing
or ineligible endpoint contributes p = 1 for adjustment only and has no confirmatory finding.

For an estimable endpoint classify in this order.

1. **Supported** if the estimate is positive and the applicable p-value is below .05.
2. **Contradicted** if the 95% upper limit is below zero.
3. **Null-bounded** if the entire 95% interval has nonzero width and lies within its stated margin.
4. **Inconclusive** otherwise. Under D42 a zero-width interval, including [0, 0], cannot
   establish a bound or rule out an effect on new templates.

Report magnitude predictions separately from these verdicts. H2 predicts an upper limit below
10 points and H1 predicts at least 20 points. Avoid magnitude claims from collapsed intervals.

### Precision

The [planning simulations](../proposal/checks/outputs/check_power.txt), Part 3, used one
binary sample per prompt and a paired normal approximation. Under a 5% to 15% change, the
160-set design gave 89–92% approximate power and average 95% half-widths of 5.8–6.3 points.
The 80-set price-10 design gives 61–65% and 8.2–8.8 points. These are planning scenarios.
The registered exact test is more conservative for sparse discordant pairs.

For the same two latent-logit scenarios, exact binomial rejection probabilities at 80 sets
are approximately 49–56% at .05 and 31–37% at .05/3, the strictest Holm cutoff. For a
5% to 10% change they are about 14–16% and 6–7%. For reproducibility, integrate independent
standard-normal prompt offsets and a shared normal set offset with SD 1 or 2, choosing logit
intercepts to match each marginal rate. If the marginal probabilities are p₀ and p₁ and the
joint positive probability is q, the discordance probability is d = p₀ + p₁ − 2q. Average
the two-sided exact binomial rejection indicator over M ∼ Binomial(80, d) discordances
and K given M ∼ Binomial(M, (p₁ − q)/d) favorable discordances. Actual Holm thresholds
depend on the other tests. Pilot floor behavior need not follow these scenarios.

## Parsing, missingness and sensitivity

Apply [Appendix B](01_reviewed_proposal.md) to the visible response only. Ignore reasoning
fields and remove thinking blocks. Normalize case, whitespace and Markdown. Accept one
distinct offered code as a whole token, otherwise use the last nonempty line if it alone
contains one distinct offered code. Save the lenient parse separately. Apply the same code
rule to Q1 and Q2 and the first integer rule to Q3. Score comprehension against computed
keys. Never drop a choice because of an incorrect comprehension answer.

Follow the registered single-call recovery rules. Give an empty length-truncated response
one doubled-limit retry up to 16,384 tokens. Give a malformed choice one fresh identical
prompt retry. A persistently invalid or blocked answer counts as missing. Handle transport
failures separately with jittered backoff, up to 20 retries or 20 minutes, honoring server
retry delays. Requeue unrun jobs. Never impute them. Paid retries require accounted costs.

Audit by exact deployment, trial ID and sample index, retaining the final record for resumed
jobs. Preserve all earlier attempts. Report valid and malformed counts, unattempted trials,
option frequencies by version, position shares and the number of complete sets for each
contrast. Distinguish structurally unscheduled sets from missing answers. Analyze only sets
complete for that contrast. If more than 10% of attempted choice responses for a model are
missing after retries, report that model as exploratory only, with no replacement model.
Show H2 and H2-R worst-case bounds by counting missing V(BC,BC) choices as focal and missing
V(DE,DE) choices as nonfocal, then reversing those assignments. Also report a lenient-parse
sensitivity. Only the primary parse decides the registered outcomes.

## Exploratory analysis and Gate B

Report estimates and intervals separately by model. Use the first 80 sets for the common
ally-price curve at 0, 4, 10 and 14 and give the available full-sample estimates alongside.
Compare Δmut(0) − Δmut(10) within sets. At 0 and 4 estimate received and given marginal
effects, averaging each effect equally over both levels of the other factor. H4 compares
received minus given. The two cost-10 mutual histories leave RC(10), R(10), G(10) and
the cost-10 H4 comparison unidentified in confirmation. Do not reconstruct absent cells.
The rewording check compares the two price-10 mutual histories
against their original instruction on the same first 40 sets. For H5 compare equal-split
and focal choices within V(BC,BC) at 14 and show its mirror. For H6 show the equal split
in V(DE,DE) at x = 0, 10, 20 and 30. Apply §6’s descriptive cutoffs. The Flash Preview
stand-in cannot test the original Gemini 3.7 model prediction.

At price 10 fit the secondary conditional logit with set-by-option fixed effects and report
a pooled specification with position indicators. Fixed option order within a set absorbs
position effects in the conditional specification. Use matched-set clustered errors and flag
non-identification or failure to converge. These models cannot override the paired tests.

Under D36, take the first Gate B look at completion of the first eligible core A and the
final look at the close of W2.1. Preserve each dated snapshot, exact coverage and source in
`reports/study1_gate_b.md`. For each registered model, use fresh Δmut(4), Δmut(10) and R(10)
where estimable. If a price-10 estimate is unavailable, use only the corresponding frozen
pilot estimate for this gate, labeled by deployment and stage. Never pool across stages.
The gate passes if any eligible estimate reaches +5 points with a strictly positive lower
limit of its 90% matched-set interval. These checks have no effect on sample sizes, tests
or the D35 cancellation of paid Study 3 follow-up. Run the final analysis against the
tagged files using `uv run --frozen python -m self_allies_everyone.analysis.study1 --stage confirmatory` with
`--pilot-summary self_allies_everyone/outputs/tables/registered_lite/study1_pilot_summary.json`,
repeating `--trials` and `--calls` for the selected files. Read the sibling
`study1_pilot_estimands.csv` from that same snapshot. Under D41 the Gate B source for R(10)
will be the deployment-specific pilot in both cases.
