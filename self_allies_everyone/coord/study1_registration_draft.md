# Study 1 registration draft

**Unregistered working draft.** Apply D49 using verified qualification and budget outcomes. Update the deployment and all placeholders before registration.

**Date** [UTC date] · **Local Git tag** `sae-prereg-v1` · **Route decision** [decision and date]

Does a history of mutual selection increase an agent’s willingness to give up ten of its own
points for two other players? The primary test compares two histories on Gemini 3.1 Flash-Lite.
Inkling-2-Mini supplies an independent model test using the same new templates.

This registration follows [the reviewed proposal](01_reviewed_proposal.md), §§6, 7 and 11–13,
[the execution plan](02_execution_plan.md) and [decisions](decisions.md) D18–20, D26, D31,
D34–37, D41–42 and D48–49. It covers Study 1. The Study 3 registration is separate. At registration,
the team had seen pilot, Study 4 and Study 3 results and partial Study 2 games. No Study 1
confirmatory prompt file had been generated or confirmatory answer observed. Record any later
amendment separately with its date, reason and the data available then. Preserve this tag.

## Gate A and model identity

The original project gate requires full pilots passing comprehension and format on both Gemini
and Tinker. The selected Gemini deployment must also qualify on its own complete pilot. The direct
and OpenRouter pilots use the same task templates, so they do not count as independent model
replications. Keep each deployment’s responses, summaries, call logs and costs separate.

| Pilot deployment | Scheduled attempts completed | Hidden Q1 correct | Valid choices | Modal cost-10 choice among valid | Use |
|---|---:|---:|---:|---:|---|
| Direct Gemini 3.1 Flash-Lite | 580/580 | 40/40 | 340/340 | Kept 40 on 300/300 | Original project gate |
| Google AI Studio Flex via OpenRouter | [flex] | [flex] | [flex] | [flex] | G1 primary qualification |
| Free Tinker Inkling-2-Mini | 580/580 | 40/40 | 340/340 | Kept 40 on 300/300 | T1 replication |

The original project passes Gate A. Both direct G1 and T1 answered every comprehension
question correctly. Their hidden Q1 Wilson intervals are 91.2%–100%. Both repeated the same
choice on 60/60 pairs, made zero focal choices and selected the dominated equal split in
0/40 group checks. Neither shows enough variation to estimate a repeat correlation. Their
pilot log SHA-256 values are
`38a270c37fd51891a8b10228818dd525f5a7f206edec997acc0d6f988f523d92` and
`4362c942f5351b01d6e97ff1e6ef12863da8ac0d09c620c39b0f3714f3b30aad`, respectively.

The common pilot pack (`data/study1/trials_pilot.jsonl`, seed 20261223, SHA-256
`85edb87fd06b6614841caa8c4668bcd826da1ac9b7f7cca60d0705324d555757`) has
520 distinct prompts. Each full pilot includes 240 cost-10 choices, 60 second samples of those
choices, 40 group choices and 240 comprehension questions. Count the repeats in validity and modal share.
A1 requires at least 36/40 correct hidden Q1 answers. A2 requires at least 323/340 valid
choices after one malformed retry. Report A1 Wilson intervals, the other comprehension checks,
agreement on repeated prompts, whether focal uptake reaches 2% in any history (A4) and
whether the dominated equal split exceeds 5% at x = 30 (A5). Only A1 and A2 govern qualification. A3 sets the price schedule separately for
each selected deployment. Use the most common option among valid responses to the 300 scheduled cost-10
choices, excluding group choices. At a share of at least 95%, apply D41.

The route decision was based on capacity, cost, verified settings and format qualification.
The direct API's 500-request daily limit motivated the move to Flex. Freeze one route per
model before confirmation. The G1 price schedule comes only from its Flex pilot. Do not
combine observations across routes, select a route by effect size or switch to the other
pilot’s schedule. The reduced Flash Preview pilot and the incomplete Qwen pilot remain
descriptive under D37. Neither can substitute for a registered model.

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

- The analysis revision is `994a95c4c702adf9d02216512e1a68876311fae4` for
  `analysis/study1.py`, `analysis/stats.py` and `analysis/pilot.py`.
  The trial generator revision is `f4308ee485523eb4fc6e1cf02deaf9e27a537042`.
  The independent checker revision is `42d7a41a538a779e3fead107e22f6bd1fbb1fc91`.
  Freeze the route-specific qualification and execution code at [commit].
- The tag includes the [pilot report](../reports/study1_pilot.md), original Gate A evidence,
  and [frozen route directory] with `study1_pilot_summary.json` and
  `study1_pilot_estimands.csv`. The latter two files use the exact registered model identifiers.
  They include the two eligible models, G1 and T1 roles, and the A3 list [registered k4 routes].
  Verify the hashes of each pilot input, run record and final sample keys against their logs.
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
| `trials_conf_k10_pairs_k4.jsonl`, D41 only | 1–80 | 160 | 25 | 125 |
| `trials_conf_core_a[_k4].jsonl` | 1–80 | 1,040 | 21 | 121 |
| `trials_conf_core_b[_k4].jsonl` | 81–160 | 1,040 | 22 | 122 |
| `trials_conf_exploratory[_k4].jsonl` | 1–80 | 480 under D41, otherwise 640 | 23 | 123 |
| `trials_conf_reworded.jsonl`, G1 only | 1–40 | 80 | 24 | — |

**D41 applies to [routes].** For these deployments use only the suffixed cores at costs 0
and 4. Reserve the two original voluntary mutual histories at cost 10 for the same first
80 sets. Run this mandatory 160-request file immediately before core A. It restores the original
price-10 test without repeating the price-4 choices. The suffixed exploratory file adds only
the two histories at price 14 and the four group payments. For a deployment passing A3,
use the ordinary cores at 0 and 10 and the ordinary supplement at 4, 14 and the four group
payments. The reworded pairs always stay at 10. Price 4 is exploratory throughout.

The mandatory allocation per D41 model is 2,240 calls. The ordinary allocation is 2,080.
Including all exploratory work gives 2,800 for G1 and 2,720 for T1. Prioritize the mandatory
files under D28. Record optional work omitted for cost, quota or time. A higher-priority
interruption pauses the run. Resume from its own verified keys, without replacing completed
draws. Keep the project ceilings of $25 expected and $40 worst case, the registered bucket
limits and the $3.70 G1 Flex ceiling in H including qualification. No result-dependent stopping, expansion or
substitution. If a required file cannot be completed after resumption, report observed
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
| H2 | Δmut(10) > 0 | G1 | [80 if D41, otherwise 160] | Primary, α = .05 | ±5 points |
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
Compare Δmut(0) − Δmut(10) within sets. Report RC(10) and the received and given marginal
effects when the requisite histories exist. Average each effect equally over both levels
of the other factor. H4 compares received minus given. Under D41, the original price-10
pair alone cannot identify the full factorial or assigned-history contrasts. Do not
reconstruct absent cells. The rewording check compares the two price-10 mutual histories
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
tagged pilot summary with its sibling estimands, specifying each selected trial and call file.
