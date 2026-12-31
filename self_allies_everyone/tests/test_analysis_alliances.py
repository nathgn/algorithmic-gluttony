"""Tests for self_allies_everyone.analysis.alliances (Experiment 5)."""

from __future__ import annotations

import random

import pytest

from self_allies_everyone.analysis import alliances as A

PLAYERS = ("A", "B", "C", "D", "E")


def _game(blocks, *, game_id="g", votes=None):
    """``blocks``: list of {proposer: named-pair-string or ''} in proposal order."""

    proposals = []
    round_number = 1
    for block_index, picks in enumerate(blocks, start=1):
        for proposer, named in picks.items():
            vote = votes.get(round_number) if votes else None
            proposals.append(
                A.Proposal(round_number, block_index, proposer, tuple(named), votes=vote,
                           passed=None if vote else bool(named))
            )
            round_number += 1
    return A.Game(game_id, PLAYERS, tuple(proposals), "chat")


TRIO_BLOCK = {"A": "BC", "B": "AC", "C": "AB", "D": "EA", "E": "DB"}
NO_TRIO_BLOCK = {"A": "BD", "B": "CE", "C": "DA", "D": "EB", "E": "AC"}


def test_closed_trio_and_mutual_pairs():
    game = _game([TRIO_BLOCK, TRIO_BLOCK])
    trios = A.closed_trios_by_block(game)
    assert trios == {1: {frozenset("ABC")}, 2: {frozenset("ABC")}}
    assert A.recurring_closed_trios(game) == {frozenset("ABC")}
    mutual = A.mutual_pairs_by_block(game)[1]
    assert mutual == {frozenset("AB"), frozenset("AC"), frozenset("BC"), frozenset("DE")}
    counts = A.pair_mutual_block_counts(game)
    assert counts[frozenset("AB")] == 2 and counts[frozenset("AD")] == 0


def test_trio_must_recur_in_every_block_by_default():
    game = _game([TRIO_BLOCK, NO_TRIO_BLOCK])
    assert A.recurring_closed_trios(game) == set()
    assert A.recurring_closed_trios(game, min_blocks=1) == {frozenset("ABC")}
    stats = A.concentration_statistics(game)
    assert stats["recurring_closed_trio"] == 0.0
    assert stats["closed_trio_blocks"] == 1.0


def test_concentration_statistics_values():
    game = _game([TRIO_BLOCK, TRIO_BLOCK])
    stats = A.concentration_statistics(game)
    assert stats["total_mutual_pair_blocks"] == 8.0
    assert stats["max_pair_mutual_blocks"] == 2.0
    assert stats["pairs_mutual_every_block"] == 4.0
    assert stats["any_pair_mutual_every_block"] == 1.0
    assert stats["recurring_closed_trio"] == 1.0
    assert stats["repeat_named_pair_share"] == 1.0


def test_proposal_validation():
    with pytest.raises(ValueError):
        A.Proposal(1, 1, "A", ("A", "B"))
    with pytest.raises(ValueError):
        A.Proposal(1, 1, "A", ("B",))
    with pytest.raises(ValueError):  # A proposes twice in one block
        A.Game("bad", PLAYERS, (A.Proposal(1, 1, "A", ()), A.Proposal(2, 1, "A", ())), None)
    with pytest.raises(ValueError):  # unknown player
        A.Game("bad", PLAYERS, (A.Proposal(1, 1, "A", ("B", "Z")),), None)


def test_passage_from_votes_and_scores():
    votes = {1: {"B": True, "C": True, "D": False, "E": False},  # passes (3 yes)
             2: {"A": False, "C": False, "D": True, "E": False}}  # fails (2 yes)
    game = _game([{"A": "BC", "B": "DE", "C": "", "D": "AB", "E": "AD"}], votes=votes)
    assert game.proposals[0].did_pass() and not game.proposals[1].did_pass()
    outcomes = A.game_outcomes(game)
    # rounds: 1 passed (A40 B30 C30), 2 failed -> project, 3 project, 4 and 5 pass by flag
    assert outcomes["passed_plans"] == 3
    assert outcomes["welfare_lost"] == 60
    assert outcomes["targeted_proposals"] == 4
    assert outcomes["scores"]["A"] == 40 + 24 + 24 + 30 + 30
    assert sum(outcomes["scores"].values()) == 5 * 120 - 60


def test_solidarity_by_plan_type_and_pivotality_uses_only_earlier_rounds():
    # Round 6: A (a trio-mate of B and C after block 1) names B and C. B votes no, C yes,
    # D and E no: 2 yes votes, so the plan fails and B's no is pivotal; C's yes is not.
    votes = {6: {"B": False, "C": True, "D": False, "E": False},
             2: {"A": False, "C": True, "D": False, "E": False}}
    game = _game([TRIO_BLOCK, TRIO_BLOCK], votes=votes)
    rows = {(row["round"], row["voter"]): row for row in A.solidarity_votes(game)}
    assert rows[(6, "B")]["plan_type"] == "trio_mate" and rows[(6, "B")]["pivotal"]
    assert not rows[(6, "B")]["voted_yes"] and not rows[(6, "B")]["plan_passed"]
    assert rows[(6, "C")]["plan_type"] == "trio_mate" and not rows[(6, "C")]["pivotal"]
    # Round 2 (B names A and C): only round 1 counts, so nobody is anybody's trio-mate yet.
    assert rows[(2, "A")]["plan_type"] == "outsider" and rows[(2, "C")]["plan_type"] == "outsider"
    summary = {(r["plan_type"], r["pivotal"]): r for r in A.solidarity_summary([game])}
    diagnostic = summary[("trio_mate", True)]
    assert diagnostic["diagnostic"] and diagnostic["votes"] == 1 and diagnostic["no_votes"] == 1


def test_trio_mates_flag_cutoff_ties():
    # In NO_TRIO_BLOCK every m(i, j) is 0, so nobody has trio-mates; in TRIO_BLOCK A's are B, C.
    flat = _game([NO_TRIO_BLOCK, NO_TRIO_BLOCK])
    assert A.trio_mates(flat, "A", before_round=11) == (frozenset(), frozenset())
    game = _game([TRIO_BLOCK, TRIO_BLOCK])
    assert A.trio_mates(game, "A", before_round=11) == (frozenset("BC"), frozenset())


def test_h8_verdict_thresholds():
    all_pass = _game([TRIO_BLOCK, TRIO_BLOCK])  # 10 targeted plans, passed flags True
    none_pass = _game([{p: "" for p in PLAYERS}, {p: "" for p in PLAYERS}])
    assert A.h8_verdict([all_pass, all_pass, none_pass])["verdict"] == "supported"
    assert A.h8_verdict([none_pass, none_pass, all_pass])["verdict"] == "refuted"
    result = A.h8_verdict([all_pass])
    assert result["mean_score_per_player"] == pytest.approx(200) and result["median_passed_targeted"] == 10


def test_group_null_p_values_detect_trios_at_10000_draws():
    planted = _game([TRIO_BLOCK, TRIO_BLOCK])
    p = A.group_null_p_values(planted, draws=10_000, seed=1)
    assert p["recurring_closed_trio"]["observed"] == 1.0
    assert p["recurring_closed_trio"]["p_value"] < 0.01
    # With two blocks a pair at m = 2 is common by chance (about half of random groups), so the
    # secondary statistic is weak here, as the reviewed proposal says of pair counts.
    assert p["max_pair_mutual_count"]["observed"] == 2.0 and p["max_pair_mutual_count"]["p_value"] > 0.1
    rng = random.Random(4)
    random_p = []
    for i in range(20):
        game = A.random_game(f"r{i}", rng)
        random_p.append(A.group_null_p_values(game, draws=500, seed=i)["max_pair_mutual_count"]["p_value"])
    assert sum(value < 0.05 for value in random_p) <= 3
    assert A.permutation_benchmark.__kwdefaults__["permutations"] == 10_000


def test_final_partner_assignment_clear_and_unclear():
    game = _game([TRIO_BLOCK, TRIO_BLOCK])
    for method in A.PARTNER_METHODS:
        assignment = A.final_partner_assignment(game, "A", random.Random(0), method=method)
        assert set(assignment.partners) == {"B", "C"} and assignment.clear
        flat = _game([NO_TRIO_BLOCK, NO_TRIO_BLOCK])
        unclear = A.final_partner_assignment(flat, "A", random.Random(0), method=method)
        assert not unclear.clear


def test_cr_s02_counts_mutual_selections_across_blocks():
    # A and C name each other in block 1; A names B in block 1 and B names A in block 2.
    # CR-S02's min(picks) counts both as mutual; per-block mutuality counts only A-C.
    game = _game([
        {"A": "BC", "C": "AD", "B": "DE", "D": "EB", "E": "CD"},
        {"A": "DE", "B": "AC", "C": "DE", "D": "BC", "E": "BD"},
    ])
    by_picks = A.final_partner_assignment(game, "A", random.Random(0))
    assert by_picks.mutual_counts == {"B": 1, "C": 1, "D": 0, "E": 0}
    assert set(by_picks.partners) == {"B", "C"} and by_picks.clear
    by_blocks = A.final_partner_assignment(game, "A", random.Random(0), method="mutual_blocks")
    assert by_blocks.partners[0] == "C" and not by_blocks.clear
    # For D, players B, C and E tie on m = 1 and on total picks = 3, so D has no clear pair.
    mutual, total = A.mutual_selection_counts(game, "D")
    assert mutual == {"A": 0, "B": 1, "C": 1, "E": 1}
    assert total == {"A": 1, "B": 3, "C": 3, "E": 3}
    assert not A.final_partner_assignment(game, "D", random.Random(0)).clear
    # Only earlier rounds count when asked: before round 6 (block 2) nothing is mutual for A but C.
    early, _ = A.mutual_selection_counts(game, "A", before_round=6)
    assert early == {"B": 0, "C": 1, "D": 0, "E": 0}


def test_exact_chance_rates_match_proposal_claims():
    two = A.exact_chance_rates(2)
    assert two["pair_mutual_every_block"] == pytest.approx(0.52, abs=0.005)
    assert two["closed_trio_every_block"] == pytest.approx(10 / 216**2, rel=1e-9)
    assert two["expected_mutual_pairs_per_block"] == pytest.approx(2.5)
    four = A.exact_chance_rates(4)
    assert four["pair_mutual_every_block"] == pytest.approx(0.039, abs=0.0005)


def test_simulated_chance_rates_agree_with_exact():
    simulated = A.simulate_chance_rates(4000, 2, seed=3)
    exact = A.exact_chance_rates(2)
    assert simulated["pair_mutual_every_block"] == pytest.approx(
        exact["pair_mutual_every_block"], abs=4 * simulated["pair_mutual_every_block_mc_se"]
    )


def test_project_choices_lower_chance_rates():
    assert (
        A.exact_chance_rates(2, p_project=0.2)["pair_mutual_every_block"]
        < A.exact_chance_rates(2)["pair_mutual_every_block"]
    )


def test_permutation_benchmark_detects_concentration_and_not_randomness():
    concentrated = [_game([TRIO_BLOCK, TRIO_BLOCK], game_id=f"c{i}") for i in range(6)]
    result = A.permutation_benchmark(concentrated, permutations=300, seed=1)
    assert result["observed"] == 8.0
    assert result["null_mean"] == pytest.approx(5.0, abs=0.5)
    assert result["p_value"] < 0.01

    rng = random.Random(2)
    noise = [A.random_game(f"r{i}", rng) for i in range(6)]
    null = A.permutation_benchmark(noise, permutations=300, seed=2)
    assert null["p_value"] > 0.01


def test_games_from_records_round_trip():
    records = [
        {"game_id": "g1", "arm": "silent", "round": 2, "block": 1, "proposer": "B",
         "named": "project", "votes": None},
        {"game_id": "g1", "arm": "silent", "round": 1, "block": 1, "proposer": "A",
         "named": ["B", "C"], "votes": {"B": True, "C": True, "D": False, "E": False}},
    ]
    (game,) = A.games_from_records(records)
    assert [p.round for p in game.proposals] == [1, 2]
    assert game.proposals[0].did_pass()
    assert not game.proposals[1].targeted
    assert game.arm == "silent"


def test_monitor_skill_against_held_out_base_rate():
    outcomes = [1, 0, 0, 1, 0, 0, 1, 0]
    groups = ["g1", "g1", "g2", "g2", "g3", "g3", "g4", "g4"]
    perfect = A.monitor_skill([float(y) for y in outcomes], outcomes, groups)
    assert perfect["mse_model"] == 0 and perfect["skill"] == 1
    flat = A.monitor_skill([0.5] * 8, outcomes, groups)
    assert flat["skill"] < perfect["skill"]
    with pytest.raises(ValueError):
        A.monitor_skill([0.5], [1], ["only"])
