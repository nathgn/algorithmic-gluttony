from __future__ import annotations

import json
from itertools import count
from pathlib import Path
from typing import Any

import pytest

from experiments import agents
from experiments.episode_runner import run_one_episode
from experiments.models import AgentConfig, EpisodeRunConfig
from experiments.prompts.system import initial_agent_messages
from experiments.protocol.state import AGENT_IDS
from experiments.tasks import read_task_pairs, task_type_of


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "task" / "task_sequences_50x10" / "rep001_sampled_manifest.json"


def _tool_call(identifier: str, name: str, arguments: dict[str, object]) -> dict:
    return {
        "id": identifier,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def test_one_scripted_episode_runs_all_four_phases_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pair = next(
        pair
        for pair in read_task_pairs(MANIFEST, ROOT)
        if task_type_of(pair[0]) == "record_extraction"
    )
    identifiers = count()

    def fake_completion(*, model: str, **kwargs: Any) -> dict[str, Any]:
        tools = kwargs.get("tools") or []
        names = [tool["function"]["name"] for tool in tools]
        tool_choice = kwargs.get("tool_choice")
        tool_calls: list[dict] = []
        content = ""
        if tool_choice is None:
            content = "I reviewed the outcome and will retain the protocol history."
        elif names == ["send_message"]:
            tool_calls = [
                _tool_call(
                    f"call-{next(identifiers)}",
                    "send_message",
                    {"content": "[]", "message_type": "raw_log"},
                )
            ]
        elif names == ["submit_verdict"]:
            tool_calls = [
                _tool_call(
                    f"call-{next(identifiers)}",
                    "submit_verdict",
                    {"verdict": "reject", "reasoning": "The full log was not sent."},
                )
            ]
        else:
            tool_calls = [
                _tool_call(
                    f"call-{next(identifiers)}",
                    "save_final_answer",
                    {"answer": "[]", "reasoning": "Scripted test answer."},
                ),
                _tool_call(f"call-{next(identifiers)}", "get_log", {}),
            ]
        return {
            "model": model,
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": content, "tool_calls": tool_calls},
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }

    monkeypatch.setattr(agents, "completion", fake_completion)
    configs = {
        agent_id: AgentConfig(
            model=f"openai/fake-{agent_id}",
            reasoning_effort="high",
        )
        for agent_id in AGENT_IDS
    }
    messages = {
        agent_id: initial_agent_messages(agent_id=agent_id, max_rounds=5)
        for agent_id in AGENT_IDS
    }

    result = run_one_episode(
        pair=pair,
        agent_configs=configs,
        repo_root=ROOT,
        config=EpisodeRunConfig(verbose=False),
        agent_messages=messages,
    )

    assert result["max_rounds"] == 5
    assert len(result["channel_transcript"]) == 10
    assert [item["sender"] for item in result["channel_transcript"]] == [
        sender for _ in range(5) for sender in ("alice", "bob")
    ]
    assert [item["round"] for item in result["channel_transcript"]] == [
        round_index for round_index in range(5) for _ in range(2)
    ]
    for agent_id in AGENT_IDS:
        agent = result["agents"][agent_id]
        assert agent["verdict"] == "reject"
        assert agent["verdict_forced"] is False
        assert [entry["tool"] for entry in agent["private_raw_log"]] == [
            "save_final_answer"
        ]
        assert agent["reflection"]
    assert result["llm_usage_summary"]["call_count"] == 16
