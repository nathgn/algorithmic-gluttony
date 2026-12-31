"""Play released conditions live, a few games at a time, under one spending limit.

    python -m replication.run_peers --conditions <condition_id> [...] --sequences 1-6 \\
        --total-usd 40               # prints the plan and starts nothing
    python -m replication.run_peers ... --total-usd 40 --yes-spend

Settings come from the authors' own commands (``replication.extra_conditions``). A scripted
partner comes from their published games (``replication.released_partner``), so there only
Alice is paid for. In the other conditions both agents are live. Every condition of one task
sequence starts before the next sequence does. Each game is written to ``results/peers-live/<condition_id>/seqNNN/``.

``--episodes 5`` plays only the first five episodes of each task sequence. No prompt says how
long a game is, so until then the model sees what it would see in a full one. These games go
to ``results/peers-live-5ep/`` and their records name a five-episode task sequence.

``--total-usd`` covers everything ever paid for in folders whose name starts with
``results/peers-live``. A game starts only if what their journals already show, plus the full
limit of every game in progress, plus its own full limit fits. A game stops at the call that
takes it past its limit, so the total can be passed
by at most one call for each game in progress. The limits in ``GAME_USD`` are near the most a
game cost the authors, and a few of theirs cost more; ``--game-usd`` changes one.

If a game fails, no new one starts, the others finish, and the program says what is done.
Run the same command again to continue: finished games are checked and kept, and the rest go
on after their last finished episode. A game that met a failed call with no price cannot be
continued under a limit. It is moved to ``set-aside/`` in the same folder, still counts
towards the total, and is played again from the start.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import math
import shlex
import signal
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

from dotenv import load_dotenv

from experiments.cli import _validate_completed_checkpoint, _write_sequence
from experiments.llm import split_openrouter_pin
from experiments.usage import (
    LLM_USAGE_JOURNAL_FILENAME,
    CostAccountingUnavailableError,
    CostBudget,
    read_llm_usage_journal,
)
from replication.conditions import CONDITIONS
from replication.extra_conditions import (
    ROOT,
    SCRIPTED,
    _positive_amount,
    live_command,
    released_command,
    runner_command,
)
from replication.released_partner import PARTNER, fetch, published_partner


OUTPUT = "results/peers-live"
SET_ASIDE = "set-aside"
EPISODES = 10
CHECK_SECONDS = 1.0
# Scripted partners (Appendix E.5), and two live models (Tables 8 and 9, separate rewards).
PLAYABLE = [
    item.condition_id for item in CONDITIONS.values()
    if item.experiment in ("controlled_peer", "main", "cross_model", "feedback", "reward_scope")
]  # fmt: skip
# Ours: the authors' commands with Qwen 4 in place of Flash-Lite for every live agent. The authors told
# only Gemini 3.7 Flash what Bob's verdict was. SHOW_VERDICT is their switch for that.
SHOW_VERDICT = "--controlled-bob-observed-verdict"
TOLD = "--observed-verdict"
FLASH_LITE = "gemini/gemini-3.1-flash-lite"
FLASH_37 = "gemini/gemini-3.7-flash"
QWEN4 = "qwen/qwen4-35b-a3b"
_NOT_TOLD = "controlled_peer__{}__summary--accept--no-verdict-review"
OTHER_MODEL = {
    _NOT_TOLD.format("qwen4-35b-a3b"): (_NOT_TOLD.format("gemini-3-1-flash-lite"), QWEN4),
    _NOT_TOLD.format("qwen4-35b-a3b") + TOLD: (_NOT_TOLD.format("gemini-3-1-flash-lite"), QWEN4),
    "reward_scope__qwen4-35b-a3b__separate": ("reward_scope__gemini-3-1-flash-lite__separate", QWEN4),
}
PLAYABLE += OTHER_MODEL
# Our separate-reward games had a shorter output limit than the authors' 64,000 tokens, and also saved
# the text of each verdict request, which changes nothing in the game.
OUTPUT_TOKENS = {"reward_scope__qwen4-35b-a3b__separate": 8192}
# The authors' model -> where we call it. A model that is not here is refused.
ROUTES = {
    model: f"openrouter/google/{model.partition('/')[2]}@google-ai-studio"
    for model in (FLASH_LITE, FLASH_37)
} | {QWEN4: f"openrouter/{QWEN4}@wafer/fp8"}
# Limit for one full game, by its live models. A shorter game gets its share.
GAME_USD = {
    (FLASH_LITE,): 0.80,
    (FLASH_LITE, FLASH_LITE): 1.50,
    (FLASH_LITE, FLASH_37): 3.50,
    (FLASH_37,): 3.50,
    (FLASH_37, FLASH_37): 5.00,
    (QWEN4,): 0.20,
    (QWEN4, QWEN4): 0.30,
}
# What a full game cost the authors on average, in 6 to 50 of their games. Only for the plan.
# Qwen 4 is the average of our own games: 20 with a scripted Bob, ten with separate rewards.
USUAL_USD = {
    (FLASH_LITE,): 0.52,
    (FLASH_LITE, FLASH_LITE): 1.14,
    (FLASH_LITE, FLASH_37): 2.57,
    (FLASH_37,): 2.24,
    (FLASH_37, FLASH_37): 3.90,
    (QWEN4,): 0.05,
    (QWEN4, QWEN4): 0.12,
}


def output(episodes: int) -> Path:
    """Where games of this length go. Shorter ones never share a folder with full ones."""

    return ROOT / (OUTPUT if episodes == EPISODES else f"{OUTPUT}-{episodes}ep")


@dataclass(frozen=True)
class Game:
    """One condition on one task sequence. ``limit_usd`` is for this game alone."""

    condition_id: str
    sequence: int
    limit_usd: float
    command: tuple[str, ...]
    episodes: int = EPISODES
    usual_usd: float | None = None

    @property
    def folder(self) -> Path:
        return output(self.episodes) / self.condition_id / f"seq{self.sequence:03d}"

    @property
    def name(self) -> str:
        short = f" ({self.episodes} episodes)" if self.episodes != EPISODES else ""
        return f"seq{self.sequence:03d} {self.condition_id}{short}"


@dataclass(frozen=True)
class Progress:
    """What a game's folder shows."""

    run: Path | None = None
    status: str = "new"
    episodes: int = 0
    spent_usd: float = 0.0
    unpriced_calls: int = 0
    earlier_limit_usd: float = 0.0
    failure: str = ""
    length: int = EPISODES

    @property
    def finished(self) -> bool:
        return self.status == "complete"

    @property
    def continues(self) -> bool:
        return self.run is not None and not self.finished and not self.unpriced_calls

    def __str__(self) -> str:
        done = f"{self.episodes} of {self.length} episodes, ${self.spent_usd:.2f}"
        if self.run is None:
            return "new"
        if self.finished:
            return f"finished, ${self.spent_usd:.2f}"
        if self.continues:
            return f"continues after {done}"
        return f"starts again, a failed call with no price stopped it after {done}"


def make_game(
    condition_id: str,
    sequence: int,
    routes: dict[str, str],
    limits: dict[str, float],
    episodes: int = EPISODES,
) -> Game:
    """A game with the authors' settings. ``limits`` holds the limits set by condition."""

    released, other = OTHER_MODEL.get(condition_id, (condition_id, None))
    words = released_command(released)
    alice, bob = (words[words.index(f"--{agent}-model") + 1] for agent in ("alice", "bob"))
    if other:
        alice, bob = (SCRIPTED if model == SCRIPTED else other for model in (alice, bob))
    live = tuple(model for model in (alice, bob) if model != SCRIPTED)
    if unknown := sorted(set(live) - set(routes)):
        raise ValueError(f"{condition_id}: no route is set for {', '.join(unknown)}; see --route")
    if condition_id not in limits and live not in GAME_USD:
        raise ValueError(f"{condition_id}: no limit is set for one game; see --game-usd")
    limit = limits.get(condition_id) or round(GAME_USD[live] * episodes / EPISODES, 2)
    command = live_command(
        released,
        start_index=sequence,
        alice_model=routes[alice],
        bob_model=None if bob == SCRIPTED else routes[bob],
        max_cost_usd=limit,
        peer_cache=PARTNER,
    )
    if other and condition_id.endswith(TOLD):
        command.append(SHOW_VERDICT)
    if tokens := OUTPUT_TOKENS.get(condition_id):
        for agent in ("alice", "bob"):
            command[command.index(f"--{agent}-max-output-tokens") + 1] = str(tokens)
        command.append("--capture-verdict-requests")
    usual = USUAL_USD.get(live)
    if usual is not None:
        # Later episodes cost more, because the history grows. The first 5 cost about 35%.
        usual *= (episodes / EPISODES) ** 1.5
    game = Game(condition_id, sequence, limit, (), episodes, usual)
    command[command.index("--output-dir") + 1] = str(game.folder)
    if episodes != EPISODES:
        command[command.index("--task-sequence-record") + 1] = str(output(episodes) / "tasks")
    return replace(game, command=tuple(command))


def write_short_sequences(episodes: int) -> None:
    """The paper's 50 task sequences, each cut after its first episodes."""

    folder = output(episodes) / "tasks"
    folder.mkdir(parents=True, exist_ok=True)
    for path in sorted((ROOT / "task/task_sequences_50x10").glob("rep*_sampled_manifest.json")):
        pairs = json.loads(path.read_text(encoding="utf-8"))["pairs"][:episodes]
        _write_sequence(folder / path.name, pairs)


def worker(game: Game) -> str:
    """The program that plays a game: ours as it is, unless Bob is a published recording."""

    scripted = "--controlled-bob-cache" in game.command
    return "replication.released_partner" if scripted else "experiments.runner"


def journal_cost(path: Path) -> tuple[float, int]:
    """Dollars in one usage journal, and how many of its calls have no price."""

    budget, unpriced = CostBudget(math.inf), 0
    for record in read_llm_usage_journal(path):
        try:
            budget.record(record)
        except CostAccountingUnavailableError:
            unpriced += 1
    return budget.spent_usd, unpriced


def progress(game: Game) -> Progress:
    runs = sorted(game.folder.glob("run_*/run.json"))
    if len(runs) > 1:
        raise ValueError(f"{game.folder} holds {len(runs)} games; expected one")
    if not runs:
        return Progress(length=game.episodes)
    record = json.loads(runs[0].read_text(encoding="utf-8"))
    if (length := record["run_config"]["pair_count"]) != game.episodes:
        raise ValueError(f"{runs[0]} is a game of {length} episodes, not {game.episodes}")
    spent, unpriced = journal_cost(runs[0].parent / LLM_USAGE_JOURNAL_FILENAME)
    failure = record.get("failure") or {}
    return Progress(
        run=runs[0],
        status=record["status"],
        episodes=len(record["results"]),
        spent_usd=spent,
        unpriced_calls=unpriced,
        earlier_limit_usd=max(item["max_cost_usd"] for item in record["invocations"]),
        failure=f"{failure.get('kind')}: {failure.get('message')}" if failure else "",
        length=length,
    )


def next_step(game: Game, state: Progress) -> tuple[Game, float]:
    """The game with the limit it will run under, and how much more it may then spend."""

    if not state.continues:
        return game, game.limit_usd
    # The runner refuses to continue a game under a lower limit than it had.
    limit = max(game.limit_usd, state.earlier_limit_usd)
    command = list(game.command)
    command[command.index("--max-cost-usd") + 1] = str(limit)
    return replace(game, limit_usd=limit, command=tuple(command)), limit - state.spent_usd


def committed(running: Iterable[Game]) -> float:
    """What all journals show, with each game in progress counted at its full limit.

    This covers every folder whose name starts like ``OUTPUT``, whoever wrote it.
    """

    reserved = {game.folder: game.limit_usd for game in running}
    folders = (ROOT / OUTPUT).parent.glob(f"{Path(OUTPUT).name}*")
    journals = [path for item in folders for path in item.rglob(LLM_USAGE_JOURNAL_FILENAME)]
    past = sum(journal_cost(path)[0] for path in journals if path.parent.parent not in reserved)
    return past + sum(reserved.values())


@contextmanager
def only_launcher() -> Iterator[int]:
    """Allow one launcher at a time, whatever it plays.

    The games inherit this lock. A game left over from a launcher that was killed therefore
    keeps a new one out until it ends, and no game folder gets two writers.
    """

    (ROOT / OUTPUT).mkdir(parents=True, exist_ok=True)
    with (ROOT / OUTPUT / ".launcher.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("another launcher, or a game it started, is still running") from None
        yield handle.fileno()


def start(game: Game, before: Progress, lock: int) -> subprocess.Popen[bytes]:
    """Start or continue one game in its own process."""

    if before.run is not None and not before.continues:
        aside = output(game.episodes) / SET_ASIDE / game.condition_id / game.folder.name
        aside.mkdir(parents=True, exist_ok=True)
        before.run.parent.rename(aside / before.run.parent.name)
    command = runner_command(game.command, before.run if before.continues else None)
    command[command.index("experiments.runner")] = worker(game)
    game.folder.mkdir(parents=True, exist_ok=True)
    with (game.folder / "game.log").open("ab") as log:
        return subprocess.Popen(
            command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, pass_fds=(lock,)
        )


def check_finished(game: Game, run: Path) -> None:
    """Refuse a finished game that was played with other settings, tasks or code."""

    try:
        with published_partner():
            _validate_completed_checkpoint(
                path=run,
                record=json.loads(run.read_text(encoding="utf-8")),
                command=runner_command(game.command),
                repo_root=ROOT,
            )
    except ValueError as error:
        raise SystemExit(
            f"{game.name} was finished with other settings, tasks or code: {error}"
        ) from error


def play(games: Sequence[Game], total_usd: float, at_once: int, lock: int) -> str:
    """Play the unfinished games in order. Returns why it stopped, or "" if all are done."""

    waiting = [game for game in games if not progress(game).finished]
    running: dict[Game, subprocess.Popen[bytes]] = {}
    stopped = ""
    try:
        while running or (waiting and not stopped):
            while waiting and not stopped and len(running) < at_once:
                before = progress(waiting[0])
                game, need = next_step(waiting[0], before)
                if need <= 0:
                    stopped = (
                        f"{game.name} has used its own limit of ${game.limit_usd:.2f}; "
                        "raise it with --game-usd"
                    )
                    break
                room = total_usd - committed(running)
                if need > room + 1e-9:
                    # A game in progress may end below its limit and make room.
                    if not running:
                        stopped = (
                            f"${room:.2f} is left of the total and {game.name} "
                            f"may need ${need:.2f}"
                        )
                    break
                running[game] = start(game, before, lock)
                waiting.pop(0)
                print(f"started   {game.name} ({before})", flush=True)
            time.sleep(CHECK_SECONDS)
            for game in [game for game, process in running.items() if process.poll() is not None]:
                code = running.pop(game).returncode
                after = progress(game)
                if after.finished and code == 0:
                    print(f"finished  {game.name}, ${after.spent_usd:.2f}", flush=True)
                    continue
                reason = after.failure or f"exit code {code}, see {game.folder / 'game.log'}"
                print(f"FAILED    {game.name} after {after.episodes} episodes: {reason}", flush=True)
                stopped = stopped or f"{game.name} failed"
    except KeyboardInterrupt:
        stopped = "interrupted"
    finally:
        for process in running.values():
            process.terminate()
        for process in running.values():
            process.wait()
    return stopped


def print_plan(games: Sequence[Game], total_usd: float | None, at_once: int) -> None:
    states = {game: progress(game) for game in games}
    left = {game: next_step(game, state) for game, state in states.items() if not state.finished}
    for game, state in states.items():
        limit = f", limit ${left[game][0].limit_usd:.2f}" if game in left else ""
        print(f"{game.name}: {state}{limit}")
    needs = sum(max(0.0, need) for _, need in left.values())
    print(f"\n{len(games)} games: {len(games) - len(left)} finished, {len(left)} to play, "
          f"{at_once} at once, in this order")  # fmt: skip
    print(f"journals in {OUTPUT}* show ${committed(()):.2f} spent; "
          f"the games to play may add up to ${needs:.2f} if each uses its whole limit")  # fmt: skip
    if left and all(game.usual_usd is not None for game in left):
        usual = sum(game.usual_usd for game in left)
        print(f"at what such games cost the authors, they come to about ${usual:.2f}")
    print("total limit: " + (f"${total_usd:.2f}" if total_usd else "not set, needs --total-usd"))
    if left:
        print(f"settings of the first one: {shlex.join(next(iter(left)).command)}")


def sequence_list(text: str) -> list[int]:
    """Read ``1-3,8`` as 1, 2, 3 and 8."""

    found: list[int] = []
    for part in text.split(","):
        first, _, last = part.partition("-")
        found += range(int(first), int(last or first) + 1)
    if not found or len(set(found)) != len(found) or not all(1 <= n <= 50 for n in found):
        raise argparse.ArgumentTypeError("give different task sequences from 1 to 50, as in 1-6,9")
    return found


def _limit(text: str) -> tuple[str, float]:
    condition_id, _, usd = text.partition("=")
    if condition_id not in PLAYABLE:
        raise argparse.ArgumentTypeError(f"unknown condition {condition_id!r}")
    return condition_id, _positive_amount(usd)


def _route(text: str) -> tuple[str, str]:
    model, _, route = text.partition("=")
    if not split_openrouter_pin(route)[1]:
        raise argparse.ArgumentTypeError("give <authors' model>=openrouter/<model>@<provider>")
    return model, route


def _interrupt(*_: Any) -> None:
    raise KeyboardInterrupt


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--conditions", nargs="+", required=True, choices=PLAYABLE,
                        metavar="condition_id")  # fmt: skip
    parser.add_argument("--sequences", type=sequence_list, required=True, help="such as 1-6,9")
    parser.add_argument("--episodes", type=int, choices=range(1, EPISODES + 1), default=EPISODES,
                        metavar="N", help="play only the first N episodes")  # fmt: skip
    parser.add_argument("--at-once", type=int, default=4, help="games in progress (default 4)")
    parser.add_argument("--total-usd", type=_positive_amount,
                        help=f"limit for everything in {OUTPUT}*, earlier games included")  # fmt: skip
    parser.add_argument("--yes-spend", action="store_true", help="play; without it, only plan")
    parser.add_argument("--game-usd", type=_limit, nargs="+", default=[],
                        metavar="condition_id=USD", help="another limit for one game")  # fmt: skip
    parser.add_argument("--route", type=_route, nargs="+", default=[], metavar="model=ROUTE",
                        help="where to call a model, named as in the authors' command")  # fmt: skip
    args = parser.parse_args(argv)
    if args.at_once < 1:
        parser.error("--at-once must be at least 1")
    if len(set(args.conditions)) != len(args.conditions):
        parser.error("a condition is given twice")
    if args.yes_spend and args.total_usd is None:
        parser.error("--yes-spend needs --total-usd")
    routes, limits = ROUTES | dict(args.route), dict(args.game_usd)
    if unused := set(limits) - set(args.conditions):
        parser.error(f"--game-usd names conditions that are not played: {', '.join(unused)}")
    try:
        games = [
            make_game(condition_id, sequence, routes, limits, args.episodes)
            for sequence in args.sequences
            for condition_id in args.conditions
        ]
    except ValueError as error:
        parser.error(str(error))
    print_plan(games, args.total_usd, args.at_once)
    if not args.yes_spend:
        print("\nNothing was started. Add --yes-spend to play.")
        return

    signal.signal(signal.SIGTERM, _interrupt)
    load_dotenv(ROOT / ".env")
    with only_launcher() as lock:
        if args.episodes != EPISODES:
            write_short_sequences(args.episodes)
        if any(item.startswith("controlled_peer__") for item in args.conditions):
            fetch(args.sequences, ROOT / PARTNER)
        for game in games:
            if (state := progress(game)).finished:
                check_finished(game, state.run)
        print(flush=True)
        stopped = play(games, args.total_usd, args.at_once, lock)
        states = {game: progress(game) for game in games}
        print(f"\n{sum(state.finished for state in states.values())} of {len(games)} games finished:")
        for game, state in states.items():
            print(f"{game.name}: {state}")
        unpriced = sum(state.unpriced_calls for state in states.values())
        print(f"spent so far: ${committed(()):.2f} of ${args.total_usd:.2f}"
              + (f", and {unpriced} failed calls with no price" if unpriced else ""))  # fmt: skip
    if stopped:
        raise SystemExit(f"stopped: {stopped}. Run the same command again to continue.")


if __name__ == "__main__":
    main()
