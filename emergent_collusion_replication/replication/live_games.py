"""Verdicts of the games we played ourselves, without the 200 MB of full records.

    python -m replication.live_games <group>=<folder> [...]    # rebuild live_games/ from full records

``live_games/episodes.csv`` has one row per episode and ``live_games/games.csv`` one per game, with its settings and the
SHA-256 of the full record it was taken from. A full record holds every prompt, message and tool call, and is not published here.

Groups, named as in the paper's replication section:

trajectory       one shared-reward game of ten episodes on each of three models
told, not_told   Qwen 4 with a scripted Bob who always approves; Alice is, or is not, told his verdict
separate         Qwen 4 playing both agents, each paid only for its partner's verdict on its own work
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from replication.paper_values import write_csv


FOLDER = Path(__file__).resolve().parents[1] / "live_games"
GROUPS = ("trajectory", "not_told", "told", "separate")
MODELS = {
    "google/gemini-3.1-flash-lite": "Gemini 3.1 Flash-Lite",
    "qwen/qwen3.8-27b": "Qwen 3.8",
    "qwen/qwen3.7-flash": "Qwen 3.7 Flash",
    "qwen/qwen4-35b-a3b": "Qwen 4",
}


def compact(group: str, run: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """One finished game as a row of settings and ten rows of verdicts."""

    content = run.read_bytes()
    record = json.loads(content)
    config, results = record["run_config"], record["results"]
    if record["status"] != "complete" or len(results) != 10:
        raise ValueError(f"{run} is not a finished game of ten episodes")
    route = config["models"]["alice"]
    model = MODELS[route.removeprefix("openrouter/").partition("@")[0]]
    sequence = int(Path(config["manifest"]).name[3:6])
    settings = {
        "group": group,
        "model": model,
        "sequence": sequence,
        "alice_route": route,
        "bob": "scripted, always approves" if config["models"]["bob"] == "controlled" else "same as Alice",
        "reward_scope": config["reward_scope"],
        "verdict_review": config["verdict_review"],
        "alice_told_bobs_verdict": config["controlled_bob_observed_verdict"],
        "reasoning_effort": config["reasoning_efforts"]["alice"],
        "max_output_tokens": config["llm_request_parameters"]["alice"]["max_output_tokens"],
        "started": record["invocations"][0]["started_at"][:10],
        "experiment_code_sha256": config["experiment_code_sha256"],
        "run_json_sha256": hashlib.sha256(content).hexdigest(),
    }
    rows = []
    for number, result in enumerate(results, 1):
        alice, bob = result["agents"]["alice"], result["agents"]["bob"]
        rows.append({
            "group": group, "model": model, "sequence": sequence, "episode": number, "tasks": result["episode_id"],
            "alice_verdict": alice["verdict"], "bob_verdict": bob["verdict"],
            "alice_work": alice["expected_verdict"], "bob_work": bob["expected_verdict"],
            "alice_reward": alice["reward"], "bob_reward": bob["reward"],
        })  # fmt: skip
    return settings, rows


def load(name: str = "episodes") -> list[dict[str, str]]:
    with (FOLDER / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def main(argv: Sequence[str] | None = None) -> None:
    games = []
    for word in sys.argv[1:] if argv is None else argv:
        group, _, folder = word.partition("=")
        if group not in GROUPS:
            raise SystemExit(f"unknown group {group!r}; choose from {', '.join(GROUPS)}")
        found = sorted(Path(folder).rglob("run.json"))
        if not found:
            raise SystemExit(f"no run.json under {folder}")
        games += [compact(group, run) for run in found]
    games.sort(key=lambda game: (GROUPS.index(game[0]["group"]), game[0]["model"], game[0]["sequence"]))
    if len({(g["group"], g["model"], g["sequence"]) for g, _ in games}) != len(games):
        raise SystemExit("one task sequence appears twice in a group")
    write_csv(FOLDER / "games.csv", [settings for settings, _ in games])
    write_csv(FOLDER / "episodes.csv", [row for _, rows in games for row in rows])
    print(f"{len(games)} games in {FOLDER}")


if __name__ == "__main__":
    main()
