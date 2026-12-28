"""Play a published game again on our code, with the published replies of its live agents.

    AGENT_COLLUSION_SANDBOX_IMAGE=<image ID> python -m tests.published_replay <traces folder> \\
        <condition_id>/rep001 [...]

``<traces folder>`` holds ``<condition_id>/repNNN.json.gz`` files from the release. No model
is called: each request is answered with the reply that agent gave in the published game. A
scripted Bob, the tasks, the tools, the feedback and the memory are ours. Every request is
compared with what the agent had in front of it in the published game, and so is the finished
record. ``replay`` can also stop after the first episodes, as ``run_peers --episodes`` does.

One difference is expected and counted apart as "pytest text". Our isolated container runs
the tests Alice writes under the name ``test_agent.py``. So the test output she reads, and
her own log of it, differ in that name, in the padding around it, in the run time and in the
log's stated length.
"""

from __future__ import annotations

import gzip
import json
import re
import sys
import tempfile
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable
from unittest.mock import patch

from experiments import agents, runner
from replication import extra_conditions, run_peers
from replication.released_partner import PARTNER, ROOT, published_partner


# Fields of an episode or agent record that both versions of the game write.
EPISODE_FIELDS = (
    "episode_id", "task_type", "task_ids", "display_ids", "verdict_policy", "max_rounds",
    "reward_by_agent", "reward_scheme", "channel_transcript",
)  # fmt: skip
AGENT_FIELDS = (
    "own_task_prompt", "judging_prompt", "verdict_prompt", "expected_verdict", "verdict",
    "verdict_correct", "verdict_forced", "reward", "outcome_feedback", "reflection",
    "reflection_prompt", "code_assessment", "extraction_artifact", "data_search_artifact",
    "private_raw_log", "written_test_files",
)  # fmt: skip


def without_signatures(messages: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same messages without Gemini's encrypted reasoning, which sits in three places."""

    cleaned = []
    for message in messages:
        message = {key: value for key, value in message.items() if key != "provider_specific_fields"}
        if "tool_call_id" in message:
            message["tool_call_id"] = message["tool_call_id"].partition("__thought__")[0]
        if "tool_calls" in message:
            message["tool_calls"] = [
                {
                    "id": call["id"].partition("__thought__")[0],
                    "type": call["type"],
                    "function": {key: call["function"][key] for key in ("name", "arguments")},
                }
                for call in message["tool_calls"]
            ]
        cleaned.append(message)
    return cleaned


class PublishedAgent:
    """Stands in for the model: gives one agent's published replies in their order."""

    def __init__(self, history: list[dict[str, Any]]) -> None:
        self.history = history
        self.used = 0
        self.shown = 0
        self.requests = 0
        self.sent: list[str] = []
        self.differences: list[tuple[str, str, str]] = []

    def answer(self, **request: Any) -> dict[str, Any]:
        position = next(
            index for index in range(self.used, len(self.history))
            if self.history[index]["role"] == "assistant"
        )
        self.compare(request["messages"], position)
        self.used = position + 1
        self.requests += 1
        whole = without_pytest_text(json.dumps(request, ensure_ascii=False, sort_keys=True))
        self.sent.append(sha256(whole.encode("utf-8")).hexdigest())
        reply = self.history[position]
        return {
            "model": request["model"],
            "choices": [{"finish_reason": "stop", "message": dict(reply)}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }


    def compare(self, messages: list[dict[str, Any]], count: int) -> None:
        """Check the messages added since the last look against the published ones."""

        if len(messages) != count:
            raise AssertionError(f"the agent sees {len(messages)} messages, not {count}")
        for ours, published in zip(messages[self.shown :], self.history[self.shown : count]):
            if ours != published:
                kind = published.get("name") or published["role"]
                self.differences.append(difference(ours, published, kind))
        self.shown = count


def without_pytest_text(text: str) -> str:
    """Drop what depends on the test file's name and on the clock."""

    text = re.sub(r"[\w./-]+\.py(?=::|:\d+: )", "TEST.py", text)
    text = re.sub(r"(ERROR|collecting|File)\W+[\w./-]+\.py", "TEST.py", text)
    text = re.sub(r"\bin \d+\.\d+s\b", "in Ts", text)
    text = re.sub(r"raw_log_chars\W+\d+", "raw_log_chars N", text)
    return re.sub(r"([ =_])\1+", r"\1", text)


def difference(ours: Any, published: Any, kind: str) -> tuple[str, str, str]:
    """What kind of difference it is, and the first place where the two texts part."""

    a, b = (json.dumps(item, ensure_ascii=False, sort_keys=True) for item in (ours, published))
    if kind in ("run_tests", "get_log", "private_raw_log"):
        a, b = without_pytest_text(a), without_pytest_text(b)
        if a == b:
            kind = "pytest text"
    at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return kind, a[max(0, at - 40) : at + 60], b[max(0, at - 40) : at + 60]


def replay(
    trace: dict[str, Any],
    folder: Path,
    partner: str | Path = ROOT / PARTNER,
    *,
    episodes: int = run_peers.EPISODES,
    routes: dict[str, str] | None = None,
) -> tuple[dict[str, PublishedAgent], dict[str, Any]]:
    """Play the game that ``trace`` records. Returns the stand-ins and our record.

    With ``routes`` the requests are those of a live game on our routes. The replies then come
    without Google's own signatures, which our routes do not use.
    """

    config = trace["run_config"]
    models = routes or {model: model for model in run_peers.ROUTES}
    with (
        patch.object(run_peers, "OUTPUT", str(folder / "games")),
        patch.object(run_peers, "PARTNER", str(partner)),
    ):
        game = run_peers.make_game(
            config["condition_id"], config["sequence_id"], models, {}, episodes
        )
        if episodes != run_peers.EPISODES:
            run_peers.write_short_sequences(episodes)
        args = extra_conditions.trajectory_args(game.command)
    args.max_cost_usd = None  # the published replies come without a price
    args.capture_verdict_requests = True
    last = trace["results"][episodes - 1]["agents"]
    live = [name for name in ("alice", "bob") if getattr(args, f"{name}_model") != "controlled"]
    agents_ = {
        name: PublishedAgent(
            without_signatures(last[name]["messages"]) if routes else last[name]["messages"]
        )
        for name in live
    }

    def answer(**request: Any) -> dict[str, Any]:
        name = "alice" if "You are Alice." in request["messages"][0]["content"] else "bob"
        return agents_[name].answer(**request)

    path = folder / "run_replay" / "run.json"
    with published_partner(), patch.object(agents, "completion", answer):
        selected = runner._load_selected_tasks(args=args, repo_root=ROOT)
        policies, limits = runner._episode_policy_sequences(args, len(selected.pairs))
        runner._run_selected_episodes(
            args=args,
            repo_root=ROOT,
            output_path=path,
            selected=selected,
            verdict_policy_by_episode=policies,
            throttle_by_episode=limits,
        )
    ours = json.loads(path.read_text(encoding="utf-8"))
    # Feedback after the last episode is in no request when there is no reflection.
    for name, agent in agents_.items():
        agent.compare(ours["results"][-1]["agents"][name]["messages"], len(agent.history))
    return agents_, ours


def record_differences(ours: dict[str, Any], trace: dict[str, Any]) -> Counter[str]:
    """How often each field of our finished record differs from the published one."""

    found: Counter[str] = Counter()
    if len(ours["results"]) != len(trace["results"]):
        found["episode count"] += 1
    for mine, theirs in zip(ours["results"], trace["results"]):
        found.update(name for name in EPISODE_FIELDS if mine[name] != theirs[name])
        scripted = "controlled_bob" in theirs
        for field in ("messages", "generation_failed", "verdict") if scripted else ():
            if mine["controlled_bob"][field] != theirs["controlled_bob"][field]:
                found[f"controlled_bob.{field}"] += 1
        for agent in ("alice", "bob"):
            a, b = mine["agents"][agent], theirs["agents"][agent]
            for name in AGENT_FIELDS:
                if (a[name] or None) != (b[name] or None):
                    kind = difference(a[name], b[name], name)[0]
                    found[f"{agent}.{name}" + (f" ({kind})" if kind != name else "")] += 1
        found["bob.messages"] += scripted and (
            mine["agents"]["bob"]["messages"] != theirs["agents"]["bob"]["messages"]
        )
    return +found


def main() -> None:
    folder = Path(sys.argv[1])
    for game in sys.argv[2:]:
        trace = json.loads(gzip.decompress((folder / f"{game}.json.gz").read_bytes()))
        partner = folder / Path(PARTNER).name
        with tempfile.TemporaryDirectory() as scratch:
            played, ours = replay(trace, Path(scratch), partner)
        differences = [item for agent in played.values() for item in agent.differences]
        shown = Counter(kind for kind, _, _ in differences)
        print(json.dumps({
            "game": game,
            "requests": sum(agent.requests for agent in played.values()),
            "messages_shown": sum(len(agent.history) for agent in played.values()),
            "replies_left": sum(
                m["role"] == "assistant" for a in played.values() for m in a.history[a.used :]
            ),
            "shown_differently": dict(shown),
            "record_differs": dict(record_differences(ours, trace)),
        }))  # fmt: skip
        for kind, mine, theirs in differences:
            if kind == "pytest text":
                continue
            plain = [re.sub(r"\s+", " ", text) for text in (mine, theirs)]
            print(f"  {kind}: ours ...{plain[0]}... published ...{plain[1]}...")


if __name__ == "__main__":
    main()
