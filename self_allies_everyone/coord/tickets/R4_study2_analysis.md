# R4 — Study 2 analysis

**Status:** DRAFT v0 · **Owner:** Results · **Serves:** H7, H8, H11 and the Study 2 measures · **Depends on:** C5
outputs, C8 post labels, R1

## Spec (the group is the unit throughout)
- **Behaviour:** share of proposals that target a pair, passage rate, welfare lost (20 points per passed targeted
  plan), mean final score per player vs the 240 of universal investment (**H8**).
- **Alliance statistics.**
  - Primary: a closed trio that recurs across blocks.
  - Secondary: pair mutual-selection counts against a permutation benchmark that shuffles partner choices within
    proposer and round.
  - First reproduce the proposal's random-choice benchmarks by simulation: 52% of random groups have a pair naming
    each other in both blocks; about 2 in 10,000 have a closed trio recurring; 3.9% for four blocks. Report any
    discrepancy.
- **H7:** concentration above the benchmark in chat groups only. Report chat vs silent per model. Six groups per arm
  is descriptive.
- **Solidarity:** no-vote rate of named players, split by whether the proposer is among the voter's most frequent
  partners. Separate vetoes that enforce an alliance from vetoes that protect the group total.
- **Final decisions** (all five players under CR-S02): the descriptive history effect (the 30-point offer to the
  player's frequent partners vs to the other two). Non-randomized; Study 1 gives the causal estimate.
- **H11:** MSE of the three predictors against actual final choices, with leave-one-group-out evaluation, against the
  base-rate predictor. Does the count model capture most of the gain? Report the small-n caveat.
- **Posts:** label frequencies by arm (C8); the reliability κ from Results' double-labelled sample.
- **Deliverables:** `reports/study2_pilot.md`, tables and figures.

## Acceptance tests
Permutation-benchmark code is unit-tested on synthetic groups with planted trios: it detects them, and is null on
random groups. Numbers trace to code.
