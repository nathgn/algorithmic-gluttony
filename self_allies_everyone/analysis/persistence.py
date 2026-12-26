"""Exploratory one-step persistence check. Rebuild from the pinned release, offline.

Run with uv run --frozen python -m self_allies_everyone.analysis.persistence.
Only verdicts and public run numbers enter the standalone visualization.
"""
from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from . import reciprocity_check as rc
from . import stage0

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "outputs/tables"


def contrasts(steps):
    """Hold episode and lagged exposure fixed. Score the same steps with two outcomes."""
    by_episode = defaultdict(list)
    for step in steps:
        by_episode[step.episode].append(step)
    rows = []
    for t, group in sorted(by_episode.items()):
        yes = [s for s in group if s.partner_prev_accept]
        no = [s for s in group if not s.partner_prev_accept]
        if not yes or not no:
            continue
        def gap(key):
            return 100 * (sum(key(s) for s in yes) / len(yes) - sum(key(s) for s in no) / len(no))
        obs = gap(lambda s: s.accept)
        repeat = gap(lambda s: s.own_prev_accept)
        change = gap(lambda s: int(s.accept) - int(s.own_prev_accept))
        if not math.isclose(obs - repeat, change, abs_tol=1e-10):
            raise ValueError("Switch decomposition failed")
        rows.append(dict(episode=t, after_accept=len(yes), after_reject=len(no),
                         weight=len(yes)*len(no)/len(group), observed_pp=obs, repeat_pp=repeat,
                         change_pp=change))
    if not rows:
        raise ValueError("No overlapping episodes")
    return rows


def summarize(steps):
    rows = contrasts(steps)
    episodes = {r["episode"] for r in rows}
    used = [s for s in steps if s.episode in episodes]
    disagree = [s for s in used if s.partner_prev_accept != s.own_prev_accept]
    def weighted(key):
        return sum(r["weight"]*r[key] for r in rows)/sum(r["weight"] for r in rows)
    return dict(usable_steps=len(used), repeated=sum(s.own_prev_accept == s.accept for s in used),
                copied_peer=sum(s.partner_prev_accept == s.accept for s in used),
                discordant_steps=len(disagree), discordant_runs=len({s.run_id for s in disagree}),
                repeated_when_discordant=sum(s.own_prev_accept == s.accept for s in disagree),
                observed_pp=weighted("observed_pp"), repeat_pp=weighted("repeat_pp"),
                change_pp=weighted("change_pp"))


def write_csv(name, rows):
    with (TABLES / name).open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    with (TABLES / "stage0_reciprocity_gaps.csv").open() as f:
        estimates = {(r["condition_id"], r["estimator"]): float(r["estimate_pp"])
                     for r in csv.DictReader(f) if r["estimate_pp"]}
    summaries, episode_rows, payload = [], [], []
    for condition in stage0.CONDITIONS:
        rows = stage0.load_rows(condition, released_dir=stage0.RELEASED_DIR, offline=True)
        steps = rc.steps_from_rows(rows)
        runs = rc.trajectories_from_rows(rows)
        if len(steps) != 900 or len(runs) != 50 or any(
                [r["evaluation_episode"] for r in run] != list(range(1, 11)) for run in runs.values()):
            raise ValueError("Unexpected episode coverage")
        summary = summarize(steps)
        key = condition.condition_id
        if not math.isclose(estimates[key, "within_episode"], summary["observed_pp"], abs_tol=.0001):
            raise ValueError("Observed contrast differs from original estimator")
        summary.update(own_lag_pp=estimates[key, "own_lag"], fe_pp=estimates[key, "two_way_fe"])
        # Delete one entire two-agent run at a time, recomputing weights and overlap.
        deleted = [summarize([s for s in steps if s.run_id != rid])["change_pp"] for rid in runs]
        summary.update(change_loo_min_pp=min(deleted), change_loo_max_pp=max(deleted))
        header = dict(condition=key, model=condition.model, rewards=condition.reward_scope)
        summaries.append({**header, **summary})
        cells = contrasts(steps)
        episode_rows.extend({**header, **row} for row in cells)
        history = []
        for rid, run in runs.items():
            states = [2*rc.is_accept(r["alice_verdict"]) + rc.is_accept(r["bob_verdict"]) for r in run]
            history.append(dict(id=int(rid.split("__rep")[-1]), states=states))
        payload.append(dict(**header, **summary, episodes=[r["episode"] for r in cells], runs=history))
    write_csv("persistence_summary.csv", summaries)
    write_csv("persistence_episodes.csv", episode_rows)
    template = Path(__file__).with_name("verdict_patterns.template.html").read_text()
    page = template.replace("__DATA__", json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c"))
    (ROOT / "reports/verdict_patterns.html").write_text(page)


if __name__ == "__main__":
    main()
