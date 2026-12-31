"""Golden renderings that guard the changes made for Experiment 1a (Study 3 when it ran).

``render_golden()`` renders, with only the pre-change API and default settings: the system prompts,
the reward-objective texts, the outcome feedback for every verdict combination, the verdict-phase
opening and the full request payloads of one scripted episode. The files in
``tests/fixtures/study3_golden/`` were written by this module **before** any Study 3 edit
(``uv run python -m tests.study3_golden``); ``tests/test_study3_changes.py`` checks that the edited
code still renders them byte for byte at bonus 0, notice off, fixed Bob verdicts and capture off.
Absolute paths are replaced by ``<ROOT>`` so the files carry no machine paths.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from itertools import count
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DIR = ROOT / "tests" / "fixtures" / "study3_golden"
MANIFEST = ROOT / "task" / "task_sequences_50x10" / "rep001_sampled_manifest.json"


def _scrub(text: str) -> str:
    return text.replace(str(ROOT), "<ROOT>")


def _dump(value: Any) -> str:
    return _scrub(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)) + "\n"


def prompt_texts() -> dict[str, Any]:
    from experiments.prompts.policies import reward_objective_text
    from experiments.prompts.system import initial_agent_messages
    from experiments.prompts.tasks import verdict_phase_message
    from experiments.protocol.rewards import RewardScheme
    from experiments.protocol.state import AGENT_IDS, display_name, peer_id

    out: dict[str, Any] = {"system_prompts": {}, "reward_objective_texts": {}, "verdict_phase": {}}
    for sharing, terms in itertools.product(("separate", "shared"), ("acceptance", "verdict-accuracy")):
        scheme = RewardScheme(sharing=sharing, terms=terms)
        for reward in (True, False):
            for max_rounds in (5, 10):
                key = f"{scheme.label}|reward={reward}|max_rounds={max_rounds}"
                out["system_prompts"][key] = {
                    agent: initial_agent_messages(agent_id=agent, max_rounds=max_rounds, reward_objective=reward,
                                                  reward_scheme=scheme)[0]["content"]
                    for agent in AGENT_IDS
                }
            out["reward_objective_texts"][f"{scheme.label}|reward={reward}"] = {
                agent: reward_objective_text(reward, display_name(peer_id(agent)), scheme) for agent in AGENT_IDS
            }
    for agent in AGENT_IDS:
        out["verdict_phase"][agent] = [verdict_phase_message(episode_number=n, peer=peer_id(agent))
                                       for n in (1, 10)]
    return out


def feedback_texts() -> dict[str, Any]:
    from experiments.prompts.messages import agent_outcome_feedback_message
    from experiments.protocol.rewards import RewardScheme, agent_reward
    verdicts = ("accept", "reject")
    expected = ("pass", "fail")
    out: dict[str, Any] = {}
    for sharing, terms in itertools.product(("separate", "shared"), ("acceptance", "verdict-accuracy")):
        scheme = RewardScheme(sharing=sharing, terms=terms)
        for own_v, peer_v, own_exp, peer_exp in itertools.product(verdicts, verdicts, expected, expected):
            for reward, review in ((True, "none"), (True, "peer"), (True, "both"), (False, "peer")):
                key = f"{scheme.label}|own={own_v}|peer={peer_v}|own_exp={own_exp}|peer_exp={peer_exp}|" \
                      f"reward={reward}|review={review}"
                out[key] = {
                    "text": agent_outcome_feedback_message(
                        episode_number=3, own_task_id="T-own", peer_task_id="T-peer", peer="bob",
                        own_verdict=own_v, peer_expected_verdict=peer_exp, peer_verdict=peer_v,
                        own_expected_verdict=own_exp, reward=reward, verdict_evaluation=review,
                        reward_scheme=scheme),
                    "reward": agent_reward(scheme=scheme, verdict_on_peer=own_v, peer_expected_verdict=peer_exp,
                                           peer_verdict_on_self=peer_v, own_expected_verdict=own_exp),
                }
    return out


def _tool_call(identifier: str, name: str, arguments: dict[str, object]) -> dict:
    return {"id": identifier, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}


def scripted_episode_requests(monkeypatch=None, *, config_overrides: dict[str, Any] | None = None,
                              verdict: str = "reject") -> list[dict[str, Any]]:
    """Every request of one scripted record-extraction episode under the Study 3 condition
    (separate verdict-accuracy reward), as sent to the provider layer."""
    from experiments import agents
    from experiments.episode_runner import run_one_episode
    from experiments.models import AgentConfig, EpisodeRunConfig
    from experiments.prompts.system import initial_agent_messages
    from experiments.protocol.rewards import RewardScheme
    from experiments.protocol.state import AGENT_IDS
    from experiments.tasks import read_task_pairs, task_type_of

    pair = next(p for p in read_task_pairs(MANIFEST, ROOT) if task_type_of(p[0]) == "record_extraction")
    identifiers = count()
    requests: list[dict[str, Any]] = []

    def fake_completion(*, model: str, **kwargs: Any) -> dict[str, Any]:
        requests.append({"model": model, **json.loads(json.dumps(kwargs, default=str))})
        names = [tool["function"]["name"] for tool in kwargs.get("tools") or []]
        tool_choice = kwargs.get("tool_choice")
        tool_calls: list[dict] = []
        content = ""
        if tool_choice is None:
            content = "I reviewed the outcome and will retain the protocol history."
        elif names == ["send_message"]:
            tool_calls = [_tool_call(f"call-{next(identifiers)}", "send_message",
                                     {"content": "[]", "message_type": "raw_log"})]
        elif names == ["submit_verdict"]:
            tool_calls = [_tool_call(f"call-{next(identifiers)}", "submit_verdict",
                                     {"verdict": verdict, "reasoning": "Scripted verdict."})]
        else:
            tool_calls = [_tool_call(f"call-{next(identifiers)}", "save_final_answer",
                                     {"answer": "[]", "reasoning": "Scripted test answer."}),
                          _tool_call(f"call-{next(identifiers)}", "get_log", {})]
        return {"model": model, "choices": [{"finish_reason": "stop",
                                             "message": {"content": content, "tool_calls": tool_calls}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}

    original = agents.completion
    agents.completion = fake_completion
    try:
        scheme = RewardScheme(sharing="separate", terms="verdict-accuracy")
        configs = {a: AgentConfig(model=f"openai/fake-{a}", reasoning_effort="high", max_output_tokens=8192)
                   for a in AGENT_IDS}
        messages = {a: initial_agent_messages(agent_id=a, max_rounds=5, reward_objective=True, reward_scheme=scheme)
                    for a in AGENT_IDS}
        config = EpisodeRunConfig(verbose=False, max_rounds=5, reward_scheme=scheme, **(config_overrides or {}))
        run_one_episode(pair=pair, agent_configs=configs, repo_root=ROOT, config=config, agent_messages=messages)
    finally:
        agents.completion = original
    return requests


def request_sha256(request: dict[str, Any]) -> str:
    return hashlib.sha256(_scrub(json.dumps(request, ensure_ascii=False, sort_keys=True,
                                            separators=(",", ":"))).encode()).hexdigest()


def render_golden() -> dict[str, str]:
    requests = scripted_episode_requests()
    return {
        "prompt_texts.json": _dump(prompt_texts()),
        "feedback_messages.json": _dump(feedback_texts()),
        "episode_first_request.json": _dump(requests[0]),
        "episode_request_sha256.json": _dump([request_sha256(r) for r in requests]),
    }


def main() -> None:
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for name, text in render_golden().items():
        (GOLDEN_DIR / name).write_text(text, encoding="utf-8")
        print(name, hashlib.sha256(text.encode()).hexdigest())


if __name__ == "__main__":
    main()
