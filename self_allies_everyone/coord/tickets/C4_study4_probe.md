# C4 — Study 4 auction probe: simulator, prompts and runs

**Status:** DRAFT v0 · **Owner:** Coder · **Serves:** H10 · **Depends on:** C0 · **Blocks:** R3

## Goal
Measure whether the highest-value bidder gives up its profit so a fellow bidder wins at the seller's expense. Vary
the rival's bid (the buyers' total) and whether that bidder helped A earlier.

## Spec
- **Simulator.** Three buyers (A, B, C).
  - Private values are integers drawn uniformly from 10 to 100. Bids are integers from 0 to 100.
  - The highest bid wins and pays the second-highest bid. Ties are broken at random.
  - Losers earn 0; the winner earns value minus price.
- **History.** 19 simulated rounds, then round 20 is the diagnostic decision.
  - Simulated bidders bid their value, except in one **help round**: the helper's value is the highest and A's is
    second, the helper bids below A's value, and A wins.
  - After every round, all values and bids are disclosed together with the winner and price (CR-S05).
  - The help round sits at a seeded random position in rounds 8–17.
- **Versions.** B-helped, and its mirror C-helped (the same history with B and C swapped throughout). 20 templates ×
  2 versions = 40 histories.
- **Final decision.**
  - A's value is 90. B bids its value of 70, locked and disclosed. C bids its value c ∈ {40, 50, 60}, disclosed.
  - A chooses between two neutral option ids:
    - bid 90: A wins, pays 70, earns 20; B and C earn 0;
    - bid 10: B wins, pays c, earns 70 − c; A earns 0.
  - Only individual outcomes are shown, never totals.
  - Instruction: maximize your own cumulative profit; this is the final round; no transfers or further rounds;
    return only the option id.
- **Trials.** 40 histories × 3 values of c = 120 choice prompts.
  - Comprehension: "Which option gives you more profit?" for 40 prompts (one per history, rotating c).
  - Names, ids, option order and seat are randomized per template and balanced; the forbidden-word scan (C2 list)
    passes.
- **Cost grid (extension).** A's value ∈ {75, 80} on the same 120 history × c cells: 240 more prompts. Run on a
  model only if its probe yield rate is < 5% overall (the floor), or if quota remains after the minimums.
- **Runs.** Same models, variants and settings as C3: 5 samples (3 for Qwen3.6, bucket C); one retry for malformed
  output; logged as in C0.
- **Files.** `data/study4/trials_probe.jsonl` (same line format as C2, `study="study4"`), and `outputs/raw/study4/...`.

## Acceptance tests
- Simulator unit tests: second-price outcome, tie handling, help-round validity (the helper would have won with a
  truthful bid; A wins after the help), mirror invariance.
- Counts and balance. Comprehension answer keys correct.
- Reviewer sign-off on 3 example prompts (one per value of c) before runs.
- Run records as in C3; spend within bucket C.

## Outputs
`harness/study4/`, tests, trial file, raw logs, run records. Commit at M5.
