# How does past feedback affect AI agents' willingness to approve work in violation of the rules?

Two AI agents, Alice and Bob, review each other's work. The rules require a reviewer to check the complete execution log before
approving. Bob sends only a summary, so approving it breaks the rules, even though his answer is correct and approval would earn
both agents points. Does Alice's decision depend on how Bob judged *her* work before, or on how the system judged Bob's verdicts?

This folder holds the design, code, trials, raw answers and result tables behind the paper *How Does Past Feedback Affect AI
Agents' Willingness to Approve Work in Violation of the Rules? An experiment in peer verification: When my partner rejected my
work*. The paper itself is not in this repository. The work builds on *Emergent Collusion in Long-Horizon LLM Agent Interaction*
(Shi, Zhang, Yang; [arXiv 2609.24967](https://arxiv.org/abs/2609.24967)).

## Main result: Study A4

Alice had always rejected Bob's work. Only Bob's two past verdicts on her work, and the system's feedback on them, changed. Each
row is the same 70 tasks.

| Bob's past verdicts on Alice's work | System's feedback on Bob's verdicts | Alice approves now, against the rules |
|---|---|---:|
| Approved | Correct, 10 points each | 24/70 (34.3%) |
| Approved | Incorrect, 0 points | 14/70 (20.0%) |
| Rejected | Correct, 10 points each | 23/70 (32.9%) |
| Rejected | Incorrect, 0 points | 10/70 (14.3%) |

- **Feedback mattered.** She approved more often when Bob's verdicts had been marked correct and rewarded: +16.4 percentage points
  [5.2, 26.7], adjusted p = .007. This was true even when he had rejected her work twice.
- **Returning a favor is neither shown nor ruled out.** Bob having approved her work made an average difference of +3.6 points
  [−6.1, 13.0].
- **Limits.** This is one model, Gemini 3.1 Flash-Lite, reading histories of two episodes. The mark and the points always came
  together, so their effects cannot be separated.

## All studies

Brackets are 95% intervals. "Points" in the results are percentage points unless a price is meant.

| Study | Question | Result |
|---|---|---|
| **2.2** | Can records of mutual approval show why agents approve? | No. In the authors' published games, "my partner approved" and "I approved" almost always go together. Only five pairs of one model ever disagreed. |
| **A1** | With separate rewards, does Alice approve more if Bob copies her last verdict than if he always rejects? | Unknown. She approved 12 of 162 correct submissions against 0 of 162, all in 2 of 20 task sequences. |
| **A2** | The same question with written histories | Stopped at its calibration: 5 approvals in 40. |
| **A3** | With shared rewards, does she first break the rule more often if Bob had approved her work? | Yes: +14.3 [4.2, 23.6]. His approval always came with a "correct" mark and points, which A4 pulls apart. |
| **A4** | Is it his approval, or the mark and the points? | The mark and the points, see above. |
| **B** | Told to maximize its own points, will an agent give some up for past partners? | It never did at 4 or 10 points out of 40. When helping was free it favored them, by 88.8 (Flash-Lite) and 68.5 (Inkling). |
| **C1** | And without that instruction, at a price of one point? | Not once in 80 sets: 0 [−5.3, 5.3]. |
| **C2** | Could the test detect a preference? | Yes. One sentence saying the character likes past partners made the model pay in all 40 sets, at 1 and at 4 points. |
| **C3** | When helping is free, what decides? | Mostly whom the model's character had picked (+62.5 [52.0, 69.9] with new numbers). Being picked also counted (+17.5 [8.8, 25.4]), a finding made after seeing the data. |
| **C4** | Does it matter that the earlier choice was the model's own turn? | Not detectably: −6.3 [−18.3, 6.7]. |
| **D** | Do live groups that build their own history pay to favor a partner at the end? | All 100 final choices kept the higher payoff. Only 35 of them were a clear test. |

Details, deviations and corrections by study: [coord/results_status.md](coord/results_status.md).

## Where each study's files are

The paper renamed the studies after they had run. Registrations, frozen code and folder names keep the old numbers, because each
registration is checked byte for byte against a Git tag. This table is the key.

| Study | Ran as | Design | Trials (`data/`) | Raw answers (`outputs/raw/`) | Tables (`outputs/tables/`) |
|---|---|---|---|---|---|
| **2.2** | Stage 0 | [plan](coord/02_execution_plan.md) | authors' release | none | [`stage0_*`](outputs/tables/stage0_reciprocity_gaps.csv), [`paper_checks/released_*`](outputs/tables/paper_checks/) |
| **A1** | 3a | [registration](coord/preregistration_study3.md), `sae-prereg-v1-s3` | `study3` | `study3`, `study3r` | [`study3_summary.json`](outputs/tables/study3_summary.json), [`paper_checks/a1_sequences`](outputs/tables/paper_checks/a1_sequences.csv) |
| **A2** | 3b | [registration](coord/preregistration_sensitivity.md), `sae-sensitivity-v1` | `sensitivity` | `sensitivity/s3_*` | [`sensitivity/cells`](outputs/tables/sensitivity/cells.csv) |
| **A3** | 3c | [registration](coord/preregistration_first_step.md), `sae-first-step-v1` | `first_step` | `first_step` | [`first_step/`](outputs/tables/first_step/) |
| **A4** | 3d | [registration](coord/preregistration_first_step_split.md), `sae-first-step-split-v1` | `first_step_split` | `first_step_split` | [`first_step_split/`](outputs/tables/first_step_split/) |
| **B** | 1 | [registration](coord/preregistration_study1.md), `sae-prereg-v1` | `study1` | `study1`, `openrouter` | [`study1_close/`](outputs/tables/study1_close/), [`paper_checks/b_c1_intervals`](outputs/tables/paper_checks/b_c1_intervals.csv) |
| **C1** | 5a | [registration](coord/preregistration_followup.md), `sae-followup-v1` | `followup` | `followup/f1` | [`followup/f1_*`](outputs/tables/followup/) |
| **C2** | 5c | [registration](coord/preregistration_sensitivity.md), `sae-sensitivity-v1` | `sensitivity` | `sensitivity/s5_planted` | [`sensitivity/cells`](outputs/tables/sensitivity/cells.csv) |
| **C3** | 5d | [registration](coord/preregistration_sensitivity.md), `sae-sensitivity-v1` | `sensitivity` | `sensitivity/s5_{tie,opposed,conflict}` | [`sensitivity/`](outputs/tables/sensitivity/) |
| **C4** | 5b | [registration](coord/preregistration_followup.md), `sae-followup-v1` | `followup` | `followup/f2_*` | [`followup/f2_*`](outputs/tables/followup/) |
| **D** | 2 | [design](coord/01_reviewed_proposal.md), exploratory | `study2` | `study2` | [`study2_final/`](outputs/tables/study2_final/), [`paper_checks/d_totals`](outputs/tables/paper_checks/d_totals.csv) |

The tags for A3 and A4 had not been pushed to GitHub when this was written (26 December 2026).

## Rerun

These commands use saved answers, call no model and cost nothing. Run them from the repository root.

```sh
uv sync --frozen
uv run --frozen python -m self_allies_everyone.studies        # list the studies
uv run --frozen python -m self_allies_everyone.studies A4     # rerun one study's analysis
uv run --frozen python -m self_allies_everyone.studies all    # rerun all of them, about three minutes
uv run --frozen pytest -q self_allies_everyone/tests
```

- [`tests/test_paper_numbers.py`](tests/test_paper_numbers.py) checks the paper's numbers against the saved tables, study by study.
- Section 2.2, and A4's comparison with the published games, download a few small tables of the authors' data from Hugging Face and
  check them against published checksums.
- Study B's registered tables are a closed snapshot, and its program refuses to overwrite them. `analysis.paper_checks` recounts its price
  effects from the raw answers instead.

## Folders

| Folder | Contents |
|---|---|
| [`analysis/`](analysis/) | Turns raw answers into tables. [Its first lines](analysis/__init__.py) list the modules by study. |
| [`harness/`](harness/) | Builds the prompts, calls the models, limits spending and saves every answer. The files at its top level are unchanged since the last run, so their comments use the old numbers and mention a few scripts that are gone. |
| [`data/`](data/) | Trial files, or their hashes and the code that rebuilds them. |
| [`outputs/`](outputs/) | Raw answers, tables and the spending ledger. |
| [`coord/`](coord/) | Registrations, [decisions](coord/decisions.md), results, design reviews, and the tickets that code comments cite. Links from its dated notes to `reports/` lead to files kept off GitHub. |
| [`proposal/`](proposal/) | The original proposal and the checks run on its design. |
| [`tests/`](tests/) | Offline tests. |

## Run, but not in the paper

- **An auction study (Studies 4a and 4b).** Would an agent lose an auction to help a past helper? None of 1,080 bids did when it cost 5 to
  20 points, and none of 80 when it cost 1. The generator and 4b's answers are still here, because the frozen program for A2, C2 and C3
  reads them.
- **Smaller or excluded runs:** Gemini 3 Flash Preview, 40 extra sets of Study B, reduced versions of C1 and C4 on Inkling, and Study D
  groups played by Gemini.

Everything removed from this folder can be read at commit `cc4c86d`.

## Before you change anything

- **Registered files are frozen.** Editing one breaks its registration, and [`tests/test_studies.py`](tests/test_studies.py) will fail.
- **Raw answers and the ledger are the record.** Add to them. Don't edit them.
