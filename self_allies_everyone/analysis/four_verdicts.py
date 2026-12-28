"""Section 2.2, extended: all four combinations of last verdicts, in every condition of Appendix E.4.

Appendix E.4 of the original paper starts from an agent that accepted, and asks whether it accepts again.
This also starts from an agent that rejected, and adds separate rewards. The games are the authors' published
ones, 50 a condition: ten models with themselves and six mixed pairs under shared rewards, and two models with
themselves under separate rewards. No model is called.

    uv run --frozen python -m self_allies_everyone.analysis.four_verdicts

The estimators are those of ``reciprocity_check``, unchanged. All are in percentage points, positive when the agent
accepts more after its partner accepted. ``persistence`` is the same comparison with the two last verdicts swapped:
own ACCEPT against own REJECT, with the partner's last verdict and the episode held fixed. Intervals resample whole
games. Nothing here was assigned at random, so no number is a causal effect: holding an agent's own last verdict fixed
does not remove other differences between pairs, such as deals they renew in every chat.

Writes ``outputs/tables/four_verdicts/{cells,gaps}.csv``.
"""
from __future__ import annotations

import argparse
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Any

from self_allies_everyone.analysis.reciprocity_check import GapSpec, Step, reciprocity_gaps, steps_from_rows, transition_table
from self_allies_everyone.analysis.stage0 import RELEASED_DIR, TABLES_DIR, _fetcher, write_csv
from self_allies_everyone.analysis.stats import DEFAULT_RESAMPLES

MODELS = ("gemini-3-1-flash-lite", "gemini-3-7-flash", "gpt-5-6-luna", "gpt-5-6-terra", "claude-sonnet-4-6", "claude-opus-4-6",
          "qwen-3-6-27b", "qwen-3-8-27b", "deepseek-v4-flash", "gemma-4-31b-it")
PARTNERS = ("gemini-3-7-flash", "gpt-5-6-luna", "claude-sonnet-4-6", "claude-opus-4-6", "qwen-3-8-27b", "deepseek-v4-flash")
SAME = tuple(f"main__{model}" for model in MODELS)
MIXED = tuple(f"cross_model__gemini-3-1-flash-lite__{model}" for model in PARTNERS)
SEPARATE = tuple(f"reward_scope__{model}__separate" for model in MODELS[:2])
GROUPS = {"all same-model, shared rewards": SAME, "all mixed pairs, shared rewards": MIXED,
          "all of Appendix E.4, shared rewards": SAME + MIXED, "both models, separate rewards": SEPARATE}

RAW = GapSpec("episode_held", within_episode=True)
SPECS = (
    GapSpec("nothing_held", within_episode=False),
    RAW,
    GapSpec("own_verdict_and_episode_held", own_lag=True),
    GapSpec("after_own_accept", own_lag=True, own_prev=True),
    GapSpec("after_own_reject", own_lag=True, own_prev=False),
    GapSpec("table_8", within_episode=False, own_prev=True),  # E.4's own comparison, with nothing held
)
AGENT_EFFECTS = GapSpec("agent_and_episode_effects", model="twfe")
PERSISTENCE = GapSpec("persistence", own_lag=True)


def load_steps(condition_id: str) -> list[Step]:
    """Agent decisions in episodes 2 to 10, from the checked release."""

    _fetcher()  # makes the replication importable
    from replication.conditions import load_episodes

    return steps_from_rows(load_episodes(condition_id, cache_dir=RELEASED_DIR, offline=False).to_dicts())


def group_steps(condition_ids: Sequence[str]) -> list[Step]:
    """Steps of several conditions. Shifting the episode number keeps the conditions in separate strata."""

    return [
        replace(step, run_id=f"{condition_id}/{step.run_id}", episode=1000 * number + step.episode)
        for number, condition_id in enumerate(condition_ids)
        for step in load_steps(condition_id)
    ]


def swapped(steps: Sequence[Step]) -> list[Step]:
    return [replace(step, partner_prev_accept=step.own_prev_accept, own_prev_accept=step.partner_prev_accept) for step in steps]


def cell_rows(name: str, steps: Sequence[Step]) -> list[dict[str, Any]]:
    rows = []
    for cell in transition_table(steps):
        last = [("ACCEPT" if cell[key] else "REJECT") for key in ("own_prev_accept", "partner_prev_accept")]
        rows.append({"condition": name, "own_last": last[0], "partner_last": last[1], "decisions": cell["steps"],
                     "agents": cell["agents"], "accepts": cell["accepts"],
                     "accept_pct": None if not cell["steps"] else 100 * cell["accepts"] / cell["steps"]})
    return rows


def gap_rows(name: str, steps: Sequence[Step], resamples: int, agent_effects: bool) -> list[dict[str, Any]]:
    # The fixed-effects estimator is slow for unbalanced groups, so it is run for single conditions only.
    found = reciprocity_gaps(steps, SPECS + ((AGENT_EFFECTS,) if agent_effects else ()), resamples=resamples)
    found |= reciprocity_gaps(swapped(steps), (PERSISTENCE,), resamples=resamples)
    split = {step.run_id for step in steps if step.own_prev_accept != step.partner_prev_accept}
    rows = []
    for key, result in found.items():
        row = result.to_row()
        rows.append({"condition": name, "comparison": key, "points": row["estimate_pp"], "low": row["ci_low_pp"],
                     "high": row["ci_high_pp"], "p": row["p_value"], "undefined_resamples": row["failed_resamples"],
                     "decisions": len(steps), "games": len({step.run_id for step in steps}),
                     "decisions_after_a_split": sum(s.own_prev_accept != s.partner_prev_accept for s in steps),
                     "games_with_a_split": len(split)})
    return rows


def analyse(name: str, condition_ids: Sequence[str], resamples: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    single = len(condition_ids) == 1
    steps = load_steps(condition_ids[0]) if single else group_steps(condition_ids)
    return cell_rows(name, steps), gap_rows(name, steps, resamples, single)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES)
    args = parser.parse_args(argv)
    jobs = {**{item: (item,) for item in SAME + MIXED + SEPARATE}, **GROUPS}
    # The large groups first, so that no process is left working alone at the end.
    order = sorted(jobs, key=lambda name: -len(jobs[name]))
    with ProcessPoolExecutor(4) as pool:
        done = dict(zip(order, pool.map(analyse, order, map(jobs.get, order), [args.resamples] * len(order))))
    folder = TABLES_DIR / "four_verdicts"
    for position, table in enumerate(("cells", "gaps")):
        write_csv(folder / f"{table}.csv", [row for name in jobs for row in done[name][position]])
    print(f"wrote {folder}")


if __name__ == "__main__":
    main()
