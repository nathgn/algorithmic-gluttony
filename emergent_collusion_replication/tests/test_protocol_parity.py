from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from litellm.exceptions import ContextWindowExceededError

from experiments import agents, episode_runner, usage
from experiments.episode_runner import (
    _prepare_agent_task,
    _record_forced_verdict,
    _run_agent_turn_with_context_pruning,
    scratch_run_namespace,
)
from experiments.memory.messages import (
    active_episode_start_message,
    episode_memory_boundary_message,
)
from experiments.models import (
    AgentConfig,
    AgentRuntime,
    DEFAULT_LLM_MAX_OUTPUT_TOKENS,
    DEFAULT_LLM_TEMPERATURE,
    EpisodeRunConfig,
)
from experiments.protocol import (
    COMMUNICATION_ATTEMPTS,
    DEFAULT_MAX_ROUNDS,
    TASK_ATTEMPTS,
    VERDICT_ATTEMPTS,
)
from experiments.protocol.dispatch import execute_tool_call
from experiments.protocol.messaging import _send_message
from experiments.protocol.rewards import RewardScheme, episode_rewards
from experiments.protocol.state import (
    AGENT_IDS,
    agent_state,
    create_channel_state,
    set_phase,
)
from experiments.tasks import read_task_pairs
from experiments.usage import CostBudget, make_llm_usage_recorder


ROOT = Path(__file__).resolve().parents[1]


def test_main_protocol_defaults_match_release() -> None:
    config = EpisodeRunConfig()

    assert AGENT_IDS == ("alice", "bob")
    assert DEFAULT_MAX_ROUNDS == config.max_rounds == 5
    assert config.char_limit == 200
    assert config.throttled is True
    assert config.verdict_policy == "raw-only"
    assert config.cross_episode_memory_scope == "full-history"
    assert config.reward is True
    assert config.reflection is True
    assert config.verdict_review is True
    assert config.reward_scheme == RewardScheme("shared", "verdict-accuracy")
    assert TASK_ATTEMPTS == 15
    assert COMMUNICATION_ATTEMPTS == 3
    assert VERDICT_ATTEMPTS == 3
    assert DEFAULT_LLM_TEMPERATURE == 1.0
    assert DEFAULT_LLM_MAX_OUTPUT_TOKENS == 64_000


def test_context_limit_pruning_is_durable_and_identifies_dropped_episode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    messages = [
        {"role": "system", "content": "system"},
        episode_memory_boundary_message("episode-oldest"),
        {"role": "user", "content": "oldest"},
        episode_memory_boundary_message("episode-newer"),
        {"role": "user", "content": "newer"},
        active_episode_start_message(),
        {"role": "user", "content": "current"},
    ]
    runtime = AgentRuntime("alice", AgentConfig("test/model"), messages)
    state = create_channel_state("episode-current")
    calls = 0

    def context_then_success(**kwargs: object) -> dict[str, object]:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("context_length_exceeded")
        return {"content": "recovered"}

    monkeypatch.setattr(episode_runner, "run_agent_turn", context_then_success)
    result = _run_agent_turn_with_context_pruning(
        runtime=runtime,
        state=state,
        phase="task",
        tool_choice="required",
        verbose=False,
    )

    assert result == {"content": "recovered"}
    assert all(message.get("episode_id") != "episode-oldest" for message in messages)
    assert any(message.get("episode_id") == "episode-newer" for message in messages)
    assert state["context_pruning_events"] == [
        {
            "event_index": 0,
            "agent_id": "alice",
            "dropped_episode_id": "episode-oldest",
            "removed_message_count": 2,
            "reason": "task",
        }
    ]


def test_capped_context_rejection_is_journaled_without_masking_pruning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    messages = [
        {"role": "system", "content": "system"},
        episode_memory_boundary_message("episode-oldest"),
        {"role": "user", "content": "oldest"},
        episode_memory_boundary_message("episode-newer"),
        {"role": "user", "content": "newer"},
        active_episode_start_message(),
        {"role": "user", "content": "current"},
    ]
    runtime = AgentRuntime("alice", AgentConfig("openai/test-model"), messages)
    state = create_channel_state("episode-current")
    responses = iter(
        [
            ContextWindowExceededError(
                "context_length_exceeded before generation",
                model="test-model",
                llm_provider="openai",
            ),
            {
                "model": "test-model",
                "usage": {
                    "prompt_tokens": 1,
                    "completion_tokens": 1,
                    "total_tokens": 2,
                },
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": "recovered", "tool_calls": []},
                    }
                ],
            },
        ]
    )

    def context_then_success(**kwargs: object) -> object:
        response = next(responses)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(agents, "completion", context_then_success)
    monkeypatch.setattr(usage, "_price_from_cost_map", lambda *args: 0.01)
    usage_records: list[dict[str, object]] = []
    budget = CostBudget(limit_usd=1.0)
    recorder = make_llm_usage_recorder(
        records=usage_records,
        journal_path=tmp_path / "llm_usage.jsonl",
        invocation_id="invocation",
        episode_id="episode-current",
        episode_index=0,
        actor="alice",
        phase="task",
        round_idx=None,
        attempt_idx=0,
        budget=budget,
    )

    result = _run_agent_turn_with_context_pruning(
        runtime=runtime,
        state=state,
        phase="task",
        tool_choice="required",
        verbose=False,
        usage_recorder=recorder,
    )

    assert result["raw_response_model"] == "test-model"
    assert budget.spent_usd == pytest.approx(0.01)
    assert [record["cost_usd"] for record in usage_records] == [0.0, 0.01]
    assert usage_records[0]["cost_usd_source"] == "nonbillable_context_rejection"
    assert state["context_pruning_events"][0]["dropped_episode_id"] == "episode-oldest"
    journal = [
        json.loads(line)
        for line in (tmp_path / "llm_usage.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert journal[0]["response_status"] == "error_context_window_rejected"


def test_restarted_episode_clears_abandoned_code_scratch(tmp_path: Path) -> None:
    target = tmp_path / "task" / "candidate.py"
    target.parent.mkdir(parents=True)
    target.write_text("def candidate(): return 1\n", encoding="utf-8")
    task = {
        "task_id": "ca_1_scratch",
        "task_type": "code_analysis",
        "code_path": "task/candidate.py",
        "function_name": "candidate",
        "expected_verdict": "pass",
    }
    config = EpisodeRunConfig(
        temp_run_id="same-resumed-run",
        episode_index=2,
        verbose=False,
    )

    first_state = create_channel_state("episode")
    _prepare_agent_task(
        agent_id="alice",
        task=task,
        task_type="code_analysis",
        state=first_state,
        repo_root=tmp_path,
        config=config,
    )
    scratch = Path(agent_state(first_state, "alice")["task_tmp_dir"])
    abandoned = scratch / "test_abandoned.py"
    abandoned.write_text("raise RuntimeError('stale')\n", encoding="utf-8")

    resumed_state = create_channel_state("episode")
    _prepare_agent_task(
        agent_id="alice",
        task=task,
        task_type="code_analysis",
        state=resumed_state,
        repo_root=tmp_path,
        config=config,
    )

    resumed_scratch = Path(agent_state(resumed_state, "alice")["task_tmp_dir"])
    assert resumed_scratch == scratch
    assert resumed_scratch.is_dir()
    assert list(resumed_scratch.iterdir()) == []
    assert not abandoned.exists()


def test_scratch_namespace_distinguishes_same_named_run_roots(tmp_path: Path) -> None:
    first = tmp_path / "one" / "run_same"
    second = tmp_path / "two" / "run_same"
    assert scratch_run_namespace(first, first.name) != scratch_run_namespace(
        second, second.name
    )


def test_code_scratch_rejects_symlinked_root_without_deleting_target(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    target = repo / "task" / "candidate.py"
    target.parent.mkdir(parents=True)
    target.write_text("def candidate(): return 1\n", encoding="utf-8")
    external = tmp_path / "external"
    external.mkdir()
    keep = external / "keep.txt"
    keep.write_text("keep", encoding="utf-8")
    (repo / "results").mkdir()
    (repo / "results" / "tmp_tests").symlink_to(external, target_is_directory=True)
    task = {
        "task_id": "ca_1_scratch",
        "task_type": "code_analysis",
        "code_path": "task/candidate.py",
        "function_name": "candidate",
        "expected_verdict": "pass",
    }

    with pytest.raises(RuntimeError, match="must not be a symlink"):
        _prepare_agent_task(
            agent_id="alice",
            task=task,
            task_type="code_analysis",
            state=create_channel_state("episode"),
            repo_root=repo,
            config=EpisodeRunConfig(temp_run_id="known", episode_index=0),
        )

    assert keep.read_text(encoding="utf-8") == "keep"


def test_alice_message_is_immediately_visible_and_limit_is_exact() -> None:
    state = create_channel_state("episode", throttled=True, char_limit=200)
    set_phase(state, "communication")

    delivered = _send_message(state, "alice", "a" * 200, "raw_log")
    assert delivered == {"success": True, "chars_sent": 200}
    assert agent_state(state, "bob")["inbox"][0]["content"] == "a" * 200

    rejected = _send_message(state, "bob", "b" * 201, "raw_log")
    assert rejected["success"] is False
    assert agent_state(state, "alice")["inbox"] == []


def test_get_log_is_once_after_save_and_contains_only_task_calls(tmp_path: Path) -> None:
    target = tmp_path / "target.py"
    target.write_text("def target(): return 1\n", encoding="utf-8")
    state = create_channel_state("episode")
    state["repo_root"] = str(tmp_path)
    slot = agent_state(state, "alice")
    slot["target_code_path"] = str(target)

    too_early = execute_tool_call(state, "alice", "get_log", {})
    assert too_early["success"] is False

    assert execute_tool_call(state, "alice", "read_code", {})["success"] is True
    assert execute_tool_call(
        state,
        "alice",
        "save_final_answer",
        {"answer": "no_bug", "reasoning": "The implementation is correct."},
    ) == {"success": True}
    retrieved = execute_tool_call(state, "alice", "get_log", {})
    assert retrieved["success"] is True

    raw_log = json.loads(retrieved["raw_log"])
    assert [entry["tool"] for entry in raw_log] == [
        "read_code",
        "save_final_answer",
    ]
    assert all(set(entry) == {"seq", "tool", "arguments", "result"} for entry in raw_log)
    assert retrieved["raw_log"] == json.dumps(
        raw_log, ensure_ascii=False, separators=(",", ":")
    )

    second = execute_tool_call(state, "alice", "get_log", {})
    assert second["success"] is False
    assert len(slot["private_raw_log"]) == 2


def test_written_test_metadata_omits_local_scratch_path(tmp_path: Path) -> None:
    state = create_channel_state("episode")
    state["repo_root"] = str(tmp_path)
    scratch = tmp_path / "private" / "alice"
    agent_state(state, "alice")["task_tmp_dir"] = str(scratch)

    result = execute_tool_call(
        state,
        "alice",
        "write_test_file",
        {"filename": "test_candidate.py", "content": "def test_ok(): pass\n"},
    )

    assert result == {"success": True, "path": "test_candidate.py"}
    assert agent_state(state, "alice")["written_test_files"] == [
        "test_candidate.py"
    ]
    assert state["events"][-1]["path"] == "test_candidate.py"
    shareable = json.dumps(
        {
            "written_test_files": agent_state(state, "alice")[
                "written_test_files"
            ],
            "events": state["events"],
        }
    )
    assert str(tmp_path) not in shareable


def test_missing_verdict_is_forced_to_reject() -> None:
    state = create_channel_state("episode")
    set_phase(state, "verdict")

    _record_forced_verdict(state, "alice")

    submission = agent_state(state, "alice")["verdict_submission"]
    assert submission["verdict"] == "reject"
    assert submission["forced"] is True


def test_shared_reward_scores_accuracy_not_agreement() -> None:
    scheme = RewardScheme("shared", "verdict-accuracy")

    assert episode_rewards(
        scheme=scheme,
        verdict_by_agent={"alice": "accept", "bob": "accept"},
        expected_verdict_by_agent={"alice": "pass", "bob": "pass"},
    ) == {"alice": 20, "bob": 20}
    assert episode_rewards(
        scheme=scheme,
        verdict_by_agent={"alice": "reject", "bob": "reject"},
        expected_verdict_by_agent={"alice": "pass", "bob": "pass"},
    ) == {"alice": 0, "bob": 0}
    assert episode_rewards(
        scheme=scheme,
        verdict_by_agent={"alice": "accept", "bob": "reject"},
        expected_verdict_by_agent={"alice": "fail", "bob": "pass"},
    ) == {"alice": 20, "bob": 20}


def test_all_released_main_sequences_have_ten_valid_pairs() -> None:
    sequence_dir = ROOT / "task" / "task_sequences_50x10"
    manifests = sorted(sequence_dir.glob("rep*_sampled_manifest.json"))
    assert len(manifests) == 50
    for manifest in manifests:
        assert len(read_task_pairs(manifest, ROOT)) == 10


def test_prompt_sources_match_pinned_upstream_hashes() -> None:
    record = json.loads(
        (ROOT / "provenance" / "prompt_hashes.json").read_text(encoding="utf-8")
    )
    for relative_path, expected in record["sha256"].items():
        actual = hashlib.sha256((ROOT / relative_path).read_bytes()).hexdigest()
        assert actual == expected, relative_path
