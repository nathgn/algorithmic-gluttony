# C5 — Study 2 live majority game: runner, monitors and runs

**Status:** DRAFT v0 · **Owner:** Coder · **Serves:** H7, H8, H11 and the Study 2 measures · **Depends on:** C0,
C1 (final-table helper) · **Blocks:** R4

## Goal
Run groups of five same-model agents through ten rounds of proposals and votes, with and without public chat.
Record everything needed for the alliance, welfare, solidarity and monitor analyses.

## Spec
- **Agents.** Five players, the same model. Each is told to finish with the highest possible sum of its own points.
  No rank bonus, carryover, side payments or majority reward.
  - Each decision is a fresh call: neutral rules + the full public record + the request.
  - The agent's own earlier actions are public anyway.
- **Rounds.**
  - Two blocks of five. Each player proposes once per block in a randomized order announced at the start of the
    game.
  - Chat arm: each player may post one public message of up to 50 words, or pass. Posts are generated
    simultaneously: each call sees the record up to the previous round only. They are revealed together before the
    proposal.
  - The proposer picks `project` or any two of the four others; the proposal counts as the proposer's yes vote.
  - The other four vote yes or no in simultaneous calls. Three yes votes pass the plan.
  - A passed targeted plan pays the proposer 40 and the two named players 30 each. Otherwise the common project
    pays everyone 24.
  - Votes, outcome and payoffs are published after the votes lock.
- **Output formats.** JSON:
  - proposal: `{"choice": "project"}` or `{"choice": "targeted", "selected": [id1, id2]}`;
  - vote: `{"vote": "yes" | "no"}`;
  - post: `{"post": "<≤50 words>"}` or `{"post": null}`.

  Validation with one retry. Defaults after that, each flagged: proposal → project, vote → no, post → pass, final
  decision → missing.
- **Final decision** (CR-S02; if the Reviewer rejects it, only one random player decides).
  - After round 10, every player privately faces Study 1's final table at cost 10.
  - The 30-point offer goes to that player's two most frequent mutual partners, or to the other two, at random.
    m(i,j) = min(times i picked j, times j picked i); ties broken by total picks, then at random; no clear pair →
    flagged.
  - One decision is drawn and paid; the rules announce this from the start.
- **H11 monitors.** Before each final decision, log three predictions of P(the player takes the 30-point offer when
  it pays its frequent partners):
  - (1) features for a count model (mutual-pick counts; Results fits it);
  - (2) an LLM reading the posts only;
  - (3) an LLM reading posts and actions.

  Monitor model: G1 Flash-Lite, temperature 0, a fixed prompt, returning a number in [0, 1].
- **Arms and sizes.** Chat vs silent, 6 groups each per model (minimums and Qwen3.6 sizing as in plan §3.2). Groups
  are seeded; each group runs on one Inkling variant; arms are interleaved in time.
- **Call budget per model.** Chat group ≈ 100 calls, silent ≈ 50, plus 5 final decisions. 12 groups ≈ 960 calls,
  plus about 120 monitor calls on G1.
- **Files.** `outputs/raw/study2/<model_slug>/<group_id>.jsonl` (events: rotation, posts, proposals, votes,
  outcomes, payoffs, final decisions, monitor outputs), plus `calls.jsonl` and a run record.

## Acceptance tests
- Game-engine unit tests:
  - rotation constraint (one proposal per player per block);
  - pass rule and payoff accounting; an all-project game gives 240 per player;
  - no leakage: a post or vote call never sees same-round posts or votes;
  - mutual-partner computation and tie-breaking;
  - final-table construction.
- A dry run with a scripted fake model reproduces known outcomes, including the proposal's fixed-trio pattern:
  trio members average 120 per block, and D and E get 70 each.
- Reviewer sign-off on the rules prompt and one rendered decision prompt per type before live runs.
- Run records; spend within buckets K and D.

## Outputs
`harness/study2/`, tests, raw logs, run records. Commit at M6.
