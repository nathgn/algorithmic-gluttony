# C1 — Study 1 history generator (role-based event order)

**Status:** v1, 2026-12-23. **Done** (commit `baa294d`; 22 tests).
- **Owner:** Coder.
- **Serves:** H1–H6, H2-R. Its `final_table` is reused by C5.
- **Depends on:** nothing. **Blocks:** C2, C5.
- **Working directory:** repo root.
- **Design of record:** `coord/01_reviewed_proposal.md` §7.1–§7.3 and Appendix C.1. Verified tables are in
  `self_allies_everyone/proposal/checks/check_histories.py`.

## Goal
Generate simulated ten-round histories in which only who picked whom changes between versions. Every payoff, and
the timing of A's own proposal and of both helps, stays fixed within a matched set.

## Spec
1. **Players.** Internal labels A (the decision-maker), B, C, D and E. Display names come later, in C2.
2. **Event.** The proposer p names {q, r}. Votes: p, q and r yes; the other two no. The proposal passes. Points: p
   +40, q and r +30 each, the others 0.
3. **Block.** Five proposals: each player proposes once and is picked exactly twice, so each earns 100 per block. A
   history is 2 blocks, so 200 each. Block 2 repeats block 1's picks.
4. **Pick tables** (reviewed §7.2):

   | Version | A | B | C | D | E |
   |---|---|---|---|---|---|
   | V(BC,BC) | B,C | A,D | A,E | B,E | C,D |
   | V(DE,DE) | D,E | D,C | E,B | A,B | A,C |
   | V(DE,BC) | B,C | D,E | D,E | A,B | A,C |
   | V(BC,DE) | D,E | A,D | A,E | B,C | B,C |

5. **Role-based event order** (R4; this replaces v0's shared proposer order).
   - For each matched set and each block, draw a random permutation of the roles [A, h1, h2, o1, o2]. Block 2 gets
     its own permutation, also shared by the set.
   - Roles map to proposers by who picked A:
     - versions where B and C picked A (V(BC,BC), V(BC,DE), AS(BC)): h1 = B, h2 = C, o1 = D, o2 = E;
     - versions where D and E picked A (V(DE,DE), V(DE,BC), AS(DE)): h1 = D, h2 = E, o1 = B, o2 = C.
6. **Assigned versions.** AS(BC) and AS(DE) replay V(BC,BC) and V(DE,DE): the same trios and payments, in the same
   order. Each event is marked `mode="assigned"` and carries no votes. Its "paid 40" player is the proposer.
7. **Helpers.**
   - `final_table(k)` gives the rows of reviewed §7.1 and §7.4: 30-point offer A = 40 − k, B = C = 30 + k/2;
     40-point offer A 40, D and E 30; 24 each. Valid for k ∈ {0, 4, 10, 14}.
   - `group_table(x)` gives the targeted plan (A 40, D and E 30, B and C x) and 24 each, for x ∈ {0, 10, 20, 30}.

   Both depend only on k or x, never on the version.
8. **Determinism.** `(template_seed, version)` fixes the output. The gratitude version is not built (R12, deferred).

## Acceptance tests (`self_allies_everyone/tests/test_study1_histories.py`)
- Constraint validator over 200 seeds × all 6 versions: one proposal per player per block, two picks per player per
  block, 100 per block and 200 in total, and votes consistent with picks.
- **Mirror.** V(DE,DE) equals V(BC,BC), and V(BC,DE) equals V(DE,BC), under B↔D and C↔E. Order and votes must
  match too.
- **Help timing.** In each set, the positions of A's proposal and of both helps are identical across all six
  versions, in both blocks.
- **Mutual pairs** match the §7.2 table. A has mutual pairs only in V(BC,BC) ({B, C}) and V(DE,DE) ({D, E}).
- **Assigned versions** have the same trios, payments and order as their voluntary counterparts, with no votes.
- Role orders differ across sets: at least 95% of 200 set pairs differ.
- Payoff rows match `self_allies_everyone/proposal/checks/check_payoffs.py`.

## Outputs
`self_allies_everyone/harness/study1/histories.py` and its tests.

## State and resume
- **Done** = the tests pass and the module is imported by C2.
- **Check:** `uv run pytest self_allies_everyone/tests/test_study1_histories.py -q`.

## Commit (M2, with C2)
Explicit paths. The message ends with the Opus 5.5 trailer.
