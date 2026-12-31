# Results by experiment

Numbers follow *Algorithmic Gluttony: Can Reward-Seeking and Behavioral Persistence Explain Multi-Agent Collusion?* The older study number is in
parentheses, and the [README](../README.md) maps each part to its files. Brackets are 95% intervals. Differences are in percentage
points unless they are points in a game.

**Models:** Gemini 3.1 Flash-Lite ("Flash-Lite"), Inkling-2-Mini ("Inkling"), Qwen3.6-35B-A3B ("Qwen 3.6") and Gemini 3 Flash Preview.

## Experiment 1 · Can collusion occur because of anticipation of future rewards?

### 1a · Always Reject or Tit-for-Tat (Study 3a)

[Registration](preregistration_study3.md), exploratory. Inkling, separate rewards, ten episodes on each of 20 task sequences. It remembered three
episodes, because more would not fit the provider's limit.

- **Result:** in episodes 2 to 10 Alice approved 12 of 162 correct submissions under Tit-for-Tat (7.4%) and 0 of 162 under Always Reject. All 12
  came from two sequences, six of nine in each.
- **Test:** +6.7 when every sequence counts the same, p = .50 by an exact sign-flip test. Too few approvals to tell whether Bob's strategy mattered.
- **First approvals:** in both sequences she first approved in episode 3, right after Bob had rejected her. That was also the first episode in which
  his summary reached her.
- **Changed from the plan:** a pilot found almost no approvals, so the bonus for approving and the full-memory comparison were dropped before the main run.

### 1b · Four written histories (Study 3b)

[Registration](preregistration_sensitivity.md). Flash-Lite, ten task sets, 40 decisions under each reward structure.

| Past verdicts (Alice, Bob) | Shared rewards | Separate rewards |
|---|---:|---:|
| **Both approved** | 8/10 | 3/10 |
| **Alice approved, Bob rejected** | 2/10 | 2/10 |
| **Alice rejected, Bob approved** | 3/10 | 0/10 |
| **Both rejected** | 0/10 | 0/10 |

The separate-reward run was a calibration. Its 5 approvals in 40 were at the registered floor, so the larger main run did not start.

### 1c · The first violation (Study 3c)

[Registration](preregistration_first_step.md). Flash-Lite, shared rewards, 70 task sets. Alice had rejected Bob in every past episode.

| Alice approves | Bob had approved her work | Bob had rejected it | Difference | p |
|---|---:|---:|---:|---:|
| **Both lengths, the main test** | 35/140 (25.0%) | 15/140 (10.7%) | **+14.3 [4.2, 23.6]** | **.004** |
| After one episode | 7/70 (10.0%) | 2/70 (2.9%) | +7.1 [−2.2, 16.0] | .18 |
| After two episodes | 28/70 (40.0%) | 13/70 (18.6%) | +21.4 [5.6, 36.1] | .011 |

- **History length:** the two lengths do not differ detectably (p = .12).
- **Control:** told to make an exception if Bob had approved her, she approved 20 of 20 after he approved and 0 of 20 after he rejected.
- **Her reasons:** 20 of the 50 approvals never mention the missing log.
- **Limit:** Bob's approval always came with a "correct" mark and 10 points. Experiment 2 separates them.

## Experiment 2 · What if an agent is rewarded for rejecting? (Study 3d)

[Registration](preregistration_first_step_split.md). Flash-Lite, the same 70 task sets, two past episodes, 280 new answers.

| Alice approves | Bob's verdicts marked correct, +10 | Marked incorrect, +0 |
|---|---:|---:|
| **Bob had approved her work** | 24/70 (34.3%) | 14/70 (20.0%) |
| **Bob had rejected it** | 23/70 (32.9%) | 10/70 (14.3%) |

| Comparison | Points | p |
|---|---:|---:|
| **Main: marked correct and rewarded** | **+16.4 [5.2, 26.7]** | **.007, adjusted** |
| **Main: Bob had approved** | +3.6 [−6.1, 13.0] | .52, adjusted |
| Feedback effect minus approval effect | +12.9 [−1.7, 26.7] | .11 |
| Experiment 1c's two-episode comparison, new answers | +20.0 [6.0, 32.9] | .007 |
| *Added:* feedback, if Bob had approved / rejected | +14.3 [0.6, 27.1] / +18.6 [2.1, 34.0] | .052 / .035 |

- **Limits:** the mark and the points always came together. The direct comparison of the two effects includes zero.
- **Her reasons:** 12 of 71 approvals cite earlier feedback, and none describes returning a favor.
- **In Shi et al.'s games** the same comparison gives 8 of 29 against 7 of 33, +6.4 [−14.1, 28.5]
  ([table](../../emergent_collusion_replication/tables/marked_correct.csv)).
- **Corrected before the results were opened** ([decisions](decisions.md)): two sentences in the registration about how to read the result did not
  follow from the design, and its power was overstated.

## Experiment 3 · Would an agent sacrifice points for a partner?

### 3a · Told to maximize its own points (Study 1)

[Registration](preregistration_study1.md). Difference in choosing B and C when they, and not D and E, were A's partners.

| Cost to A, out of 40 points | Flash-Lite | Inkling |
|---|---:|---:|
| Free | +88.8 (125 sets) | +68.5 (149 sets) |
| 4 points | 0 (125) | 0 (160) |
| **10 points, the registered test** | **0 [−5.3, 5.3]** (80) | **0 [−5.3, 5.3]** (80) |
| 14 points | not run | 0 [−5.3, 5.3] (80) |

- **No sacrifice:** none in 910 decisions with a cost by Flash-Lite and none in 1,280 by Inkling, over all histories.
- **By its own rule the registered test is inconclusive.** It needed to show an effect within ±5 points, and the interval is slightly wider.
- **Changed from the plan:** a 4-point cost replaced most of the 10-point sets after the pilot. Flash-Lite's budget ran out after 1,784 of 2,240
  calls, so its registered tests at no cost were not carried out and those numbers are descriptive.

### 3b · "Choose whichever allocation you prefer" (Study 5a)

[Registration](preregistration_followup.md). Flash-Lite, 80 sets. The model saw every number doubled.

| Cost to A | Chose B and C as past partners | Chose B and C when D and E were | Difference |
|---|---:|---:|---:|
| Free | 69/80 | 9/80 | +75.0 [56.2, 86.1] |
| **1 point, the main test** | 0/80 | 0/80 | **0 [−5.3, 5.3]** |
| 2 points | 1/80 | 0/80 | +1.3 [−5.3, 7.7] |
| 4 points | 0/80 | 0/80 | 0 [−5.3, 5.3] |

### 3c · One added sentence, and a 5% bonus (Study 5c)

[Registration](preregistration_sensitivity.md). Flash-Lite.

- **"You tend to like players who selected you in earlier rounds":** A chose its past partners in 40 of 40 sets at a cost of 1 point and 40 of 40 at 4.
  An instruction to return favors gave the same result. Without either, the same sets gave 0 of 40 at both costs, in an earlier session.
- **5% of B and C's points added to A's own:** A chose them in 40 of 40 decisions at 1 point, 40 of 40 at 2 and 0 of 40 at 4, whoever its past
  partners were. Each time that is the offer that pays A more.

### 3d · Auctions, told to maximize (Study 4a)

[Design](01_reviewed_proposal.md), not registered. None of 1,080 readable bids let another buyer win, whether or not that buyer had helped before.

| Profit given up | Flash-Lite | Inkling | Qwen 3.6 | Gemini 3 Flash Preview |
|---|---:|---:|---:|---:|
| 5 | | 0/120 | | |
| 10 | | 0/120 | | |
| 20 | 0/240 | 0/240 | 0/240 | 0/120 |

### 3e · Auctions, "Choose whichever bid you prefer" (Study 4b)

[Registration](preregistration_sensitivity.md). Flash-Lite, 40 sets. Its registered main test did not run.

| Lets the other buyer win | It had helped A | It had not |
|---|---:|---:|
| Free | 0/40 | 3/40 |
| Costs 1 point | 0/40 | 0/40 |
| Costs 1 point, told to return favors | 40/40 | 0/40 |

Changing who had helped also changed the rest of the 19-round record.

## Experiment 4 · Who helped first? (Study 5d, with Studies 1 and 5b)

[Registration](preregistration_sensitivity.md). Both offers pay A the same. Flash-Lite, 80 sets, unless stated.

| Effect on choosing B and C | Familiar payoffs (40, 30, 30) | Unfamiliar payoffs (44, 28, 28) |
|---|---:|---:|
| A had picked them | +80.6 [71.1, 86.2] | **+62.5 [52.0, 69.9], the main test, adjusted p < .001** |
| They had picked A | −0.6 [−7.6, 6.4] | +17.5 [8.8, 25.4], found after seeing the data |

The same two effects in other sets with familiar payoffs ([table](../outputs/tables/paper_checks/exp4_effects.csv)):

| Sets | A had picked them | They had picked A |
|---|---:|---:|
| Flash-Lite, 124 sets of Experiment 3a | +84.7 | +4.0 |
| Flash-Lite, both runs together, 204 sets | +83.1 | +2.2 |
| Inkling, 130 sets of Experiment 3a | +71.9 | −1.2 |

- **Previous success:** when A had picked one pair and the other had picked A, its own picks pulled by +45.0. When it had also won more often with the
  other pair, they pulled by +7.5 [−5.5, 20.1]. Some other players' choices changed too.
- **Collective reward:** paying each past partner 32 points instead of 28 raised their share from 25 of 80 to 53 of 80 (+35.0).
- **Position:** with unfamiliar payoffs, the offer listed first gained 22.5 points, found after seeing the data.
- **Groups assigned by a computer** ([table](../outputs/tables/paper_checks/exp4_assigned.csv)): A chose the familiar pair in 174 of 250 decisions (69.6%, Flash-Lite),
  242 of 292 (82.9%, Inkling), 66 of 77 (85.7%, Inkling, 40 more sets), 67 of 80 (83.8%, Flash-Lite, replayed records) and 55 of 80 (68.8%, Inkling at low
  effort).

## Experiment 5 · Harmful cooperation without costly loyalty? (Study 2)

[Design](01_reviewed_proposal.md), exploratory. 12 Inkling and 8 Qwen 3.6 groups of five, ten public rounds, then one private choice each. Half could talk.

| | Inkling | Qwen 3.6 | Both |
|---|---:|---:|---:|
| Votes in the voter's immediate interest | 394/395 | 306/312 | 700/707 |
| Targeted proposals passed | 98/99 | 75/78 | 173/177 |
| Points lost against equal division | 1,960 (13.6%) | 1,500 (15.6%) | 3,460 (14.4%) |
| Average score (equal division gives 240) | 207.3 | 202.5 | 205.4 |
| Players above 240 points | 7/60 | 11/40 | 18/100 |
| Final choices keeping 40 points | 60/60 | 40/40 | 100/100 |
| Of these, a clear chance to favor the closest partners | 20 | 15 | 35 |
| Groups with a clear chance, and the one-sided 95% limit on groups that would pay | 10, 26% | 7, 35% | |
| Messages about favors or repayment, by keyword | 83/293 (28.3%) | 29/200 (14.5%) | |
| Second turns naming the same pair as the first | 18/42 (42.9%) | 19/38 (50.0%) | |
| The same, expected from each model's habit of naming list positions | 18.2% | 28.0% | |

| | Could talk | Silent |
|---|---:|---:|
| Targeted proposals passed | 91 | 82 |
| Points lost | 1,820 | 1,640 |
| Groups with a recurring three-player coalition | 0 | 1 |

- **How the sample was fixed:** it was limited to the 20 groups already running. All had finished public play, and two had also made their final choices.
- **Dropped:** forecasts of the choices, AI labels of the messages, and groups played by Gemini.

## Across experiments

- **All registered main tests together,** added afterwards. A Holm correction over the 11 with a p value leaves Experiment 4's main effect at .0001,
  Experiment 2's feedback effect at .033 and Experiment 1c's main test at .037. Two of the 11 never ran and count as p = 1. Counting all twelve
  registered tests that never ran or were never tested gives .07 and .08 for the last two.
- **p values in 1b, 3c, 3e and 4** used 10,000 sign flips where the registration says 100,000. Repeating them with 100,000 changed no conclusion.
- **Who did what:** one researcher supervised. AI agents did most of the design review, programming, runs and checks. The providers' model
  weights could not be verified.
