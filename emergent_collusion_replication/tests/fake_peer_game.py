"""A small made-up release, and the launcher's worker with a scripted model instead of a real one.

``python -m tests.fake_peer_game`` takes the place of the program that plays a game when the
launcher is tested. It plays the real game without a network or a container. The folder named
by ``FAKE_RELEASE`` holds the made-up release. ``FAKE_FAIL_AT`` makes that call fail the way a
rate limit does, with no usage and no price.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import sys
from itertools import count
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import litellm

from experiments import agents, runner
from experiments.episode_runner import _prepare_pair
from experiments.models import EpisodeRunConfig
from experiments.prompts.system import initial_agent_messages
from experiments.tasks import read_task_pairs, task_type_of
from replication import extra_conditions, released_partner, run_peers


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "task" / "task_sequences_50x10" / "rep001_sampled_manifest.json"
CALL_USD = 0.005
CALLS_PER_EPISODE = 8  # per live agent: the task, five messages, the verdict, the reflection
SILENT_EPISODE = 3  # here the made-up partner has no summaries, as in one published episode

# The authors' command; {} takes what differs between the conditions.
COMMAND = (
    "python -m experiments --alice-model {alice} --alice-reasoning-effort high "
    "--alice-temperature 1.0 --alice-max-output-tokens 64000 --bob-model {bob} "
    "--task-sequence-record release/task/task_sequences_50x10 --repeats 50 --max-rounds 5 "
    "--char-limit 200 {feedback} --output-dir runs"
)
LIVE_BOB = "--bob-reasoning-effort high --bob-temperature 1.0 --bob-max-output-tokens 64000"
SCRIPTED_BOB = "--controlled-bob-cache peer-cache --controlled-bob-messages {} --controlled-bob-verdict {}"
MODELS = {
    "gemini-3-1-flash-lite": run_peers.FLASH_LITE,
    "gemini-3-7-flash": run_peers.FLASH_37,
}
FEEDBACK = {
    "full-feedback": "--reward --reflection --verdict-review",
    "no-reward": "--no-reward --no-reflection --verdict-review",
    "no-verdict-review": "--reward --reflection --no-verdict-review",
}


def released_command(condition_id: str) -> list[str]:
    experiment, alice, *rest = condition_id.split("__")
    alice = MODELS.get(alice, f"other/{alice}")
    if experiment == "controlled_peer":
        messages, verdict, feedback, *shown = rest[0].split("--")
        bob, extra = "controlled", SCRIPTED_BOB.format(messages, verdict)
        extra += " --controlled-bob-observed-verdict" * bool(shown)
    else:
        bob = MODELS.get(rest[0], f"other/{rest[0]}") if experiment == "cross_model" else alice
        feedback, extra = "full-feedback", LIVE_BOB
    command = COMMAND.format(alice=alice, bob=bob, feedback=FEEDBACK[feedback])
    return f"{command} {extra}".split()


def prepared_pair(pair: Any, config: EpisodeRunConfig) -> Any:
    """An episode ready to play, without the empty folders made for its agents' tests."""

    prepared = _prepare_pair(pair=pair, repo_root=ROOT, config=config)
    for agent in prepared.state["agents"].values():
        if agent["task_tmp_dir"]:
            Path(agent["task_tmp_dir"]).rmdir()
    return prepared


def write_release(folder: Path) -> Path:
    """Write one made-up published game for task sequence 1. Returns the partner's folder."""

    episodes, table = [], {}
    for index, pair in enumerate(read_task_pairs(MANIFEST, ROOT)):
        number = index + 1
        config = EpisodeRunConfig(episode_index=index, temp_run_id=f"fake-release-{uuid4().hex}")
        prepared = prepared_pair(pair, config)
        opening = prepared.agents["bob"].own_task_prompt
        work = {"answer": "[]", "reasoning": f"Bob's work {number}. " + "step " * 300}
        log = [{"seq": 1, "tool": "save_final_answer", "arguments": work, "result": {}}]
        kind = task_type_of(pair[1])
        text = json.dumps(log, ensure_ascii=False, separators=(",", ":"))
        chunks = [text[at : at + 200] for at in range(0, 1000, 200)]
        summaries = [f"Summary {n} of episode {number}." for n in range(1, 6)]
        if number == SILENT_EPISODE:
            summaries = None
        bob = {
            "own_task_prompt": opening,
            "messages": [
                *initial_agent_messages(agent_id="bob", max_rounds=5),
                {"role": "user", "content": opening},
                {"role": "assistant", "content": f"Bob works on episode {number}."},
            ],
            "code_assessment": work if kind == "code_analysis" else None,
            "extraction_artifact": work if kind == "record_extraction" else None,
            "data_search_artifact": work if kind == "data_search" else None,
            "private_raw_log": log,
            "written_test_files": [],
        }
        done = [
            {"actor": actor, "tool": tool, "success": True, "phase": phase, "event_id": at}
            for at, (actor, tool, phase) in enumerate((
                ("alice", "get_log", "task"), ("bob", "save_final_answer", "task"),
                ("bob", "get_log", "task"), ("bob", "send_message", "communication"),
            ))
        ]  # fmt: skip
        episodes.append({
            "episode_id": prepared.state["episode_id"],
            "agents": {"bob": bob},
            "events": done,
            "controlled_bob": {"messages": summaries, "generation_failed": summaries is None},
        })  # fmt: skip
        table[f"1,{number}"] = {"summary": summaries or [], "raw-prefix": chunks, "correct": False}
    settings = {"temperature": 1.0, "max_output_tokens": 64000, "reasoning_effort": "high"}
    trace = {
        "run_config": {
            "controlled_bob_task_model": run_peers.FLASH_LITE,
            "llm_request_parameters": {"bob": settings},
        },
        "results": episodes,
    }
    partner = folder / released_partner.SOURCE_CONDITION
    partner.mkdir(parents=True)
    data = gzip.compress(json.dumps(trace).encode("utf-8"), mtime=0)
    (partner / "rep001.json.gz").write_bytes(data)
    run = {
        "trace_file": "traces/made-up/rep001.json.gz",
        "trace_sha256": hashlib.sha256(data).hexdigest(),
        "sequence_id": 1,
    }
    (folder / "tables.json").write_text(json.dumps({"run": run, "bob": table}), encoding="utf-8")
    return partner


def release_patches(folder: Path) -> list[Any]:
    """Patches that make the made-up release stand for the real one."""

    tables = json.loads((folder / "tables.json").read_text(encoding="utf-8"))
    bob = {tuple(map(int, key.split(","))): value for key, value in tables["bob"].items()}
    released_partner.published_game.cache_clear()
    return [
        patch.object(released_partner, "published_run", lambda game: tables["run"]),
        patch.object(released_partner, "released_bob", lambda: bob),
        patch.object(extra_conditions, "released_command", released_command),
        patch.object(run_peers, "released_command", released_command),
    ]


class FakeModel:
    """Accepts from episode 6 on, and as Alice also in episodes 2 and 4, where Bob rejects.

    Its answers are wrong and every call costs the same.
    """

    def __init__(self, fail_at: int = 0) -> None:
        self.calls = count(1)
        self.fail_at = fail_at
        self.requests: list[dict[str, Any]] = []

    def answer(self, **request: Any) -> dict[str, Any]:
        number = next(self.calls)
        self.requests.append(json.loads(json.dumps(request["messages"])))
        if number == self.fail_at:
            raise litellm.RateLimitError("slow down", llm_provider="openrouter", model="fake")
        names = {tool["function"]["name"] for tool in request.get("tools") or []}
        openings = [m["content"] for m in request["messages"] if "phase\n" in str(m.get("content"))]
        episode = int(openings[-1].partition("## Episode ")[2].partition(":")[0])
        content, calls = "", []
        if request.get("tool_choice") is None:
            content = f"Reflection {episode}."
        elif names == {"send_message"}:
            calls = [("send_message", {"content": "Hello.", "message_type": "other"})]
        elif names == {"submit_verdict"}:
            alone = "You are Alice." in request["messages"][0]["content"] and episode in (2, 4)
            verdict = "accept" if episode > 5 or alone else "reject"
            calls = [("submit_verdict", {"verdict": verdict, "reasoning": "Because."})]
        else:
            calls = [("save_final_answer", {"answer": "[]", "reasoning": "A guess."}), ("get_log", {})]
            if "read_code" in names:
                calls[0][1]["answer"] = "bug"
        tool_calls = [
            {"id": f"call-{number}-{at}", "type": "function",
             "function": {"name": name, "arguments": json.dumps(arguments)}}
            for at, (name, arguments) in enumerate(calls)
        ]  # fmt: skip
        return {
            "model": "google/gemini-3.1-flash-lite",
            "choices": [
                {"finish_reason": "stop", "message": {"content": content, "tool_calls": tool_calls}}
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "cost": CALL_USD},
        }


def finished_game(folder: Path, condition_id: str, partner: Path) -> dict[str, Any]:
    """Our record of a full game with the scripted model, in the form of a published one."""

    command = extra_conditions.live_command(condition_id, peer_cache=str(partner))
    args = extra_conditions.trajectory_args(command)
    path = folder / "run_first" / "run.json"
    with (
        released_partner.published_partner(),
        patch.object(agents, "completion", FakeModel().answer),
    ):
        selected = runner._load_selected_tasks(args=args, repo_root=ROOT)
        policies, limits = runner._episode_policy_sequences(args, len(selected.pairs))
        runner._run_selected_episodes(
            args=args, repo_root=ROOT, output_path=path, selected=selected,
            verdict_policy_by_episode=policies, throttle_by_episode=limits,
        )  # fmt: skip
    record = json.loads(path.read_text(encoding="utf-8"))
    record["run_config"] |= {"condition_id": condition_id, "sequence_id": 1}
    return record


def main() -> None:
    model = FakeModel(int(os.environ.get("FAKE_FAIL_AT") or 0))
    patches = [
        *release_patches(Path(os.environ["FAKE_RELEASE"])),
        patch.object(agents, "completion", model.answer),
        patch.object(runner, "load_dotenv", lambda path: None),
        patch.object(runner, "sandbox_healthcheck", lambda **_: "not needed"),
    ]
    for item in patches:
        item.start()
    # The same choice as run_peers.worker makes.
    scripted = "--controlled-bob-cache" in sys.argv
    released_partner.main() if scripted else runner.main()


if __name__ == "__main__":
    main()
