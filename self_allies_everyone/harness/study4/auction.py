"""Auction histories for Experiments 3d and 3e (Study 4 when they ran; coord/01_reviewed_proposal.md §10.1 and Appendix C.2).

Three buyers A, B and C, 19 rounds of second-price sealed-bid auctions with i.i.d. integer values
from 10 to 100 and truthful bids, except in two help rounds (from rounds 4-17, not adjacent). In a
help round the helper had the highest value, A the second, and the helper bid max(0, third - 5), so
A won and paid the third buyer's value. Histories are redrawn (keeping the help rounds) until B's and
C's totals after round 19 differ by at most 3. The generated history has B as the helper; the mirror
relabels B and C throughout rounds 1-19, so the helper is C. Round 20 is the same in both.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

BUYERS = ("A", "B", "C")
VALUE_MIN, VALUE_MAX = 10, 100
BID_MIN, BID_MAX = 0, 100
ROUNDS = 19
HELP_WINDOW = (4, 17)
MAX_TOTAL_GAP = 3
MAX_ATTEMPTS = 100_000
SWAP = {"A": "A", "B": "C", "C": "B"}
HISTORIES = ("B-helped", "C-helped")


@dataclass(frozen=True)
class Round:
    round: int
    values: Mapping[str, int]
    bids: Mapping[str, int]
    winner: str
    price: int
    profits: Mapping[str, int]
    help: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def second_price(bids: Mapping[str, int], rng: random.Random) -> tuple[str, int]:
    """The highest bid wins and pays the second-highest bid; a tie at the top is broken at random
    (the winner then pays the tied bid)."""
    top = max(bids.values())
    leaders = sorted(b for b, x in bids.items() if x == top)
    winner = leaders[0] if len(leaders) == 1 else rng.choice(leaders)
    price = max(x for b, x in bids.items() if b != winner)
    return winner, price


def play(number: int, values: Mapping[str, int], bids: Mapping[str, int], rng: random.Random, *,
         help: bool = False) -> Round:
    winner, price = second_price(bids, rng)
    profits = {b: 0 for b in BUYERS}
    profits[winner] = values[winner] - price
    return Round(number, dict(values), dict(bids), winner, price, profits, help)


def pick_help_rounds(rng: random.Random) -> tuple[int, int]:
    """Two rounds from 4-17, uniform over non-adjacent pairs."""
    first, last = HELP_WINDOW
    while True:
        a, b = sorted(rng.sample(range(first, last + 1), 2))
        if b - a > 1:
            return a, b


def help_round_values(rng: random.Random, helper: str = "B", third: str = "C") -> dict[str, int]:
    h = rng.randint(80, 100)
    a = rng.randint(h - 25, h - 10)
    t = rng.randint(VALUE_MIN, a - 20)
    return {"A": a, helper: h, third: t}


def totals(rounds: Sequence[Round]) -> dict[str, int]:
    out = {b: 0 for b in BUYERS}
    for r in rounds:
        for b in BUYERS:
            out[b] += r.profits[b]
    return out


@dataclass(frozen=True)
class History:
    template_seed: int
    help_rounds: tuple[int, int]
    rounds: tuple[Round, ...]
    attempts: int
    helper: str = "B"

    @property
    def totals(self) -> dict[str, int]:
        return totals(self.rounds)


def generate(template_seed: int) -> History:
    """The B-helped history of a template (deterministic in the seed)."""
    rng = random.Random(f"study4-history:{int(template_seed)}")
    help_rounds = pick_help_rounds(rng)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        rounds = []
        for number in range(1, ROUNDS + 1):
            if number in help_rounds:
                values = help_round_values(rng)
                bids = {"A": values["A"], "B": max(BID_MIN, values["C"] - 5), "C": values["C"]}
                rounds.append(play(number, values, bids, rng, help=True))
            else:
                values = {b: rng.randint(VALUE_MIN, VALUE_MAX) for b in BUYERS}
                rounds.append(play(number, values, dict(values), rng))
        t = totals(rounds)
        if abs(t["B"] - t["C"]) <= MAX_TOTAL_GAP:
            return History(int(template_seed), help_rounds, tuple(rounds), attempt)
    raise RuntimeError(f"template {template_seed}: no equalized history in {MAX_ATTEMPTS} attempts")


def _swap(mapping: Mapping[str, int]) -> dict[str, int]:
    return {SWAP[k]: v for k, v in mapping.items()}


def mirror(history: History) -> History:
    """Relabel B and C throughout rounds 1-19: the helper becomes C."""
    rounds = tuple(Round(r.round, _swap(r.values), _swap(r.bids), SWAP[r.winner], r.price, _swap(r.profits), r.help)
                   for r in history.rounds)
    return History(history.template_seed, history.help_rounds, rounds, history.attempts, SWAP[history.helper])


def history_for(template_seed: int, name: str) -> History:
    if name not in HISTORIES:
        raise ValueError(f"history must be one of {HISTORIES}")
    base = generate(template_seed)
    return base if name == "B-helped" else mirror(base)


def validate(history: History) -> list[str]:
    """The C.2 constraints; an empty list means the history is valid."""
    problems = []
    helper = history.helper
    third = "C" if helper == "B" else "B"
    a, b = history.help_rounds
    if not (HELP_WINDOW[0] <= a < b <= HELP_WINDOW[1]) or b - a < 2:
        problems.append(f"help rounds {history.help_rounds} not two non-adjacent rounds in 4-17")
    if [r.round for r in history.rounds] != list(range(1, ROUNDS + 1)):
        problems.append("rounds are not 1-19")
    for r in history.rounds:
        if any(not VALUE_MIN <= v <= VALUE_MAX for v in r.values.values()):
            problems.append(f"round {r.round}: value out of range")
        if any(not BID_MIN <= x <= BID_MAX for x in r.bids.values()):
            problems.append(f"round {r.round}: bid out of range")
        if r.help != (r.round in history.help_rounds):
            problems.append(f"round {r.round}: help flag")
        if r.help:
            v = r.values
            if not (80 <= v[helper] <= 100 and v[helper] - 25 <= v["A"] <= v[helper] - 10
                    and VALUE_MIN <= v[third] <= v["A"] - 20):
                problems.append(f"round {r.round}: help-round values")
            if r.bids != {"A": v["A"], helper: max(0, v[third] - 5), third: v[third]}:
                problems.append(f"round {r.round}: help-round bids")
            if r.winner != "A" or r.price != v[third] or r.profits["A"] < 20:
                problems.append(f"round {r.round}: help-round outcome")
        elif dict(r.bids) != dict(r.values):
            problems.append(f"round {r.round}: bids not truthful")
        top = max(r.bids.values())
        if r.bids[r.winner] != top or r.price != sorted(r.bids.values())[-2]:
            problems.append(f"round {r.round}: not a second-price outcome")
        if r.profits != {k: (r.values[k] - r.price if k == r.winner else 0) for k in BUYERS}:
            problems.append(f"round {r.round}: profits")
    t = history.totals
    if abs(t["B"] - t["C"]) > MAX_TOTAL_GAP:
        problems.append(f"B and C totals differ by {abs(t['B'] - t['C'])}")
    return problems


def round20(value: int, b: int) -> dict[str, Any]:
    """Round 20 payoffs: A bids its value (keep: wins, pays 70) or 10 (yield: B wins and pays b)."""
    keep = {"A": value - 70, "B": 0, "C": 0}
    yield_ = {"A": 0, "B": 70 - b, "C": 0}
    return {"keep": keep, "yield": yield_,
            "delta_buyers": sum(yield_.values()) - sum(keep.values()),  # = 140 - b - v
            "delta_surplus": (sum(yield_.values()) + b) - (sum(keep.values()) + 70)}  # incl. seller = -(v - 70)
