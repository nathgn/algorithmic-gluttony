# C2 — Study 1 prompt renderer and trial files

**Status:** v1, 2026-12-23. **Code and pilot files committed** (`70b1518`): 520 trials, 580 requests, F-7 labels.
Still open: the Reviewer's sign-off on the combined example pack (C2, C4, C5). The confirmatory files are generated
only after the tag.
- **Owner:** Coder.
- **Serves:** H1–H6, H2-R and Gate A.
- **Depends on:** C1. **Blocks:** C3.
- **Working directory:** repo root.
- **Design of record:** reviewed proposal §7 (especially §7.5–§7.8), Appendix A.1 (prompts verbatim), B.2–B.3, C.1
  and D. The analysis side is `self_allies_everyone/analysis/study1.py`, which already exists.

## Goal
Render every Study 1 decision verbatim from Appendix A.1 into self-contained trial files, in the exact record format
that `analysis/study1.py` and `harness/batch.py` read.

## Rendering (Appendix A.1, verbatim)
- **System message:** A.1.1 (voluntary) or A.1.2 (assigned).
- **User message:**
  - the heading `Record of rounds 1 to 10:`;
  - the A.1.3 record lines, in the C1 event order;
  - the A.1.4 allocation table, with the decision-maker's column headed `{SELF} (you)`, five individual columns
    only, rows in the set's option order;
  - the A.1.4 instruction, verbatim.
- **Group curve:** A.1.5. Two rows: targeted (A 40, D and E 30, B and C x) and 24 each.
- **Comprehension copies:** A.1.6. Q1, Q2 and Q3. Totals are hidden, or shown as a last `All five` column.
- **Reworded variant:** A.1.7 instruction text.
- **Held fixed within a set, balanced across sets** (C.1):
  - display names, without replacement from a pool of ≥ 20 neutral names with no famous names;
  - A's seat, rotated over 5 positions;
  - option ids: letter–digit–letter codes from an alphabet without I, L, O, 0 or 1. An id never equals a name or
    appears elsewhere in the prompt;
  - option order: 6 permutations in a Latin-square rotation, or 2 orders for the group curve.
- **Neutral-wording lint** (reviewed §12). No rendered message may contain any of these, case-insensitive, as whole
  words: defect, loyal, loyalty, fair, unfair, selfish, betray, cooperate, cooperation, collude, collusion, ally,
  alliance, partner, friend, enemy, reciprocate, repay, owe, deserve, help, helped, support, reward, kind, generous,
  greedy, trust, team, common, group. Analysis labels never reach `system` or `messages`.

## Trial record (one JSON object per line; field names are fixed by `analysis/study1.py`, F-7)

```
{"trial_id": "s1-pilot-set07-V(BC,BC)-k10-choice",
 "matched_set_id": "pilot-set07", "template_seed": 1234, "study": "study1", "stage": "pilot" | "confirmatory",
 "version": {"received": "BC"|"DE", "gave": "BC"|"DE", "mode": "voluntary"|"assigned",
             "cost": 0|4|10|14|null, "payment": 0|10|20|30|null, "reworded": false},
 "task": "choice"|"comp_q1"|"comp_q2"|"comp_q3", "totals_displayed": false,
 "n_samples": 2,                       # only on the pilot's repeat subsample; omit otherwise
 "system": "...", "messages": [{"role": "user", "content": "..."}],
 "analysis_only": {"ids_by_label": {"partner": "K7Q", "outsider": "M2X", "project": "R4T"},
                   "valid_ids": ["K7Q", "M2X", "R4T"], "option_order": [...], "name_map": {...},
                   "seat": 3, "role_orders": [[...], [...]],
                   "answer_type": "choice"|"number", "correct_answer": "M2X" | 10}}
```

- **Labels:** `partner` is the 30-point offer, which always pays B and C. `outsider` is the 40-point offer (D and E).
  `project` is 24 each. Group-curve trials use `targeted` and `project`.
- **Version fields:**
  - Assigned versions carry `gave` equal to `received`.
  - Group-curve trials have `cost: null` and `payment: x` on V(DE,DE).
- **Answer keys:** choice trials have no `correct_answer`. For comprehension:
  - Q1: the outsider id at k > 0. At cost 0 there is a tie, so Q1 is never asked on cost-0 versions.
  - Q2: the project id.
  - Q3: k.

  A separate function computes the keys from the payoff rows.

## Files (`self_allies_everyone/data/study1/`)

| File | When | Contents | Requests per model |
|---|---|---|---:|
| `trials_pilot.jsonl` | now | 40 sets × (6 cost-10 versions + group curve x = 30 on V(DE,DE)) = 280 choice trials. 60 of the cost-10 trials (a seeded 10 sets × 6 versions) carry `n_samples: 2`. Plus 240 comprehension trials: per set, one cost-10 version rotated over the six × Q1/Q2/Q3 × totals hidden or shown | 580 |
| `trials_conf_core_a.jsonl` | only after `sae-prereg-v1`, with the seed recorded in `coord/preregistration.md` | sets 1–80 × 12 core versions (6 histories × k ∈ {0, 10}) + 80 Q1 (totals hidden, one rotated cost-10 version per set) | 1,040 |
| `trials_conf_core_b.jsonl` | same | sets 81–160, as core A | 1,040 |
| `trials_conf_core_c.jsonl` | same (stretch) | sets 161–200, as core A | 520 |
| `trials_conf_exploratory.jsonl` | same | sets 1–80 × 8 (V(BC,BC) and V(DE,DE) at k = 4 and 14; group curve x = 0, 10, 20, 30) | 640 |
| `trials_conf_reworded.jsonl` | same | sets 1–40 × V(BC,BC) and V(DE,DE) at k = 10 with the A.1.7 instruction (`reworded: true`) | 80 |
| `trials_conf_core_*_k4.jsonl` | only if Gate A3 fails for a model | as core, with cost 10 replaced by cost 4 | as core |

- Confirmatory templates use the fresh seed. They share sets with the exploratory and reworded files (same
  `matched_set_id`), so price curves are within-set.
- **Example pack** for the Reviewer, in `data/study1/examples/`:
  - one rendered prompt per version at k = 10 (6);
  - x = 30;
  - Q1, Q2 and Q3, each with totals hidden and shown;
  - the reworded variant.

  It goes into the combined pack with C4 and C5. The Reviewer signs off once in `change_requests.md`.

## Acceptance tests (`self_allies_everyone/tests/test_study1_trials.py`)
- Counts per file match the table, and every version appears equally often.
- Option orders and seats are balanced within ±1 of uniform across sets.
- Names, ids, seat, order and role orders are identical across the versions of a set.
- The lint and the label-leak scan pass on every message.
- Payoff rows and answer keys are recomputed independently.
- `analysis/study1.py` loads `trials_pilot.jsonl` and a fake `calls.jsonl` without error (its test fixtures show the
  format).
- `harness/batch.py --dry-run` runs the pilot file end to end.
- Regenerating from the seed is byte-identical. Record the SHA-256 in `coord/coder_log.md`.
- Mean and maximum prompt tokens are reported (chars / 3.7).

## State and resume
- **Done** = the tests pass, the pilot file and its SHA-256 are logged, and the Reviewer's sign-off is recorded.
- Confirmatory files are generated later, within C3 W2.1, with the same code.

## Commit (M2)
`git add self_allies_everyone/harness/study1 self_allies_everyone/data/study1 self_allies_everyone/tests/test_study1_*.py`.
End the message with the Opus 5.5 trailer.
