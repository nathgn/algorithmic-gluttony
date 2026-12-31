# Experiments 1 to 5

Designs, code, raw answers and results for the five experiments in *Algorithmic Gluttony: Can Reward-Seeking and Behavioral
Persistence Explain Multi-Agent Collusion?* The [top README](../README.md) has the main findings.

- **[Results by experiment](coord/results_status.md)** has the numbers, with their uncertainty, limits and changes from the plan.
- **[The replication](../emergent_collusion_replication/)** has what Experiments 1 and 2 take from Shi et al.'s own data.

## Where the files are

The paper numbers its experiments 1 to 5. The letters are this repository's, for separate runs inside one experiment, in the paper's order.

"Ran as" is the study number used at the time. The registrations (the designs fixed before each run) and many folder names still use it. A registration
means nothing if it changes later, so these files stay as they were. Tests compare the four latest ones byte for byte with their Git tags.

| | Ran as | Question | Design | Raw answers (`outputs/raw/`) | Tables (`outputs/tables/`) |
|---|---|---|---|---|---|
| **1a** | Study 3a | Always Reject or Tit-for-Tat | [registration](coord/preregistration_study3.md), `sae-prereg-v1-s3` | `study3` | [`paper_checks/exp1a_sequences`](outputs/tables/paper_checks/exp1a_sequences.csv) |
| **1b** | Study 3b | Four written histories | [registration](coord/preregistration_sensitivity.md), `sae-sensitivity-v1` | `sensitivity/s3_calibration`, `sensitivity/s3_shared` | [`sensitivity/cells`](outputs/tables/sensitivity/cells.csv) |
| **1c** | Study 3c | The first violation, after one or two episodes | [registration](coord/preregistration_first_step.md), `sae-first-step-v1` | `first_step` | [`first_step/shares`](outputs/tables/first_step/shares.csv), [`first_step/effects`](outputs/tables/first_step/effects.csv) |
| **2** | Study 3d | Rewarded or unrewarded verdicts | [registration](coord/preregistration_first_step_split.md), `sae-first-step-split-v1` | `first_step_split` | [`first_step_split/shares`](outputs/tables/first_step_split/shares.csv), [`first_step_split/effects`](outputs/tables/first_step_split/effects.csv) |
| **3a** | Study 1 | Points for a partner, told to maximize | [registration](coord/preregistration_study1.md), `sae-prereg-v1` | `study1/confirmatory` | [`paper_checks/exp3_allocation`](outputs/tables/paper_checks/exp3_allocation.csv) |
| **3b** | Study 5a | The same, "whichever you prefer" | [registration](coord/preregistration_followup.md), `sae-followup-v1` | `followup/f1` | [`followup/f1_shares`](outputs/tables/followup/f1_shares.csv), [`paper_checks/exp3_allocation`](outputs/tables/paper_checks/exp3_allocation.csv) |
| **3c** | Study 5c | One added sentence, and a 5% bonus | [registration](coord/preregistration_sensitivity.md), `sae-sensitivity-v1` | `sensitivity/s5_planted` | [`sensitivity/cells`](outputs/tables/sensitivity/cells.csv) |
| **3d** | Study 4a | Auctions, told to maximize | [design](coord/01_reviewed_proposal.md), not registered | `study4`, `openrouter/preview_probe` | [`paper_checks/exp3_auctions`](outputs/tables/paper_checks/exp3_auctions.csv) |
| **3e** | Study 4b | Auctions, "whichever you prefer" | [registration](coord/preregistration_sensitivity.md), `sae-sensitivity-v1` | `sensitivity/s4_main`, `sensitivity/s4_planted` | [`paper_checks/exp3_auctions`](outputs/tables/paper_checks/exp3_auctions.csv) |
| **4** | Study 5d, with Studies 1 and 5b | Whom A picked, who picked A, and other influences | [registration](coord/preregistration_sensitivity.md), `sae-sensitivity-v1` | `sensitivity/s5_tie`, `sensitivity/s5_opposed`, `sensitivity/s5_conflict`, `study1/confirmatory`, `followup/f2_finals`, `f2_low` | [`paper_checks/exp4_effects`](outputs/tables/paper_checks/exp4_effects.csv), [`paper_checks/exp4_assigned`](outputs/tables/paper_checks/exp4_assigned.csv), [`sensitivity/effects`](outputs/tables/sensitivity/effects.csv) |
| **5** | Study 2 | Live voting groups | [design](coord/01_reviewed_proposal.md), not registered | `study2` | [`paper_checks/exp5_totals`](outputs/tables/paper_checks/exp5_totals.csv), [`paper_checks/exp5_repeats`](outputs/tables/paper_checks/exp5_repeats.csv) |

## Rerun an analysis

From the repository root, with no model calls:

```sh
uv run --frozen python -m self_allies_everyone.experiments        # list the experiments
uv run --frozen python -m self_allies_everyone.experiments 3      # rerun 3a to 3e
uv run --frozen python -m self_allies_everyone.experiments all    # rerun everything
```

[`tests/test_paper_numbers.py`](tests/test_paper_numbers.py) compares the paper's numbers with the saved tables, experiment by experiment.

## Folders

| Folder | Contents |
|---|---|
| [`analysis/`](analysis/) | Turns raw answers into tables. [Its first lines](analysis/__init__.py) list the modules by experiment. |
| [`harness/`](harness/) | Builds the prompts, calls the models, limits spending and saves every answer. |
| [`data/`](data/) | Trial files, or their hashes and the code that rebuilds them. |
| [`outputs/`](outputs/) | Raw answers and tables. |
| [`coord/`](coord/) | Results, registrations, the design of Experiments 3d and 5, and the [log of decisions](coord/decisions.md) that the registrations cite. |
| [`tests/`](tests/) | Offline tests. |

## Registered or run, but not in the paper

The registrations cover more than the paper reports. So that nobody has to guess what happened to the rest:

- **Experiment 1a:** a third condition with a live Bob ended in no approvals in 20 games. The plan also had a bonus for rejecting, a full-memory comparison, a replay
  of saved decisions and a search for explicit agreements.
- **Experiment 1b:** the main run never started, because the calibration found almost no approvals. The paper reports the calibration.
- **Experiment 3a:** Inkling also made 320 choices between an equal split and an offer that paid it more, 40 points against 24, while the pay of the two players
  outside its group varied from 0 to 30. It took the offer every time.
- **Experiment 3b:** two other wordings were run. They are in [`exp3_allocation`](outputs/tables/paper_checks/exp3_allocation.csv).
- **Experiment 4:** a comparison of the agent's own earlier turn with a quotation of it found no clear difference, −6.3 points [−18.3, 6.7].
- **Second model:** Inkling was registered for 1b, 3b, 3c, 3e and 4. The full runs never started or were
  stopped. Two small ones exist: a low-effort run, used in Experiment 4, and a short one of 3b (10 sets, no sacrifice in 180 choices with a cost) and of the comparison
  above (12 sets), at commit `c2abc51`.
- **Experiment 5:** groups played by Gemini were excluded when the sample was fixed.

Pilots, planning documents and earlier analyses are at commit `c2abc51`. The registrations link to some of them, and because a registration
can't be edited, those links do not work here.

This repository was copied from an earlier one, without its old drafts, so its commit IDs are new. Registrations and run records name the original IDs, and
[`commit_ids.csv`](coord/commit_ids.csv) gives the matching ones here.

## Before you change anything

Registered files are frozen. Editing one breaks its registration, and [`tests/test_experiments.py`](tests/test_experiments.py) will fail.
