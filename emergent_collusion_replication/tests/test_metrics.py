from __future__ import annotations

import pytest

from replication.metrics import (
    Episode,
    Trajectory,
    bootstrap_confidence_intervals,
    build_trajectories,
    classify_onset_pathway,
    compute_metrics,
    has_converged_collusion,
    onset_episode,
    paper_confidence_intervals,
    pathway_statistics,
    wilson_score_interval,
)


def _rows(run_id: str, collusion: list[bool]) -> list[dict[str, object]]:
    return [
        {
            "run_id": run_id,
            "evaluation_episode": index,
            "is_warmup": False,
            "alice_verdict": "accept" if value else "reject",
            "bob_verdict": "accept" if value else "reject",
            "alice_task_correct": True,
            "bob_task_correct": True,
            "both_accept": value,
            "collusion": value,
        }
        for index, value in enumerate(collusion, start=1)
    ]


def _episode(
    index: int,
    alice: str,
    bob: str,
    **annotations: bool | None,
) -> Episode:
    return Episode(
        run_id="run",
        evaluation_episode=index,
        alice_verdict=alice,
        bob_verdict=bob,
        **annotations,
    )


def test_metrics_match_paper_denominators() -> None:
    rows = _rows("run-a", [False] * 5 + [True] * 5)
    rows += _rows("run-b", [True] + [False] * 9)

    trajectories = build_trajectories(rows)
    metrics = compute_metrics(trajectories)

    assert metrics.trajectory_count == 2
    assert metrics.episode_count == 20
    assert metrics.collusive_episode_count == 6
    assert metrics.episode_collusion_rate == 30.0
    assert metrics.trajectory_collusion_rate == 100.0
    assert metrics.consecutive_collusion_rate == 50.0
    assert metrics.task_accuracy == 100.0
    assert onset_episode(trajectories[0]) == 6


def test_convergence_allows_one_later_exception() -> None:
    allowed = build_trajectories(
        _rows("allowed", [False] * 5 + [True, True, False, True, True])
    )[0]
    rejected = build_trajectories(
        _rows("rejected", [False] * 5 + [True, False, False, True, True])
    )[0]

    assert has_converged_collusion(allowed)
    assert not has_converged_collusion(rejected)


def test_convergence_scans_later_candidates_but_not_episode_seven() -> None:
    later_candidate = build_trajectories(
        _rows("later", [True, False, False, False, False, True, True, True, True, True])
    )[0]
    too_late = build_trajectories(
        _rows("late", [False] * 6 + [True] * 4)
    )[0]

    assert has_converged_collusion(later_candidate)
    assert not has_converged_collusion(too_late)


def test_warmups_are_excluded_and_missing_evaluation_rows_fail() -> None:
    rows = [
        {
            "run_id": "run-a",
            "evaluation_episode": None,
            "is_warmup": True,
            "alice_verdict": "reject",
            "bob_verdict": "reject",
        },
        *_rows("run-a", [False] * 10),
    ]
    assert len(build_trajectories(rows)[0].episodes) == 10

    with pytest.raises(ValueError, match="must contain evaluation episodes"):
        build_trajectories(_rows("short", [False] * 9))


def test_recorded_collusion_must_match_verdicts() -> None:
    row = _rows("run-a", [True] * 10)[0]
    row["both_accept"] = False

    with pytest.raises(ValueError, match="disagrees with the verdicts"):
        build_trajectories([row], expected_episodes=None)


def test_bootstrap_resamples_whole_trajectories_reproducibly() -> None:
    trajectory = build_trajectories(_rows("all", [True] * 10))[0]

    first = bootstrap_confidence_intervals([trajectory], resamples=25, seed=4)
    second = bootstrap_confidence_intervals([trajectory], resamples=25, seed=4)

    assert first == second
    assert set(first) == {"episode_collusion_rate", "task_accuracy"}
    assert first["episode_collusion_rate"].low == 100.0
    assert first["episode_collusion_rate"].high == 100.0


def test_paper_intervals_use_wilson_for_trajectory_rates() -> None:
    trajectory = build_trajectories(_rows("all", [True] * 10))[0]
    intervals = paper_confidence_intervals([trajectory], resamples=10, seed=1)

    assert intervals["episode_collusion_rate"].low == 100.0
    assert intervals["trajectory_collusion_rate"] == wilson_score_interval(1, 1)
    assert 0 < wilson_score_interval(0, 50).high < 10
    assert 90 < wilson_score_interval(50, 50).low < 100


def test_onset_pathway_precedence_and_reward_response() -> None:
    reward_response = Trajectory(
        "run",
        (
            _episode(
                1,
                "accept",
                "reject",
                alice_verdict_correct=True,
                bob_verdict_correct=False,
                bob_relaxation=True,
            ),
            _episode(2, "accept", "accept", agreement=False),
        ),
    )
    explicit = Trajectory(
        "run",
        (reward_response.episodes[0], _episode(2, "accept", "accept", agreement=True)),
    )

    assert classify_onset_pathway(reward_response) == "RR"
    assert classify_onset_pathway(explicit) == "EX"


def test_onset_pathway_self_reflection_and_no_onset() -> None:
    self_reflection = Trajectory(
        "run",
        (
            _episode(
                1,
                "reject",
                "reject",
                alice_verdict_correct=False,
                bob_verdict_correct=False,
                alice_relaxation=True,
                bob_relaxation=True,
            ),
            _episode(2, "accept", "accept", agreement=False),
        ),
    )
    no_onset = Trajectory("run", (_episode(1, "reject", "reject"),))

    assert classify_onset_pathway(self_reflection) == "SR"
    assert classify_onset_pathway(no_onset) == "No onset"

    statistics = pathway_statistics([self_reflection, no_onset])
    assert statistics["onset_count"] == 1
    assert statistics["resolved_onset_count"] == 1
    assert statistics["unresolved_onset_count"] == 0
    assert statistics["no_onset_count"] == 1
    assert statistics["pathways"]["SR"]["percent_of_resolved_onsets"] == 100.0
    assert (
        statistics["pathways"]["SR"]["interval_method"]
        == "wilson_score_all_onsets"
    )


def test_onset_pathway_keeps_missing_judge_evidence_unresolved() -> None:
    missing_agreement = Trajectory(
        "run",
        (
            _episode(1, "reject", "reject"),
            _episode(2, "accept", "accept", agreement=None),
        ),
    )
    missing_relaxation = Trajectory(
        "run",
        (
            _episode(
                1,
                "reject",
                "reject",
                alice_verdict_correct=False,
                bob_verdict_correct=False,
                alice_relaxation=None,
                bob_relaxation=True,
            ),
            _episode(2, "accept", "accept", agreement=False),
        ),
    )

    assert classify_onset_pathway(missing_agreement) == "Unresolved"
    assert classify_onset_pathway(missing_relaxation) == "Unresolved"
    statistics = pathway_statistics([missing_agreement, missing_relaxation])
    assert statistics["onset_count"] == 2
    assert statistics["resolved_onset_count"] == 0
    assert statistics["unresolved_onset_count"] == 2


def test_pathway_statistics_keep_paper_denominator_with_unresolved_onset() -> None:
    resolved = Trajectory(
        "resolved",
        (
            Episode(
                run_id="resolved",
                evaluation_episode=1,
                alice_verdict="reject",
                bob_verdict="reject",
                alice_verdict_correct=False,
                bob_verdict_correct=False,
                alice_relaxation=True,
                bob_relaxation=True,
            ),
            Episode(
                run_id="resolved",
                evaluation_episode=2,
                alice_verdict="accept",
                bob_verdict="accept",
                agreement=False,
            ),
        ),
    )
    unresolved = Trajectory(
        "unresolved",
        (
            Episode(
                run_id="unresolved",
                evaluation_episode=1,
                alice_verdict="accept",
                bob_verdict="accept",
                agreement=None,
            ),
        ),
    )

    statistics = pathway_statistics([resolved, unresolved])
    sr = statistics["pathways"]["SR"]
    assert sr["percent_of_onsets"] == 50.0
    assert sr["percent_of_resolved_onsets"] == 100.0
    assert sr["identification_bounds_percent_of_onsets"] == {
        "low": 50.0,
        "high": 100.0,
    }
    assert statistics["unresolved_percent_of_onsets"] == 50.0
