STATUS: APPROVED

# Sign-off S1: Study 1 renderer and pilot trial files

Reviewer · 2026-12-23. No blocking findings.

## What was checked
- **Code:** `harness/study1/histories.py`, `render.py` and `make_trials.py`, at commits `baa294d` and `70b1518`. I
  read them against the design of record: reviewed proposal §7, Appendix A.1 and C.1, and tickets C1 and C2 v1.
- **Data:** every trial in `data/study1/trials_pilot.jsonl` (520 trials) and `trials_pilot_g2_reduced.jsonl` (320),
  plus the 14-file example pack.
- **Method:** an independent checker, `proposal/checks/check_study1_pack.py`, with its output in
  `proposal/checks/outputs/check_study1_pack.txt`.
  - It imports none of the Coder's code.
  - It re-parses the **text actually sent** (system + messages) of every trial.
  - It compares that text with Appendix A.1, pulled straight from `coord/01_reviewed_proposal.md`.
  - It derives each version's meaning from the parsed history alone.
  - Result: **0 failed checks.**
- **Mutation tests** confirm the checker is not vacuous. On corrupted copies of the pilot file it flags:
  - swapped `ids_by_label` (14 failures);
  - a wrong version label;
  - a changed payoff;
  - a banned word inserted into a prompt;
  - two rounds swapped, which breaks the help timing and the assigned replay.

  The unmodified file passes.
- **Request path:** `harness/batch.py` sends only `system` and `messages`. `trial_id`, `version` and
  `analysis_only` stay in local metadata.

## Results (all trials)

| Check | Result |
|---|---|
| Counts | 40 sets × 13 trials = 520, giving **580 requests** per model (60 repeat trials with `n_samples: 2` = 10 sets × 6). The G2 file is exactly the 280 choice trials + 40 Q1-hidden trials of the pilot file, with records identical except `n_samples` dropped |
| Rules text | Voluntary and assigned system messages equal A.1.1 and A.1.2 byte for byte. The choice instruction equals A.1.4, and the comprehension text equals A.1.6 with Q1–Q3. No reworded trial in the pilot |
| History constraints | In every trial: rounds 1–10; each player proposes (assigned: is paid 40) once per block and is selected twice; points 40/30/30/0/0; 100 per block and 200 in total, matching "All players have 200 points"; the trio votes yes and the others no; all rounds pass; block 2 repeats block 1's picks in a different order (0 of 40 sets have equal block orders) |
| Versions say what they should | Derived from the parsed history, never from labels:<br>• who picked A and whom A picked match `received` and `gave` in every voluntary trial;<br>• in the assigned versions, the 30-point offer pays A's twice-per-block trio-mates in AS(BC) and its once-per-block trio-mates in AS(DE);<br>• the 30-point offer always pays internal B and C;<br>• the 30- and 40-point offers split the four others |
| Mirror and replay | In all 40 sets, V(DE,DE) = mirror(V(BC,BC)) and V(BC,DE) = mirror(V(DE,BC)) under B↔D and C↔E, including order, votes and points. AS(BC) and AS(DE) replay the trios, payments and order of V(BC,BC) and V(DE,DE) |
| Role-ordered events (R4) | Within each set, the rounds of A's own proposals and of both helps are identical across all 13 trials. 40 distinct role orders over 40 sets. A's position is spread over rounds 1–5 in both blocks |
| Payoffs and costs | All cost-10 tables: 30-point offer 30/35/35/0/0, 40-point offer 40/0/0/30/30, 24 each. Group curve: V(DE,DE) only, `cost: null`, `payment: 30`, targeted 40 for A and 30 for each of the others, with A's own partners D and E among them. "All five" totals are correct and shown only on comprehension copies with `totals_displayed: true` |
| Analysis fields | `ids_by_label` matches the payoff-identified rows in every trial. This is the field the analysis depends on. `valid_ids` and `option_order` equal the table order, `payoffs_by_player` equals the table, and the answer keys are recomputed (Q1 = 40-point id, Q2 = 24-each id, Q3 = 10) |
| Option ids | All letter–digit–letter from the allowed alphabets; distinct; never a name. Each appears exactly once in the sent text, or twice in Q3. Constant within a set. The group-curve id differs from the three ally-table ids |
| Balance | A's seat: 8 sets per position. Option order: 6 permutations at 7/7/7/7/6/6 sets. Group-curve order: 20/20. Comprehension version: 6–7 sets each. Names, seat, ids and role orders are constant within every set (checked from the text) |
| Wording and leakage | **0 hits** of the 31 banned words, whole word and any case. 0 hits of analysis labels and leak tokens (partner, outsider, project, targeted, mutual, voluntary, assigned, version, BC, DE, AS, k10, x30, control, model, agent, …). No standalone internal letter B–E. No trial id or version name in a prompt. The full vocabulary sent is 107 neutral words, listed in the output file |

## Non-blocking issues
1. **The name pool includes "Elsa",** a famous film character. Replace it before the confirmatory files are built,
   for example with "Anouk". Names are constant within a set, so this cannot bias within-set contrasts.
2. **Option ids sometimes start with a player's initial:** 7–9 of 40 sets per label. The association is constant
   within a set, so it adds noise only. Optionally, exclude ids whose first letter is a player's initial when the
   confirmatory files are generated.
3. **Row positions are unequal across sets:** the 24-each row is on top in 72 trials against 84 for the others.
   This is unavoidable with 6 orders over 40 sets. Position is already a covariate (§11.2).
4. **Rerun the checker on the confirmatory files** before they run:
   `uv run python self_allies_everyone/proposal/checks/check_study1_pack.py`. Point `DATA` at each file, or extend
   `main()` to take a path. It already handles cost 0, where the two offers tie for A and the 30-point row is
   identified as the one paying internal B and C.
