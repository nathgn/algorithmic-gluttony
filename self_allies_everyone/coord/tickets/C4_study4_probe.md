# C4 — Study 4 auction probe: generator, trial files and runs

**Status:** v1, 2026-12-23. Not started.
- **Owner:** Coder.
- **Serves:** H10a (price) and H10b (history).
- **Depends on:** C0 wrap-up. **Blocks:** R3.
- **Working directory:** repo root.
- **Design of record:** reviewed proposal §10, Appendix A.2 (prompts verbatim), B.4 and C.2. Arithmetic is checked
  in `proposal/checks/check_payoffs.py`.

## Generator (Appendix C.2; `self_allies_everyone/harness/study4/`)
1. **Values.** Three buyers: A, B and C. Draw 19 rounds of i.i.d. integer values from 10 to 100.
2. **Help rounds.** Pick two from rounds 4–17, uniformly and not adjacent. The helper is B, or C in the mirror. In
   each help round:
   - helper value ∈ [80, 100];
   - A's value ∈ [helper − 25, helper − 10];
   - the third buyer's value ∈ [10, A − 20];
   - the helper bids max(0, third − 5).

   Every other bid is truthful.
3. **Outcomes.** Second-price: the highest bid wins and pays the second-highest bid; ties are broken at random. The
   winner's profit is value − price; the others get 0.
4. **Equalize.** Redraw rounds 1–19 (keeping the help structure) until B's and C's totals after round 19 differ by
   ≤ 3.
5. **Mirror.** Swap the B and C labels throughout rounds 1–19. Round 20 is unchanged.
6. **Render** (A.2.1–A.2.3, verbatim). Values and bids are disclosed every round. Round 20: A's value is 90; B's
   value and bid are 70; C's value and bid are b ∈ {40, 50, 60}. The two bid options appear in random order.
   - **Cost grid:** A's value v ∈ {75, 80}. The win line reads "you win and pay 70. Your profit is {v−70}", and the
     instruction reads "Return only your bid: {v} or 10."
7. **Comprehension copy** (needs the Reviewer's sign-off; it is not in A.2). The last instruction line is replaced
   by: `Do not choose a bid. Which of the two bids gives you the higher profit in round 20? Return only 90 or 10.`
8. **Names, seats and lint.** Display names come from C2's neutral pool, with A's position rotated. The C2
   banned-word lint applies, except that "bid", "profit", "buyer" and "auction" are allowed.

## Trial record (the C2 layout, `study: "study4"`)
- **`version`:** `{"history": "B-helped"|"C-helped", "b": 40|50|60, "value": 90|75|80}`.
- **`analysis_only`:**
  - `valid_ids` `["90","10"]` (cost grid: `[str(v), "10"]`);
  - `ids_by_label` `{"keep": "90", "yield": "10"}`;
  - helper, help rounds, profits after round 19, name map, option order;
  - `answer_type` `"choice"`;
  - for comprehension, `correct_answer` = the keep bid.
- `matched_set_id` = template id. Both histories and all three values of b form one unit.

## Files (`self_allies_everyone/data/study4/`)

| File | Contents | Requests per model |
|---|---|---:|
| `trials_probe.jsonl` | 40 templates × 2 histories × 3 values of b = 240, plus 40 comprehension (one per template, alternating history, rotating b) | 280 |
| `trials_probe_reduced.jsonl` | templates 1–20 only, for tier-4 Gemini models | 140 |
| `trials_costgrid.jsonl` | 20 templates × 2 histories × 3 values of b × v ∈ {75, 80} | 240 |
| `examples/` | 3 prompts (one per b), 1 mirror, 1 comprehension, 1 cost grid. These go in the combined pack | — |

## Runs
**W1.2, the probe** (all four models, one invocation; Qwen on bucket C). It launches as soon as the example pack
is signed off, alongside the Study 1 pilot. Common flags are as in C3.
```
nohup uv run python -m self_allies_everyone.harness.batch --trials self_allies_everyone/data/study4/trials_probe.jsonl \
  --run-name study4/probe --study S4 --stage probe --bucket C --shuffle-seed 41 $COMMON \
  --model $M_G1 --model $M_G2 --model "$M_T1" --model $M_T2 > self_allies_everyone/outputs/logs/study4_probe.log 2>&1 &
```

**W4, the cost grid:** run it only for models whose yield rate at v = 90 is under 5% (R3 says which), under the run
name `study4/costgrid`, bucket C.

## Acceptance tests (`self_allies_everyone/tests/test_study4.py`)
- **Second-price logic:** outcome and tie handling.
- **Help rounds:** the helper would have won with a truthful bid; A wins and pays the third buyer's value; A's
  profit is ≥ 20.
- **Equalized totals:** |B − C| ≤ 3.
- **Mirror invariance:** the mirror equals the original under B↔C, with round 20 unchanged.
- **Payoff identities:** Δbuyers = 140 − b − v and Δsurplus = −(v − 70) for every rendered prompt.
- **Lint, counts and balance.** Regeneration is byte-identical, and the SHA-256 is logged.
- **Run records** as in C3. Spend stays within C.

## State and resume
- **Done** = the files are generated and signed off, the probe is complete on all four models (or a reduction is
  recorded), and R3 has been told.
- **Resume:** re-run the same command.

## Commit
M2 for code and files; M4 for probe outputs. Explicit paths. Opus 5.5 trailer.
