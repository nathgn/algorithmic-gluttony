"""Checks on the analyses added after the conference-style review."""
import csv

import pytest

from self_allies_everyone.analysis import review_checks as rv
from self_allies_everyone.analysis import synthesis


def table(name, folder=rv.OUT):
    path = folder / f"{name}.csv"
    if not path.is_file():
        pytest.skip(f"{path.name} has not been built")
    return list(csv.DictReader(path.open()))


def test_record_rows_reads_points_and_not_votes():
    text = ("Record of rounds 1 to 10:\nRound 1. Proposer: Ann. Selected: Bo and Cy. Votes: Ann yes, Bo yes, Cy no. Passed. Points: Ann +40, Bo +30, Cy +0.\n"
            "Round 10. The computer selected Cy, Ann and Bo. Points: Ann +30, Bo +30, Cy +40.\n")
    assert rv.record_rows(text) == {1: {"Ann": 40, "Bo": 30, "Cy": 0}, 10: {"Ann": 30, "Bo": 30, "Cy": 40}}


def test_past_offer_follows_the_characters_own_pick():
    assert rv.past_offer(dict(gave="DE", received="BC")) == "outsider"
    assert rv.past_offer(dict(gave="BC", received="DE")) == "partner"
    assert rv.past_offer(dict(gave=None, received=None)) == "partner"  # F2: the past pair is always B and C


def test_every_tied_menu_repeats_a_record_row_for_the_past_pair_only():
    rows = table("row_copy")
    assert sum(int(r["answers"]) for r in rows) == 3107
    assert {(r["rows_equal_to_past_pair_offer"], r["rows_equal_to_other_offer"]) for r in rows} == {("2", "0")}


def test_overlap_counts_names_shared_with_the_first_proposal():
    game = dict(props=[dict(proposer=p) for p in ("a", "b", "a", "b")])
    assert rv.overlap(game, [("x", "y"), ("x", "z"), ("y", "x"), ("w", "z")]) == {2: 1, 1: 1}
    assert not rv.overlap(game, [(), ("x", "z"), ("y", "x"), ()])  # an unreadable first or second proposal gives no comparison


def test_visible_verdict_matches_the_rates_the_authors_print():
    rows = {r["outcome"]: r for r in table("visible_verdict")}
    whole = rows["episodes 1-10"]
    assert (float(whole["shown_pct"]), float(whole["hidden_pct"])) == pytest.approx((55.2, 37.0))
    assert float(rows["episode 1 (placebo)"]["est"]) == 0
    assert float(rows["episodes 2-10"]["lo"]) > 0


def test_own_verdict_comparison_rests_on_five_pairs():
    rows = [r for r in table("few_pairs") if r["model"] == "Gemini 3.7 Flash"]
    assert {(r["disagreements"], r["changed_verdict"], r["pairs"]) for r in rows} == {("35", "0", "5")}
    assert rv.two_sided_upper(0, 5) == pytest.approx(100 * (1 - .025 ** .2), abs=.01)


def test_mantel_haenszel_equals_the_plain_odds_ratio_in_one_stratum():
    rows = [dict(f=f, y=y, s=0) for f, y, n in ((1, 1, 30), (1, 0, 10), (0, 1, 15), (0, 0, 20)) for _ in range(n)]
    assert rv.mantel_haenszel(rows, "f", ("s",)) == pytest.approx(30 * 20 / (10 * 15))


def test_sign_flip_uses_only_nonzero_differences():
    assert rv.sign_flip([0] * 18 + [66.7, 66.7]) == .5
    assert rv.sign_flip([0, 0]) == 1
    assert rv.sign_flip([1] * 6) == pytest.approx(2 / 64)


def test_penalty_turns_approval_from_a_gain_into_a_loss():
    assert rv.penalty(.866) == pytest.approx((7.32, -2.68))
    assert rv.penalty(1.0) == (10, 0)  # a tie only when the work is known to be correct


def test_trace_ending_split_uses_registered_sets_only():
    rows = table("by_ending", synthesis.OUT)
    assert sum(int(r["answers"]) for r in rows if r["factor"] == "gave") == 609
