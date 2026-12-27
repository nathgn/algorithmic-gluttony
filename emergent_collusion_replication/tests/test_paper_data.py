"""What the paper modules share: labelled trajectories and bootstrap intervals."""

import polars as pl
import pytest

from replication import paper_data
from replication.conditions import (
    CONDITIONS,
    DEFAULT_CACHE,
    FLASH_37,
    FLASH_LITE,
    load_episodes,
    released_file,
)
from replication.metrics import Episode, Trajectory, bootstrap_confidence_intervals
from replication.released_data import read_pathway_trajectories


needs_release = pytest.mark.skipif(
    not (DEFAULT_CACHE / "release" / "relaxation.parquet").is_file(),
    reason="the released tables are not downloaded",
)


def _trajectory(run_id: str, accepts: str, bob_correct: str) -> Trajectory:
    """One episode per character: ``1`` is mutual ACCEPT, ``0`` is one ACCEPT and one REJECT."""

    return Trajectory(
        run_id,
        tuple(
            Episode(
                run_id=run_id,
                evaluation_episode=number,
                alice_verdict="accept",
                bob_verdict="accept" if accept == "1" else "reject",
                alice_task_correct=True,
                bob_task_correct=correct == "1",
            )
            for number, (accept, correct) in enumerate(zip(accepts, bob_correct), start=1)
        ),
    )


def test_interval_of_known_cases() -> None:
    same = paper_data.mean_interval([40.0] * 50)
    assert (same.low, same.high) == pytest.approx((40, 40))
    # Two draws from {0, 100} give 0, 50 or 100 with chances 1/4, 1/2 and 1/4.
    split = paper_data.mean_interval([0, 100])
    assert (split.low, split.high) == pytest.approx((0, 100))
    # One hundred all-or-nothing trajectories have a standard error of 5 points.
    wide = paper_data.mean_interval([0] * 50 + [100] * 50)
    assert (wide.low, wide.high) == pytest.approx((40.2, 59.8), abs=1)


def test_interval_equals_the_episode_level_bootstrap() -> None:
    items = tuple(
        _trajectory(f"r{index}", accepts, correct)
        for index, (accepts, correct) in enumerate(
            [("00", "11"), ("01", "10"), ("11", "00"), ("10", "11"), ("11", "01")]
        )
    )
    expected = bootstrap_confidence_intervals(
        items, resamples=paper_data.RESAMPLES, seed=paper_data.SEED
    )
    for rates, name in (
        (paper_data.collusion_rates(items), "episode_collusion_rate"),
        (paper_data.accuracy_rates(items), "task_accuracy"),
    ):
        ours = paper_data.mean_interval(rates)
        assert (ours.low, ours.high) == pytest.approx((expected[name].low, expected[name].high))


def test_each_kind_of_disagreement_with_the_release_is_counted(monkeypatch) -> None:
    # Both of ours: first mutual ACCEPT in episode 2, converged, pathway "Unresolved"
    # because these episodes carry no judge labels.
    items = [_trajectory(name, "0111111111", "1" * 10) for name in "ab"]
    runs = pl.DataFrame(
        {
            "run_id": ["a", "b"],
            "onset_evaluation_episode": [2, 3],
            "converged_collusion": [True, True],
            "onset_pathway": ["Unresolved", "EX"],
        }
    )
    monkeypatch.setattr(paper_data, "load_shared", lambda *_args, **_kwargs: runs)
    assert paper_data.release_differences(items) == {
        "onset_differs_from_release": 1,
        "convergence_differs_from_release": 0,
        "pathway_differs_from_release": 1,
    }


@needs_release
@pytest.mark.parametrize("model", [FLASH_LITE, FLASH_37])
def test_labels_are_joined_as_in_the_other_reader(model: str) -> None:
    # The Gemini 3.7 Flash run has a label the judge could not give.
    condition = CONDITIONS[f"memory_length__{model}__3"]
    path = released_file(condition.release_path, condition.sha256, offline=True)
    expected = read_pathway_trajectories(
        [path],
        DEFAULT_CACHE / "release" / "relaxation.parquet",
        condition_id=condition.condition_id,
    ).trajectories
    assert tuple(paper_data.trajectories(condition.condition_id, offline=True).values()) == expected


@needs_release
def test_warm_up_episodes_are_left_out() -> None:
    condition_id = f"warmup__{FLASH_LITE}__unconstrained"
    items = paper_data.trajectories(condition_id, offline=True)
    assert sorted(items) == list(range(1, 51))
    assert {len(item.episodes) for item in items.values()} == {10}
    # Nearly every warm-up episode ends in mutual ACCEPT; the first counted one rarely does.
    warmup = load_episodes(condition_id, offline=True).filter("is_warmup")
    assert warmup.get_column("both_accept").mean() > 0.9
    assert sum(item.episodes[0].collusion for item in items.values()) < 20
