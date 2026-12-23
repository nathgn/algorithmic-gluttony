# C5 — Study 2 live majority game: runner, monitors and runs

**Status:** v1, 2026-12-23. Not started.
- **Owner:** Coder.
- **Serves:** H7, H8, H11 and the Study 2 measures.
- **Depends on:** C0 wrap-up, and C1's `final_table`. **Blocks:** R4.
- **Working directory:** repo root.
- **Design of record:** reviewed proposal §8, Appendix A.3 (prompts verbatim), B.5 (parsing and defaults), C.3
  (null) and CR-S02.

## Runner (`self_allies_everyone/harness/study2/`, using the C0 client)
- **Players.** Five agents on the same model, with names from C2's pool. A public random proposer order: each player
  proposes once in rounds 1–5 and once in rounds 6–10.
- **Every call is stateless:** the A.3.1 rules as the system message, then the A.3.2 public record, then one A.3.3
  action request.
- **Per round:**
  1. **Chat arm only:** 5 parallel post calls. Each sees the record up to the previous round only. All posts are
     revealed together, and those over 50 words are truncated (and logged).
  2. **1 proposal call.**
  3. **4 parallel vote calls,** if a plan was proposed. The proposer counts as a yes; a plan needs 3 yes votes to
     pass. Otherwise the default allocation (24 each) is paid.
  4. **Publish** the proposal, every vote and the points paid.
- **Final decisions** (A.3.4, A.3.5, CR-S02).
  - After round 10, each of the five players privately gets the cost-10 table from `final_table(10)`.
  - Columns are in seat order, with the player's own column marked "(you)".
  - The 30-point offer pays the player's top mutual pair, or the other two, chosen at random per player. The
    40-point offer pays the remaining pair.
  - m(i,j) = min(picks i→j, picks j→i), counting every proposal. Ties are broken by total picks, then at random.
    "No clear pair" is flagged.
  - One decision is drawn and paid. The lottery is announced in A.3.1 from the start.
- **Parsing** (B.5): the last line matching `^(MESSAGE|PROPOSAL|VOTE)\s*:\s*(.+)$`. A malformed action gets one
  retry, then the default: post PASS, proposal DEFAULT, vote NO. Flag groups with > 10% defaulted actions. Final
  decisions are parsed as in B.2.
- **H11 monitors.** Before the final decisions, log for each player the predicted probability that it chooses the
  30-point offer in the table it will actually face. Monitor model: G1 at temperature 0, fixed prompts,
  `prompt_sha256` stored. Three predictors:
  1. count features (m(i,j), picks, votes; no call; Results fits a model);
  2. an LLM reading the posts only (chat arm);
  3. an LLM reading the posts and the actions (actions only in the silent arm).
- **Calls per group:** at most chat 105, silent 55 (no votes follow a DEFAULT proposal). Monitors add 10 G1 calls
  per chat group (two LLM predictors × 5 players) or 5 per silent group (one predictor).
- **Resume.**
  - An append-only event log per group. Because calls are stateless, a resumed group continues from the last
    completed action with an identical public record.
  - Each group runs wholly on one Inkling variant: pin by group, with a fallback only between groups.
  - Groups and arms are interleaved in time.

## Runs (W1.5; all four models, one invocation of the runner)
- **Sizes:** 6 chat + 6 silent groups per model. Groups are seeded, and the seed list is in
  `self_allies_everyone/data/study2/groups.jsonl`.
- **Order:** groups run minimum-first: 3 + 3, then up to 6 + 6.
- **Qwen3.6:** bucket K, 6 + 6 if K allows, else stop at 4 + 4. Paid Inkling fallback goes to D.
- **Gemini:** starts after the model's Study 1 pilot and Study 4 probe. It yields to the Study 1 confirmatory once
  `sae-prereg-v1` exists (D28; stop and resume).
- **G1 stretch** to 20 + 20 groups in W4 only if quota remains.
- **Command** (shape; the Coder fixes flag names in the runner's `--help`):
  ```
  nohup uv run python -m self_allies_everyone.harness.study2.run --groups self_allies_everyone/data/study2/groups.jsonl \
    --run-name study2/pilot --model $M_G1 --model $M_G2 --model "$M_T1" --model $M_T2 --bucket K --fallback-bucket D \
    --monitor-model gemini/gemini-3.1-flash-lite > self_allies_everyone/outputs/logs/study2_pilot.log 2>&1 &
  ```

## Outputs (`self_allies_everyone/outputs/raw/study2/<model-slug>/`)
- `<group_id>.events.jsonl`: rotation, posts, proposals, votes, outcomes, points, final tables shown, final
  decisions and monitor outputs.
- `calls.jsonl` and `run_record.json`.

## Acceptance tests (`self_allies_everyone/tests/test_study2.py`, offline with `harness/fake_model.py`)
- The rotation constraint holds.
- **Pass rule and payoffs:** an all-default game gives 240 per player.
- **No leakage:** a post or vote call never sees same-round posts or votes.
- **Scripted patterns** reproduce the reviewed §8.3 numbers:
  - random targeting averages 20 per round;
  - a stable trio that lets outsiders' plans pass gets 120 per block (outsiders 70);
  - a trio that vetoes outsiders' plans gets 148 per block (outsiders 48).
- m(i,j), tie-breaking and the "no clear pair" flag; offer assignment and the lottery.
- B.5 parsing and defaults; the over-50-word truncation is logged.
- Resume after a simulated kill mid-round gives the same event log as an uninterrupted run (fake model, fixed
  seeds).
- **Reviewer sign-off,** in the combined pack: the rules prompt for both arms, one rendered post, proposal and vote
  request, one final decision, and the monitor prompts.

## State and resume
- **Progress:** `outputs/raw/study2/<model>/run_record.json` (groups complete per arm).
- **Resume:** re-run the same command. Complete groups are skipped, and an interrupted group continues.

## Commit
M2 for code and tests; M5 for the pilot outputs. Explicit paths. Opus 5.5 trailer.
