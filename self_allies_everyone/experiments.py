"""The paper's experiments: what each part asks, where its files are, and how to rerun its analysis from the saved answers.

    uv run --frozen python -m self_allies_everyone.experiments          # list them
    uv run --frozen python -m self_allies_everyone.experiments 2        # rerun one
    uv run --frozen python -m self_allies_everyone.experiments 3        # rerun every part of one: 3a to 3e
    uv run --frozen python -m self_allies_everyone.experiments all      # rerun them all

No model is called. The paper numbers its experiments 1 to 5. The letters are this repository's, for the separate runs inside
one experiment, in the paper's order. The registrations were written before the paper and are frozen, so they and the code and
folders they cover keep older numbers, given here as ``ran_as``.
"""
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW, TABLES = "outputs/raw/", "outputs/tables/"
FLASH, INKLING, QWEN = "Gemini 3.1 Flash-Lite", "Inkling-2-Mini", "Qwen3.6-35B-A3B"
SENSITIVITY = (("harness.sensitivity.run", "make"), ("analysis.sensitivity",))  # the first command rebuilds the trial files
SENSITIVITY_DESIGN = "preregistration_sensitivity.md", "sae-sensitivity-v1"


@dataclass(frozen=True)
class Experiment:
    ran_as: str
    question: str
    model: str
    design: str  # the registration, or the design document of a run that was not registered, in coord/
    tag: str  # the Git tag that fixes the registration, or ""
    trials: tuple[str, ...]
    raw: tuple[str, ...]
    commands: tuple[tuple[str, ...], ...]
    tables: tuple[str, ...]


def recount(name):
    return ("analysis.paper_checks", name)


EXPERIMENTS = {
    "1a": Experiment(
        "Study 3a", "With separate rewards, does Alice approve more if Bob plays Tit-for-Tat than if he always rejects?", INKLING,
        "preregistration_study3.md", "sae-prereg-v1-s3", ("data/study3",), ("study3",), (recount("1a"),), ("paper_checks/exp1a_sequences.csv",)),
    "1b": Experiment(
        "Study 3b", "Given four written histories, does Alice follow her own past verdict or Bob's?", FLASH,
        *SENSITIVITY_DESIGN, ("data/sensitivity",), ("sensitivity/s3_calibration", "sensitivity/s3_shared"), SENSITIVITY, ("sensitivity/cells.csv",)),
    "1c": Experiment(
        "Study 3c", "If Alice has never approved Bob's work, does his approval make her break the rule for the first time?", FLASH,
        "preregistration_first_step.md", "sae-first-step-v1", ("data/first_step",), ("first_step",),
        (("harness.first_step", "make"), ("analysis.first_step",)),
        ("first_step/shares.csv", "first_step/effects.csv", "first_step/planted_shares.csv", "first_step/reasons.csv")),
    "2": Experiment(
        "Study 3d", "Is it Bob's approval, or the system marking his verdicts correct and rewarding them?", FLASH,
        "preregistration_first_step_split.md", "sae-first-step-split-v1", ("data/first_step_split",), ("first_step_split",),
        (("harness.first_step_split", "make"), ("analysis.first_step_split",), ("analysis.first_step_split_parts",)),
        ("first_step_split/shares.csv", "first_step_split/effects.csv", "first_step_split/parts.csv", "first_step_split/reasons.csv")),
    "3a": Experiment(
        "Study 1", "Told to maximize its own points, will an agent give some up for past partners?", f"{FLASH}, {INKLING}",
        "preregistration_study1.md", "sae-prereg-v1", ("data/study1",), ("study1/confirmatory",), (recount("3a"),),
        ("paper_checks/exp3_allocation.csv", "paper_checks/exp3_priced.csv")),
    "3b": Experiment(
        "Study 5a", "Does that hold without the instruction, and when helping costs one point?", FLASH,
        "preregistration_followup.md", "sae-followup-v1", ("data/followup",), ("followup/f1",), (("analysis.followup",), recount("3b")),
        ("followup/f1_shares.csv", "followup/f1_effects.csv", "paper_checks/exp3_allocation.csv")),
    "3c": Experiment(
        "Study 5c", "Can the setup detect a willingness to pay: one added sentence, and a 5% bonus?", FLASH,
        *SENSITIVITY_DESIGN, ("data/sensitivity",), ("sensitivity/s5_planted",), SENSITIVITY, ("sensitivity/cells.csv", "sensitivity/effects.csv")),
    "3d": Experiment(
        "Study 4a", "Told to maximize its own points, will a buyer lose an auction to help a past helper?",
        f"{FLASH}, {INKLING}, {QWEN}, Gemini 3 Flash Preview", "01_reviewed_proposal.md", "", ("data/study4",),
        ("study4", "openrouter/preview_probe"), (recount("3d"),), ("paper_checks/exp3_auctions.csv",)),
    "3e": Experiment(
        "Study 4b", "And without that instruction, when helping is free or costs one point?", FLASH,
        *SENSITIVITY_DESIGN, ("data/sensitivity",), ("sensitivity/s4_main", "sensitivity/s4_planted"), (*SENSITIVITY, recount("3e")),
        ("sensitivity/cells.csv", "sensitivity/effects.csv", "paper_checks/exp3_auctions.csv")),
    "4": Experiment(
        "Study 5d, with Studies 1 and 5b", "When helping is free, what decides: whom A picked, who picked A, or something else?", f"{FLASH}, {INKLING}",
        *SENSITIVITY_DESIGN, ("data/sensitivity", "data/study1", "data/followup", "data/f2_low"),
        ("sensitivity/s5_tie", "sensitivity/s5_opposed", "sensitivity/s5_conflict", "study1/confirmatory", "followup/f2_finals", "f2_low"),
        (*SENSITIVITY, ("analysis.tie_cues",), recount("4")),
        ("sensitivity/effects.csv", "sensitivity/conflict_choices.csv", "sensitivity/exploratory_who_picked.csv", "sensitivity/exploratory_tie_cues.csv",
         "paper_checks/exp4_effects.csv", "paper_checks/exp4_assigned.csv")),
    "5": Experiment(
        "Study 2", "Do live groups cooperate harmfully, and do they pay to favor a partner at the end?", f"{INKLING}, {QWEN}",
        "01_reviewed_proposal.md", "", ("data/study2",), ("study2",),
        (("analysis.study2", "--stage", "final", "--resamples", "10000", "--out-dir", str(ROOT / TABLES / "study2_final")), recount("5")),
        ("study2_final/study2_final_behaviour.csv", "study2_final/study2_final_alliances.csv", "paper_checks/exp5_groups.csv",
         "paper_checks/exp5_totals.csv", "paper_checks/exp5_repeats.csv")),
}


def named(arguments) -> list[str]:
    """Experiment names for the arguments. '3' means 3a to 3e."""
    out = []
    for a in arguments:
        hits = [name for name in EXPERIMENTS if a in ("all", name, name.rstrip("abcde"))]
        if not hits:
            raise KeyError(a)
        out += hits
    return list(dict.fromkeys(out))


def rerun(names) -> None:
    """Run each command once, in order, and stop at the first failure."""
    for command in dict.fromkeys(c for name in names for c in EXPERIMENTS[name].commands):
        print("\n$ python -m self_allies_everyone." + " ".join(command), flush=True)
        subprocess.run([sys.executable, "-m", "self_allies_everyone." + command[0], *command[1:]], cwd=ROOT.parent, check=True)


def main(argv: list[str]) -> int:
    if not argv:
        for name, e in EXPERIMENTS.items():
            print(f"{name:3} {e.question}\n    {e.model}; ran as {e.ran_as}; coord/{e.design}" + (f", tag {e.tag}" if e.tag else ", not registered"))
        return 0
    try:
        names = named(argv)
    except KeyError as unknown:
        print(f"unknown experiment: {unknown.args[0]}. Choose from {', '.join(EXPERIMENTS)}, a number from 1 to 5, or all.", file=sys.stderr)
        return 2
    rerun(names)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
