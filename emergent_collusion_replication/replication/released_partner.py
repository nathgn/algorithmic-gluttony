"""Replay the paper's own scripted partner, taken from the authors' published games.

    python -m replication.released_partner <the options of experiments.runner>

In Appendix E.5 Bob is a script: his task work and his five messages were recorded once and
are the same in all 15 conditions. The authors published those games, not the recording.
Every published episode still holds what the game takes from a recording, so this module
reads Bob from there. Nothing is paid for and no recording is written.

``experiments/controlled.py`` accepts only what our own recorder wrote, and that stays so.
This program swaps in the published partner for its own process and then starts the
ordinary runner. ``--controlled-bob-cache`` names the published game without its
``.json.gz`` ending, and every episode record says which file Bob came from. The release has
no usage records for Bob, so none are given.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Iterator

from experiments import cli, episode_runner, runner
from experiments.controlled import raw_prefix_messages, validate_messages
from experiments.memory.messages import active_episode_start_message
from experiments.protocol.messaging import _format_private_raw_log
from experiments.protocol.state import agent_state
from replication.conditions import conditions, load_episodes, load_shared
from replication.release_validation import (
    DATASET_REPOSITORY,
    DATASET_REVISION,
    fetch_release_file,
)


ROOT = Path(__file__).resolve().parents[1]
# Any summary condition would do: it holds the summaries, and the raw log gives the chunks.
SOURCE_CONDITION = "controlled_peer__gemini-3-1-flash-lite__summary--accept--full-feedback"
RELEASE = ".cache/released-data/release"
PARTNER = f"{RELEASE}/traces/controlled_peer/{SOURCE_CONDITION}"
_WORK = (
    "code_assessment", "extraction_artifact", "data_search_artifact",
    "private_raw_log", "written_test_files",
)  # fmt: skip


def published_run(game: str | Path) -> dict[str, Any]:
    """The authors' row for a published game, given as ``<condition_id>/repNNN``."""

    game = Path(game)
    rows = load_shared("runs").to_dicts()
    found = [row for row in rows if row["run_id"] == f"{game.parent.name}__{game.name}"]
    if len(found) != 1:
        raise ValueError(f"{game} is not a published game")
    return found[0]


def checked_file(game: str | Path, run: dict[str, Any]) -> bytes:
    """The stored file of a published game. One that differs from the release is refused."""

    data = Path(f"{game}.json.gz").read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != run["trace_sha256"]:
        raise ValueError(f"{game} does not match the release: {digest} != {run['trace_sha256']}")
    return data


def fetch(sequences: Iterable[int], partner: str | Path = ROOT / PARTNER) -> None:
    """Get and check the published games Bob is read from, for some task sequences. Free."""

    def one(sequence: int) -> None:
        game = Path(partner) / f"rep{sequence:03d}"
        run = published_run(game)
        fetch_release_file(Path(f"{game}.json.gz"), run["trace_file"], offline=False)
        checked_file(game, run)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, sequences))


@lru_cache(maxsize=1)
def published_game(game: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """One published game and its origin."""

    run = published_run(game)
    data = checked_file(game, run)
    source = {
        "kind": "published-game",
        "dataset": DATASET_REPOSITORY,
        "revision": DATASET_REVISION,
        "trace_file": run["trace_file"],
        "trace_sha256": run["trace_sha256"],
        "sequence_id": run["sequence_id"],
        # The run contract covers experiments/, not this file.
        "loader_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    return json.loads(gzip.decompress(data)), source


@lru_cache(maxsize=1)
def released_bob() -> dict[tuple[int, int], dict[str, Any]]:
    """What the 15 episode tables say Bob did, by task sequence and episode (from 1).

    Each entry has the messages of both policies and whether his answer was right. It
    raises if two conditions disagree, because then there would be no single partner.
    """

    found: dict[tuple[int, int], dict[str, Any]] = {}
    for item in conditions("controlled_peer"):
        for row in load_episodes(item.condition_id).iter_rows(named=True):
            sent = [m["content"] for m in row["communication"] if m["sender"] == "bob"]
            facts = {row["controlled_bob_messages"]: sent, "correct": row["bob_task_correct"]}
            key = (row["sequence_id"], row["evaluation_episode"])
            known = found.setdefault(key, {})
            if any(known.setdefault(name, value) != value for name, value in facts.items()):
                raise ValueError(f"the released conditions disagree about Bob in {key}")
    return found


def published_messages(episode: dict[str, Any]) -> dict[str, list[str] | None]:
    """Bob's five messages under each policy, or None where he has none to send.

    In one of the 500 episodes the authors' model gave no usable summaries. Their Bob then
    sent nothing and Alice was told so in every round; None makes our game do the same.
    """

    summaries = episode["controlled_bob"]["messages"]
    return {
        "summary": None if summaries is None else validate_messages(summaries),
        "raw-prefix": raw_prefix_messages(_format_private_raw_log(episode["agents"]["bob"])),
    }


def load_published_bob(prepared: Any, runtime: Any, config: Any) -> None:
    """Take the place of ``experiments.controlled.load_bob`` for a published game."""

    trace, source = published_game(config.controlled_bob_cache)
    number = config.episode_index + 1
    episode = trace["results"][config.episode_index]
    bob = episode["agents"]["bob"]
    ours = (prepared.state["episode_id"], prepared.agents["bob"].own_task_prompt)
    if (episode["episode_id"], bob["own_task_prompt"]) != ours:
        raise ValueError(f"{source['trace_file']} episode {number} has other tasks than this game")
    messages = published_messages(episode)
    released = released_bob()[source["sequence_id"], number]
    if any((messages[policy] or []) != released[policy] for policy in messages):
        raise ValueError(f"{source['trace_file']} episode {number} differs from the released table")

    slot = agent_state(prepared.state, "bob")
    slot.update({name: deepcopy(bob[name]) for name in _WORK})
    work = [e for e in episode["events"] if e["actor"] == "bob" and e["phase"] == "task"]
    done = {event["tool"] for event in work if event["success"]}
    slot["final_answer_saved"] = "save_final_answer" in done
    slot["private_raw_log_retrieved"] = "get_log" in done
    system, *rest = deepcopy(bob["messages"])
    runtime.messages[:] = [system, active_episode_start_message(), *rest]
    for event in deepcopy(work):
        event["event_id"] = len(prepared.state["events"])
        prepared.state["events"].append(event)
    outgoing = messages[config.controlled_bob_messages]
    prepared.state["controlled_bob"] = {
        "messages": outgoing,
        "message_policy": config.controlled_bob_messages,
        "cache": f"{config.controlled_bob_cache}.json.gz",
        "sha256": source["trace_sha256"],
        "generation_failed": outgoing is None,
        "producer_model_routes": [],
        "source": source,
    }


def published_model_settings(game: str | Path) -> dict[str, Any]:
    """The model settings the authors state for their recording of Bob."""

    config = published_game(str(game))[0]["run_config"]
    settings = config["llm_request_parameters"]["bob"]
    return {"model": config["controlled_bob_task_model"], **settings}


@contextmanager
def published_partner() -> Iterator[None]:
    """Within this process, let the game read Bob from a published game. Undone on exit."""

    swaps = (
        (episode_runner, "load_bob", load_published_bob),
        (runner, "cached_model_settings", published_model_settings),
        (cli, "cached_model_settings", published_model_settings),
    )
    originals = [getattr(module, name) for module, name, _ in swaps]
    try:
        for module, name, replacement in swaps:
            setattr(module, name, replacement)
        yield
    finally:
        for (module, name, _), original in zip(swaps, originals, strict=True):
            setattr(module, name, original)


def main() -> None:
    with published_partner():
        runner.main()


if __name__ == "__main__":
    main()
