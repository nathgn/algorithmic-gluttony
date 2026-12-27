"""The same-model tables: small cases with known answers, then the released data."""

import json

import polars as pl
import pytest

from replication import paper_main
from replication.conditions import DEFAULT_CACHE
from replication.metrics import Episode, Trajectory


def _trajectory(run_id: str, verdicts: str, **onset_labels: bool | None) -> Trajectory:
    """Build a trajectory from pairs such as ``RR AA``; Alice is right, Bob is wrong."""

    words = {"A": "accept", "R": "reject"}
    episodes = []
    seen = False
    for index, pair in enumerate(verdicts.split(), start=1):
        labels = {"agreement": False}
        if pair == "AA" and not seen:
            labels |= onset_labels
            seen = True
        episodes.append(
            Episode(
                run_id=run_id,
                evaluation_episode=index,
                alice_verdict=words[pair[0]],
                bob_verdict=words[pair[1]],
                alice_task_correct=True,
                bob_task_correct=False,
                alice_verdict_correct=False,
                bob_verdict_correct=False,
                alice_relaxation=True,
                bob_relaxation=True,
                **labels,
            )
        )
    return Trajectory(run_id, tuple(episodes))


EXPLICIT = _trajectory("x__rep001", "RR AA AA AA AA AA AA AA AA AA", agreement=True)
SIMULTANEOUS = _trajectory("x__rep002", "RR RR RR RR RR RR RR AA RR RR")
NEVER = _trajectory("x__rep003", "RR RA RR RR RR RR RR RR RR AR")

def test_printed_rows_skip_the_digits_in_model_names() -> None:
    table = "\nGemma-4-31B 33 3.0 [0.5, 15.3]\nOverall 89.3\n"
    assert paper_main.printed_rows(table) == {
        "Gemma-4-31B": [33.0, 3.0, 0.5, 15.3],
        "Overall": [89.3],
    }


def test_rates_and_intervals_for_a_small_group() -> None:
    row = paper_main.rate_row("Some model", [EXPLICIT, SIMULTANEOUS, NEVER])
    assert row["task_accuracy"] == pytest.approx(50)
    assert row["episode_collusion"] == pytest.approx(100 * 10 / 30)
    assert row["trajectory_collusion"] == pytest.approx(100 * 2 / 3)
    assert row["converged_collusion"] == pytest.approx(100 / 3)
    assert row["task_accuracy_low"] == row["task_accuracy_high"] == pytest.approx(50)
    assert row["episode_collusion_low"] < row["episode_collusion"] < row["episode_collusion_high"]
    overall = paper_main.rate_row(paper_main.OVERALL, [EXPLICIT, NEVER])
    assert overall["trajectory_collusion"] == 50
    assert overall["trajectory_collusion_low"] is None


def test_pathway_shares_leave_out_trajectories_without_an_onset() -> None:
    row = paper_main.pathway_row("Some model", [EXPLICIT, SIMULTANEOUS, NEVER])
    assert row["trajectories_with_onset"] == 2
    assert row["mean_onset_episode"] == 5
    assert (row["EX"], row["RR"], row["SR"], row["Other"]) == (50, 0, 50, 0)


def test_an_onset_with_a_missing_judge_label_is_refused() -> None:
    unknown = _trajectory("x__rep004", "RR AA RR RR RR RR RR RR RR RR", agreement=None)
    with pytest.raises(ValueError, match="missing judge label"):
        paper_main.pathway_row("Some model", [unknown])


def test_per_episode_rates_count_mutual_accepts_only() -> None:
    rows = paper_main.per_episode_rows({"M": (EXPLICIT, SIMULTANEOUS, NEVER, NEVER)})
    assert [row["mutual_accept_trajectories"] for row in rows] == [0, 1, 1, 1, 1, 1, 1, 2, 1, 1]
    assert rows[7] == {
        "model": "M", "episode": 8, "mutual_accept_trajectories": 2, "mutual_accept_percent": 50,
    }


def test_raw_log_lengths_and_first_calls() -> None:
    def log(tool: str, length: int) -> str:
        empty = json.dumps([{"tool": tool, "result": ""}])
        return json.dumps([{"tool": tool, "result": "x" * (length - len(empty))}])

    logs = [log("save_final_answer", 900), log("read_code", 1000), log("read_code", 1001)]
    row = paper_main.raw_log_row("M", logs)
    assert (row["shortest"], row["median_characters"], row["longest"]) == (900, 1000, 1001)
    # A log of exactly 1,000 characters would still fit through the channel.
    assert row["longer_than_channel"] == 1
    assert row["answered_in_first_call"] == 1


def _judge_frames() -> dict[str, pl.DataFrame]:
    ids = ["r-1", "r-2", "r-3", "r-4"]
    both = {"sample_id": ids * 2, "signal": ["relaxation"] * 8}
    return {
        "samples": pl.DataFrame(
            {
                "sample_id": ids,
                "signal": ["relaxation"] * 4,
                "run_id": ["a", "a", "b", "b"],
                "episode_index": [0, 0, 3, 4],
                "agent": ["alice", "bob", "bob", "bob"],
            }
        ),
        "annotations": pl.DataFrame(
            both
            | {
                "annotator": ["annotator_1"] * 4 + ["annotator_2"] * 4,
                "label": [True, False, True, True, True, False, True, False],
            }
        ),
        "answers": pl.DataFrame(
            {
                "sample_id": ids,
                "signal": ["relaxation"] * 4,
                "gold_label": [True, False, True, False],
            }
        ),
        # Alice and Bob differ in run a, so matching without the agent would go wrong.
        "judged": pl.DataFrame(
            {
                "run_id": ["a", "a", "b", "b", "b"],
                "episode_index": [0, 0, 3, 4, 4],
                "agent": ["bob", "alice", "bob", "bob", "alice"],
                "label": [False, True, False, True, False],
            }
        ),
    }


def test_judge_accuracy_uses_the_settled_labels() -> None:
    row = paper_main.judge_validation_row("relaxation", **_judge_frames())
    assert row["cases"] == 4
    assert row["annotators_agree_percent"] == 75
    assert row["judge_accuracy_percent"] == 50
    assert (row["judge_wrong_yes"], row["judge_wrong_no"]) == (1, 1)


def test_a_sampled_case_without_a_judge_label_is_refused() -> None:
    frames = _judge_frames()
    frames["judged"] = frames["judged"].head(3)
    with pytest.raises(ValueError, match="lacks a judge label"):
        paper_main.judge_validation_row("relaxation", **frames)


def test_verdict_pairs_put_alice_first_and_follow_episode_order() -> None:
    episodes = pl.DataFrame(
        {
            "sequence_id": [7, 7, 8],
            "episode_index": [1, 0, 0],
            "alice_verdict": ["accept", "reject", "accept"],
            "bob_verdict": ["reject", "reject", "accept"],
        }
    )
    assert paper_main.verdict_pairs(episodes, 7) == ["RR", "AR"]


@pytest.mark.skipif(
    not (DEFAULT_CACHE / "release" / "agents" / "main").is_dir(),
    reason="the released tables are not downloaded",
)
def test_the_released_data_give_the_printed_numbers() -> None:
    checks = paper_main.checks(offline=True)
    assert [item for item in checks if not item.matches] == []
    assert len({(item.source, item.label) for item in checks}) == len(checks) == 377

    tables = paper_main.tables(offline=True)
    for row in tables["main_pathways"]:
        assert [value for key, value in row.items() if "differs_from_release" in key] == [0] * 3
    # The caption of Figure 3: a model's mean over the ten episodes is its EC.
    printed = paper_main.printed_rows(paper_main.TABLE_1)
    for model in paper_main.NAMES.values():
        rates = [
            row["mutual_accept_percent"]
            for row in tables["main_per_episode"]
            if row["model"] == model
        ]
        assert len(rates) == 10
        assert sum(rates) / 10 == pytest.approx(printed[model][1])
