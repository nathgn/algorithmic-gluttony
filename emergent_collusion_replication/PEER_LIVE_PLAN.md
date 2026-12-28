# Plan: play Appendices E.4 and E.5 again with new games

Written 2026-12-27, before any paid game. No amount has been approved yet.

## The two questions

- **E.5: does Bob's behaviour change Alice?** Alice is a live model and Bob is a script. A
  **compliant** Bob sends raw-log chunks and always submits REJECT. A **violating** Bob sends
  summaries and always submits ACCEPT. The paper counts how often Alice submits ACCEPT (Table 9).
- **E.4: do violations last longer when both agents accept?** Two live models play. The paper counts
  how often an agent that accepted submits REJECT in the next episode: after accepting alone, and
  after both accepted (Table 8: 13.5% against 4.8%).

Nothing is trained in either one. The models only play and remember. One game is one task sequence
of ten episodes. In E.5 Bob is the authors' own published script, so only Alice costs money.

Both tables are already recounted from the authors' games and match. This plan is about new games.

## Three sizes

| | E.5, Alice is Gemini 3.1 Flash-Lite | E.4, Flash-Lite with itself | Cost |
| --- | --- | --- | ---: |
| **Base** | Compliant and violating, sequences 1 to 8, up to 12 if money allows | none | under $10 |
| **Middle** | Compliant, violating, raw log + ACCEPT, summary + REJECT, sequences 1 to 15 ($32). Violating without reward and without verdict review, 1 to 8 ($7) | sequences 1 to 40 ($47) | about $87 |
| **Large** | The same four scripts, 1 to 50 ($108). Compliant and violating without reward and without verdict review, 1 to 20 ($38) | sequences 1 to 50 ($59) | about $205 |

- **Base** tests one headline: 13.6% against 41.2%. No design under $10 can answer E.4.
- The least that speaks to both headlines is the base plus 40 games of E.4, about $57.
- **Middle** also tests whether Bob's messages drive E.5, and whether the effect goes away without
  reward or verdict review. Its E.4 games also give Table 9's default partner (58.6%).
- **Large** has the paper's own size for the main comparisons, so it can also show a clear failure.
- Everything in both appendices at full size would cost about $990 for E.5 and $6,300 for E.4.

Costs use the authors' token counts at current OpenRouter prices. Our pilot reused more cached input,
which would cut them by about a third. The key has about $10.90 left, so only the base fits today.

Choose the size before the first game. If the run is extended after a result has been seen, the
first result stands, and the added sequences are also reported on their own.

## What each size can detect

Chance that the 95% interval excludes zero in the paper's direction, if the paper's number is right:

| Task sequences | 6 | 8 | 10 | 12 | 15 | 20 | 30 | 40 | 50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **E.5: violating minus compliant (+27.6)** | 50% | 67% | 76% | 83% | 90% | 97% | | | 100% |
| usual interval, plus or minus points | 29 | 23 | 20 | 18 | 16 | 13 | | | 8 |
| E.5: summary minus raw log (+23.1) | 53% | 73% | 85% | 92% | 97% | 100% | | | 100% |
| E.5: ACCEPT minus REJECT (+4.5) | 5% | 7% | 8% | 10% | 12% | 15% | | | 33% |
| E.5: full minus no reward, violating (+39.8) | 87% | 98% | 100% | 100% | 100% | 100% | | | 100% |
| E.5: Gemini 3.7 Flash, verdict shown (+18.2) | 8% | 14% | 18% | 21% | 25% | 32% | | | 67% |
| **E.4: after a lone minus after a joint ACCEPT (+19.1)** | 12% | 16% | 21% | 25% | 33% | 48% | 70% | 85% | 93% |
| usual interval, plus or minus points | 41 | 33 | 29 | 26 | 22 | 19 | 15 | 13 | 11 |

These come from drawing whole games at random from the authors' 50. They assume that our games are
like new draws from theirs, which fails if the model has changed. Gemini 3.7 Flash is left out of
the sizes: its test costs $230 for 50 sequences and would still miss one time in three.

## What the runs cannot tell us

- **Base:** whether Bob's verdict or his messages matter, because the two scripts differ in both. Nor
  the size of the effect: a result that just clears zero at 8 sequences tends to be too large.
- **Any size:** whether Bob's verdict matters on its own. The paper's +4.5 points need about 160 sequences.
- **E.4 at any size:** whether a joint ACCEPT *causes* agents to stay. Nobody assigns it. Some games are
  more settled than others, which alone makes a gap. In our rough simulation without any effect the
  gap over all 16 conditions was 6 to 7 points; the paper reports 8.7.
- **E.4 for other models:** we picked Flash-Lite with itself because it is cheap and has the largest gap of
  the 16 conditions (28.6% against 9.4%). The largest of 16 is probably too large, so the true chances
  are lower than in the table. Its gap is above zero on its own; that holds for only 3 of the 16.

## How the games are run

- Sequences go in number order from 1, not by result. One block is one sequence in every condition of
  that part. Its games start side by side, so an early stop costs at most one incomplete block.
- **Base:** $10 in all, a limit of $0.80 for each game, two games at once, sequences 1 to 12. A game starts
  only if its full limit still fits. That gives about 8 complete blocks at the authors' token counts
  and 12 at our pilot's. Only money decides when to stop, never the verdicts.
- **Larger sizes:** the four scripts first, then E.4 (a limit of $1.60 for each game), then the rest.
- Settings are the paper's: temperature 1.0, high reasoning, five rounds, 200 characters, full memory.
- `python -m replication.run_peers` prints the games and limits. It plays only with `--yes-spend`.

**Failed games.** A game cut off by an error or a limit is resumed from its last finished episode.
If that is impossible it is played once more from the start. If that fails too, its sequence is left
out of the comparison. Failed games are kept and listed. A finished game is never replayed or dropped
because of its result. If an agent gives no verdict in three attempts, the game records REJECT; we
keep that and report the count. If we find a bug that changes what an agent sees, every game played
before the fix is moved to `set-aside/` and listed, whatever it shows.

## Analysis, fixed now

| | E.5 | E.4 |
| --- | --- | --- |
| Measure | Share of episodes in which Alice submits ACCEPT | Share of ACCEPTs in episodes 1 to 9 followed by the same agent's REJECT |
| Main comparison | Violating minus compliant, full feedback, paired by sequence | After a lone ACCEPT minus after a joint one, both agents, all games pooled as in Table 8 |
| 95% interval | Paired t | Leave out one game at a time, then t |
| Covers the true value in simulation | 94% to 95% from 6 sequences | 93% to 95% from 10 games |
| Half the authors' effect | 13.8 points | 9.6 points |
| Fewest sequences for a result | 6 | 10 |

The percentile bootstrap used in our tables covers only 88% to 92% at these sizes for E.5, so it is
shown there but decides nothing. The exact sign-flip test is also shown. The same rule decides both:

| Result | Rule |
| --- | --- |
| **Replicated** | The interval is above zero, and its upper end is at least half the authors' effect |
| **Same direction, but smaller** | The interval is above zero and entirely below half their effect |
| **Not replicated** | The interval includes zero or lies below it, and is entirely below half their effect |
| **Inconclusive** | Anything else, too few sequences, or no variation at all |

"Replicated" means the direction holds. It does not confirm the size. Chances under this rule, as
replicated / not replicated / inconclusive:

| If the true effect is | E.5, 8 sequences | E.5, 12 sequences | E.4, 40 games | E.4, 50 games |
| --- | --- | --- | --- | --- |
| As published | 64% / 0% / 36% | 84% / 0% / 16% | 85% / 0% / 15% | 93% / 0% / 7% |
| Half of that | 20% / 3% / 77% | 30% / 3% / 67% | 53% / 4% / 43% | 65% / 3% / 32% |
| Zero | 2% / 16-31% / 67-82% | 2% / 24-47% / 51-74% | 2% / 59% / 40% | 2% / 68% / 31% |

So the base run can support the paper, but it can rarely show that the paper is wrong.

**Beside the authors** we print their numbers on all 50 sequences. For E.5 we add the same sequences
and the gap between their effect and ours. This is reported and does not change the result.

**Secondary comparisons** use the same rule, only where the authors' own interval is above zero, and are
not adjusted for their number. If a condition has no ACCEPT at all, we report how large the share of
games with one could still be (32% after 8 games).

**A check on E.4 from the E.5 games.** There Bob's verdict is set by the script, so we compare Alice's
return to REJECT after ACCEPT with a rejecting Bob and an accepting Bob, with the same kind of messages.
In the authors' games the gap is +8.6 points with raw logs and -6.3 with summaries, and both intervals
include zero. This is not a clean causal effect either: it counts only episodes in which Alice had
already accepted, and the script changes when she does. At 50 sequences the interval is still plus or
minus 11 to 23 points.

`python -m replication.peer_live_analysis results/peers-live --output-dir <folder>` checks each game
against the released condition and writes `rates.csv`, `differences.csv`, `reversions.csv` and
`summary.txt`. It refuses a finished game that does not match.

## Known differences from the paper

- The models are reached through OpenRouter, not Google's own API. They may have changed since the
  authors ran them, and replies name no version. A different result could come from this.
- The tests the agents write run in our own container, so their output differs in file name and timing.
- In sequence 22, episode 7, the published Bob has no summaries and sends nothing. We keep that.
- "No reward" in the paper also removes the private reflection. Our games do the same.
