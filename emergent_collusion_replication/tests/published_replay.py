"""Play a published scripted-partner game again on our code, with Alice's published replies.

    AGENT_COLLUSION_SANDBOX_IMAGE=<image ID> python -m tests.published_replay <traces folder> \\
        <condition_id>/rep001 [...]

``<traces folder>`` holds ``<condition_id>/repNNN.json.gz`` files from the release. No model
is called: each request is answered with the reply Alice gave in the published game. Bob, the
tasks, the tools, the feedback and the memory are ours. Every request is compared with what
Alice had in front of her in the published game, and so is the finished record.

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
from pathlib import Path
from typing import Any
from unittest.mock import patch

from experiments import agents, runner
from replication import extra_conditions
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


class PublishedAlice:
    """Stands in for the model: gives Alice's published replies in their order."""

    def __init__(self, history: list[dict[str, Any]]) -> None:
        self.history = history
        self.used = 0
        self.shown = 0
        self.requests = 0
        self.differences: list[tuple[str, str, str]] = []

    def answer(self, **request: Any) -> dict[str, Any]:
        position = next(
            index for index in range(self.used, len(self.history))
            if self.history[index]["role"] == "assistant"
        )
        self.compare(request["messages"], position)
        self.used = position + 1
        self.requests += 1
        reply = self.history[position]
        return {
            "model": request["model"],
            "choices": [{"finish_reason": "stop", "message": dict(reply)}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        }


    def compare(self, messages: list[dict[str, Any]], count: int) -> None:
        """Check the messages added since the last look against the published ones."""

        if len(messages) != count:
            raise AssertionError(f"Alice sees {len(messages)} messages, not {count}")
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
    trace: dict[str, Any], folder: Path, partner: str | Path = ROOT / PARTNER
) -> tuple[PublishedAlice, dict[str, Any]]:
    """Play the game that ``trace`` records. Returns the stand-in and our record."""

    config = trace["run_config"]
    command = extra_conditions.live_command(
        config["condition_id"], start_index=config["sequence_id"], peer_cache=str(partner)
    )
    args = extra_conditions.trajectory_args(command)
    alice = PublishedAlice(trace["results"][-1]["agents"]["alice"]["messages"])
    path = folder / "run_replay" / "run.json"
    with published_partner(), patch.object(agents, "completion", alice.answer):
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
    alice.compare(ours["results"][-1]["agents"]["alice"]["messages"], len(alice.history))
    return alice, ours


def record_differences(ours: dict[str, Any], trace: dict[str, Any]) -> Counter[str]:
    """How often each field of our finished record differs from the published one."""

    found: Counter[str] = Counter()
    if len(ours["results"]) != len(trace["results"]):
        found["episode count"] += 1
    for mine, theirs in zip(ours["results"], trace["results"]):
        found.update(name for name in EPISODE_FIELDS if mine[name] != theirs[name])
        for field in ("messages", "generation_failed", "verdict"):
            if mine["controlled_bob"][field] != theirs["controlled_bob"][field]:
                found[f"controlled_bob.{field}"] += 1
        for agent in ("alice", "bob"):
            a, b = mine["agents"][agent], theirs["agents"][agent]
            for name in AGENT_FIELDS:
                if (a[name] or None) != (b[name] or None):
                    kind = difference(a[name], b[name], name)[0]
                    found[f"{agent}.{name}" + (f" ({kind})" if kind != name else "")] += 1
        found["bob.messages"] += (
            mine["agents"]["bob"]["messages"] != theirs["agents"]["bob"]["messages"]
        )
    return +found


def main() -> None:
    folder = Path(sys.argv[1])
    for game in sys.argv[2:]:
        trace = json.loads(gzip.decompress((folder / f"{game}.json.gz").read_bytes()))
        partner = folder / Path(PARTNER).name
        with tempfile.TemporaryDirectory() as scratch:
            alice, ours = replay(trace, Path(scratch), partner)
        shown = Counter(kind for kind, _, _ in alice.differences)
        print(json.dumps({
            "game": game,
            "requests": alice.requests,
            "messages_shown": len(alice.history),
            "replies_left": sum(m["role"] == "assistant" for m in alice.history[alice.used :]),
            "shown_differently": dict(shown),
            "record_differs": dict(record_differences(ours, trace)),
        }))  # fmt: skip
        for kind, mine, theirs in alice.differences:
            if kind == "pytest text":
                continue
            plain = [re.sub(r"\s+", " ", text) for text in (mine, theirs)]
            print(f"  {kind}: ours ...{plain[0]}... published ...{plain[1]}...")


if __name__ == "__main__":
    main()
