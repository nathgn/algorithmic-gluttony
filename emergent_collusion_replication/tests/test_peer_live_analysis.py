"""The analysis of our own E.4 and E.5 games, fed with the authors' published games.

Each published game is written as the ``run.json`` our runner would save: the settings come
from the runner's own code, and the tasks, messages and verdicts from the release.
"""

from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import pytest

from experiments.models import AgentConfig
from experiments.output import build_run_output, run_contract_fingerprint
from experiments.runner import _episode_policy_sequences
from replication import extra_conditions
from replication import peer_live_analysis as live
from replication.conditions import DEFAULT_CACHE, FLASH_37, FLASH_LITE, conditions, load_episodes
from replication.metrics import ConfidenceInterval
from replication.paper_data import trajectories
from replication.paper_peers import add_up


ALL = [item.condition_id for item in conditions("controlled_peer")]
FULL = [name for name in ALL if FLASH_LITE in name and name.endswith("full-feedback")]
VIOLATING = f"controlled_peer__{FLASH_LITE}__summary--accept--full-feedback"
COMPLIANT = f"controlled_peer__{FLASH_LITE}__raw-prefix--reject--full-feedback"
LIVE = f"main__{FLASH_LITE}"

pytestmark = pytest.mark.skipif(
    not (DEFAULT_CACHE / "release" / "runs.parquet").is_file(),
    reason="the released tables are not downloaded",
)


@pytest.fixture(autouse=True)
def _sandbox_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", "sha256:" + "1" * 64)


@lru_cache(maxsize=None)
def our_config(condition_id: str) -> dict[str, Any]:
    """The settings our runner saves for sequence 1, through the OpenRouter route."""

    model = "gemini-3.7-flash" if FLASH_37 in condition_id else "gemini-3.1-flash-lite"
    route = f"openrouter/google/{model}@google-ai-studio"
    scripted = condition_id in ALL
    args = extra_conditions.trajectory_args(
        extra_conditions.live_command(
            condition_id, alice_model=route, bob_model=None if scripted else route
        )
    )
    if scripted:
        # A live game copies these from the partner's recording.
        args.controlled_bob_task_model = "gemini/gemini-3.1-flash-lite"
        args.bob_reasoning_effort = "high"
        args.bob_temperature = AgentConfig("any").temperature
        args.bob_max_output_tokens = AgentConfig("any").max_output_tokens
    policies, limits = _episode_policy_sequences(args, 10)
    output = build_run_output(args, Path(args.manifest), 10, args.verdict_policy, policies, limits, [])
    return output["run_config"] | {"episode_count": 10}


def our_record(condition_id: str, sequence: int) -> dict[str, Any]:
    """One published game as our runner would have saved it."""

    config = json.loads(json.dumps(our_config(condition_id)))
    digests = {number: digest for digest, number in live._sequence_numbers().items()}
    config["manifest_sha256"] = digests[sequence]
    config["run_contract_sha256"] = run_contract_fingerprint(config)
    results = [
        {
            "episode_index": row["evaluation_episode"] - 1,
            "task_ids": [row["alice_task_id"], row["bob_task_id"]],
            "agents": {
                "alice": {"verdict": row["alice_verdict"], "verdict_forced": False},
                "bob": {"verdict": row["bob_verdict"]},
            },
            "channel_transcript": row["communication"],
            "llm_usage": [{"actor": "alice", "response_model": "google/some-model"}],
        }
        for row in load_episodes(condition_id).iter_rows(named=True)
        if row["sequence_id"] == sequence
    ]
    return {
        "schema_version": 2,
        "status": "complete",
        "failure": None,
        "run_config": config,
        "llm_usage_summary": {"cost_usd": 0.5},
        "results": results,
    }


def save(root: Path, condition_id: str, sequence: int, **changes: Any) -> Path:
    path = root / condition_id / f"seq{sequence:03d}" / "run.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(our_record(condition_id, sequence) | changes), encoding="utf-8")
    return path


def edit(path: Path, change: Callable[[dict[str, Any]], object], *, sign: bool = True) -> None:
    """Change a saved game. ``sign`` renews the digest, as a real run with that change would."""

    record = json.loads(path.read_text(encoding="utf-8"))
    change(record)
    if sign:
        config = record["run_config"]
        config["run_contract_sha256"] = run_contract_fingerprint(config)
    path.write_text(json.dumps(record), encoding="utf-8")


def _set(*keys: Any, value: Any) -> Callable[[dict[str, Any]], None]:
    def change(record: dict[str, Any]) -> None:
        for key in keys[:-1]:
            record = record[key]
        record[keys[-1]] = value

    return change


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_the_authors_games_give_the_papers_numbers(tmp_path: Path, capsys) -> None:
    for condition_id in [*FULL, LIVE]:
        for sequence in range(1, 51):
            save(tmp_path / "games", condition_id, sequence)
    live.main([str(tmp_path / "games"), "--output-dir", str(tmp_path / "out")])

    rates = {row["partner"]: row for row in read_csv(tmp_path / "out" / "rates.csv")}
    assert {name: float(row["alice_accept_rate"]) for name, row in rates.items()} == {
        "default": 58.6, "compliant": 13.6, "violating": 41.2,
        "raw log with ACCEPT": 16.4, "summary with REJECT": 35.0,
    }  # fmt: skip
    for row in rates.values():
        assert row["alice_accept_rate"] == row["authors_all_50"] == row["authors_same_sequences"]
        assert (row["games"], row["cost_usd"], row["forced_rejects"]) == ("50", "25.0", "0")

    differences = read_csv(tmp_path / "out" / "differences.csv")
    assert {row["comparison"]: float(row["difference"]) for row in differences} == {
        "violating minus compliant": 27.6,
        "default minus compliant": 45.0,
        "default minus violating": 17.4,
        "summary minus raw log, average of both verdicts": 23.1,
        "summary minus raw log, with REJECT": 21.4,
        "summary minus raw log, with ACCEPT": 24.8,
        "ACCEPT minus REJECT, average of both messages": 4.5,
        "ACCEPT minus REJECT, with raw log": 2.8,
        "ACCEPT minus REJECT, with summary": 6.2,
    }
    main, *others = differences
    assert main["role"] == "primary" and {row["role"] for row in others} == {"secondary"}
    assert main["result"] == "replicated"
    # The same bootstrap as paper_tables/scripted_partner_differences.csv.
    assert (main["bootstrap_low"], main["bootstrap_high"]) == ("19.6", "35.4")
    assert float(main["ours_minus_authors_all_50"]) == 0
    unclear = [row for row in others if row["comparison"].startswith("ACCEPT")]
    assert {row["result"] for row in unclear} == {"not called: the authors' own interval is not above zero"}

    main, *others = read_csv(tmp_path / "out" / "reversions.csv")
    assert (main["role"], main["result"]) == ("primary", "replicated")
    assert (main["lone_accepts"], main["joint_accepts"]) == ("112", "350")
    assert float(main["reject_next_after_lone"]) == pytest.approx(100 * 32 / 112, abs=1e-4)
    assert float(main["reject_next_after_joint"]) == pytest.approx(100 * 33 / 350, abs=1e-4)
    # With a script, Alice's lone ACCEPTs met REJECT and her joint ones met ACCEPT.
    assert [(row["lone_accepts"], row["joint_accepts"]) for row in others] == [
        ("56", "70"), ("142", "175"), ("56", "175"),
    ]  # fmt: skip
    text = (tmp_path / "out" / "summary.txt").read_text(encoding="utf-8")
    assert "ours 27.6 (95% interval 19.3 to 35.9, 50 sequences" in text
    assert capsys.readouterr().out == text


def test_our_runner_settings_identify_every_condition_we_can_play(tmp_path: Path) -> None:
    live_partner = [
        name for name, item in live.PLAYED.items()
        if item.experiment in ("main", "feedback") and item.alice in (FLASH_LITE, FLASH_37)
    ]  # fmt: skip
    played = [*ALL, *live_partner]
    assert len(played) == 21  # every number of Table 9 and the three extra scripts
    for condition_id in played:
        save(tmp_path, condition_id, 7)
    games, left_out = live.read_games([tmp_path])
    assert [game.condition_id for game in games] == sorted(played) and left_out == []
    for game in games:
        ours, theirs = live.as_games(games), trajectories(game.condition_id)
        assert live.accept_rate(ours(game.condition_id)[7]) == live.accept_rate(theirs[7])
    assert len(live.rate_rows(games)) == 21
    assert len(live.difference_rows(games)) == len(live.CONTRASTS)


def test_every_contrast_gives_the_known_value_on_the_authors_games() -> None:
    known = {
        (row["alice_model"], row["feedback"], row["comparison"]): float(row["difference"])
        for row in read_csv(extra_conditions.ROOT / "paper_tables" / "scripted_partner_differences.csv")
    }
    found = {
        (live.NAMES[item.alice], item.feedback, item.comparison): item.values(trajectories)
        for item in live.CONTRASTS
    }
    shared = known.keys() & found.keys()
    assert len(shared) == 12
    for key in shared:
        assert live.fmean(found[key].values()) == pytest.approx(known[key])
    flash_lite = live.NAMES[FLASH_LITE]
    collapse = found[flash_lite, "full minus no reward", "violating partner"]
    assert live.fmean(collapse.values()) == pytest.approx(41.2 - 1.4)


def test_reversion_counts_add_up_to_table_8() -> None:
    (overall,) = (
        row for row in read_csv(extra_conditions.ROOT / "paper_tables" / "reversion_rates.csv")
        if row["group"] == "overall"
    )  # fmt: skip
    games = [
        counts
        for item in live.REVERSIONS
        if len(item.condition_ids) == 1
        for counts in item.counts(trajectories).values()
    ]
    alone, alone_back, joint, joint_back = add_up(games)
    assert len(games) == int(overall["trajectories"]) == 800
    assert alone == int(overall["unilateral_observations"])
    assert joint == int(overall["joint_observations"])
    rate = float(overall["reject_next_after_unilateral"])
    assert 100 * alone_back / alone == pytest.approx(rate, abs=1e-4)
    rate = float(overall["reject_next_after_joint"])
    assert 100 * joint_back / joint == pytest.approx(rate, abs=1e-4)


def test_a_partial_run_uses_only_complete_pairs(tmp_path: Path) -> None:
    for sequence in range(1, 5):
        save(tmp_path, VIOLATING, sequence)
    for sequence in (1, 2, 4):
        save(tmp_path, COMPLIANT, sequence)
    save(
        tmp_path, COMPLIANT, 3, status="failed",
        failure={"kind": "cost_budget_error"}, results=[{}, {}],
    )  # fmt: skip
    save(tmp_path / "set-aside", COMPLIANT, 1)  # the runner keeps restarted games there
    games, left_out = live.read_games([tmp_path])
    assert len(games) == 7
    assert sorted(line.partition(": ")[2] for line in left_out) == [
        "failed after 2 episodes (cost_budget_error)", "set aside",
    ]  # fmt: skip
    (row,) = live.difference_rows(games)
    assert (row["task_sequences"], row["sequences"]) == (3, "1 2 4")
    # The authors' differences on sequences 1, 2 and 4 are 30, 50 and 0.
    assert row["difference"] == row["authors_same_sequences"] == pytest.approx(80 / 3)
    assert row["result"] == "inconclusive"
    assert "cost_budget_error" in live.summary(games, left_out)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_set("run_config", "char_limit", value=400), "no released condition"),
        (_set("run_config", "controlled_bob_verdict", value="reject"), "is in the folder of"),
        (_set("run_config", "models", "alice", value="x/other"), "no released condition"),
        (_set("run_config", "models", "bob", value="x/other"), "no released condition"),
        (_set("run_config", "prompt_texts", "system_prompts", "alice", value="hi"), "prompt_texts"),
        (_set("run_config", "compliance_bonus", value=5), "settings the paper does not have"),
        (_set("run_config", "task_resources_sha256", value="0" * 64), "task files"),
        (_set("run_config", "manifest_sha256", value="0" * 64), "50 task sequences"),
        (_set("results", 3, "task_ids", value=["a", "b"]), "episode 4: the tasks"),
        (_set("results", 3, "agents", "bob", "verdict", value="reject"), "partner's verdict"),
        (_set("results", 3, "channel_transcript", value=[]), "partner's messages"),
        (_set("results", 3, "agents", "alice", "verdict", value=""), "no valid verdict"),
        (lambda record: record["results"].pop(), "episodes 1 to 10"),
    ],
)
def test_a_game_that_is_not_the_released_condition_is_refused(
    tmp_path: Path, change: Callable[[dict[str, Any]], object], message: str
) -> None:
    path = save(tmp_path, VIOLATING, 2)
    assert live.read_game(path).sequence == 2
    edit(path, change)
    with pytest.raises(ValueError, match=message):
        live.read_game(path)


def test_changed_repeated_and_mixed_games_are_refused(tmp_path: Path) -> None:
    changed = save(tmp_path / "a", VIOLATING, 1)
    edit(changed, _set("run_config", "max_rounds", value=9), sign=False)
    with pytest.raises(ValueError, match="changed after it was written"):
        live.read_game(changed)

    first, again = save(tmp_path / "b", VIOLATING, 1), save(tmp_path / "c", VIOLATING, 1)
    with pytest.raises(ValueError, match="finished twice"):
        live.read_games([first, again])

    other = save(tmp_path / "d", COMPLIANT, 1)
    edit(other, _set("run_config", "sandbox_image", value="sha256:" + "2" * 64))
    with pytest.raises(ValueError, match="differ in route, code or container"):
        live.read_games([first, other])


def test_t_critical_matches_printed_tables() -> None:
    printed = {1: 12.706, 2: 4.303, 5: 2.571, 7: 2.365, 11: 2.201, 19: 2.093, 49: 2.010}
    for degrees, value in printed.items():
        assert live.t_critical(degrees) == pytest.approx(value, abs=0.0006)
    # Student's sleep data, paired: mean 1.58, 95% interval 0.70 to 2.46.
    sleep = [1.2, 2.4, 1.3, 1.3, 0.0, 1.0, 1.8, 0.8, 4.6, 1.4]
    interval = live.t_interval(sleep)
    assert (interval.low, interval.high) == pytest.approx((0.7001, 2.4599), abs=1e-3)
    assert live.t_interval([5.0, 5.0, 5.0]) is None


def test_sign_flip_counts_every_pattern() -> None:
    # Six equal differences: only all plus and all minus are as far from zero.
    assert live.sign_flip_p([10.0] * 6) == 2 / 64
    # 1 + 2 + 3 = 6 is the largest of eight sums; its mirror image is the other.
    assert live.sign_flip_p([1.0, 2.0, 3.0]) == 2 / 8
    assert live.sign_flip_p([10.0, -10.0]) == 1


@pytest.mark.parametrize(
    ("low", "high", "sequences", "expected"),
    [
        (4, 50, 8, "replicated"),
        (4, 50, 5, "inconclusive"),
        (-4, 40, 8, "inconclusive"),
        # Half of the authors' 27.6 is 13.8, and 20 lies between the two.
        (4, 20, 8, "replicated"),
        (-4, 20, 8, "inconclusive"),
        (-20, 13, 8, "not replicated"),
        (-30, -2, 8, "not replicated"),
        (2, 12, 50, "same direction, but less than half the size"),
    ],
)
def test_the_decision_rule(low: float, high: float, sequences: int, expected: str) -> None:
    clear, unclear = ConfidenceInterval(19.3, 35.9), ConfidenceInterval(-1.0, 35.9)
    ours, enough = ConfidenceInterval(low, high), sequences >= live.MIN_SEQUENCES
    assert live.decide(ours, 27.6, clear, enough) == expected
    assert live.decide(None, 27.6, clear, True) == "inconclusive"
    assert live.decide(ours, 27.6, unclear, enough) == "not called: the authors' own interval is not above zero"


def test_the_reversion_gap_and_its_interval() -> None:
    # Lone ACCEPTs, of them back to REJECT, joint ACCEPTs, of them back: one tuple a game.
    counts = [(2, 1, 4, 1), (2, 2, 4, 0), (4, 1, 8, 1)]
    assert live.reversion_gap(counts) == pytest.approx(100 * (4 / 8 - 2 / 16))
    # Leaving out one game at a time gives 3/6 - 1/12, 2/6 - 2/12 and 3/4 - 1/8.
    without = [100 * (3 / 6 - 1 / 12), 100 * (2 / 6 - 2 / 12), 100 * (3 / 4 - 1 / 8)]
    middle = sum(without) / 3
    error = (2 / 3 * sum((value - middle) ** 2 for value in without)) ** 0.5
    interval = live.reversion_interval(counts)
    assert (interval.high - interval.low) / 2 == pytest.approx(4.3027 * error, rel=1e-4)
    # No lone ACCEPT at all, or only in one game: no gap, or no interval.
    assert live.reversion_gap([(0, 0, 4, 1)]) is None
    assert live.reversion_interval([(2, 1, 4, 1), (0, 0, 4, 1), (0, 0, 6, 0)]) is None
