"""All four combinations of last verdicts, against the paper's Table 8 and the earlier four-condition analysis."""
import csv

import pytest

from self_allies_everyone.analysis import four_verdicts as fv
from self_allies_everyone.analysis import stage0
from self_allies_everyone.analysis.reciprocity_check import Step

pytestmark = pytest.mark.skipif(not (stage0.RELEASED_DIR / "release/episodes/main").is_dir(), reason="needs the released tables")


def saved(name, key):
    with (stage0.TABLES_DIR / "four_verdicts" / name).open() as handle:
        return {(row["condition"], *(row[k] for k in key)): row for row in csv.DictReader(handle)}


def test_all_of_e4_gives_table_8():
    steps = fv.group_steps(fv.SAME + fv.MIXED)
    cells = {(r["own_last"], r["partner_last"]): r for r in fv.cell_rows("all", steps)}
    both, alone = cells["ACCEPT", "ACCEPT"], cells["ACCEPT", "REJECT"]
    assert (both["decisions"], alone["decisions"]) == (8972, 1321)  # 10,293 in the paper
    assert round(100 - both["accept_pct"], 1) == 4.8 and round(100 - alone["accept_pct"], 1) == 13.5
    assert len(steps) == 16 * 50 * 2 * 9


def test_separate_rewards_give_the_papers_table():
    cells = {(r["own_last"], r["partner_last"]): r for r in fv.cell_rows("x", fv.load_steps(fv.SEPARATE[1]))}
    for partner, accepts, decisions in (("ACCEPT", 301, 337), ("REJECT", 79, 563)):
        found = [cells[own, partner] for own in ("ACCEPT", "REJECT")]
        assert (sum(r["accepts"] for r in found), sum(r["decisions"] for r in found)) == (accepts, decisions)


def test_saved_gaps_agree_with_the_earlier_analysis():
    new = saved("gaps.csv", ["comparison"])
    names = {"within_episode": "episode_held", "own_lag": "own_verdict_and_episode_held", "pooled": "nothing_held"}
    with (stage0.TABLES_DIR / "stage0_reciprocity_gaps.csv").open() as handle:
        old = [row for row in csv.DictReader(handle) if row["estimator"] in names]
    assert len(old) == 12
    for row in old:
        assert float(new[row["condition_id"], names[row["estimator"]]]["points"]) == pytest.approx(float(row["estimate_pp"]), abs=1e-3)


def test_groups_keep_conditions_apart_and_persistence_swaps_the_verdicts():
    def step(run, episode, own, partner, accept):
        return Step(run, "alice", episode, accept, partner, own, None, None, None)

    # Each agent repeats itself and ignores its partner.
    steps = [step(f"r{n}", 2, own, partner, own) for n, (own, partner) in enumerate(
        [(True, True), (True, False), (False, True), (False, False)] * 3)]
    gaps = {row["comparison"]: row["points"] for row in fv.gap_rows("x", steps, 0, False)}
    assert (gaps["nothing_held"], gaps["own_verdict_and_episode_held"], gaps["persistence"]) == (0, 0, 100)
    grouped = fv.group_steps(fv.SEPARATE)
    assert len({s.run_id for s in grouped}) == 100 and {s.episode // 1000 for s in grouped} == {0, 1}
