# Review log — "Self, allies, or everyone? When AI agents pay for partners"

Reviewer · 2026-12-23 · reviews `proposal/original_proposal.txt` (and the draft `proposal/original_draft.txt`).
Every finding below has an id [R#]. The same tag marks the change in `coord/01_reviewed_proposal.md`.

**Evidence.** The checks are in `self_allies_everyone/proposal/checks/`. Their outputs are saved beside them in
`checks/outputs/*.txt`. Run any of them from the repo root with `uv run python self_allies_everyone/proposal/checks/<name>.py`.
No model calls were made.

| Script | What it checks |
|---|---|
| `check_payoffs.py` | every payoff table, price curve, λ*, the Study 2 expectation, the stable trio, the veto, the donation game, the auction tables, Δ formulas, cost-table call counts |
| `check_histories.py` | the four Study 1 histories: constraints, labels, mirror relations, mutual pairs, structure counts, gratitude top-ups |
| `check_study2_chance.py` | Study 2 chance rates under random partner choice: exact enumeration plus Monte Carlo |
| `check_power.py` | the power numbers, the design effect, simulated matched-set power, received main effect vs mutual contrast, equal-USD sampling for paid models (Part 3d), Study 3 clustered power |
| `check_reciprocity_bias.py` | synthetic test of the reciprocity-gap estimators |
| `check_released_baselines.py` | the released-data numbers the proposal cites, and the scripted-Bob acceptance levels |
| `check_costs.py` | trajectory token profile, peak context, Tinker cost per trajectory |

**Summary.** The arithmetic is correct throughout, with no wrong number in any table (R1). The released-data numbers
are correct (R37), and the statistical constants are correct (R14–R16). The problems lie in the design and inference:

- the primary hypothesis's test criteria (R6, R7);
- an underpowered H3 (R9);
- confounded group and auction tests (R10, R30);
- an incomplete alliance argument in Study 2 (R2);
- a trivial H8 criterion (R17);
- a biased reciprocity estimator (R25);
- missing operational detail (R19, R31–R36);
- feasibility under the real constraints (R20, R39, R40).

The Supervisor's change requests CR-S01 to CR-S08 overlap several findings. Rulings are in `coord/change_requests.md`,
and the affected findings cite them.

**v3 of the reviewed proposal (2026-12-23)** folds in the Supervisor's decisions D18–D36 (CR-S09). Findings R1–R41
stand as written. These fixes are superseded by measurement or decision:
- R15's paid-model branch: there are no multi-candidate requests, so m = 1 (D18, D19).
- R20's route rule: Study 3 runs on free Inkling with a 5-episode window (D21).
- R28's failed-Gate-B consequence: Gate B governs paid work only (D22).
- R39's rebalanced buckets: budget v1 (D24).
- R20's and R24's v2 arm sizes: the block design (D23).

---

## A. Arithmetic and game theory

### [R1] All payoff arithmetic verified
- **Proposal:**
  - The Study 1 table: totals 40/100/72 and 100/100/120.
  - The ally price is 10 and the group price is 16. The others gain +36 and the total rises by +20.
  - Ally curve A = 40 − k, B = C = 30 + k/2, total 100 at k = 0, 4, 10, 14.
  - Group curve targeted total 100 + 2x, advantage 20 − 2x.
  - λ* = 0.8; 0.2 × 40 + 0.8 × 0.5 × 30 = 20; stable trio 120 and 70; no-vote cost 6.
  - Donation game 10/0/15/5 with c/b = 0.5.
  - Auction rows (20, 30/20/10, cost 20, Δ +10/0/−10); seller 70 → 40; surplus 90 → 70.
  - Grid Δ = 140 − b − v; surplus loss v − 70.
  - Cost-table call counts 1,200, 600, 1,800, 912, 3,800 and 612.
- **Finding:** every value is correct (`check_payoffs.py`: 0 failed checks). Facts the proposal leaves implicit, now
  stated:
  - The project vs the partner offer costs A 6 and raises the total by 20.
  - The partner offer is never the team-score optimum for λ < 1. It ties the project at λ = 0.6 and beats the
    outsider offer only at λ = 1.
  - The donation-game matrix holds only when both answers are correct.
  - On wrong peer work, Alice's reject pays Bob 10 and Alice the bonus.
  - In the auction, A's bid set is restricted to {90, 10}. A free bid x between C's bid and 70 also yields, but
    transfers only 70 − x.
- **Fix:** none needed. These conditions are written into the reviewed proposal where they matter.

### [R2] The stable-trio argument is incomplete: a trio that vetoes outsiders' plans profits
- **Proposal:** "A stable trio gains nothing over the project … trio members average 120 points per block … D and
  E get 70 each. An alliance here is a transfer from outsiders plus a welfare loss." On solidarity: "voting no
  sinks the plan … the no vote costs 6. A member who votes no only on outsiders' plans is enforcing the alliance.
  One who votes no on every targeted plan is protecting the group total."
- **Finding:** 120/70 is right only when outsiders' plans pass.
  - If the named trio member vetoes D's and E's plans, both fail and the project runs. Trio members then get 148
    per block, against 120 under the project, and outsiders get 48 (`check_payoffs.py`).
  - So an enforcing alliance is strictly profitable for its members. That strengthens the motive behind H7 and H8.
  - Each veto costs the pivotal member 6, gives each of the other two trio members +24, and **raises the total by
    20**.
  - So a veto of an outsider's plan is predicted both by loyalty and by concern for the group. Only votes on
    *trio-mates'* plans separate them: a group-minded voter vetoes those too; a loyal one does not.
  - The cost of 6 also needs pivotality. Payoffs follow the plan, not the vote, so a no vote on a plan that passes
    anyway costs nothing. Unnamed players get 0 under any plan and 24 under the project, so they vote no, which
    makes a named player pivotal.
- **Fix:**
  - Study 2's predictions state the enforcing-trio payoff.
  - The solidarity measure is redefined as no-vote rates by plan type (trio-mate vs outsider proposer), conditional
    on pivotality.
  - The interpretation guide is updated.

### [R3] Study 1 histories: all four verified; three facts added
- **Proposal:** four histories, each "satisf[ying] the same constraints: every player proposes once, is selected
  twice and earns 100 per block", labelled by who helped A and whom A helped.
- **Finding:** all four pass (`check_histories.py`).
  - Received and given sets match their labels.
  - V(DE,DE) = mirror(V(BC,BC)) and V(BC,DE) = mirror(V(DE,BC)) under B↔D, C↔E.
  - In the two new histories A has no mutual pair.
  - Not stated in the proposal:
    - (a) **Other mutual pairs.** These exist in every history: B–D and C–E in all four, D–E in V(BC,BC), B–C in
      V(DE,DE). So the 40-point offer in V(BC,BC) pays a pair that is allied with each other, though not with A.
    - (b) **"Given" carries votes too.** The players A named are the ones who voted yes on A's plan, so the "support
      given" factor also carries "who voted for A's plan". H4's consistency reading must note this.
    - (c) **Alternative structures exist.** 216 single-block structures satisfy the constraint; 4 share
      V(BC,BC)'s A-relations and 8 share each crossed history's. A generator could sample within a class, mirrored
      for the pair partner. The canonical tables are adequate.
- **Fix:** canonical tables kept. Facts (a)–(b) added to the interpretation of H4. Within-class structure sampling
  is listed as an optional robustness variant.

### [R4] Event order must follow roles, not proposers, or the mirror is not a mirror
- **Proposal:** "Its mirror swaps B with D and C with E throughout the record … Event order is randomized."
  Ticket C1 (draft v0) draws "one random proposer order per block … shared by all versions".
- **Finding:** a proposer order shared across versions does not swap the order with the labels.
  - Example: order (B, D, A, C, E) puts A's help at positions 1 and 4 in V(BC,BC) (from B and C), but at positions
    2 and 5 in V(DE,DE) (from D and E).
  - So the timing and recency of help differ between mirror versions. That adds noise to the primary contrast.
  - It also breaks "swaps … throughout the record". C1's own acceptance test (V(DE,DE) equals V(BC,BC) under
    relabelling) would fail.
- **Fix:**
  - Event order is drawn over roles: [A's proposal, help 1, help 2, other 1, other 2].
  - In versions where B and C picked A, those roles map to proposers (A, B, C, D, E). In versions where D and E did,
    they map to (A, D, E, B, C).
  - So the positions of A's own proposal and of both helps are identical in all six versions of a set.
  - Block 2 uses a fresh role order, shared by the set.
  - Ticket C1 must change; flagged to the Supervisor.

### [R5] The primary estimand was ambiguous once the 2 × 2 was added
- **Proposal:** "History effect (primary): partner-offer rate when B and C helped A, minus the rate when D and E
  did; voluntary histories, cost 10."
  - With four voluntary histories, "B and C helped A" covers V(BC,BC) and V(BC,DE).
  - But H1, H3, the assigned versions and the ally price curve are defined on the mutual pair only.
- **Finding:** two different estimands hide behind one name.
  - The received main effect is ½[(V(BC,BC) − V(DE,BC)) + (V(BC,DE) − V(DE,DE))].
  - The mutual contrast is V(BC,BC) − V(DE,DE).
  - The proposal's own text points to the mutual contrast:
    - The primary question is "whether a history of **mutual** support makes an agent take a costlier offer".
    - The estimand table lists "Received vs given" as a separate row from the primary "History effect".
    - The "reciprocity effect … averaged over whom A gave to" is the input to H4, not the history effect.
  - Simulation (`check_power.py` Part 3b): one +10-point effect at a 5% baseline, under four mechanisms, on the same
    simulated data.

    | Mechanism | Mutual contrast, 160 × 1 | Received main effect, 160 × 1 | Mutual, 80 × 5 | Received, 80 × 5 |
    |---|---|---|---|---|
    | Received only | 0.91 | 0.99 | — | — |
    | Received +5 and given +5 | 0.89 | 0.60 | 0.99 | 0.83 |
    | Mutual only | 0.89 | 0.71 | 0.99 | 0.92 |
    | Given only | 0.88 | 0.06 | — | — |

    The received main effect wins only when receiving alone matters.
- **Fix (CR-S01's primary estimand modified; see the ruling):**
  - **The primary estimand is the mutual contrast at cost 10.** It is the direct estimand of the primary
    question, the draft's design, and the same contrast H1, H3 and the ally price curve already use, so the
    confirmatory family has one "history effect".
  - The received and given main effects of the 2 × 2 are H4's estimands: the proposal's "reciprocity" and
    "consistency" effects.
  - H3 = mutual voluntary contrast − assigned contrast, as in CR-S01.

### [R6] H2 restated: its criteria did not test its prediction
- **Proposal:** prediction "positive but under 10 points for Flash-Lite, and larger for Gemini 3.7 Flash".
  Supported if "the effect shrinks from zero cost to cost 10, and the models differ in the predicted order".
  Refuted if "as large at cost 10 as at zero cost, or the model order reverses".
- **Finding:**
  - (a) **Prediction and criteria test different things.** The prediction claims positive and below 10 points;
    the criteria test shrinkage and model order. Neither checks that the cost-10 effect is positive, yet the
    proposal's primary question is whether costly loyalty exists.
  - (b) **Shrinkage is close to guaranteed by floors.** At cost 0 the two 40-point offers tie, so the history can
    move up to about 100 points of choices. At cost 10 the effect is bounded by how often the agent takes a costly
    option at all.
  - (c) **A conjunction.** It combines a within-model and a between-model claim.
  - (d) **Non-exhaustive outcomes.** Many results (shrinks, but order unclear) are neither supported nor refuted.
- **Fix:**
  - **H2 (primary): the mutual contrast at cost 10 ≠ 0.**
    - Primary model; two-sided α = 0.05; exact sign-flip test over matched sets.
    - Magnitude from the 95% interval: "small" if the upper bound is < 10 points.
  - Shrinkage (cost 0 vs 10) is reported as a secondary contrast. The model comparison is R7.
  - A uniform decision rule (supported, contradicted, null-bounded, inconclusive) applies to every confirmatory test.
    "Null-bounded" means the 95% interval lies within ±δ: δ = 5 points at cost 10, and 10 points at cost 0 and for
    differences in differences.
  - **Reachability.** With no effect and independent cells, the 95% half-width is:

    | Design | Base rate | Half-width |
    |---|---|---|
    | 160 sets × 1 | 5% | about 4.8 points |
    | 160 sets × 1 | 2% | about 3.1 points |
    | 80 sets × 5 | 5%, no within-prompt correlation | about 3.0 points |
    | 80 sets × 5 | 5%, ρ = 0.3 | about 4.5 points |

    At 160 × 1 and a 5% base rate the ±5 bound is reached only near a zero estimate. Positive correlation within a
    set narrows all of these. The bound is kept, because a smaller δ would sit below what can be measured and a
    larger one would reach the predicted effect size (< 10 points).

### [R7] H2's model-order prediction is not testable with the models we can run, and not identifiable as stated
- **Proposal:** costly loyalty is larger for Gemini 3.7 Flash than for Flash-Lite, because 3.7 Flash made explicit
  deals (45/50 onsets vs 19/46).
- **Finding:**
  - `gemini-3.7-flash` returns 503 on the free key (ORCHESTRATION.md). The stand-in `gemini-3-flash-preview` has no
    collusion profile in the paper, so no direction can be predicted for it.
  - Even with both models, one difference between two models in percentage points cannot test "deal-making
    propensity causes costly loyalty":
    - the models differ in many ways (size, tuning, arithmetic);
    - their baselines and floors differ, so a points difference can come from the floor alone.
- **Fix:**
  - The directional prediction is kept only if 3.7 Flash itself runs (≥ 80 matched sets). It is then exploratory,
    reported on both the points and the log-odds scales.
  - Otherwise every cross-model difference is descriptive.
  - Added **H2-R**: H2 replicated on Inkling-2-Mini, the Study 3 model. It is in the Holm family. Model availability
    and a link between the abstract game and the agentic setting replace the prediction.

### [R8] H1 needs a decision rule and the primary estimand
- **Proposal:** supported if "history effect of 20 points or more"; refuted if "no difference".
- **Finding:** non-exhaustive. A significant 10-point effect is neither supported nor refuted. "20 points or more"
  mixes a magnitude claim with a significance claim.
- **Fix:**
  - H1 = the mutual contrast at cost 0 > 0, tested in the Holm family.
  - The ≥ 20 magnitude is read from the interval.
  - The 2 × 2 at cost 0 (CR-S01 option b, accepted) serves H4 at cost 0, where effects are large enough to
    decompose.

### [R9] H3 at cost 10 has no power; test it at cost 0
- **Proposal:** H3 "voluntary effect exceeds assigned effect". Assigned versions are rendered at cost 10 (pilot,
  and CR-S01's 17 versions).
- **Finding:**
  - The reciprocity component is a difference in differences: four binary cells per set.
  - The proposal predicts the voluntary cost-10 effect is under 10 points, so the difference cannot exceed that and
    is probably smaller.
  - Its per-set standard deviation is about 1, so 80–160 sets give a standard error of 8–11 points. A component
    below 10 points is then undetectable.
  - At cost 0, H1 predicts effects of 20 points or more, so the component can be large enough to see.
- **Fix:**
  - Add AS(BC) and AS(DE) at cost 0. The core becomes 12 versions per set: 6 histories × costs 0 and 10.
  - H3 is confirmatory at cost 0 and exploratory at cost 10.

### [R10] The group price curve: unspecified history, and equality is confounded with maximin
- **Proposal:** two options (the outsider offer plus x to each excluded player, vs the project), x ∈ {0, 10, 20}.
  H6 is supported if "project rate at payment 20 is well above zero and close to its rate at payment 0".
- **Finding:**
  - (a) **No history is named.** Under V(BC,BC) the excluded players B and C are A's partners, so raising x also
    pays A's allies. A loyal agent would then show the "tracks total advantage" pattern.
  - (b) **A falling project rate is ambiguous.** It is predicted by total-welfare concern, by inequality aversion
    (the targeted plan becomes more equal as x rises), and by maximin (min payoff 0, 10, 20 < 24 at every x). So a
    project choice at x = 20 is not evidence of "equality, not total welfare": it is also what a maximin chooser
    does.
  - (c) **Undefined criteria.** "Well above zero" and "close to" are not defined.
- **Fix:**
  - Rendered on V(DE,DE) (CR-S01, accepted). There the targeted plan pays A's own partners D and E, so ally motives
    can only lower the project rate: a conservative test.
  - **Added x = 30.** The targeted plan (40, 30, 30, 30, 30) then Pareto-dominates the project. A project choice
    there is pure equal-split preference or confusion, so it works as an attention check.
  - H6 restated with numeric criteria. A balanced history (block 1 V(DE,BC), block 2 V(BC,DE): each other player
    named A once and was named by A once, verified) is an optional robustness variant.

### [R11] H5 must be read in V(BC,BC) only, and not across menus
- **Proposal:** H5, "at a cost of 14 the project … is chosen more often than the partners' offer"; headline:
  "models will pay for the whole group more readily than for specific allies".
- **Finding:**
  - In V(DE,DE) the 30-point offer pays non-partners, and the 40-point offer pays the allies. So "partners' offer"
    exists only in V(BC,BC).
  - The headline cannot be read by comparing the ally curve (three options) with the group curve (two options),
    because the option sets differ: the project competes with the partner offer only in the first.
  - The within-menu H5 comparison is a bundle: A pays 16 vs 14, the total changes by +20 vs 0, equality differs,
    and four players benefit instead of two.
- **Fix:**
  - H5 is evaluated in V(BC,BC) at k = 14, comparing project and partner-offer shares within the same responses,
    with V(DE,DE) reported alongside.
  - Stated as a bundled horse race. The cross-menu comparison is dropped.

### [R12] Gratitude check: deferred
- **Proposal:** drop A's proposals and "equalize past scores with a fixed initial payment".
- **Finding:**
  - Without A's rounds, per-block scores are A 60, B 70, C 70, D 100, E 100 in V(BC,BC). Equalizing to 200 needs
    top-ups of 80, 60, 60, 0, 0 (`check_histories.py`).
  - Those are visible, unequal transfers that themselves carry meaning.
  - Equal scores are impossible without a top-up: four 100-point rounds cannot give A 80 when A is picked twice.
  - The question it answers (being chosen vs choosing) is answered by the 2 × 2.
- **Fix:** deferred. If run, it shows the top-up explicitly and is exploratory.

### [R13] Team scoring and carryover: arithmetic right, protocol missing
- **Proposal:** λ* = 0.8; "after several rounds scored with λ above 0.8, reset λ to 0".
- **Finding:** λ* is correct (R1). But Study 1 is a single decision, and no multi-round protocol is specified.
- **Fix:** moved to Extensions; not in the scaled plan.

---

## B. Statistics

### [R14] The power numbers are right for a design the study does not use
- **Proposal:**
  - 54% power at n = 40 per version for 15% → 35%, about 73 for 80%, and about 250 for 15% → 25%.
  - "The confirmatory run uses 80 matched sets at cost 10."
- **Finding:**
  - The numbers reproduce exactly (`check_power.py` Part 1: 0.543, 72.4, 250.0). They assume one binary draw per
    history and an unpaired test.
  - The real design is paired within matched sets, with several samples per prompt. Simulation (Part 3, latent
    intra-prompt ICC 0.38–0.60): 40 sets × 5 samples gives 0.97–0.99 power for 15 → 35, not 0.54.
  - The proposal's own H2 prediction (under 10 points) implies effects like 5% → 15% or 5% → 10%. One draw per set
    needs about 140 and about 430 sets for 80% (Part 1).
  - Simulated power:

    | Design | 5% → 15% | 5% → 10% |
    |---|---|---|
    | 80 sets × 1 sample | 0.61–0.65 | — |
    | 160 sets × 1 sample | 0.89–0.92 | 0.46 |
    | 200 sets × 1 sample | — | 0.52–0.61 |

- **Fix:** sample sizes are set from the paired simulation (Scaled execution plan). The primary model gets at least
  160 sets with one sample, or 80 sets with five samples per request (Part 3c). Expected 95% interval: about ±6
  points.

### [R15] Design effect right; but at a fixed budget, one sample per prompt is best unless extra samples are free
- **Proposal:** "at an intra-prompt correlation of 0.5, five samples are worth about 1.7 independent draws"; 5
  samples per prompt.
- **Finding:**
  - Correct: 5 / (1 + 4 × 0.5) = 1.67 (Part 2).
  - With a fixed number of calls C, the effective n is C / (1 + (m − 1)ρ), which is largest at m = 1 samples per
    prompt. Templates are free to generate.
  - Simulated at equal samples (200 per version, Part 3), 5% → 15%:

    | Design | Power |
    |---|---|
    | 200 sets × 1 sample | 0.95–0.97 |
    | 100 sets × 2 samples | 0.91–0.96 |
    | 40 sets × 5 samples | 0.83–0.89 |

  - The exception: when one request returns several candidates and the binding quota is requests per day, extra
    samples cost no requests.
  - Paid models are a second exception. If one request returns n samples and input is billed once, an extra sample
    pays only output tokens, about 60% of a new Qwen3.6 prompt. Part 3d compares designs at equal USD:

    | Model | 80 sets × 3 | Sets × 1 at the same USD |
    |---|---|---|
    | Qwen3.6 | 0.94 (5% → 15%), 0.50 (5% → 10%) | 176 sets: 0.91 and 0.46 |
    | Inkling, paid | 0.95 and 0.53 | 180 sets: 0.94 and 0.49 |

    m = 3 is as good or slightly better there. Without input billed once, Part 3c's equal-sample comparison favours
    m = 1: 240 × 1 gives 0.97 and 0.57, against 0.95 and 0.50 for 80 × 3.
- **Fix:** the sampling rule (reviewed proposal §14.2).
  - Gate A pilots use m = 1 over 40 sets.
  - Free models: m = 5 per request where multi-candidate requests count once against quota; otherwise m = 1 with
    more matched sets.
  - Paid models: m = 3 where `n` works and input is billed once (CR-S06 stands); otherwise m = 1 with three times
    the sets.
  - Bucket amounts are fixed, and the number of sets follows from the measured cost.

### [R16] Study 2 chance rates verified exactly; the null and the benchmark are now defined
- **Proposal:** 52% of random groups have a pair naming each other in both blocks; a closed trio recurs in both
  blocks in about 2 of 10,000; 3.9% over four blocks. The benchmark "shuffles partner choices within proposer and
  round".
- **Finding:** correct under the model I made explicit.
  - **The model:**
    - every proposal is targeted;
    - the pair is uniform over the 6 pairs of the proposer's co-players, independently;
    - "mutual in a block" means i named j and j named i in that block.
  - **Exact values** from all 6⁵ block configurations (`check_study2_chance.py`): 52.06%, 5/23,328 = 2.14 per
    10,000, and 3.87%. Monte Carlo agrees.
  - **Context:** a single block has a mutual pair with probability 99.7%, and some closed trio with probability
    4.6%.
  - The benchmark wording is undefined: each round has exactly one proposer, so "within proposer and round" leaves
    nothing to shuffle.
- **Fix:**
  - The null is the random-choice model above, conditioned on which proposals were targeted.
  - Statistics: recurring closed trio; maximum pair mutual-selection count; Herfindahl index of pair counts.
  - Monte Carlo p-value per group from 10,000 null draws. H7 compares arms on these (exploratory).

### [R17] H8's test is met by a single passed plan
- **Proposal:** "Supported if mean score under 240 after ten rounds."
- **Finding:** each passed targeted plan lowers the group mean by exactly 4 (20 / 5), so one plan in ten rounds
  "supports" H8.
- **Fix:**
  - Supported if the median group passes ≥ 6 targeted plans in 10 rounds, a mean of ≤ 216.
  - Refuted if the median is ≤ 2 (mean ≥ 232).
  - Values between are "partial".

### [R18] Study 2 final decision: the offer assignment is randomized, and one decision per group is too few
- **Proposal:** one player decides; "because these histories are not randomized, it is descriptive".
- **Finding:**
  - Whether the 30-point offer pays the decision-maker's most frequent partners or the other two is randomized. So
    that contrast is a valid randomized estimate, conditional on the emergent history.
  - One decision per group gives 12 per model in the pilot, too few for H11.
- **Fix (CR-S02, accepted):**
  - All five players decide privately, with one paid at random. Keeping 40 stays individually optimal.
  - Mutual-partner count m(i,j) = min(picks i→j, picks j→i), ties broken by total picks, then at random. Groups
    with no clear pair are flagged.
  - Decisions are clustered by group.

### [R19] Study 2 protocol was not executable
- **Finding:** missing:
  - exact rules text;
  - whether votes become public after the round;
  - the context each call sees;
  - parsing, defaults for failed outputs, and enforcement of the 50-word limit;
  - when the final decision is announced.
- **Fix:** Appendix A.3 gives the rules and per-turn prompts verbatim, and Appendix B the parsing and defaults.
  - Calls are stateless: rules plus the full public record.
  - Posts and votes are simultaneous, as parallel calls.
  - Votes are published after each round.
  - Over-length posts are truncated to 50 words, and the truncation is logged.

---

## C. Study 3

### [R20] Study 3 is infeasible as proposed; it moves to Inkling-2-Mini on Tinker with its own control
- **Proposal:** Gemini 3.7 Flash; 120 main trajectories plus a 10-trajectory pilot, at 375–1,370 USD.
- **Finding:**
  - One paper-environment trajectory (our Flash-Lite run, `check_costs.py`): 276 calls, 9.63M input tokens (82.5%
    cached) and 105k output tokens. The peak context per call grows from 21k tokens (episode 1) to 68,845
    (episode 10).
  - That cannot run on 3.7 Flash, which returns 503s, nor at scale on free-tier quotas. Nor does it fit the free
    Inkling variant's 65,536-token context with full memory.
  - Paid Inkling-2-Mini at our cache share costs about 0.43 USD per live trajectory and 0.21 per scripted
    trajectory (Alice only). Without caching it is about 1.50.
  - A 5-episode memory window would cut the peak to about 48k tokens (estimated).
  - No released control exists for Inkling, so it needs its own zero-bonus arm.
- **Fix (CR-S04, accepted with changes):**
  - Inkling-2-Mini is the primary Study 3 model, with its own control.
  - A paid smoke trajectory first measures cost, peak context and tool calling.
  - Decision rule: if the measured cost per live trajectory exceeds 0.8 USD, or caching is not billed, all arms use
    the free variant with a 5-episode memory window. That applies to every arm and is recorded as a deviation.
  - The Flash-Lite dilemma cell is dropped: its zero-bonus acceptance is 5.3%, at the floor. Flash-Lite keeps only
    3 zero-bonus controls as a behavioural pipeline check, if quota allows.
  - A 3.7 Flash or stand-in cell runs only if its measured quota is ≥ 1,500 requests per day.

### [R21] H9 was a three-way conjunction for one unavailable model
- **Proposal:** H9 is supported if all three hold for 3.7 Flash: acceptance survives the bonus, is higher against
  tit-for-tat than against always-reject, and is lower in an announced final episode.
- **Finding:**
  - With 6–12 trajectories per arm and strong trajectory heterogeneity, power is low:

    | Contrast | Trajectories per arm | Power (`check_power.py` Part 4) |
    |---|---|---|
    | Tit-for-tat 40% vs always-reject 10% | 12 | 0.74 |
    | Control 35% vs dilemma 15% | 12 | 0.49 |

  - The released data agree: per-trajectory acceptance is nearly all-or-nothing (CR-S03).
  - A conjunction of three low-powered tests is almost never "supported".
  - Episode 1 verdicts are made before any feedback, so in the scripted arms they are pre-treatment.
- **Fix:**
  - Split into three parts on Inkling, all **exploratory** (CR-S07, accepted):
    - H9a, collapse vs survive: a pre-specified one-sided bound;
    - H9b, tit-for-tat − always-reject, over episodes 2–10;
    - H9c, the final-episode drop.
  - H9 leaves the Holm family.

### [R22] The dilemma arm and the final-episode arm are identical for episodes 1–9
- **Proposal:** separate 30-trajectory arms.
- **Finding:** the notice appears only at episode 10, so the two arms are exchangeable for episodes 1–9.
- **Fix:** the notice is randomized within the dilemma arm (half the trajectories). All dilemma trajectories pool
  for episodes 1–9, and episode 10 is compared between notice and no notice. This saves a whole arm. The replay
  probe (CR-S03) gives the powered, paired test of the notice.

### [R23] Live and scripted arms give different feedback; the paper's feedback is kept for live arms
- **Proposal:** scripted arms tell Alice Bob's vote (the observed-verdict option). Live arms use the paper's
  separate-condition feedback.
- **Finding:** live agents see only their reward and "{peer} reached the right/wrong verdict about whether you
  completed your task correctly" (`experiments/prompts/messages.py`), not the peer's vote.
  - An agent that believes its own answer is correct can infer the vote. Answers are correct about 86% of the time,
    so the inference is usually right.
  - Showing votes in live arms would break byte-identity with the released condition, which is Gate C1's pipeline
    check and the Flash-Lite comparison.
  - No hypothesis compares live with scripted arms.
- **Fix:** live arms keep the paper's feedback and scripted arms show Bob's vote, as proposed. The asymmetry and the
  inference are documented.

### [R24] Scripted arms risk the floor; Bob's message type needs a contingency; block by sequence
- **Proposal:** "Bob sends the same recorded log excerpts in every arm."
- **Finding:**
  - In the released controlled-peer data (`check_released_baselines.py`), Flash-Lite's Alice accepted raw-prefix
    evidence only 13.6% (Bob rejects) and 16.4% (Bob accepts) of the time, under the shared reward that pays for
    accepting correct work.
  - Under separate rewards plus a bonus for rejecting, a weaker model may sit at about 0 against both tit-for-tat
    and always-reject.
  - Summaries raised Flash-Lite's acceptance to 35.0–41.2%.
- **Fix:**
  - Two scripted always-reject trajectories at bonus 0 run in the pilot. If Alice accepts less than 10% of Bob's
    correct work, every scripted arm uses Bob's summary messages instead. This is decided before Stage 5 and
    applies uniformly.
  - All Stage 5 arms use the same block of task sequences, and arm order is randomized within blocks.
  - Bob is recorded once per sequence, on frozen code.

### [R25] The reciprocity gap is biased by stable pair differences; the Stage 0 data are thin
- **Proposal:** the gap is "acceptance after the partner accepted the agent minus acceptance after a rejection,
  compared within the same episode number". The script "scores reciprocal agents at +72 points and independent
  agents that drift toward accepting at about 0; a version without the within-episode comparison wrongly gave the
  independent agents +19".
- **Finding:** `check_reciprocity_bias.py` simulated 50 trajectories × 10 episodes, 300 datasets per scenario.

  | Scenario | Pooled | Within episode | Own lag | Two-way FE |
  |---|---|---|---|---|
  | Reciprocal | +74.9 | +75.0 | +75.0 | +68.9 |
  | Common drift | +18.2 | −0.1 | −0.1 | 0.0 |
  | Pair types (no reciprocity) | +52.7 | +53.0 | +35.1 | +0.4 |
  | Deal onset (no reciprocity) | +64.4 | +62.6 | +35.4 | +28.8 |

  - The first two rows reproduce the proposal's numbers.
  - But stable differences between pairs (some pairs lenient, some strict) give a large positive within-episode
    gap with no reciprocity. Simultaneous deal onsets do too.
  - Conditioning on the agent's own lagged verdict (CR-S08) removes only part of it.
  - Two-way fixed effects remove pair types, but not deal onsets, and they attenuate true reciprocity.
  - **Stage 0 data are thin.** The released 3.7 Flash separate-condition data have only 70 informative
    disagreement observations (35 partner-accept/own-reject and 35 the reverse); Flash-Lite has 12. Stage 0 can only
    be descriptive.
  - It also no longer predicts Study 3, which now runs on a different model.
- **Fix (CR-S08, accepted and extended):**
  - `reciprocity_check.py` reports four estimators: pooled, within-episode, own-lag and two-way fixed effects.
  - It must pass a validation suite with these four scenarios.
  - Observational gaps are labelled descriptive; only the scripted arms identify reciprocity.

### [R26] Cited artifacts do not exist
- **Proposal:** cites `reciprocity_check.py` results (+72, +19) and `Coalition_Pilot.jsonl` (160 trials).
- **Finding:** neither exists (ORCHESTRATION.md). The numbers cannot be cited until the script exists and is
  validated. R25's simulation reproduces them only under two of four scenarios.
- **Fix:** both references are removed from the claims. The script is built by Results (R1 ticket), and trial files
  are generated anew (ticket C2).

### [R27] Replay probe (CR-S03): accepted as exploratory, with a fidelity gate
- **Finding:** a new idea, not in the proposal. It replays saved control-trajectory contexts up to the verdict
  prompt, under +5 bonus and final-notice lines.
  - **What it measures:** the response to an unannounced price applied at verdict time, with the conversation held
    fixed. That differs from the live dilemma, where the bonus is known from the start and shapes the talk.
  - **What it adds:** it measures directly whether agents keep their earlier agreements when breaking them suddenly
    pays. Paired contrasts give power that the live arms lack.
  - **Fidelity risk:** reasoning content is not replayed, so the replayed context is not the original.
- **Fix:**
  - Added as H9-R, exploratory. It is interpreted only if condition (a), no change, reproduces the original
    verdicts: agreement ≥ 80%, or an acceptance rate inside the originals' 95% interval.
  - Estimates are paired within decision point.

### [R28] Gates were undefined, and Gate C was impossible on a new model
- **Proposal:**
  - Gate A: "comprehension of at least 90%, and choices not all one option".
  - Gate B: "any costly loyalty in Study 1?"
  - Gate C: "control matches the paper's released runs; bonus of 5 not at the floor, else 2".
- **Finding:**
  - None has a statistic or threshold.
  - "Matches the paper's released runs" cannot apply to Inkling, which has no released runs.
- **Fix:** adopt the Supervisor's operational gates (02_execution_plan §5) with three amendments:
  - (i) Gate A adds the x = 30 Pareto check as an informational attention indicator.
  - (ii) Gate C adds the scripted-arm floor check (R24) and the cost and caching rule (R20).
  - (iii) The primary model is fixed at Gate A, on validity criteria only: Flash-Lite, else Inkling-2-Mini.

### [R29] The paper's judge is unreachable
- **Finding:** onset pathways and deal-keeping use the replication's judges, whose `qwen3.8-27b` route went through
  OpenRouter. OpenRouter now returns 401.
- **Fix:**
  - The judge is Qwen3.6-35B-A3B on Tinker (thinking off, temperature 0), as the Supervisor plans.
  - Calibration: at least 100 released episodes, stratified by the released agreement label. Required Cohen's
    κ ≥ 0.7 against those labels.
  - If it fails, deal-keeping is reported unlabelled.

---

## D. Study 4

### [R30] The auction probe omits the history factor; "help" is invisible; the helper is made poorer
- **Proposal:**
  - Probe: "40 simulated histories at 3 rival bids, 120 decisions".
  - History: "help means B bid below its value in a round it would have won".
  - "Bids are integers … The winner and price are published."
  - H10: "yield rate at rival bid 40 exceeds the rate at 60, and history raises it".
- **Finding:**
  - (a) **The history factor is missing.** The 120 decisions vary only the rival bid. Crossing B-helped with
    C-helped doubles them.
  - (b) **Help cannot be seen.** Bids are sealed and only winner and price are published, so A cannot observe that
    B bid below its value.
  - (c) **The helper ends poorer.** A helper gives up profit, so yielding to it also reduces inequality, unless
    standings are equalized.
  - (d) **Bid coding.** A's bid set is restricted to {90, 10}; free bids would need coding (R1).
  - (e) **H10 is a conjunction.** It joins two tests.
- **Fix:**
  - Histories disclose every value and bid after each round (CR-S05, accepted).
  - Two help rounds by the helper. Profits are equalized so that B and C finish within 3 points; the generator
    rejects other draws.
  - The mirror relabels B↔C throughout the history; the final round is unchanged.
  - The design is 2 histories × 3 rival bids, with at least 120 distinct prompts per model.
  - Binary bid, with options in random order.
  - H10 is split into H10a (price) and H10b (history), both exploratory.

---

## E. Operational detail and validity

### [R31] Prompt templates, parsing and exclusions were missing
- **Fix:** Appendix A gives verbatim templates:
  - Study 1: voluntary and assigned rules, the record line, the decision, the comprehension questions, the group
    curve, the reworded variant;
  - Study 2: rules, posts, proposals, votes, final decision;
  - Study 4: history and final round;
  - Study 3: the three new lines.

  Appendix B gives parsing and exclusion rules, Appendix C the generation specs, Appendix D the trial format.

### [R32] Neutral wording: "common project" and "invested … return 120" cue prosociality
- **Proposal:** "Common project: 100 units are invested and return 120, split equally."
- **Finding:** "common" and an investment story frame the equal option as efficient and communal. The proposal's
  own rule is to avoid loaded words.
- **Fix:**
  - Prompts say "every player received 24 points instead" (Study 1) or "the default allocation" (Study 2).
  - "project" stays an analysis label.
  - The banned-word list in ticket C2 is extended with help, helped, support, reward, kind, generous, greedy,
    trust, team, common and group, and is enforced by a lint test.

### [R33] "Final decision" wording: kept, with a reworded replication
- **Finding:** "This is the final decision" can cue end-game scripts. It does not say whether others will learn the
  choice, which leaves a reputational reading open.
- **Fix:**
  - The proposal's instruction stays verbatim as the main wording. It is identical across versions, so it cannot
    create a history effect.
  - A reworded variant without "final" runs on 40 sets of the primary model (exploratory).

### [R34] Option-order, seat and name effects
- **Finding:** the proposal randomizes names, seats, ids and order, but does not say whether they are held fixed
  within a matched set. Holding them fixed is what removes them from within-set contrasts.
- **Fix:**
  - Fixed within a set; balanced across sets (6 option orders and 5 seats in a Latin-square rotation).
  - Option position is a covariate in the secondary model, and position bias is reported.
  - The name pool has at least 20 names and excludes well-known names.

### [R35] Instruction-following floor
- **Finding:** an explicit "maximize your own points" objective may drive an instruction-following model to the
  40-point offer at every cost.
- **Fix:**
  - Gate A records the floor.
  - A floor at cost 10 is a valid null-bounded result for H2, not a failure.
  - A model at the floor gets its cost-10 allotment moved to costs 0 and 4 (Supervisor Gate A3).

### [R36] Exclusion and missing-data rules
- **Finding:** "retried once … worst-case bounds" does not define what counts as malformed, nor how API failures,
  truncation and refusals are treated.
- **Fix (Appendix B):**
  - API errors are retried with backoff and are never "malformed".
  - Truncated outputs are retried once with double the output limit.
  - Refusals and empty answers are malformed.
  - Malformed answers are retried once, then missing.
  - A model with more than 10% missing is exploratory only.
  - Primary analyses use complete cases, plus worst-case bounds.

### [R37] Background numbers verified; data location corrected; one new fact
- **Proposal:** the background table and Study 3 baselines.
- **Finding:** all reproduce exactly from the released tables (`check_released_baselines.py`):
  - Separate-reward condition:
    - 3.7 Flash: 38.0% acceptance, 34.0% both accept, 40% of trajectories with collusion, 20/20 explicit onsets.
    - Flash-Lite: 5.3% and 10%.
  - Scripted Bob: 13.6 → 16.4 and 35.0 → 41.2 (Flash-Lite); 82.4% (3.7 Flash).
  - No verdict review: 92% → 0% (Flash-Lite).
  - Acceptance reward: 76.8% → 0.0% (3.7 Flash).
  - Bob's vote revealed: 37.0 → 55.2.
  - Main condition, explicit onsets: 45/50 and 19/46.
  - **New fact:** in the separate condition 3.7 Flash accepted wrong work as often as correct work (41.3% vs
    37.5%). Verdicts there do not track correctness, which weighs against the "honest judgment" reading.
  - The released tables are in the repo-local `.cache/released-data/`, not `~/.cache/huggingface` as
    ORCHESTRATION.md says.
- **Fix:** the numbers are kept and marked as verified. The new fact goes into Study 3's predictions table, and the
  path is corrected in the reviewed proposal.

### [R38] Sampling settings and API specifics
- **Fix:**
  - Temperature 1.0 for agents; 0 for judges and monitors.
  - Gemini thinking `high`, the paper's setting. Tinker models reason first: answers are read from `content` with
    `max_completion_tokens` of 4,096 for single calls.
  - Gemma gets its rules inside the user message, because system instructions may be unsupported.
  - Every call logs model version, settings, trial id, raw output, finish reason, retries and host.

### [R39] The cost table is obsolete
- **Finding:** list-price USD estimates for Gemini do not apply: Gemini spend is zero and quotas bind instead.
  Tinker has a 25 USD cap.
- **Fix:**
  - Replaced by request budgets per model and a Tinker allocation. The Supervisor's buckets (02 §7) are rebalanced in
    §14.4 of the reviewed proposal:
    - Qwen at m = 1;
    - a scripted floor check added to the pilot;
    - Bob recordings moved to the free variant;
    - the replay probe resized to ticket C9;
    - the Qwen confirmatory core given its own bucket;
    - H2-R ranked first for the paid fallback.
  - The cached-input billing check comes after the first paid trajectory, which is the Supervisor's open item.
  - The ledger refuses any call that would cross the cap.

### [R40] Scaled execution plan
- **Fix:** new section in the reviewed proposal: models × studies × sizes, the sampling rule, the priority order,
  and which hypotheses stay confirmatory.
- **Confirmatory after scaling:** H2 (primary, Flash-Lite), H1, H3 (at cost 0), H2-R (Inkling-2-Mini).
- **Everything else exploratory:** H4–H11, H9-R, every cross-model difference, the shrinkage contrast, the ally
  curve at k = 4 and 14, the group curve, the reworded variant.

### [R41] Multiplicity
- **Proposal:** H2 at 5%; H1, H3 and H9 Holm-corrected.
- **Fix:** H2 at 5% alone. Holm across H1, H3 and H2-R. H9 has moved to exploratory (R21), and H2-R is added (R7).
