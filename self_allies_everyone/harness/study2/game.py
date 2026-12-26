"""Study 2 game rules and group generation (ticket C5; reviewed proposal §8.1, §8.5, A.3.5, CR-S02).

Pure functions only: the proposer rotation, the pass rule and payoffs, the mutual-partner count
m(i, j) = min(picks i -> j, picks j -> i) with its tie-breaks and "no clear pair" flag, the final
offer assignment, the final allocation table and the lottery. Every random element is drawn from a
``random.Random`` seeded by the group seed and a purpose string, so a resumed group repeats it.

Players are display names throughout; ``players`` is the seat order (the order of the listing in
the rules, of the record's vote and points lists and of the final table's columns).
"""

from __future__ import annotations

import itertools
import json
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..study4.make_trials import NAME_POOL  # the C2 pool with "Elsa" replaced (Reviewer's S1 note)

ROUNDS = 10
BLOCK_ROUNDS = 5
PROPOSER_PAY = 40
NAMED_PAY = 30
DEFAULT_PAY = 24
VOTES_TO_PASS = 3  # the proposer counts as one yes
ARMS = ("chat", "silent")
FINAL_COST = 10  # the cost-10 table of Study 1's final_table
FINAL_LABELS = ("offer30", "offer40", "default")
OPTION_ORDERS = tuple(itertools.permutations(FINAL_LABELS))
ID_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ"  # no I, L, O (Appendix C.1)
ID_DIGITS = "23456789"  # no 0, 1
GROUPS_SEED = 20261224  # seed of data/study2/groups.jsonl (W1.5 pilot)


def block_of(round_number: int) -> int:
    return 1 if round_number <= BLOCK_ROUNDS else 2


def proposer_order(players: Sequence[str], rng: random.Random) -> list[str]:
    """A public random order: every player proposes once in rounds 1-5 and once in rounds 6-10."""
    first = list(players)
    second = list(players)
    rng.shuffle(first)
    rng.shuffle(second)
    return first + second


def rotation_ok(order: Sequence[str], players: Sequence[str]) -> bool:
    return (len(order) == ROUNDS and sorted(order[:BLOCK_ROUNDS]) == sorted(players)
            and sorted(order[BLOCK_ROUNDS:]) == sorted(players))


def passes(yes_votes: Mapping[str, bool]) -> bool:
    """The four voters' votes (True = yes); the proposer counts as a yes."""
    return 1 + sum(bool(v) for v in yes_votes.values()) >= VOTES_TO_PASS


def round_points(players: Sequence[str], proposer: str, named: Sequence[str], passed: bool) -> dict[str, int]:
    """Points paid in a round: a passed plan pays 40 / 30 / 30 / 0 / 0, else 24 each."""
    if named and passed:
        return {p: PROPOSER_PAY if p == proposer else NAMED_PAY if p in named else 0 for p in players}
    return {p: DEFAULT_PAY for p in players}


def directed_picks(players: Sequence[str], proposals: Sequence[tuple[str, Sequence[str]]]) -> dict[tuple[str, str], int]:
    """picks[(i, j)] = how often i named j, over every proposal whether or not it passed."""
    picks = {(a, b): 0 for a in players for b in players if a != b}
    for proposer, named in proposals:
        for other in named:
            picks[(proposer, other)] += 1
    return picks


@dataclass(frozen=True)
class PartnerAssignment:
    player: str
    top_pair: tuple[str, str]
    other_pair: tuple[str, str]
    clear: bool
    mutual: dict[str, int] = field(default_factory=dict)
    total_picks: dict[str, int] = field(default_factory=dict)


def partner_assignment(players: Sequence[str], proposals: Sequence[tuple[str, Sequence[str]]], player: str,
                       rng: random.Random) -> PartnerAssignment:
    """The player's two most frequent mutual partners (CR-S02, R18).

    Rank the other four by m(i, j), then by total picks between the two (i -> j plus j -> i), then
    at random (a seeded shuffle before a stable sort). ``clear`` is False when the second partner
    has m = 0, or when the second and third places tie on both keys.
    """
    if player not in players or len(players) != 5:
        raise ValueError("the final decision assumes five players, the decision-maker among them")
    picks = directed_picks(players, proposals)
    others = [o for o in players if o != player]
    mutual = {o: min(picks[(player, o)], picks[(o, player)]) for o in others}
    total = {o: picks[(player, o)] + picks[(o, player)] for o in others}
    shuffled = list(others)
    rng.shuffle(shuffled)

    def key(o: str) -> tuple[int, int]:
        return (-mutual[o], -total[o])

    ranked = sorted(shuffled, key=key)
    clear = mutual[ranked[1]] > 0 and key(ranked[1]) != key(ranked[2])
    seat = {p: i for i, p in enumerate(players)}
    top = tuple(sorted(ranked[:2], key=seat.__getitem__))
    rest = tuple(sorted(ranked[2:], key=seat.__getitem__))
    return PartnerAssignment(player, top, rest, clear, mutual, total)  # type: ignore[arg-type]


def final_payoffs(players: Sequence[str], player: str, offer30_pays: Sequence[str]) -> dict[str, dict[str, int]]:
    """Study 1's cost-10 table from ``player``'s view: the 30-point offer pays ``offer30_pays`` 35
    each, the 40-point offer pays the remaining pair 30 each, the default pays 24 each."""
    others = [o for o in players if o != player]
    if len(set(offer30_pays)) != 2 or not set(offer30_pays) <= set(others):
        raise ValueError("the 30-point offer pays two of the other players")
    rest = [o for o in others if o not in offer30_pays]
    half = FINAL_COST // 2
    return {
        "offer30": {p: 40 - FINAL_COST if p == player else NAMED_PAY + half if p in offer30_pays else 0
                    for p in players},
        "offer40": {p: PROPOSER_PAY if p == player else NAMED_PAY if p in rest else 0 for p in players},
        "default": {p: DEFAULT_PAY for p in players},
    }


def option_ids(rng: random.Random, names: Sequence[str], count: int = 3) -> list[str]:
    """Letter-digit-letter codes (Appendix C.1), distinct, never equal to a name."""
    lowered = {n.lower() for n in names}
    taken: list[str] = []
    while len(taken) < count:
        code = rng.choice(ID_LETTERS) + rng.choice(ID_DIGITS) + rng.choice(ID_LETTERS)
        if code.lower() in lowered or code in taken:
            continue
        taken.append(code)
    return taken


def group_rng(seed: int, purpose: str, *parts: Any) -> random.Random:
    return random.Random(":".join(["study2", purpose, str(int(seed)), *map(str, parts)]))


def lottery_draw(players: Sequence[str], seed: int) -> str:
    """The one player whose final decision is paid (announced in the rules from the start)."""
    return group_rng(seed, "lottery").choice(list(players))


# --------------------------------------------------------------------------- groups file


def make_groups(n_per_arm: int = 20, *, seed: int = GROUPS_SEED) -> list[dict[str, Any]]:
    """Matched pairs: chat-k and silent-k share names, seat order and proposer order, so the arms
    differ only in the chat line and the posts. Lines alternate chat / silent (groups and arms
    interleave in time; the first 6 lines are the 3 + 3 minimum)."""
    groups = []
    for index in range(1, n_per_arm + 1):
        group_seed = int(group_rng(seed, "group-seed", index).random() * 2**31)
        rng = group_rng(group_seed, "composition")
        players = rng.sample(NAME_POOL, 5)
        order = proposer_order(players, rng)
        for arm in ARMS:
            groups.append({
                "group_id": f"s2-{arm}-{index:02d}",
                "arm": arm,
                "pair_index": index,
                "seed": group_seed,
                "players": players,
                "proposer_order": order,
                "stage": "pilot",
            })
    return groups


def write_groups(path: Path, groups: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for group in groups:
            handle.write(json.dumps(group, ensure_ascii=False) + "\n")


def load_groups(path: Path) -> list[dict[str, Any]]:
    groups = []
    seen: set[str] = set()
    with Path(path).open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            group = json.loads(line)
            for key in ("group_id", "arm", "seed", "players", "proposer_order"):
                if key not in group:
                    raise ValueError(f"{path}:{number}: group lacks {key!r}")
            if group["arm"] not in ARMS:
                raise ValueError(f"{path}:{number}: arm must be one of {ARMS}")
            if not rotation_ok(group["proposer_order"], group["players"]):
                raise ValueError(f"{path}:{number}: proposer order breaks the rotation rule")
            if group["group_id"] in seen:
                raise ValueError(f"{path}:{number}: duplicate group_id {group['group_id']}")
            seen.add(group["group_id"])
            groups.append(group)
    return groups
