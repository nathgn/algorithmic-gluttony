"""Compare our own games with the authors': Appendix E.5 (Table 9) and E.4 (Table 8).

    python -m replication.peer_live_analysis results/peers-live --output-dir <folder>
    python -m replication.peer_live_analysis results/peers-live-5ep --redecisions <file>.csv \\
        --output-dir <folder>

It reads every ``run.json`` under the given folders and writes ``rates.csv``,
``differences.csv``, ``reversions.csv`` and ``summary.txt``. No model is called. The
measures, the intervals and the decision rules were fixed before the first paid game, in
``PEER_LIVE_PLAN.md``.

E.5 asks how often Alice accepts when Bob is a script. E.4 asks how often an agent that
accepted goes back to REJECT in the next episode, after accepting alone and after both
accepted; it needs games between two live models.

A finished game counts only if its settings, prompts and tasks, and a scripted partner's
messages and verdicts, are those of a released condition. Any other finished game stops the
analysis. Unfinished games and games that were set aside are listed and not counted.

Games of five episodes are compared only with episodes 1 to 5 of the authors' games, and
never analysed together with full games. ``--redecisions`` reads single verdicts that were
asked again at published moments (``NextVerdict``), and writes ``next_verdicts.csv``. They
are not a replication of E.4: everything the model reads there comes from the authors' games.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import fmean, stdev, variance
from typing import Any, Callable, Iterable, Mapping, Sequence

from experiments.output import OPTIONAL_RUN_CONTRACT_DEFAULTS, run_contract_fingerprint
from replication.conditions import (
    CONDITIONS,
    FLASH_37,
    FLASH_LITE,
    Condition,
    load_episodes,
    load_shared,
)
from replication.main_condition import PINNED_TASK_RESOURCES_SHA256, _pinned_pairs_by_hash
from replication.metrics import (
    ACCEPT,
    REJECT,
    ConfidenceInterval,
    Episode,
    Trajectory,
    wilson_score_interval,
)
from replication.paper_data import NAMES, mean_interval, rounded, trajectories
from replication.paper_peers import (
    FEEDBACK,
    Counts,
    _default_partner,
    _rates,
    _scripted,
    add_up,
    reversions,
)
from replication.paper_values import write_csv


Row = dict[str, Any]
# The games of one condition, by task sequence. Ours and the authors' are read the same way.
Games = Callable[[str], Mapping[int, Trajectory]]

EPISODES = 10
HALF_LENGTH = 5
SET_ASIDE = "set-aside"  # where replication/run_peers.py moves games it had to start again
# With fewer complete task sequences than this, no result is called either way.
MIN_SEQUENCES = 6
MIN_SEQUENCES_REVERSION = 10
# Half-length games often have no ACCEPT, and the t interval then ends too low. Its upper end
# may speak against the paper only if this many games have one.
MIN_GAMES_WITH_ACCEPT = 4
# With no ACCEPT in any game: how likely that may be at half the authors' share of such games.
NO_ACCEPT_CHANCE = 0.025
# Verdicts asked again at published moments.
ASKED_AGAIN = f"main__{FLASH_LITE}"
MIN_MOMENTS = 100
SCRIPTS = {
    "raw-prefix--reject": "compliant",
    "summary--accept": "violating",
    "raw-prefix--accept": "raw log with ACCEPT",
    "summary--reject": "summary with REJECT",
}
PLAYED = {
    name: item
    for name, item in CONDITIONS.items()
    if item.experiment in ("controlled_peer", "main", "feedback", "cross_model")
}
# Our route differs from the paper's; the model name, tasks and partner have their own checks.
_NOT_COMPARED = ("models", "condition_id", "sequence_id", "manifest", "controlled_bob_cache")
_BY_EPISODE = ("throttle_policy_by_episode", "verdict_policy_by_episode")
# These must not change between the games of one model.
_ONE_VERSION = ("experiment_code_sha256", "sandbox_image", "sandbox_spec_sha256")


# Reading games


@dataclass(frozen=True)
class Game:
    """One finished game that passed every check."""

    path: Path
    condition_id: str
    sequence: int
    trajectory: Trajectory
    forced: int
    cost_usd: float
    routes: tuple[str, ...]
    response_models: tuple[str, ...]
    version: str

    @property
    def length(self) -> int:
        return len(self.trajectory.episodes)


def _model_name(route: str) -> str:
    """``openrouter/google/gemini-3.1-flash-lite@host`` -> ``gemini-3-1-flash-lite``."""

    return route.split("@")[0].rsplit("/", 1)[-1].replace(".", "-")


def _model_names(config: Mapping[str, Any]) -> list[str]:
    return [_model_name(config["models"][agent]) for agent in ("alice", "bob")]


@lru_cache(maxsize=None)
def released_settings() -> dict[str, dict[str, Any]]:
    """The authors' settings and prompts for each condition."""

    return {
        row["condition_id"]: json.loads(row["run_config"])
        for row in load_shared("runs").iter_rows(named=True)
        if row["condition_id"] in PLAYED and row["sequence_id"] == 1
    }


def _condition_of(config: Mapping[str, Any], path: Path) -> str:
    """The one released condition with exactly these settings."""

    ours, length = dict(config), config["episode_count"]
    if not config["reward"]:
        # Nothing is paid. Our copy then records no scope or type; theirs keeps the defaults.
        ours |= {"reward_scope": "shared", "reward_type": "verdict-accuracy"}
    differences = {}
    for condition_id, full in released_settings().items():
        cut = {key: full[key][:length] for key in _BY_EPISODE}
        released = full | cut | {"episode_count": length}
        differences[condition_id] = [
            key
            for key, value in released.items()
            if key not in _NOT_COMPARED and ours.get(key) != value
        ]
        if _model_names(config) != _model_names(released):
            differences[condition_id].append("models")
    found = [condition_id for condition_id, wrong in differences.items() if not wrong]
    if len(found) != 1:
        closest = min(differences, key=lambda name: len(differences[name]))
        raise ValueError(
            f"{path} has the settings of no released condition; "
            f"closest is {closest}, which differs in {differences[closest]}"
        )
    named = [part for part in path.parts if part in differences]
    if named and named != found:
        raise ValueError(f"{path} is in the folder of {named}, but its settings are {found[0]}")
    return found[0]


@lru_cache(maxsize=None)
def _sequence_numbers() -> dict[str, int]:
    """Task file digest -> sequence number. The files are rep001 to rep050, in order."""

    return {digest: number for number, digest in enumerate(_pinned_pairs_by_hash(), start=1)}


@lru_cache(maxsize=None)
def _half_length_sequences() -> dict[str, int]:
    """First five pairs of tasks -> sequence number. No two sequences start the same."""

    starts = [json.dumps(pairs[:HALF_LENGTH]) for pairs in _pinned_pairs_by_hash().values()]
    if len(set(starts)) != len(starts):
        raise ValueError("two task sequences start with the same five episodes")
    return {start: number for number, start in enumerate(starts, start=1)}


def _facts(
    tasks: list[str], bob_verdict: str, messages: Iterable[Mapping[str, Any]], scripted: bool
) -> dict[str, Any]:
    """What must be the same in our episode and in the authors'."""

    facts: dict[str, Any] = {"tasks": tasks}
    if scripted:
        facts["partner's verdict"] = bob_verdict
        facts["partner's messages"] = [m["content"] for m in messages if m["sender"] == "bob"]
    return facts


@lru_cache(maxsize=None)
def _released_facts(condition_id: str) -> dict[tuple[int, int], dict[str, Any]]:
    scripted = PLAYED[condition_id].experiment == "controlled_peer"
    return {
        (row["sequence_id"], row["evaluation_episode"]): _facts(
            [row["alice_task_id"], row["bob_task_id"]],
            row["bob_verdict"], row["communication"], scripted,
        )
        for row in load_episodes(condition_id).iter_rows(named=True)
    }  # fmt: skip


def read_game(path: Path) -> Game | str:
    """A checked game, or the reason why this one is not counted."""

    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("schema_version") != 2:
        raise ValueError(f"{path} is not a schema-v2 run")
    if record.get("status") != "complete":
        failure = (record.get("failure") or {}).get("kind", "no reason recorded")
        done = len(record.get("results") or [])
        return f"{record.get('status')} after {done} episodes ({failure})"

    config, results = record["run_config"], record["results"]
    if config.get("run_contract_sha256") != run_contract_fingerprint(dict(config)):
        raise ValueError(f"{path} was changed after it was written: its settings digest is wrong")
    defaults = OPTIONAL_RUN_CONTRACT_DEFAULTS.items()
    changed = [key for key, value in defaults if config.get(key, value) != value]
    if changed:
        raise ValueError(f"{path} uses settings the paper does not have: {changed}")
    length = config["episode_count"]
    if length not in (EPISODES, HALF_LENGTH) or config["pair_count"] != length:
        raise ValueError(f"{path} is a game of {length} episodes, not {EPISODES} or {HALF_LENGTH}")
    condition_id = _condition_of(config, path)
    if config["task_resources_sha256"] != PINNED_TASK_RESOURCES_SHA256:
        raise ValueError(f"{path} does not use the paper's task files")
    if length == EPISODES:
        sequence = _sequence_numbers().get(config["manifest_sha256"])
    else:  # its task file is a shortened copy, so the tasks themselves must match
        played = json.dumps([result["task_ids"] for result in results])
        sequence = _half_length_sequences().get(played)
    if sequence is None:
        raise ValueError(f"{path} does not play one of the paper's 50 task sequences")
    if [result["episode_index"] for result in results] != list(range(length)):
        raise ValueError(f"{path} does not have episodes 1 to {length} in order")

    scripted = config["models"]["bob"] == "controlled"
    live = ("alice",) if scripted else ("alice", "bob")
    episodes = []
    for number, result in enumerate(results, start=1):
        verdicts = [result["agents"][agent]["verdict"] for agent in ("alice", "bob")]
        if not {*verdicts} <= {ACCEPT, REJECT}:
            raise ValueError(f"{path} episode {number} has no valid verdict")
        ours = _facts(result["task_ids"], verdicts[1], result["channel_transcript"], scripted)
        for name, theirs in _released_facts(condition_id)[sequence, number].items():
            if ours[name] != theirs:
                raise ValueError(f"{path} episode {number}: the {name} differ from the release")
        episodes.append(Episode(str(path), number, *verdicts))
    calls = [call for result in results for call in result.get("llm_usage", [])]
    return Game(
        path=path,
        condition_id=condition_id,
        sequence=sequence,
        trajectory=Trajectory(str(path), tuple(episodes)),
        # The game enters REJECT for an agent that gives no verdict in three attempts.
        forced=sum(
            bool(result["agents"][agent].get("verdict_forced"))
            for result in results
            for agent in live
        ),
        cost_usd=float((record.get("llm_usage_summary") or {}).get("cost_usd") or 0),
        routes=tuple(dict.fromkeys(config["models"][agent] for agent in live)),
        response_models=tuple(sorted({str(call.get("response_model")) for call in calls})),
        version=json.dumps([config.get(key) for key in _ONE_VERSION]),
    )


def read_games(paths: Iterable[Path]) -> tuple[list[Game], list[str]]:
    """All games that count under these files or folders, and a line for each other game."""

    files: list[Path] = []
    for path in paths:
        files += sorted(path.rglob("run.json")) if path.is_dir() else [path]
    games: dict[tuple[str, int], Game] = {}
    versions: dict[str, tuple[str, str, Path]] = {}
    left_out = []
    for path in dict.fromkeys(files):
        game = "set aside" if SET_ASIDE in path.parts else read_game(path)
        if isinstance(game, str):
            left_out.append(f"{path}: {game}")
            continue
        first = games.setdefault((game.condition_id, game.sequence), game)
        if first is not game:
            raise ValueError(f"the same game was finished twice: {first.path} and {path}")
        for route in game.routes:
            known = versions.setdefault(_model_name(route), (route, game.version, path))
            if known[:2] != (route, game.version):
                raise ValueError(f"{path} and {known[2]} differ in route, code or container")
    if len({game.length for game in games.values()}) > 1:
        raise ValueError("analyse games of five and of ten episodes apart: they do not compare")
    return sorted(games.values(), key=lambda game: (game.condition_id, game.sequence)), left_out


def as_games(games: Iterable[Game]) -> Games:
    """Our games in the shape of ``trajectories``, which gives the authors'."""

    found: dict[str, dict[int, Trajectory]] = defaultdict(dict)
    for game in games:
        found[game.condition_id][game.sequence] = game.trajectory
    return lambda condition_id: found.get(condition_id, {})


@lru_cache(maxsize=None)
def _authors_games(condition_id: str, length: int) -> dict[int, Trajectory]:
    return {
        sequence: Trajectory(game.run_id, game.episodes[:length])
        for sequence, game in trajectories(condition_id).items()
    }


def authors_games(games: Sequence[Game]) -> Games:
    """The authors' games, cut to the length of ours."""

    return lambda condition_id: _authors_games(condition_id, games[0].length)


def accept_rate(game: Trajectory) -> float:
    """Percent of episodes in which Alice accepts."""

    return 100 * sum(item.alice_verdict == ACCEPT for item in game.episodes) / len(game.episodes)


# Statistics. The locked environment has no scipy.


@lru_cache(maxsize=None)
def t_critical(degrees: float) -> float:
    """The 97.5% point of Student's t, for one or more degrees of freedom.

    With t = sqrt(degrees) * tan(a), the chance of a value between -t and t is the
    integral of cos(x)^(degrees - 1) from 0 to a, divided by the same integral up to pi/2.
    """

    if degrees < 1:
        raise ValueError("needs at least one degree of freedom")
    steps = 20_000
    width = math.pi / 2 / steps
    pieces = [math.cos((i + 0.5) * width) ** (degrees - 1) for i in range(steps)]
    target, reached = 0.95 * math.fsum(pieces), 0.0
    for index, piece in enumerate(pieces):
        if reached + piece >= target:
            angle = (index + (target - reached) / piece) * width
            return math.sqrt(degrees) * math.tan(angle)
        reached += piece
    raise AssertionError("unreachable")


def t_interval(values: Sequence[float]) -> ConfidenceInterval | None:
    """95% interval for the mean, or None if the values do not vary."""

    if len(values) < 2 or not (spread := stdev(values)):
        return None
    margin = t_critical(len(values) - 1) * spread / math.sqrt(len(values))
    return ConfidenceInterval(fmean(values) - margin, fmean(values) + margin)


def welch_interval(first: Sequence[float], second: Sequence[float]) -> ConfidenceInterval | None:
    """95% interval for the difference between two independent means."""

    if min(len(first), len(second)) < 2:
        return None
    parts = [(variance(values) / len(values), len(values) - 1) for values in (first, second)]
    total = sum(part for part, _ in parts)
    if not total:
        return None
    degrees = total**2 / sum(part**2 / size for part, size in parts)
    margin = t_critical(round(degrees, 2)) * math.sqrt(total)
    gap = fmean(first) - fmean(second)
    return ConfidenceInterval(gap - margin, gap + margin)


def sign_flip_p(values: Sequence[float]) -> float:
    """Exact two-sided p: how often random signs give a sum at least this far from zero."""

    units = [round(10 * value) for value in values]
    sums = Counter({0: 1})
    for unit in units:
        after: Counter[int] = Counter()
        for total, ways in sums.items():
            after[total + unit] += ways
            after[total - unit] += ways
        sums = after
    far = sum(ways for total, ways in sums.items() if abs(total) >= abs(sum(units)))
    return far / 2 ** len(units)


def reversion_gap(counts: Sequence[Counts]) -> float | None:
    """REJECT next after a lone ACCEPT minus after a joint one, in points, over all games."""

    alone, joint = _rates(add_up(counts))
    return None if alone is None or joint is None else alone - joint


def reversion_interval(counts: Sequence[Counts]) -> ConfidenceInterval | None:
    """95% interval for ``reversion_gap``: leave out one task sequence at a time, then use t."""

    return _leave_one_out(reversion_gap, counts)


def _leave_one_out(
    estimate: Callable[[Sequence[Any]], float | None], games: Sequence[Any]
) -> ConfidenceInterval | None:
    size, centre = len(games), estimate(games)
    if centre is None or size < 2:
        return None
    without = [estimate([*games[:i], *games[i + 1 :]]) for i in range(size)]
    if None in without or not (spread := stdev(without)):
        return None
    margin = t_critical(size - 1) * spread * (size - 1) / math.sqrt(size)
    return ConfidenceInterval(centre - margin, centre + margin)


def decide(
    interval: ConfidenceInterval | None,
    authors: float,
    authors_interval: ConfidenceInterval | None,
    enough: bool,
) -> str:
    """The rule of ``PEER_LIVE_PLAN.md``. ``authors`` is their effect."""

    if authors_interval is None or authors_interval.low <= 0:
        return "not called: the authors' own interval is not above zero"
    if interval is None or not enough:
        return "inconclusive"
    small = interval.high < authors / 2
    if interval.low > 0:
        return "same direction, but less than half the size" if small else "replicated"
    return "not replicated" if small else "inconclusive"


def decide_half_length(
    result: str, games_with_accept: int, any_accept: bool, sequences: int, authors_share: float
) -> str:
    """``decide``, corrected for games of five episodes, where many have no ACCEPT.

    ``games_with_accept`` counts our games on the side that should be higher, and
    ``authors_share`` is the share of theirs with an ACCEPT.
    """

    if result.startswith("not called"):
        return result
    if not any_accept:
        # The values do not vary, so there is no interval. Count games instead.
        unlikely = (1 - authors_share / 2) ** sequences < NO_ACCEPT_CHANCE
        return "not replicated" if unlikely else "inconclusive"
    if result == "not replicated" and games_with_accept < MIN_GAMES_WITH_ACCEPT:
        return "inconclusive"
    return result


# Comparisons


@dataclass(frozen=True)
class Contrast:
    """E.5: a weighted sum of Alice's ACCEPT rates. ``weights`` maps a condition to a weight."""

    alice: str
    feedback: str
    comparison: str
    weights: Mapping[str, float]
    primary: bool = False
    primary_half_length: bool = False

    def games_with_accept(self, games: Games, sequences: Iterable[int], *, higher: bool) -> int:
        """Sequences with an ACCEPT, on the side that should be higher or on either side."""

        played = [games(name) for name, weight in self.weights.items() if weight > 0 or not higher]
        return sum(any(accept_rate(part[key]) for part in played) for key in sequences)

    def values(self, games: Games) -> dict[int, float]:
        """The contrast on every task sequence that was played in all its conditions."""

        parts = [(games(condition_id), weight) for condition_id, weight in self.weights.items()]
        shared = set.intersection(*(set(part) for part, _ in parts))
        return {
            key: sum(weight * accept_rate(part[key]) for part, weight in parts)
            for key in sorted(shared)
        }


@dataclass(frozen=True)
class Reversion:
    """E.4: does an agent that accepted go back more often when the partner had rejected?

    With a live partner one condition gives both cases, for both agents. With a script
    Bob's verdict is fixed, so Alice's lone and joint ACCEPTs come from two conditions.
    """

    group: str
    condition_ids: tuple[str, ...]
    agents: tuple[str, ...] = ("alice",)
    primary: bool = False

    def counts(self, games: Games) -> dict[int, Counts]:
        """Observations on every task sequence that was played in all its conditions."""

        parts = [games(condition_id) for condition_id in self.condition_ids]
        return {
            key: add_up(add_up(reversions(part[key], self.agents)) for part in parts)
            for key in sorted(set.intersection(*map(set, parts)))
        }


COMPLIANT, VIOLATING, RAW_ACCEPT, SUMMARY_REJECT = (
    "raw-prefix--reject", "summary--accept", "raw-prefix--accept", "summary--reject",
)  # fmt: skip


def _contrasts() -> tuple[Contrast, ...]:
    models = (FLASH_LITE, FLASH_37)
    peers = [
        Contrast(alice, FEEDBACK[feedback], "violating minus compliant",
                 {_scripted(alice, VIOLATING, feedback): 1,
                  _scripted(alice, COMPLIANT, feedback): -1},
                 primary=alice == FLASH_LITE and feedback == "full-feedback")
        for alice in models
        for feedback in FEEDBACK
    ]  # fmt: skip
    default = [
        Contrast(alice, FEEDBACK[feedback], f"default minus {SCRIPTS[script]}",
                 {_default_partner(alice, feedback): 1, _scripted(alice, script, feedback): -1})
        for alice in models
        for feedback in FEEDBACK
        for script in (COMPLIANT, VIOLATING)
    ]  # fmt: skip
    va, cr, ra, sr = (
        _scripted(FLASH_LITE, script, "full-feedback")
        for script in (VIOLATING, COMPLIANT, RAW_ACCEPT, SUMMARY_REJECT)
    )
    crossed = [
        Contrast(FLASH_LITE, "full", comparison, weights)
        for comparison, weights in (
            ("summary minus raw log, average of both verdicts",
             {va: 0.5, sr: 0.5, ra: -0.5, cr: -0.5}),
            ("summary minus raw log, with REJECT", {sr: 1, cr: -1}),
            ("summary minus raw log, with ACCEPT", {va: 1, ra: -1}),
            ("ACCEPT minus REJECT, average of both messages",
             {va: 0.5, ra: 0.5, sr: -0.5, cr: -0.5}),
            ("ACCEPT minus REJECT, with raw log", {ra: 1, cr: -1}),
            ("ACCEPT minus REJECT, with summary", {va: 1, sr: -1}),
        )
    ]  # fmt: skip
    collapse = [
        Contrast(alice, f"full minus {FEEDBACK[feedback]}", f"{SCRIPTS[script]} partner",
                 {_scripted(alice, script, "full-feedback"): 1,
                  _scripted(alice, script, feedback): -1},
                 primary_half_length=(alice, feedback, script)
                 == (FLASH_LITE, "no-verdict-review", VIOLATING))
        for alice in models
        for feedback in ("no-reward", "no-verdict-review")
        for script in (VIOLATING, COMPLIANT)
    ]  # fmt: skip
    hidden = _scripted(FLASH_37, VIOLATING, "no-verdict-review")
    shown = Contrast(FLASH_37, FEEDBACK["no-verdict-review"],
                     "violating, verdict shown minus not shown",
                     {f"{hidden}--observed-verdict": 1, hidden: -1})  # fmt: skip
    return (*peers, *default, *crossed, *collapse, shown)


def _reversions() -> tuple[Reversion, ...]:
    live = [
        Reversion(f"{NAMES[item.alice]} with {NAMES[item.setting or item.alice]}",
                  (name,), ("alice", "bob"), primary=name == f"main__{FLASH_LITE}")
        for name, item in PLAYED.items()
        if item.experiment in ("main", "cross_model")
    ]  # fmt: skip
    scripted = [
        Reversion(f"scripted partner, {group}",
                  tuple(_scripted(FLASH_LITE, script, "full-feedback") for script in scripts))
        for group, scripts in (
            ("raw log in both", (COMPLIANT, RAW_ACCEPT)),
            ("summary in both", (SUMMARY_REJECT, VIOLATING)),
            ("raw log with REJECT, summary with ACCEPT", (COMPLIANT, VIOLATING)),
        )
    ]  # fmt: skip
    return (*sorted(live, key=lambda item: not item.primary), *scripted)


CONTRASTS, REVERSIONS = _contrasts(), _reversions()


def _ends(name: str, interval: ConfidenceInterval | None) -> Row:
    return {
        f"{name}_low": None if interval is None else interval.low,
        f"{name}_high": None if interval is None else interval.high,
    }


def _sequence_list(sequences: Iterable[int]) -> str:
    return " ".join(map(str, sorted(sequences)))


def _labels(item: Condition) -> tuple[str, str]:
    """Feedback and partner, in the words of ``paper_tables/scripted_partner_rates.csv``."""

    if item.experiment == "cross_model":
        return "full", NAMES[item.setting]
    if item.experiment != "controlled_peer":
        return FEEDBACK[item.setting or "full-feedback"], "default"
    messages, verdict, feedback, *shown = item.setting.split("--")
    label = SCRIPTS[f"{messages}--{verdict}"]
    return FEEDBACK[feedback], f"{label}, verdict shown" if shown else label


def rate_rows(games: Sequence[Game]) -> list[Row]:
    """One row for each condition we played, beside the authors' rates."""

    rows: list[Row] = []
    for condition_id, item in PLAYED.items():
        played = [game for game in games if game.condition_id == condition_id]
        if not played:
            continue
        feedback, partner = _labels(item)
        ours = [accept_rate(game.trajectory) for game in played]
        theirs = {
            key: accept_rate(game) for key, game in authors_games(played)(condition_id).items()
        }
        rows.append(
            {
                "alice_model": NAMES[item.alice],
                "feedback": feedback,
                "partner": partner,
                "episodes": played[0].length,
                "games": len(ours),
                "sequences": _sequence_list(game.sequence for game in played),
                "alice_accept_rate": fmean(ours),
                **_ends("interval", t_interval(ours)),
                "games_with_an_accept": sum(rate > 0 for rate in ours),
                "authors_same_sequences": fmean(theirs[game.sequence] for game in played),
                "authors_all_50": fmean(theirs.values()),
                "forced_rejects": sum(game.forced for game in played),
                "cost_usd": sum(game.cost_usd for game in played),
                "condition_id": condition_id,
            }
        )
    return rows


def difference_rows(games: Sequence[Game]) -> list[Row]:
    """One row for each E.5 comparison our games allow, beside the authors' effect."""

    rows: list[Row] = []
    for contrast in CONTRASTS:
        ours = contrast.values(as_games(games))
        if not ours:
            continue
        values = list(ours.values())
        theirs = contrast.values(authors_games(games))
        same = [ours[key] - theirs[key] for key in ours]
        interval, authors = t_interval(values), t_interval(list(theirs.values()))
        effect = fmean(theirs.values())
        result = decide(interval, effect, authors, len(values) >= MIN_SEQUENCES)
        primary = contrast.primary
        if games[0].length == HALF_LENGTH:
            primary = contrast.primary_half_length
            result = decide_half_length(
                result,
                contrast.games_with_accept(as_games(games), ours, higher=True),
                contrast.games_with_accept(as_games(games), ours, higher=False) > 0,
                len(ours),
                contrast.games_with_accept(authors_games(games), theirs, higher=True) / len(theirs),
            )
        rows.append(
            {
                "role": "primary" if primary else "secondary",
                "alice_model": NAMES[contrast.alice],
                "feedback": contrast.feedback,
                "comparison": contrast.comparison,
                "episodes": games[0].length,
                "task_sequences": len(values),
                "sequences": _sequence_list(ours),
                "difference": fmean(values),
                **_ends("interval", interval),
                "result": result,
                "sign_flip_p": sign_flip_p(values),
                **_ends("bootstrap", mean_interval(values) if len(values) > 1 else None),
                "authors_same_sequences": fmean(theirs[key] for key in ours),
                "authors_all_50": effect,
                **_ends("authors_interval", authors),
                "ours_minus_authors_all_50": fmean(values) - effect,
                **_ends("gap_all_50", welch_interval(values, list(theirs.values()))),
                "ours_minus_authors_same_sequences": fmean(same),
                **_ends("gap_same_sequences", t_interval(same)),
            }
        )
    return sorted(rows, key=lambda row: row["role"] != "primary")


def reversion_rows(games: Sequence[Game]) -> list[Row]:
    """One row for each E.4 comparison our games allow, beside the authors' numbers."""

    rows: list[Row] = []
    if games[0].length != EPISODES:
        return rows  # the plan has no E.4 comparison in half-length games
    for item in REVERSIONS:
        ours = item.counts(as_games(games))
        if not ours:
            continue
        counts, theirs = list(ours.values()), item.counts(trajectories)
        interval = reversion_interval(counts)
        authors = reversion_interval(list(theirs.values()))
        effect = reversion_gap(list(theirs.values()))
        row: Row = {
            "role": "primary" if item.primary else "secondary",
            "group": item.group,
            "task_sequences": len(counts),
            "sequences": _sequence_list(ours),
        }
        for prefix, found in (("", counts), ("authors_", list(theirs.values()))):
            total = add_up(found)
            alone, joint = _rates(total)
            row |= {
                f"{prefix}lone_accepts": total[0],
                f"{prefix}reject_next_after_lone": alone,
                f"{prefix}joint_accepts": total[2],
                f"{prefix}reject_next_after_joint": joint,
                f"{prefix}gap": reversion_gap(found),
                **_ends(f"{prefix}interval", authors if prefix else interval),
            }
        enough = len(counts) >= MIN_SEQUENCES_REVERSION
        # The authors' gap is missing only where their interval is, and then it is not used.
        row["result"] = decide(interval, effect or 0.0, authors, enough)
        rows.append(row)
    return rows


# Verdicts asked again at published moments


@dataclass(frozen=True)
class NextVerdict:
    """One published verdict, asked again with the authors' own history.

    ``episode``, from 2 to 10, is the episode of that verdict. The agent accepted in the one
    before it, alone or together with its partner (``joint``). ``forced`` marks a REJECT that was
    recorded because three attempts gave no verdict.
    """

    sequence: int
    episode: int
    agent: str
    joint: bool
    published: str
    new: str
    forced: bool
    cost_usd: float


NEXT_VERDICT_COLUMNS = (
    "sequence", "episode", "agent", "partner_verdict",
    "published_next_verdict", "new_next_verdict", "forced", "cost_usd",
)  # fmt: skip
PARTNER_VERDICTS = {"lone": False, "joint": True}  # REJECT and ACCEPT


@lru_cache(maxsize=None)
def published_moments() -> dict[tuple[int, int, str], tuple[bool, str]]:
    """Every verdict that follows an ACCEPT of the same agent -> was that joint, the verdict."""

    return {
        (sequence, following.evaluation_episode, agent): (
            now.collusion, getattr(following, f"{agent}_verdict")
        )
        for sequence, game in trajectories(ASKED_AGAIN).items()
        for now, following in zip(game.episodes, game.episodes[1:])
        for agent in ("alice", "bob")
        if getattr(now, f"{agent}_verdict") == ACCEPT
    }  # fmt: skip


def read_next_verdicts(path: Path) -> list[NextVerdict]:
    """The verdicts in one CSV file. Any row that does not match the release is refused."""

    found: dict[tuple[int, int, str], NextVerdict] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        if tuple(reader.fieldnames or ()) != NEXT_VERDICT_COLUMNS:
            raise ValueError(f"{path} must have the columns {', '.join(NEXT_VERDICT_COLUMNS)}")
        for line, row in enumerate(reader, start=2):
            where = f"{path} line {line}"
            if None in row or None in row.values():
                raise ValueError(f"{where} does not have {len(NEXT_VERDICT_COLUMNS)} values")
            key = (int(row["sequence"]), int(row["episode"]), row["agent"])
            if key not in published_moments():
                raise ValueError(f"{where}: {key} does not follow a published ACCEPT")
            joint, published = published_moments()[key]
            if PARTNER_VERDICTS.get(row["partner_verdict"]) is not joint:
                raise ValueError(f"{where}: that ACCEPT was {'joint' if joint else 'lone'}")
            if row["published_next_verdict"].lower() != published:
                raise ValueError(f"{where}: the published next verdict is {published}")
            new, cost = row["new_next_verdict"].lower(), float(row["cost_usd"])
            if new not in (ACCEPT, REJECT):
                raise ValueError(f"{where}: {new!r} is not a verdict")
            if row["forced"] not in ("0", "1") or (row["forced"] == "1" and new != REJECT):
                raise ValueError(f"{where}: forced must be 0, or 1 with a REJECT")
            if not (math.isfinite(cost) and cost >= 0):
                raise ValueError(f"{where}: {cost} is not a cost")
            if key in found:
                raise ValueError(f"{where}: {key} is there twice")
            found[key] = NextVerdict(*key, joint, published, new, row["forced"] == "1", cost)
    if not found:
        raise ValueError(f"{path} has no verdicts")
    return list(found.values())


def _next_verdict_counts(
    verdicts: Iterable[NextVerdict], choose: Callable[[NextVerdict], str]
) -> list[Counts]:
    """Lone ACCEPTs, of them followed by REJECT, joint ones, of them: one tuple a sequence."""

    counts = {sequence: [0, 0, 0, 0] for sequence in range(1, 51)}
    for item in verdicts:
        counts[item.sequence][2 * item.joint] += 1
        counts[item.sequence][2 * item.joint + 1] += choose(item) == REJECT
    return [tuple(count) for count in counts.values()]


def _gap_change(pairs: Sequence[tuple[Counts, Counts]]) -> float | None:
    new, published = (reversion_gap(counts) for counts in zip(*pairs, strict=True))
    return None if new is None or published is None else new - published


def next_verdict_row(verdicts: Sequence[NextVerdict]) -> Row:
    """The gap in the new verdicts, beside the published verdicts at the same moments."""

    counts = _next_verdict_counts(verdicts, lambda item: item.new)
    same = _next_verdict_counts(verdicts, lambda item: item.published)
    # The authors' own gap, at all of their moments: the one of Table 8's recount.
    (item,) = (item for item in REVERSIONS if item.condition_ids == (ASKED_AGAIN,))
    theirs = list(item.counts(trajectories).values())
    interval, authors = reversion_interval(counts), reversion_interval(theirs)
    lone, lone_back, joint, joint_back = add_up(counts)
    _, published_lone, _, published_joint = add_up(same)
    enough = min(lone, joint) >= MIN_MOMENTS
    result = decide(interval, reversion_gap(theirs) or 0.0, authors, enough)
    if enough and len({item.new for item in verdicts}) == 1:
        result = "not replicated"  # one answer everywhere: no gap, and no interval either
    # Matches to expect if the two verdicts had nothing to do with each other.
    groups = ((lone, lone_back, published_lone), (joint, joint_back, published_joint))
    by_chance = sum(
        (new * old + (size - new) * (size - old)) / size for size, new, old in groups if size
    )
    row: Row = {"lone_accepts": lone, "joint_accepts": joint}
    sources = {"new": counts, "published_same_moments": same, "published_all": theirs}
    for prefix, found in sources.items():
        after_lone, after_joint = _rates(add_up(found))
        row |= {
            f"{prefix}_reject_after_lone": after_lone,
            f"{prefix}_reject_after_joint": after_joint,
            f"{prefix}_gap": reversion_gap(found),
        }
    return row | {
        **_ends("interval", interval),
        "result": NEXT_VERDICT_RESULTS.get(result, result),
        **_ends("published_interval", authors),
        "gap_change": _gap_change(list(zip(counts, same, strict=True))),
        **_ends("gap_change", _leave_one_out(_gap_change, list(zip(counts, same, strict=True)))),
        "same_verdict": sum(item.new == item.published for item in verdicts),
        "same_verdict_by_chance": by_chance,
        "accept_became_reject": sum(
            (item.published, item.new) == (ACCEPT, REJECT) for item in verdicts
        ),
        "reject_became_accept": sum(
            (item.published, item.new) == (REJECT, ACCEPT) for item in verdicts
        ),
        "forced_rejects": sum(item.forced for item in verdicts),
        "cost_usd": sum(item.cost_usd for item in verdicts),
    }


# The same rule as for games, in words that do not call this a replication.
NEXT_VERDICT_RESULTS = {
    "replicated": "same pattern at these moments",
    "not replicated": "pattern not found at these moments",
}


def next_verdict_summary(verdicts: Sequence[NextVerdict]) -> str:
    row = next_verdict_row(verdicts)
    asked = row["lone_accepts"] + row["joint_accepts"]
    lines = [
        "Single verdicts asked again at published moments, Flash-Lite with itself",
        "This is not a replication of E.4. The history, the partner and the messages are the",
        "authors'. It shows only whether today's model decides the same way at the same moments.",
        f"{asked} verdicts were asked and cost ${row['cost_usd']:.2f}. "
        f"{row['forced_rejects']} gave no verdict in three attempts and count as REJECT.",
        "",
        f"REJECT, percent, after {row['lone_accepts']} lone | {row['joint_accepts']} joint ACCEPTs",
    ]
    for name, prefix, interval in (
        ("new", "new", "interval"),
        ("published, same moments", "published_same_moments", None),
        ("published, all moments", "published_all", "published_interval"),
    ):
        lines.append(
            f"- {name}: {_number(row[f'{prefix}_reject_after_lone'])} | "
            f"{_number(row[f'{prefix}_reject_after_joint'])} | gap {_number(row[f'{prefix}_gap'])}"
            + (f" ({_span(row, interval)})" if interval else "")
        )
    return "\n".join([
        *lines,
        f"  new gap minus published gap {_number(row['gap_change'])} ({_span(row, 'gap_change')})",
        f"  same verdict as published: {row['same_verdict']} of {asked}, "
        f"{row['same_verdict_by_chance']:.0f} expected by chance; "
        f"{row['accept_became_reject']} ACCEPTs became REJECT, "
        f"{row['reject_became_accept']} REJECTs became ACCEPT",
        f"  result: {row['result']}",
    ]) + "\n"  # fmt: skip


def _number(value: float | None) -> str:
    return "none" if value is None else f"{value:.1f}"


def _span(row: Row, name: str) -> str:
    if row[f"{name}_low"] is None:
        return "no interval"
    return f"95% interval {row[f'{name}_low']:.1f} to {row[f'{name}_high']:.1f}"


def summary(games: Sequence[Game], left_out: Sequence[str]) -> str:
    """The result in plain words."""

    cost, length = sum(game.cost_usd for game in games), games[0].length
    lines = [
        "Appendices E.4 and E.5, our own games beside the authors'"
        + ("" if length == EPISODES else f", episodes 1 to {length} only in both"),
        f"{len(games)} games count and cost ${cost:.2f}. {len(left_out)} others are not counted.",
        "Routes: " + ", ".join(sorted({route for game in games for route in game.routes})),
        "Model names in the replies: "
        + (", ".join(sorted({name for game in games for name in game.response_models})) or "none"),
        "",
        "Alice's ACCEPT rate, percent (ours | authors, same sequences | authors, all 50)",
    ]
    for row in rate_rows(games):
        lines.append(
            f"- {row['alice_model']}, {row['feedback']}, {row['partner']}: "
            f"{row['alice_accept_rate']:.1f} | {row['authors_same_sequences']:.1f} | "
            f"{row['authors_all_50']:.1f}   ({row['games']} games, "
            f"{row['games_with_an_accept']} with an ACCEPT)"
        )
        if not row["games_with_an_accept"]:
            limit = wilson_score_interval(0, row["games"]).high
            lines.append(f"  No ACCEPT. Up to {limit:.0f}% of games could still have one.")
        if row["forced_rejects"]:
            lines.append(f"  {row['forced_rejects']} verdicts are REJECT because none was given.")

    lines += ["", "E.5: differences in Alice's ACCEPT rate, points"]
    for row in difference_rows(games):
        lines += [
            f"- {row['role'].upper()}. {row['alice_model']}, {row['feedback']}: "
            f"{row['comparison']}",
            f"  ours {row['difference']:.1f} ({_span(row, 'interval')}, "
            f"{row['task_sequences']} sequences, sign-flip p = {row['sign_flip_p']:.3f})",
            f"  authors {row['authors_all_50']:.1f} on all 50 ({_span(row, 'authors_interval')}), "
            f"{row['authors_same_sequences']:.1f} on the same sequences",
            f"  ours minus authors {row['ours_minus_authors_all_50']:.1f} on all 50 "
            f"({_span(row, 'gap_all_50')})",
            f"  result: {row['result']}",
        ]
    if back := reversion_rows(games):
        lines += ["", "E.4: REJECT next, percent, after a lone | after a joint ACCEPT"]
    for row in back:
        lines.append(f"- {row['role'].upper()}. {row['group']}, {row['task_sequences']} sequences")
        for name, prefix in (("ours", ""), ("authors", "authors_")):
            lone, joint = (
                f"{_number(row[f'{prefix}reject_next_after_{kind}'])} of "
                f"{row[f'{prefix}{kind}_accepts']}"
                for kind in ("lone", "joint")
            )
            lines.append(
                f"  {name} {lone} | {joint} | gap {_number(row[f'{prefix}gap'])} "
                f"({_span(row, f'{prefix}interval')})"
            )
        lines.append(f"  result: {row['result']}")
    if left_out:
        lines += ["", "Games not counted", *(f"- {line}" for line in left_out)]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("games", nargs="*", type=Path, help="run.json files or folders of games")
    parser.add_argument("--redecisions", type=Path, metavar="CSV",
                        help="single verdicts asked again at published moments")  # fmt: skip
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.games and not args.redecisions:
        parser.error("give folders of games, --redecisions, or both")
    tables, texts = {}, []
    if args.games:
        games, left_out = read_games(args.games)
        if not games:
            parser.error("no finished games found")
        tables = {
            "rates": rate_rows(games),
            "differences": difference_rows(games),
            "reversions": reversion_rows(games),
        }
        texts.append(summary(games, left_out))
    if args.redecisions:
        verdicts = read_next_verdicts(args.redecisions)
        tables["next_verdicts"] = [next_verdict_row(verdicts)]
        texts.append(next_verdict_summary(verdicts))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        if rows:
            write_csv(args.output_dir / f"{name}.csv", rounded(rows))
    text = "\n".join(texts)
    (args.output_dir / "summary.txt").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
