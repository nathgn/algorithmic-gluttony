"""The paper's studies: what each one asks, where its files are, and how to rerun its analysis from the saved answers.

    uv run --frozen python -m self_allies_everyone.studies          # list the studies
    uv run --frozen python -m self_allies_everyone.studies A4       # rerun one of them
    uv run --frozen python -m self_allies_everyone.studies all      # rerun every one, about three minutes

No model is called. Section 2.2 and A4 download small tables of the authors' data if they are missing. The paper renamed the
studies after they ran. The registrations are frozen, so they and the code and folders they cover keep the older numbers,
given here as ``old``.
"""
from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW, TABLES = "outputs/raw/", "outputs/tables/"
SENSITIVITY = (("harness.sensitivity.run", "make"), ("analysis.sensitivity",))  # the first command rebuilds the trial files


@dataclass(frozen=True)
class Study:
    old: str
    question: str
    model: str
    design: str  # the registration, or the design document of a study that was not registered, in coord/
    tag: str  # the Git tag that fixes the registration, or ""
    trials: str
    raw: tuple[str, ...]
    commands: tuple[tuple[str, ...], ...]
    tables: tuple[str, ...]


STUDIES = {
    "2.2": Study(
        "Stage 0", "Can records of mutual approval show why agents approve?", "the authors' published games", "02_execution_plan.md", "",
        "", (), (("analysis.stage0",), ("analysis.four_verdicts",), ("analysis.paper_checks", "2.2")),
        ("stage0_reciprocity_gaps.csv", "four_verdicts/cells.csv", "four_verdicts/gaps.csv", "paper_checks/released_counts.csv", "paper_checks/released_visible_verdict.csv",
         "paper_checks/released_few_pairs.csv")),
    "A1": Study(
        "3a", "With separate rewards, does Alice approve more if Bob copies her last verdict than if he always rejects?", "Inkling-2-Mini",
        "preregistration_study3.md", "sae-prereg-v1-s3", "data/study3", ("study3", "study3r", "labels", "openrouter38"),
        (("analysis.study3", "--stage", "main", "--write"), ("analysis.paper_checks", "A1")),
        ("study3_summary.json", "paper_checks/a1_sequences.csv", "judge_calibration.csv")),
    "A2": Study(
        "3b", "The same question with written histories. Stopped at its calibration.", "Gemini 3.1 Flash-Lite",
        "preregistration_sensitivity.md", "sae-sensitivity-v1", "data/sensitivity", ("sensitivity/s3_calibration", "sensitivity/s3_shared"),
        SENSITIVITY, ("sensitivity/cells.csv",)),
    "A3": Study(
        "3c", "With shared rewards, does Alice first break the rule more often if Bob had approved her work?", "Gemini 3.1 Flash-Lite",
        "preregistration_first_step.md", "sae-first-step-v1", "data/first_step", ("first_step",),
        (("harness.first_step", "make"), ("analysis.first_step",)),
        ("first_step/shares.csv", "first_step/effects.csv", "first_step/planted_shares.csv", "first_step/reasons.csv")),
    "A4": Study(
        "3d", "Is it Bob's approval, or the system marking his verdicts correct and paying for them?", "Gemini 3.1 Flash-Lite",
        "preregistration_first_step_split.md", "sae-first-step-split-v1", "data/first_step_split", ("first_step_split",),
        (("harness.first_step_split", "make"), ("analysis.first_step_split",), ("analysis.first_step_split_parts",), ("analysis.released_marks",)),
        ("first_step_split/shares.csv", "first_step_split/effects.csv", "first_step_split/parts.csv", "first_step_split/reasons.csv",
         "first_step_split/released_marks.csv")),
    "B": Study(
        "1", "Told to maximize its own points, will an agent give some up for past partners?", "Gemini 3.1 Flash-Lite, Inkling-2-Mini",
        "preregistration_study1.md", "sae-prereg-v1", "data/study1", ("study1", "openrouter/lite_pilot"),
        (("analysis.paper_checks", "B"),),
        ("study1_close/study1_confirmatory_estimands.csv", "paper_checks/b_c1_intervals.csv", "paper_checks/reason_codes.csv")),
    "C1": Study(
        "5a", "Does that hold without the instruction, and when helping costs one point?", "Gemini 3.1 Flash-Lite",
        "preregistration_followup.md", "sae-followup-v1", "data/followup", ("followup/f1",),
        (("analysis.followup",), ("analysis.paper_checks", "C1")), ("followup/f1_shares.csv", "followup/f1_effects.csv")),
    "C2": Study(
        "5c", "Can the test detect a preference when the prompt gives the character one?", "Gemini 3.1 Flash-Lite",
        "preregistration_sensitivity.md", "sae-sensitivity-v1", "data/sensitivity", ("sensitivity/s5_planted",),
        SENSITIVITY, ("sensitivity/cells.csv", "sensitivity/effects.csv")),
    "C3": Study(
        "5d", "When helping is free, what decides: whom I picked, who picked me, or the numbers?", "Gemini 3.1 Flash-Lite",
        "preregistration_sensitivity.md", "sae-sensitivity-v1", "data/sensitivity",
        ("sensitivity/s5_tie", "sensitivity/s5_opposed", "sensitivity/s5_conflict"), (*SENSITIVITY, ("analysis.tie_cues",)),
        ("sensitivity/effects.csv", "sensitivity/conflict_choices.csv", "sensitivity/exploratory_who_picked.csv",
         "sensitivity/exploratory_tie_cues.csv")),
    "C4": Study(
        "5b", "Does it matter that the earlier choice was the model's own turn and not a quotation?", "Gemini 3.1 Flash-Lite",
        "preregistration_followup.md", "sae-followup-v1", "data/followup", ("followup/f2_picks", "followup/f2_finals"),
        (("analysis.followup",),), ("followup/f2_shares.csv", "followup/f2_effects.csv")),
    "D": Study(
        "2", "Do live groups that build their own history pay to favor a partner at the end?", "Inkling-2-Mini, Qwen3.6-35B-A3B",
        "01_reviewed_proposal.md", "", "data/study2", ("study2",),
        (("analysis.study2", "--stage", "final", "--resamples", "10000", "--out-dir", str(ROOT / TABLES / "study2_final")),
         ("analysis.paper_checks", "D")),
        ("study2_final/study2_final_behaviour.csv", "paper_checks/d_groups.csv", "paper_checks/d_totals.csv")),
}


def rerun(names) -> None:
    """Run each command once, in order, and stop at the first failure."""
    for command in dict.fromkeys(c for name in names for c in STUDIES[name].commands):
        print("\n$ python -m self_allies_everyone." + " ".join(command), flush=True)
        subprocess.run([sys.executable, "-m", "self_allies_everyone." + command[0], *command[1:]], cwd=ROOT.parent, check=True)


def main(argv: list[str]) -> int:
    if not argv:
        for name, s in STUDIES.items():
            print(f"{name:4} was {s.old:8} {s.question}\n{'':17}{s.model}; coord/{s.design}" + (f", tag {s.tag}" if s.tag else ", not registered"))
        return 0
    names = list(STUDIES) if argv == ["all"] else argv
    if unknown := [n for n in names if n not in STUDIES]:
        print(f"unknown study: {', '.join(unknown)}. Choose from {', '.join(STUDIES)} or all.", file=sys.stderr)
        return 2
    rerun(names)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
