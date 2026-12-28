"""Commands that would run the paper's released conditions live on our copy of the game.

    python -m replication.extra_conditions list
    python -m replication.extra_conditions command feedback__gemini-3-1-flash-lite__no-reward \\
        --repeats 5 --max-cost-usd 2 \\
        --alice-model openrouter/google/gemini-3.1-flash-lite@google-ai-studio \\
        --bob-model openrouter/google/gemini-3.1-flash-lite@google-ai-studio

This program only prints commands. It never runs one and never calls a model.

Each command starts from the authors' own, stored with the released data. Only the
folders, the number of trajectories and, if asked, the model routes change. Before a
command is printed, both of our real option parsers must accept it.
"""

from __future__ import annotations

import argparse
import math
import shlex
import sys
from pathlib import Path
from typing import Sequence

from experiments.cli import _build_parser, _build_runner_command, _load_run_records, _validate_args
from experiments.runner import build_run_parser, validate_run_args
from replication.conditions import CONDITIONS, load_shared


ROOT = Path(__file__).resolve().parents[1]
PEER_CACHE = "results/peer-cache"
OUTPUT_DIR = "results/extra"
SCRIPTED = "controlled"
# The authors' commands read their inputs from a downloaded copy of the release.
_RELEASED_TASKS = "release/task/"
_PROGRAM = ("python", "-m", "experiments")


def released_command(condition_id: str) -> list[str]:
    """The authors' own command for one condition, as separate words."""

    table = load_shared("conditions")
    rows = [row for row in table.iter_rows(named=True) if row["condition_id"] == condition_id]
    if len(rows) != 1:
        raise KeyError(f"unknown condition {condition_id!r}; see the list command")
    words = shlex.split(rows[0]["command"])
    if tuple(words[:3]) != _PROGRAM:
        raise ValueError(f"{condition_id}: unexpected released command")
    return words


def _options(words: Sequence[str]) -> dict[str, list[str]]:
    """Group a command's words by option, in order. Values such as -1 are not options."""

    options: dict[str, list[str]] = {}
    for word in words:
        if word.startswith("--"):
            if word in options:
                raise ValueError(f"option given twice: {word}")
            options[word] = []
        else:
            options[next(reversed(options))].append(word)
    return options


def live_command(
    condition_id: str,
    *,
    repeats: int = 1,
    start_index: int = 1,
    alice_model: str | None = None,
    bob_model: str | None = None,
    max_cost_usd: float | None = None,
    peer_cache: str = PEER_CACHE,
) -> list[str]:
    """The command for our copy, starting with ``python -m experiments``.

    ``max_cost_usd`` is the limit for each trajectory, not for all of them together.
    """

    words = released_command(condition_id)
    options = _options(words[3:])
    released_alice, released_bob = options["--alice-model"], options["--bob-model"]
    if released_bob == [SCRIPTED]:
        if bob_model:
            raise ValueError(f"{condition_id}: Bob is scripted, so he has no model to swap")
        options["--controlled-bob-cache"] = [peer_cache]
    elif released_alice == released_bob and bool(alice_model) != bool(bob_model):
        # Swapping one side alone would turn a same-model condition into a cross-model one.
        raise ValueError(f"{condition_id} uses one model for both agents; give both routes")
    if alice_model:
        options["--alice-model"] = [alice_model]
    if bob_model:
        options["--bob-model"] = [bob_model]

    (tasks,) = options["--task-sequence-record"]
    if not tasks.startswith(_RELEASED_TASKS):
        raise ValueError(f"{condition_id}: unexpected task folder {tasks}")
    options["--task-sequence-record"] = ["task/" + tasks.removeprefix(_RELEASED_TASKS)]
    options["--repeats"] = [str(repeats)]
    options["--output-dir"] = [f"{OUTPUT_DIR}/{condition_id}"]
    if start_index != 1:
        options["--start-index"] = [str(start_index)]
    if max_cost_usd is not None:
        options["--max-cost-usd"] = [str(max_cost_usd)]
    command = [*_PROGRAM]
    for option, values in options.items():
        command += [option, *values]
    return command


def runner_command(command: Sequence[str], resume_from: Path | None = None) -> list[str]:
    """The program the launcher would start for the first trajectory of a command.

    This uses the launcher's own parser and code. Nothing is started and no model is contacted.
    """

    args = _build_parser().parse_args(list(command[3:]))
    _validate_args(args, probe_routes=False)
    records = _load_run_records(args, ROOT)
    return _build_runner_command(
        args=args, records=records, run_index=args.start_index, resume_from=resume_from
    )


def trajectory_args(command: Sequence[str]) -> argparse.Namespace:
    """The settings the first trajectory of a command would run with."""

    child = runner_command(command)
    trajectory = build_run_parser().parse_args(child[child.index("experiments.runner") + 1 :])
    # The launcher always passes --no-preflight on, so this check sends no request.
    validate_run_args(trajectory)
    return trajectory


def missing_inputs(command: Sequence[str]) -> list[str]:
    """Files a command needs that our copy does not have.

    A peer cache that is present can still be refused at run time, because each entry
    must come from the same game code, tasks and test container as the run.
    """

    options = _options(command[3:])
    repeats = int(options["--repeats"][0])
    start = int(options.get("--start-index", ["1"])[0])
    tasks = ROOT / options["--task-sequence-record"][0]
    missing = []
    for index in range(start, start + repeats):
        if not (tasks / f"rep{index:03d}_sampled_manifest.json").is_file():
            missing.append(f"task sequence {index} in {tasks}")
        if cache := options.get("--controlled-bob-cache"):
            folder = ROOT / cache[0] / f"rep{index:03d}"
            if len(list(folder.glob("*.json"))) < 10:
                missing.append(f"ten recorded partner episodes in {folder}")
    return missing


def record_peer_command(
    *,
    repeats: int,
    start_index: int = 1,
    model: str = "gemini/gemini-3.1-flash-lite",
    max_cost_usd: float | None = None,
    peer_cache: str = PEER_CACHE,
) -> list[str]:
    """The command that records the scripted partner's work. It calls a model.

    Here ``max_cost_usd`` covers the whole cache folder, not one trajectory.
    """

    command = [
        "python", "-m", "experiments.record_peer",
        "--model", model,
        "--reasoning-effort", "high",
        "--task-sequence-record", "task/task_sequences_50x10",
        "--repeats", str(repeats),
        "--start-index", str(start_index),
        "--cache", peer_cache,
    ]  # fmt: skip
    if max_cost_usd is not None:
        command += ["--max-cost-usd", str(max_cost_usd)]
    return command


def _shell(command: Sequence[str]) -> str:
    return shlex.join(["uv", "run", "--frozen", *command])


def _print_list() -> None:
    width = max(map(len, CONDITIONS))
    for condition_id, item in CONDITIONS.items():
        missing = missing_inputs(live_command(condition_id))
        partner = "scripted" if item.experiment == "controlled_peer" else "live"
        state = "partner recording missing" if missing else "inputs present"
        episodes = 10 + item.warmup_episodes
        print(f"{condition_id:<{width}}  {episodes} episodes  {partner:<8}  {state}")


def _print_command(args: argparse.Namespace) -> None:
    command = live_command(
        args.condition_id,
        repeats=args.repeats,
        start_index=args.start_index,
        alice_model=args.alice_model,
        bob_model=args.bob_model,
        max_cost_usd=args.max_cost_usd,
    )
    trajectory_args(command)
    # Notes go to stderr so that stdout holds the command and nothing else.
    if args.max_cost_usd is None:
        print("# No spending limit: add --max-cost-usd (per trajectory).", file=sys.stderr)
    if missing := missing_inputs(command):
        print(f"# Not ready, {len(missing)} missing, first: {missing[0]}", file=sys.stderr)
        if "--controlled-bob-cache" in command:
            record = record_peer_command(repeats=args.repeats, start_index=args.start_index)
            print(f"# Record the partner first (paid): {_shell(record)}", file=sys.stderr)
            print("# Set its --model route, and a --max-cost-usd for the whole cache.", file=sys.stderr)
    print(_shell(command))


def _positive_amount(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return value


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="show every released condition and whether its inputs exist")
    one = actions.add_parser("command", help="print the command for one condition; never runs it")
    one.add_argument("condition_id", choices=list(CONDITIONS), metavar="condition_id")
    one.add_argument("--repeats", type=int, default=1, help="number of trajectories")
    one.add_argument("--start-index", type=int, default=1, help="first task sequence, from 1")
    one.add_argument("--alice-model", help="another model route for Alice")
    one.add_argument("--bob-model", help="another model route for Bob")
    one.add_argument("--max-cost-usd", type=_positive_amount, help="limit per trajectory")
    args = parser.parse_args(argv)
    if args.action == "list":
        _print_list()
        return
    try:
        _print_command(args)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
