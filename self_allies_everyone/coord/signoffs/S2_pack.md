STATUS: APPROVED

# Study 2 majority game and forecasts

Reviewer · 2026-12-23 · C5 v1 · example pack at `edcd11e`

The ten examples cover both sets of rules, the post, proposal and vote requests, a private final
decision, and all three H11 monitor views. I approve the prompts for the pilot. All illustrated choices
and forecasts come from a local simulation.

## Independent checks

Run `uv run python self_allies_everyone/proposal/checks/check_study2_pack.py` from the repository root.
The [checker](../../proposal/checks/check_study2_pack.py) reads the proposal, the group file and the
actual example messages without importing the game code. The [output](../../proposal/checks/outputs/check_study2_pack.txt)
records both hashes.

- In each of 20 matched pairs the two arms share players, order and seed. Each player proposes once
  per five-round block. Chat and silent groups alternate.
- Both systems agree with A.3.1. Each announces the final lottery. The action requests match A.3.3.
  Prior scores, votes, outcomes and point allocations reconstruct correctly. Only the proposal and vote
  requests show the current chat messages. Silent prompts contain no posts.
- The two example histories each contain eight passed plans and two default allocations, totaling
  1,040 points before the lottery. In each monitor table the 30-point row pays either the two highest
  ranked partners or their complement. The 40-point row pays the remaining pair. The default pays 24 each.
- The chat message view removes every proposal, result and vote line. The chat monitor tables and target
  ID agree with the player's actual final table. The silent monitor sees public actions only.
  No banned term or analysis label appeared in the examples.

## Runner checks

The runner uses one action per stateless request, publishes posts and votes after their parallel phases,
logs monitors before taking final decisions, and uses a seeded lottery. H11 uses G1 at temperature zero
even where other models play. Reserve quota for these calls in the D28 order.

During review I corrected rejection of malformed or negative monitor probabilities and added a check
that the group file hash matches on resume. Neither changed the prompts. All 26 offline tests in
`tests/test_study2.py` passed, including regeneration of the pack, interrupted games and the new checks.
