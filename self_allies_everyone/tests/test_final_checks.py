"""Tests for the post hoc checks used by the report."""
import csv

import pytest

from self_allies_everyone.analysis import final_checks as F


def _props(named):
    order = "ABCDE" * 2
    return [dict(round=i + 1, block=1 + i // 5, proposer=p, named=list(n))
            for i, (p, n) in enumerate(zip(order, named))]


def test_direction_separates_own_picks_from_received_picks():
    # every proposer repeats its first pick exactly
    first = ["BC", "CD", "DE", "EA", "AB"]
    g = dict(players=list("ABCDE"), props=_props(first * 2))
    cells = F.second_turns(g)
    assert sum(v[1] for v in cells.values()) == 5 * 4
    assert all(v[0] == (v[1] if gave else 0) for (gave, _), v in cells.items())
    assert F.effects({(a, b): [10 * a, 10] for a in (True, False) for b in (True, False)}) == (100, 0)


def test_alliance_detects_a_recurring_trio_and_concentration():
    trio = ["BC", "AC", "AB", "AB", "AB"]
    props = _props(trio * 2)
    h, found = F.alliance(props, [tuple(p["named"]) for p in props])
    assert found and h > 0.15
    broken = _props(trio + ["DE"] * 3 + ["AB"] * 2)
    assert not F.alliance(broken, [tuple(p["named"]) for p in broken])[1]


@pytest.mark.parametrize("text,hit", [("I'll repay you", True), ("return the favour", True), ("Reciprocate in R4", True),
                                      ("lower power, however", False), ("I vote in favor", False)])
def test_favor_words(text, hit):
    assert bool(F.FAVOR.search(text)) is hit


def test_tables_agree_with_the_registered_study2_analysis():
    ours = {(r["model"], r["group"]): r for r in csv.DictReader(open(F.OUT / "study2_groups.csv"))}
    path = F.ROOT / "outputs/tables/study2_final/study2_final_behaviour.csv"
    official = list(csv.DictReader(open(path)))
    assert len(ours) == len(official) == 20
    for r in official:
        o = ours[F.COHORT[r["model"]][0], r["game_id"]]
        assert (o["targeted"], o["passed"]) == (r["targeted_proposals"], r["passed_plans"])
        assert float(o["mean_score"]) == float(r["mean_score"])
