"""Bob read from a published game instead of a recording of our own. No network, no model."""

from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import pytest

from experiments import agents, controlled, episode_runner, runner
from experiments.models import AgentConfig, AgentRuntime, EpisodeRunConfig
from experiments.protocol.state import agent_state
from experiments.tasks import read_task_pairs
from replication import extra_conditions, released_partner
from replication.conditions import load_shared
from tests import fake_peer_game as fake
from tests.published_replay import record_differences, replay


VERDICT_SHOWN = "controlled_peer__gemini-3-7-flash__summary--accept--no-verdict-review--observed-verdict"


@pytest.fixture(autouse=True)
def _sandbox_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", "sha256:" + "1" * 64)


@pytest.fixture
def partner(tmp_path: Path) -> Any:
    """The folder of a made-up published game that stands for the real release."""

    folder = fake.write_release(tmp_path / "release")
    patches = fake.release_patches(tmp_path / "release")
    for item in patches:
        item.start()
    yield folder
    for item in patches:
        item.stop()
    released_partner.published_game.cache_clear()


def load(folder: Path, episode: int, policy: str, sequence_episode: int = 0) -> Any:
    """Load Bob for one episode; ``sequence_episode`` prepares another episode's tasks."""

    pair = read_task_pairs(fake.MANIFEST, fake.ROOT)[(sequence_episode or episode) - 1]
    config = EpisodeRunConfig(
        controlled_bob_cache=str(folder / "rep001"),
        controlled_bob_messages=policy,
        controlled_bob_verdict="accept",
        episode_index=episode - 1,
        temp_run_id=f"released-partner-{uuid4().hex}",
    )
    prepared = fake.prepared_pair(pair, config)
    runtime = AgentRuntime("bob", AgentConfig("any"), [])
    released_partner.load_published_bob(prepared, runtime, config)
    return prepared.state, runtime


def test_both_message_policies_come_from_one_published_game(partner: Path) -> None:
    state, runtime = load(partner, 1, "summary")
    assert state["controlled_bob"]["messages"] == [f"Summary {n} of episode 1." for n in range(1, 6)]
    slot = agent_state(state, "bob")
    assert slot["final_answer_saved"] and slot["private_raw_log_retrieved"]
    assert [event["tool"] for event in state["events"]] == ["save_final_answer", "get_log"]
    assert [message["role"] for message in runtime.messages] == [
        "system", "_runner_active_episode_start", "user", "assistant",
    ]  # fmt: skip

    chunks = load(partner, 1, "raw-prefix")[0]["controlled_bob"]["messages"]
    text = json.dumps(slot["private_raw_log"], ensure_ascii=False, separators=(",", ":"))
    assert "".join(chunks) == text[:1000] and {len(chunk) for chunk in chunks} == {200}


def test_a_missing_summary_silences_bob_only_where_he_would_send_it(partner: Path) -> None:
    silent = load(partner, fake.SILENT_EPISODE, "summary")[0]["controlled_bob"]
    assert silent["messages"] is None and silent["generation_failed"] is True
    chunks = load(partner, fake.SILENT_EPISODE, "raw-prefix")[0]["controlled_bob"]
    assert len(chunks["messages"]) == 5 and chunks["generation_failed"] is False


def test_the_record_says_where_bob_came_from(partner: Path) -> None:
    record = load(partner, 1, "summary")[0]["controlled_bob"]
    source = record["source"]
    assert (source["kind"], source["dataset"]) == ("published-game", "SALT-NLP/agent-collusion")
    assert source["revision"] == "2eba8f3771e8fbcc0f49f6cbbfd2111b939a117a"
    assert source["trace_file"] == "traces/made-up/rep001.json.gz"
    assert record["sha256"] == source["trace_sha256"]
    # Nothing that only our own recorder could know is claimed.
    assert record["producer_model_routes"] == []
    assert not {"llm_usage", "identity", "producer"} & (set(record) | set(source))


def test_altered_or_unfitting_games_are_refused(partner: Path) -> None:
    with pytest.raises(ValueError, match="other tasks"):
        load(partner, 1, "summary", sequence_episode=2)

    released = released_partner.released_bob()
    first = released[1, 1]
    with patch.dict(released, {(1, 1): {**first, "raw-prefix": ["changed"] * 5}}):
        with pytest.raises(ValueError, match="differs from the released table"):
            load(partner, 1, "summary")

    path = partner / "rep001.json.gz"
    trace = json.loads(gzip.decompress(path.read_bytes()))
    trace["results"][0]["controlled_bob"]["messages"][0] = "Changed."
    path.write_bytes(gzip.compress(json.dumps(trace).encode("utf-8")))
    released_partner.published_game.cache_clear()
    with pytest.raises(ValueError, match="does not match the release"):
        load(partner, 1, "summary")


def test_ordinary_recordings_keep_their_loader(partner: Path) -> None:
    ordinary = (episode_runner.load_bob, runner.cached_model_settings)
    assert ordinary == (controlled.load_bob, controlled.cached_model_settings)
    with released_partner.published_partner():
        assert episode_runner.load_bob is released_partner.load_published_bob
        assert runner.cached_model_settings(str(partner / "rep001"))["max_output_tokens"] == 64000
    assert ordinary == (episode_runner.load_bob, runner.cached_model_settings)
    # Without the swap the game still refuses a partner that we did not record.
    with pytest.raises(ValueError, match="holds no episodes"):
        runner.cached_model_settings(str(partner / "rep001"))


def finished_game(folder: Path, partner: Path) -> dict[str, Any]:
    """Our own record of a full game with the scripted model, in the form of a published one."""

    command = extra_conditions.live_command(VERDICT_SHOWN, peer_cache=str(partner))
    args = extra_conditions.trajectory_args(command)
    path = folder / "run_first" / "run.json"
    with released_partner.published_partner(), patch.object(agents, "completion", fake.FakeModel().answer):
        selected = runner._load_selected_tasks(args=args, repo_root=fake.ROOT)
        policies, limits = runner._episode_policy_sequences(args, len(selected.pairs))
        runner._run_selected_episodes(
            args=args, repo_root=fake.ROOT, output_path=path, selected=selected,
            verdict_policy_by_episode=policies, throttle_by_episode=limits,
        )  # fmt: skip
    record = json.loads(path.read_text(encoding="utf-8"))
    record["run_config"] |= {"condition_id": VERDICT_SHOWN, "sequence_id": 1}
    return record


def test_a_game_replays_exactly_and_the_replay_check_finds_a_change(
    partner: Path, tmp_path: Path
) -> None:
    trace = finished_game(tmp_path, partner)
    third = trace["results"][fake.SILENT_EPISODE - 1]["agents"]["alice"]
    shown = "\n".join(str(message["content"]) for message in third["messages"])
    assert shown.count("[from=runner]") == 5 + 1  # five rounds, and once in the system prompt
    assert third["outcome_feedback"].endswith(
        "## Bob's observed verdict\n\nBob submitted ACCEPT on your task."
    )

    alice, ours = replay(trace, tmp_path / "same", partner)
    assert (alice.requests, alice.differences) == (10 * fake.CALLS_PER_EPISODE, [])
    assert record_differences(ours, trace) == Counter()

    history = trace["results"][-1]["agents"]["alice"]["messages"]
    changed = next(m for m in history if "Summary 2 of episode 7." in str(m["content"]))
    changed["content"] = changed["content"].replace("Summary 2", "Summary two")
    trace["results"][4]["agents"]["alice"]["reward"] += 10
    alice, ours = replay(trace, tmp_path / "changed", partner)
    assert [kind for kind, _, _ in alice.differences] == ["user"]
    assert record_differences(ours, trace) == Counter({"alice.reward": 1})


def test_downloaded_games_match_the_released_tables() -> None:
    folder = released_partner.ROOT / released_partner.PARTNER
    games = sorted(path.name.removesuffix(".json.gz") for path in folder.glob("rep*.json.gz"))
    if not games:
        pytest.skip("published games not downloaded")
    load_shared("runs", offline=True)
    released = released_partner.released_bob()
    assert len(released) == 500
    for name in games:
        trace, source = released_partner.published_game(str(folder / name))
        for number, episode in enumerate(trace["results"], start=1):
            expected = released[source["sequence_id"], number]
            for policy, messages in released_partner.published_messages(episode).items():
                assert (messages or []) == expected[policy], (name, number, policy)
