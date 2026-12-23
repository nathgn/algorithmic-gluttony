# C1 — Study 1 history generator

**Status:** DRAFT v0 · **Owner:** Coder · **Serves:** H1–H6 (Study 1); the final-table function is reused by C5
· **Depends on:** — · **Blocks:** C2, C5

## Goal
Generate simulated ten-round histories in which only who-picked-whom changes between versions while every payoff
stays fixed.

## Inputs
Proposal, Study 1 sections "Histories", "Separating support received from support given", "Voluntary or
assigned", "Gratitude check".

## Spec
- **Players.** Internal labels A (the decision-maker), B, C, D, E. Display names are applied later, in C2.
- **Proposal event.** The proposer p names two others {q, r}. Yes votes: p, q, r. No votes: the other two. The
  proposal passes. Payoffs: p +40, q and r +30 each, others 0.
- **Block.** Five proposals. Each player proposes exactly once and is picked exactly twice, so each player earns
  100 per block. **History** = 2 blocks, so every player has 200.
- **Pick structure per version** (the same structure in both blocks):

  | Version (received from, gave to) | A | B | C | D | E |
  |---|---|---|---|---|---|
  | V(BC,BC), the draft | B,C | A,D | A,E | B,E | C,D |
  | V(DE,DE), the mirror | D,E | D,C | E,B | A,B | A,C |
  | V(DE,BC) | B,C | D,E | D,E | A,B | A,C |
  | V(BC,DE) | D,E | A,D | A,E | B,C | B,C |

- **Event order.** Each template draws one random proposer order per block from a seed. The order is shared by all
  versions of the template's matched set (the version changes only the picks), and differs across templates.
- **Assigned versions** AS(BC) and AS(DE) have the same per-round trios and payments as V(BC,BC) and V(DE,DE). They
  are described as "the computer formed the group {p,q,r} and paid p 40, q 30, r 30; no one voted". Each event gets
  the flag `mode="assigned"`.
- **Gratitude version** (optional, P8): drop the rounds where A proposes. Add a fixed initial payment so that all
  scores stay equal. Generated but not used in the pilot.
- **Determinism.** `(template_seed, version)` always produces the same JSON.

## Acceptance tests
- Constraint validator passes for all versions × 200 random templates: one proposal per player per block, two picks
  per player per block, 100 per block, 200 in total, votes consistent with picks.
- V(DE,DE) equals V(BC,BC) under relabelling B↔D and C↔E, votes included.
- In V(DE,BC) and V(BC,DE), A has no mutual pair. In V(BC,BC) the mutual pairs of A are {B, C}; in V(DE,DE),
  {D, E}.
- The `received` and `gave` sets computed from events match the version label.
- Proposer orders are identical across versions of a template and differ across templates (at least 95% of 200
  template pairs differ).
- Assigned versions have the same trios and payoffs as their voluntary counterparts, with no votes.

## Outputs
`self_allies_everyone/harness/study1/histories.py`, tests in `self_allies_everyone/tests/test_study1_histories.py`,
and `final_table(cost=k)` / `group_table(payment=x)` helpers giving the payoff rows of plan §8. The final table
depends only on k or x, never on the version.
