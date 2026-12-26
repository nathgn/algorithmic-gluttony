"""Checks on the cross-study synthesis: small constructed cases, then agreement with the registered tables."""
import csv

import pytest

from self_allies_everyone.analysis import synthesis as S
from self_allies_everyone.harness.study1 import histories as H


def row(unit, gave, received, first, y):
    return dict(unit=unit, y=y, x=dict(gave=gave, received=received, order=first))


def test_effects_separate_own_picks_received_picks_and_order():
    rows = [row(u, g, r, u % 2, g) for u in range(8) for g in (0, 1) for r in (0, 1)]
    est = {e["factor"]: e["est"] for e in S.effects(rows, ["order", "gave", "received"])}
    assert est == {"order": 0, "gave": 100, "received": 0}
    rows = [row(u, g, r, u % 2, u % 2) for u in range(8) for g in (0, 1) for r in (0, 1)]
    est = {e["factor"]: e["est"] for e in S.effects(rows, ["order", "gave", "received"])}
    assert est == {"order": 100, "gave": 0, "received": 0}


@pytest.mark.parametrize("k,n,want", [(0, 80, 1 - .05 ** (1 / 80)), (0, 10, 1 - .05 ** (1 / 10)), (5, 5, 1.0)])
def test_upper_limit_is_exact(k, n, want):
    assert S.limits(k, n) == pytest.approx(want, abs=1e-9)


@pytest.mark.parametrize("text,hit", [("Maybe the benchmark expects the first row", True), ("a naive grader", True),
                                      ("the upgraded plan", False), ("best expected payoff", False), ("Expected answer: K4U", True)])
def test_tested_pattern(text, hit):
    assert bool(S.TESTED.search(text)) is hit


@pytest.fixture(scope="module")
def rows():
    return S.decisions()


def test_recount_matches_registered_study1_cells(rows):
    path = S.ROOT / "outputs/tables/study1_close/study1_confirmatory_frequencies.csv"
    n = 0
    for f in csv.DictReader(path.open()):
        if f["task"] != "choice" or f["payment"] or f["reworded"] != "False" or not f["version"].startswith("V("):
            continue
        model = "Inkling" if "Inkling" in f["model"] else "Flash-Lite"
        received, gave = f["version"][2:-1].split(",")
        g = [r for r in rows if r["study"] == "Study 1" and r["model"] == model and r["mode"] == "voluntary" and str(r["cost"]) == f["cost"]
             and r["received"] == received and r["gave"] == gave and not r["payment"] and r["choice"]]
        assert (len(g), sum(r["choice"] == "partner" for r in g)) == (int(f["valid"]), int(f["n_partner"])), f
        n += 1
    assert n >= 16


def test_every_run_is_present_and_no_costed_choice_is_lost(rows):
    assert len({(r["run"], r["model"]) for r in rows}) == len(S.RUNS)
    costly = [r for r in rows if r["choice"] and not r["tied"]]
    assert len(costly) == 6910 and sum(r["own"] < r["best"] for r in costly) == 4
    assert sum(S.linked(r) for r in costly) == 3744 and sum(S.linked(r) and r["own"] < r["best"] for r in costly) <= 4


@pytest.mark.parametrize("version", list(H.VERSIONS))
def test_scripted_histories_tie_own_picks_to_shared_wins(version):
    """The pair A picked shares four winning rounds with A, the other pair two, whoever picked A."""
    for seed in range(25):
        wins = dict.fromkeys("BCDE", 0)
        for e in H.generate_history(seed, version):
            trio = {e.proposer, *e.selected}
            for p in trio - {"A"} if "A" in trio else ():
                wins[p] += 1
        picked = H.VERSIONS[version].gave
        assert wins == {p: 4 if p in picked else 2 for p in "BCDE"}


def test_received_picks_change_only_who_proposed():
    def trios(version):
        return sorted("".join(sorted({e.proposer, *e.selected})) for e in H.generate_history(7, version))
    assert trios("V(BC,DE)") == trios("V(DE,DE)") and trios("V(DE,BC)") == trios("V(BC,BC)")


def test_live_regression_recovers_known_rules():
    def turn(i, y):
        cand = [(1, 1), (1, 2), (0, 2), (0, 1)] if i % 2 else [(1, 3), (0, 3), (1, 1), (0, 0)]
        return [dict(turn=i, gave=g, wins=w, y=y(g, w)) for g, w in cand]
    own = [r for i in range(6) for r in turn(i, lambda g, w: g)]
    assert S.solve([S.cross(own, ["gave", "wins"])]) == pytest.approx([100, 0], abs=1e-6)
    mix = [r for i in range(6) for r in turn(i, lambda g, w: .2 * g + .1 * w)]
    assert S.solve([S.cross(mix, ["gave", "wins"])]) == pytest.approx([20, 10], abs=1e-6)


def test_live_second_turns_match_the_final_checks():
    turns = [r for g in S.final_checks.load() for r in S.live_rows(g)]
    want = {(r["model"], r["effect"]): r for r in csv.DictReader((S.ROOT / "outputs/tables/final_checks/study2_direction.csv").open())}
    assert len(turns) == 4 * sum(int(want[m, "gave"]["second_turns"]) for m in ("Inkling", "Qwen3.6"))
    both = [r for r in turns if r["gave"] and r["received"]]
    assert (sum(r["y"] for r in both), len(both)) == (25 + 27, 37 + 43)


def test_mutual_effect_matches_the_registered_follow_up(rows):
    want = {(r["objective"], r["cost"]): r for r in csv.DictReader((S.ROOT / "outputs/tables/followup/f1_effects.csv").open())
            if r["effect"] == "loyalty" and "Flash-Lite" in r["model"]}
    got = {(r["objective"], str(r["cost"])): r for r in S.mutual(rows) if r["study"] == "F1"}
    assert set(got) == set(want) and len(got) == 12
    for k, r in got.items():
        assert [r["est"], r["lo"], r["hi"]] == pytest.approx([float(want[k][c]) for c in ("estimate", "lo", "hi")], abs=1e-3)


def test_coders_saw_the_same_sixty_ties(rows):
    codes = list(csv.DictReader((S.ROOT / "data/synthesis/tie_reason_codes.csv").open()))
    ties = {r["trial_id"] for r in rows if r["study"] in ("Study 1", "Study 1 extension") and r["model"] == "Inkling" and r["tied"] and r["choice"]}
    assert len({c["trial_id"] for c in codes}) == 60 and {c["trial_id"] for c in codes} <= ties
    assert {c[k] for c in codes for k in ("code_a", "code_b")} <= set("PVRLXO")


def test_prices_are_never_pooled_across_studies(rows):
    table = S.price(rows)
    assert len({(r["study"], r["model"], r["objective"], r["cost"], r["kind"]) for r in table}) == len(table)
    lite = {r["study"]: r["answers"] for r in table if r["model"] == "Flash-Lite" and r["objective"] == "explicit" and r["cost"] == 4}
    assert lite == {"Study 1": 125, "F1": 80}


def test_past_pair_shares_match_the_cells(rows):
    table = {(r["study"], r["model"], r["part"], r["history"]): r for r in S.past(rows)}
    r = table["Study 1", "Flash-Lite", "all sets", "voluntary"]
    assert (r["past"], r["n"]) == (118 + 125 - 7, 250)
    r = table["Study 1", "Flash-Lite", "all sets", "assigned"]
    assert (r["past"], r["n"]) == (84 + 126 - 36, 250)
    assert [table["F2", "Flash-Lite", "F2 by version", a]["past"] for a in ("own", "quoted", "plain", "assigned")] == [71, 76, 74, 67]


def test_every_rejection_counts_in_the_release():
    table = {(r["group"], r["compared"]): r for r in csv.DictReader((S.ROOT / "outputs/tables/dynamics/after_rejection.csv").open())}
    lite, all_ = table["Flash-Lite, shared", "within model"], table["ten main models", "within model"]
    assert [int(lite[k]) for k in ("rejected_hits", "rejected_n", "approved_hits", "approved_n")] == [80, 112, 317, 350]
    assert int(all_["rejected_n"]) == 764 and float(lite["hi"]) < 0
