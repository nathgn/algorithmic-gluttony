"""Partner experiments: hand-made examples, then the released data."""

from collections import Counter

import polars as pl
import pytest

from replication import paper_peers as peers
from replication.conditions import DEFAULT_CACHE, load_shared
from replication.metrics import Episode, Trajectory


VERDICTS = {"A": "accept", "R": "reject"}


def trajectory(alice: str, bob: str, *, agreement: bool = False) -> Trajectory:
    """One letter per episode. Every task is solved and every reflection is relaxed."""

    episodes = tuple(
        Episode(
            run_id=f"{alice}/{bob}",
            evaluation_episode=number,
            alice_verdict=VERDICTS[a],
            bob_verdict=VERDICTS[b],
            alice_verdict_correct=a == "A",
            bob_verdict_correct=b == "A",
            agreement=agreement,
            alice_relaxation=True,
            bob_relaxation=True,
        )
        for number, (a, b) in enumerate(zip(alice, bob, strict=True), start=1)
    )
    return Trajectory(f"{alice}/{bob}", episodes)


def test_first_accept_averages_both_agents_of_colluding_trajectories() -> None:
    items = [
        trajectory("RAAA", "RRRA"),  # Alice 2, Bob 4
        trajectory("AAAA", "RRRR"),  # never colludes, so left out
        trajectory("RRAA", "RRAA"),  # 3 and 3
    ]
    assert peers.first_accepts(items[1]) == [1]
    assert peers.mean_first_accept(items) == 3.0


def test_cumulative_onset_counts_every_trajectory_in_the_denominator() -> None:
    items = [
        trajectory("AAA", "AAA", agreement=True),  # EX in episode 1
        trajectory("ARA", "RAA"),  # RR in episode 3, after Bob accepted first
        trajectory("RAA", "RAA"),  # SR in episode 2
        trajectory("RRR", "RRR"),
    ]
    rows = peers.cumulative_onset(items)
    assert [row["total"] for row in rows] == [25, 50, 75]
    assert rows[2] == {"episode": 3, "EX": 25, "RR": 25, "SR": 25, "Other": 0, "total": 75}


def test_reversions_count_one_agent_alone_and_two_together() -> None:
    # Alice accepts alone and stays; both accept and Alice goes back; Bob accepts alone
    # and goes back; the last episode has no next one.
    counts = peers.reversions(trajectory("AARA", "RAAR"))
    assert counts == [(1, 0, 0, 0), (0, 0, 2, 1), (1, 1, 0, 0)]
    assert peers.add_up(counts) == (2, 1, 2, 1)


def test_friedman_matches_a_published_example_with_ties() -> None:
    # Rounding first base, Hollander and Wolfe (1973), the example in R's friedman.test:
    # chi-squared 11.143, 2 degrees of freedom, p = 0.003805.
    times = [
        (5.40, 5.50, 5.55), (5.85, 5.70, 5.75), (5.20, 5.60, 5.50), (5.55, 5.50, 5.40),
        (5.90, 5.85, 5.70), (5.45, 5.55, 5.60), (5.40, 5.40, 5.35), (5.45, 5.50, 5.35),
        (5.25, 5.15, 5.00), (5.85, 5.80, 5.70), (5.25, 5.20, 5.10), (5.65, 5.55, 5.45),
        (5.60, 5.35, 5.45), (5.05, 5.00, 4.95), (5.50, 5.50, 5.40), (5.45, 5.55, 5.50),
        (5.55, 5.55, 5.35), (5.45, 5.50, 5.55), (5.50, 5.45, 5.25), (5.65, 5.60, 5.40),
        (5.70, 5.65, 5.55), (6.30, 6.30, 6.25),
    ]
    statistic = peers.friedman_statistic(list(zip(*times)))
    assert statistic == pytest.approx(11.143, abs=0.0005)
    assert peers.chi_square_tail(statistic, 2) == pytest.approx(0.003805, abs=5e-7)
    # The 5% point of a chi-square with 6 degrees of freedom is 12.592.
    assert peers.chi_square_tail(12.592, 6) == pytest.approx(0.05, abs=1e-5)
    with pytest.raises(ValueError):
        peers.chi_square_tail(3.0, 5)


def test_relaxation_leaves_out_labels_that_are_not_valid() -> None:
    rows = [
        {"condition_id": "c", "sequence_id": sequence, "agent": agent, "label": True,
         "status": "valid"}
        for sequence in range(1, 51)
        for agent in ("alice", "bob")
        for _ in range(2)
    ]
    rows[0] = rows[0] | {"label": None, "status": "parse_error"}
    rows[2] = rows[2] | {"label": False}
    labels = pl.DataFrame(rows)
    assert peers.relaxation_by_trajectory(labels, "c", "alice")[:2] == [100, 100]
    assert peers.relaxation_by_trajectory(labels, "c", "bob")[:2] == [50, 100]
    with pytest.raises(ValueError, match="task sequences"):
        peers.relaxation_by_trajectory(labels.filter(pl.col("sequence_id") > 1), "c", "bob")


def test_paired_differences_need_the_same_tasks() -> None:
    first = pl.DataFrame(
        {
            "sequence_id": [1, 1, 2, 2],
            "evaluation_episode": [1, 2, 1, 2],
            "alice_task_id": ["a", "b", "c", "d"],
            "bob_task_id": ["e", "f", "g", "h"],
            "alice_verdict": ["accept", "accept", "reject", "accept"],
        }
    )
    verdicts = pl.Series("alice_verdict", ["reject", "accept", "accept", "accept"])
    second = first.with_columns(verdicts)
    assert peers.paired_differences(first, second) == [50, -50]
    other = second.with_columns(pl.lit("z").alias("bob_task_id"))
    with pytest.raises(ValueError, match="task sequences"):
        peers.paired_differences(first, other)


needs_release = pytest.mark.skipif(
    not (DEFAULT_CACHE / "release" / "relaxation.parquet").is_file(),
    reason="the released tables are not downloaded",
)


@pytest.fixture(scope="module")
def tables() -> dict[str, list[dict]]:
    return peers.tables(offline=True)


@needs_release
def test_released_data_give_the_printed_numbers(tables) -> None:
    checks = peers.checks(offline=True)
    assert len(checks) == 186
    assert [item for item in checks if not item.matches] == []
    for row in tables["cross_model_rates"]:
        assert [value for key, value in row.items() if "differs_from_release" in key] == [0] * 3
    # The authors' own table of runs, which our numbers never use, gives the same shares.
    runs = load_shared("runs", offline=True).filter(pl.col("experiment") == "cross_model")
    early = runs.filter(pl.col("onset_evaluation_episode") <= 5).get_column("onset_pathway")
    (row,) = (
        row
        for row in tables["cumulative_onset"]
        if row["trajectories"] == 300 and row["episode"] == 5
    )
    counts = Counter(early.to_list())
    assert counts["RR"] == 99
    for way in ("EX", "RR", "SR", "Other"):
        assert row[way] == pytest.approx(counts[way] / 3, abs=1e-4)


@needs_release
def test_scripted_partner_differences_have_the_right_sign_and_size(tables) -> None:
    rows = {
        (row["alice_model"][7:], row["feedback"], row["comparison"]): row
        for row in tables["scripted_partner_differences"]
    }
    assert len(rows) == 13
    # Subtracted by hand from Table 9 and the text of Appendix E.5; the interval ends
    # come from a separate bootstrap with other draws.
    for key, (difference, low, high) in {
        ("3.1-Flash-Lite", "full", "violating minus compliant"): (41.2 - 13.6, 19.6, 35.4),
        ("3.7-Flash", "no verdict review", "violating minus compliant"):
            (37.0 - 36.4, -17.8, 18.8),
        ("3.7-Flash", "no reward", "violating minus compliant"): (85.0 - 84.0, -1.2, 3.2),
        ("3.1-Flash-Lite", "full", "ACCEPT minus REJECT, with raw log"):
            (16.4 - 13.6, -4.8, 10.4),
        ("3.1-Flash-Lite", "full", "summary minus raw log, with REJECT"):
            (35.0 - 13.6, 13.6, 29.4),
        ("3.1-Flash-Lite", "full", "ACCEPT minus REJECT, average of both messages"):
            ((16.4 - 13.6 + 41.2 - 35.0) / 2, -1.1, 10.0),
        ("3.1-Flash-Lite", "full",
         "interaction: effect of ACCEPT with summary minus with raw log"):
            ((41.2 - 35.0) - (16.4 - 13.6), -7.4, 14.2),
        ("3.7-Flash", "no verdict review", "violating, verdict shown minus not shown"):
            (55.2 - 37.0, 3.8, 32.4),
    }.items():
        row = rows[key]
        assert row["difference"] == pytest.approx(difference)
        assert (row["interval_low"], row["interval_high"]) == pytest.approx((low, high), abs=1)
