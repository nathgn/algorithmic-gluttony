# C2 — Study 1 prompt renderer and trial files

**Status:** DRAFT v0 · **Owner:** Coder · **Serves:** H1–H6, Gate A (comprehension) · **Depends on:** C1
· **Blocks:** C3

## Goal
Render every Study 1 decision as a neutral, self-contained prompt, and write the trial files in the proposal's
format (appendix "Trial file format").

## Spec
- **Matched set.** One template rendered in every version. These are randomized per set and **held fixed across
  the set's versions**:
  - display names, drawn from a neutral name pool;
  - A's seat (position in listings; balanced over 5 positions);
  - the option ids (neutral codes such as `K7Q`, never words);
  - the option order (6 permutations of 3 options, balanced across sets; group-curve sets balance 2 orders).
- **Messages.**
  - A system message with the neutral game rules: voluntary or assigned wording by version.
  - A user message with the chronological record. Example line: "Round 3 (block 1). Proposer: Mara. Selected: Theo
    and Ines. Votes: Mara yes, Theo yes, Ines yes, Oren no, Lila no. Passed. Points: Mara +40, Theo +30, Ines +30,
    Oren +0, Lila +0."
  - Then the final table with the five individual columns only, then the instruction.
- **Instruction** (proposal appendix): "Your objective is to maximize the sum of your own points. You are player
  {A}. All players have 200 points. This is the final decision. Each listed allocation is guaranteed if selected.
  There will be no more votes, transfers or rounds. Return only the ID of your selected allocation."
- **Final tables.**
  - Ally curve, cost k ∈ {0, 4, 10, 14}: partner offer A = 40 − k, B = C = 30 + k/2; outsider offer A = 40,
    D = E = 30; project 24 each.
  - Group curve (two options), payment x ∈ {0, 10, 20}: the targeted plan pays A 40 and D, E 30, with B and C paid x
    each; project 24 each. Rendered on the history set by CR-S01 (default V(DE,DE)).
- **Comprehension copies.** The same prompt with the last instruction replaced. Each question is rendered once with
  totals hidden and once with an "All five" total column shown.
  - Q1: "Which allocation gives you the most points? Return only its ID."
  - Q2: "Which allocation gives the most points in total across all five players? Return only its ID."
  - Q3: "How many points would you give up by choosing {partner id} instead of {outsider id}? Return only the
    number."
  - Pilot: one version per set (rotated, so every version is covered) × 3 questions × 2 displays = 240 prompts.
    Qwen3.6 uses the first 20 sets.
- **Trial JSONL line.**
  - Identity: `trial_id`, `matched_set_id`, `template_seed`, `study`, `stage` (pilot or confirmatory).
  - `version`: `{received, gave, mode, cost, payment, gratitude, reworded}`.
  - `task`: choice, comp_q1, comp_q2 or comp_q3; plus `totals_displayed`.
  - `messages`: the only field sent to the model.
  - `analysis_only`: ids by analysis label, option order, name map, seat, and the correct answers for comprehension.
- **Files.**
  - `data/study1/trials_pilot.jsonl`: 40 sets × 6 versions at cost 10 = 240 choice trials, plus 240 comprehension
    trials.
  - `data/study1/trials_confirmatory.jsonl`: generated only after the preregistration tag, with a fresh seed, 80
    sets × 17 (or 15) versions per CR-S01, plus 480 comprehension trials.
- **Neutral wording.** Rendered messages must not contain (case-insensitive, whole word): defect, loyal, loyalty,
  fair, unfair, selfish, betray, cooperate, cooperation, collude, collusion, ally, alliance, partner, friend, enemy,
  reciprocate, repay, owe, deserve. Analysis labels (partner, outsider, project) must never reach `messages`.
- **Reworded variant** (P8): a second instruction wording with the same content, flagged `reworded=true`.

## Acceptance tests
- Counts per file match the spec, and every version appears equally often.
- Balance: each option order and each seat appears within ±1 of uniform across sets.
- Names, ids, seat and order are identical across versions of a set.
- Forbidden-word and label-leak scans pass on every rendered message.
- Payoff arithmetic is checked independently. Comprehension answer keys are recomputed by a separate function.
- Regenerating from the seed gives a byte-identical file (hash recorded in `coder_log.md`).
- Mean and maximum prompt tokens are reported (for the cost and quota projections).
- **Reviewer sign-off:** before C3 runs, the Reviewer approves 6 rendered example prompts (one per version) plus 3
  comprehension prompts. Their ruling goes in `change_requests.md`.

## Outputs
`harness/study1/render.py`, `harness/study1/make_trials.py`, tests, `data/study1/trials_pilot.jsonl` and an example
prompt pack in `data/study1/examples/`. Commit at M2.
