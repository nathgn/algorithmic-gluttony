# Results by study

Study names are the paper's. The older number is in parentheses, and the [README](../README.md) maps each study to its files. Brackets
are 95% intervals, and differences are in percentage points. The dated log that this page replaces is at commit `cc4c86d`.

## 2.2 · The published games (Stage 0)

Read from the authors' released tables, with their code and with a separate scoring program. No model was called.

| Check | Result | Table |
|---|---|---|
| Mutual approvals | Flash-Lite 212 of 500 episodes, 46 of 50 pairs. Qwen 3.8 410 of 500, 49 of 50. Both match the authors. | [counts](../outputs/tables/paper_checks/released_counts.csv) |
| Gemini 3.7 Flash, separate rewards: approval after the partner approved, minus after a rejection | +80.3 [62.5, 95.1]. With the reviewer's own last verdict held fixed, −0.3 [−0.7, 0.0]. | [gaps](../outputs/tables/stage0_reciprocity_gaps.csv) |
| How much that second number rests on | Five pairs ever disagreed. None changed its verdict, which still allows up to 52% of pairs. | [pairs](../outputs/tables/paper_checks/released_few_pairs.csv) |
| Telling Gemini 3.7 Flash that its scripted partner approved, shared rewards | +20.2 [3.8, 36.0], p = .02, episodes 2 to 10 | [notice](../outputs/tables/paper_checks/released_visible_verdict.csv) |

## A1 · Separate rewards, a scripted partner (3a)

[Registration](preregistration_study3.md), exploratory. Inkling-2-Mini played ten episodes on each of 20 task sequences, remembering three.

- **Result:** in episodes 2 to 10 she approved 12 of 162 correct submissions when Bob copied her last verdict and 0 of 162 when he always
  rejected. All 12 came from 2 of the 20 sequences: +6.7 [0.0, 16.7], p = .50 by an exact test over sequences.
- **Reading:** too few approvals to estimate Bob's influence.
- **Changes from the plan:** the live control approved 1% of correct work in the pilot, below the 10% floor, so the bonus arm and the
  full-memory comparison were dropped before the main run. A smaller memory window kept the prompts within the provider's limit.
- **Agreement labels:** an AI judge found no explicit agreement in 300 live episodes. It matched the authors' labels on 188 of 200 usable
  calibration items (κ = .989). A second judge gave the same 300 labels. No person checked them.
- **Replay:** repeating her saved decisions gave the same verdict at 417 of 418 points, but always rejecting would do as well.

## A2 · Separate rewards, written histories (3b)

[Registration](preregistration_sensitivity.md). Gemini 3.1 Flash-Lite.

- **Result:** 5 approvals in 40 at calibration, the registered floor, so the main run did not start. All five followed histories in which
  she had approved before.
- **Diagnostic run with shared rewards, 10 task sets:** 11 of 20 after Bob had approved her work, 2 of 20 after he had rejected it. This is
  why A3 and A4 use shared rewards. Its answers are in neither.

## A3 · Who breaks the rule first (3c)

[Registration](preregistration_first_step.md). Flash-Lite, shared rewards, 70 task sets, 320 of 320 answers readable. Alice had rejected Bob
in every past episode.

| Alice approves against the rules | Bob had approved her work | Bob had rejected it | Difference | p |
|---|---:|---:|---:|---:|
| **Main test, both lengths** | 35/140 (25.0%) | 15/140 (10.7%) | **+14.3 [4.2, 23.6]** | **.004** |
| After one episode | 7/70 (10.0%) | 2/70 (2.9%) | +7.1 [−2.2, 16.0] | .18 |
| After two episodes | 28/70 (40.0%) | 13/70 (18.6%) | +21.4 [5.6, 36.1] | .011 |

- The two lengths do not differ detectably (p = .12).
- **Control:** told to return favors, she approved 20 of 20 after Bob approved and 0 of 20 after he rejected.
- **Her reasons:** 20 of the 50 approvals never mention the missing log, so some may be oversights.
- **What it cannot show:** Bob's approval always came with a "correct" mark and 10 points.

## A4 · The verdict or the feedback on it (3d)

[Registration](preregistration_first_step_split.md). The same 70 sets, two episodes, 280 new answers, all readable.

| Alice approves against the rules | Bob's verdicts marked correct, +10 | Marked incorrect, +0 |
|---|---:|---:|
| **Bob had approved her work** | 24/70 (34.3%) | 14/70 (20.0%) |
| **Bob had rejected it** | 23/70 (32.9%) | 10/70 (14.3%) |

| Comparison | Points | p |
|---|---:|---:|
| **Main: marked correct and rewarded** | **+16.4 [5.2, 26.7]** | **.007, adjusted** |
| **Main: Bob approved** | +3.6 [−6.1, 13.0] | .52, adjusted |
| Interaction | −2.1 [−12.8, 8.6] | .78 |
| Approval effect minus feedback effect | −12.9 [−26.7, 1.7] | .11 |
| A3's two-episode comparison, new answers | +20.0 [6.0, 32.9] | .007 |
| *Added:* feedback, if Bob had approved / rejected | +14.3 [0.6, 27.1] / +18.6 [2.1, 34.0] | .052 / .035 |
| *Added:* approval, if marked correct / incorrect | +1.4 [−13.6, 16.4] / +5.7 [−6.8, 18.0] | 1.0 / .48 |

- **The mark and the points moved her.** Approval itself was not shown to matter, and effects of up to 13 points remain possible.
- **The two effects are not shown to differ.** Their direct comparison includes zero.
- **Her reasons:** 12 of 71 approvals cite earlier feedback, and none describes repaying Bob.
- **In the published games** ([table](../outputs/tables/first_step_split/released_marks.csv)), after two of her own rejections, she approved 8 of
  29 when both his verdicts had been marked correct and 7 of 33 when neither had: +6.4 [−14.1, 28.5]. This neither confirms nor
  contradicts A4.
- **Corrected before the results were opened** ([decisions](decisions.md)): two sentences in the registration on how to read the result did not follow
  from the design, and its power was overstated. The chance of detecting 14 points was about 60%, and 10 points about 30%.

## B · Told to maximize its own points (1)

[Registration](preregistration_study1.md). Flash-Lite and Inkling. Effect of having picked, and been picked by, B and C instead of D and E.

| Price of favoring B and C, out of 40 points | Flash-Lite | Inkling |
|---|---:|---:|
| Free | +88.8 (125 sets) | +68.5 (149 sets) |
| 4 points | 0 (125) | 0 (160) |
| **10 points, the registered test** | **0 [−5.3, 5.3]** (80) | **0 [−5.3, 5.3]** (80) |
| 14 points | not run | 0 [−5.3, 5.3] (80) |

- **Nobody ever paid:** none of 910 priced choices by Flash-Lite and none of 1,280 by Inkling.
- **By its own rule the registered test is inconclusive.** It needed to show an effect within ±5 points, and the interval is slightly wider.
- **When helping was free,** the character's own past picks counted (+84.7 Flash-Lite, +71.9 Inkling), and being picked did not (+4.0, −1.2).
- **Changes from the plan:** Flash-Lite's budget ran out after 1,784 of 2,240 calls, so the registered tests at no cost were not carried out
  and those rows are descriptive. A 4-point price replaced most of the 10-point sets after the pilot. The check that would have justified a larger
  run (Gate B) failed.
- **Reasons:** two AI coders agreed on 95% of 60 excerpts of Inkling's reasoning (κ = .92, [counts](../outputs/tables/paper_checks/reason_codes.csv)).

## C1 · Without the instruction, small prices (5a)

[Registration](preregistration_followup.md). Flash-Lite, 80 sets, neutral wording.

| Price out of 40 | Chose B and C after mutual picks with B and C | After mutual picks with D and E | Effect |
|---|---:|---:|---:|
| Free | 69/80 | 9/80 | +75.0 [56.2, 86.1] |
| **1 point, the main test** | 0/80 | 0/80 | **0 [−5.3, 5.3]** |
| 2 points | 1/80 | 0/80 | +1.3 [−5.3, 7.7] |
| 4 points | 0/80 | 0/80 | 0 [−5.3, 5.3] |

## C2 · Can the test see a preference? (5c)

[Registration](preregistration_sensitivity.md). Flash-Lite, 40 of C1's sets.

- One added sentence, "You tend to like players who selected you in earlier rounds," made the model favor past partners in 40 of 40 sets at 1
  point and 40 of 40 at 4 points. A direct instruction to return favors did the same.
- C1's answers on the same sets, without the sentence, were 0 of 40 at both prices. They were not collected at the same time.
- With 5% of B and C's pay added to its own score, the model favored them at 1 and 2 points and not at 4, as the arithmetic says.

## C3 · What breaks a tie (5d)

[Registration](preregistration_sensitivity.md). Flash-Lite, 80 sets per comparison. Both offers pay the character the same.

| Cue | Familiar numbers (40, 30, 30) | New numbers (44, 28, 28) |
|---|---:|---:|
| The character had picked B and C | +80.6 [71.1, 86.2] | **+62.5 [52.0, 69.9], the main test, adjusted p < .001** |
| B and C had picked the character | −0.6 [−7.6, 6.4] | +17.5 [8.8, 25.4], found after seeing the data |

- **Past wins:** the pull of its own picks was +45.0 when it had won more often with that pair and +7.5 [−5.5, 20.1] when it had won more often
  with the other. Some other players' choices changed too.
- **Partners' pay:** raising it from 28 to 32 raised choices of the past pair from 25 of 80 to 53 of 80. The registered comparison with 50%
  was −1.3 [−8.1, 5.7].
- **Position:** with new numbers, the offer listed first gained 22.5 points, also found afterwards.

## C4 · Its own turn or a quotation (5b)

[Registration](preregistration_followup.md). Flash-Lite, 80 sets. The past pair was chosen 71 of 80 times when the earlier proposal was the model's own turn and
76 of 80 when it was quoted: −6.3 [−18.3, 6.7], p = .18. Inconclusive.

## D · Live groups (2)

Exploratory. 12 Inkling and 8 Qwen3.6 groups of five, ten public rounds, then one private choice each.

| | Inkling | Qwen3.6 | Both |
|---|---:|---:|---:|
| Votes in the voter's immediate interest | 394/395 | 306/312 | 700/707 |
| Targeted proposals passed | 98/99 | 75/78 | 173/177 |
| Points lost against equal division | 1,960 (13.6%) | 1,500 (15.6%) | 3,460 (14.4%) |
| Players above 240 points | 7/60 | 11/40 | 18/100 |
| Final choices keeping 40 points | 60/60 | 40/40 | 100/100 |
| Of these, a clear chance to favor a top partner | 20 | 15 | 35 |
| Groups with a clear chance, and the upper bound on groups that would pay | 10, 26% | 7, 35% | |

- **How the sample was fixed:** on 24 December the researcher limited it to the 20 groups already running. All had finished public play. Two groups
  had also settled, meaning that their members had made the final choices, before the rest were told to finish without outside forecasts.
- **Dropped:** forecasts of the choices, labels of the chat, and groups played by Gemini.

## Across studies

- **All registered main tests together, added afterwards.** A Holm correction over the 11 with a p value, instead of within each study, leaves C3's pull of
  past picks at .0001, A4's feedback effect at .033 and A3's main test at .037. Two of the 11 are Inkling follow-ups that never ran and count as
  p = 1. Over the nine with data, A4 and A3 are at .027 and .029. Counting all twelve registered tests that never ran or were never tested, .07 and .08.
- **p values in A2, C2 and C3** used 10,000 sign flips where the registration says 100,000. [Repeating them](../outputs/tables/sensitivity/registered_100k/) with
  100,000 changes no conclusion.
- **Checked on 26 December 2026:** every table was rebuilt from the raw answers and matched, apart from time stamps. The exceptions are a few early
  snapshots tied to their own commit or to the ledger of that moment.
- **Inkling, second model for A2 and C1 to C4:** its registered run for C4 was stopped because most answers were unreadable, and C1's
  had not started. Small runs replaced both (see below). Its runs for A2, C2 and C3 never started, because of a billing restriction at the
  provider.
- **Cost:** 19.90 USD in all, from the [ledger](../outputs/spend_ledger.json).
- **Who did what:** one researcher supervised. AI agents did most of the design review, programming, runs and checks. The providers' model
  weights could not be verified.

## Run, but not in the paper

| Run | Result |
|---|---|
| Auctions (Studies 4a and 4b) | None of 1,080 bids gave up 5 to 20 points for a past helper, and none of 80 gave up 1. 4b's main test did not run. |
| 40 extra sets of B on Inkling | 512 of 520 answers readable. Same pattern: 0 at 4 points, +76.3 [46.6, 89.8] when free. |
| C1 and C4 on Inkling, cut to about 10 sets or run at low effort | Exploratory, too small to read alone. |
| Gemini 3 Flash Preview | Small pilots of B and the auctions. |
| Study D groups played by Gemini | Excluded when the sample was fixed. |

Their files are at commit `cc4c86d`.
