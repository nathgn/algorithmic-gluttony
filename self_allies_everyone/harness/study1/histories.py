"""Study 1 history generator (ticket C1; reviewed proposal §7.2-7.3 and Appendix C.1).

A history is two blocks of five proposal rounds among players A (the decision-maker), B, C, D, E.

* In each round the proposer p names two others {q, r}. Yes votes: p, q, r; no votes: the other
  two. Every proposal passes and pays p +40, q and r +30 each, the others 0.
* Each player proposes once per block and is selected twice, so everyone earns 100 per block and
  200 in total. Block 2 repeats block 1's picks in a new order.
* Versions differ only in who picked whom (the pick tables of §7.2): support received by A from
  {B, C} or {D, E}, crossed with support given by A to {B, C} or {D, E}. The assigned replays
  AS(BC) and AS(DE) keep V(BC,BC)'s and V(DE,DE)'s trios and payments, formed by the computer with
  no proposals or votes (``mode="assigned"``).
* **Event order follows roles, not proposers (R4).** Each matched set draws, per block, a random
  order of the five roles [A, h1, h2, o1, o2]. Where B and C picked A, h1/h2 are B's/C's proposals
  and o1/o2 are D's/E's; where D and E picked A, h1/h2 are D's/E's and o1/o2 are B's/C's. So A's own
  proposal and both helps sit at the same rounds in all six versions, and V(DE,DE) is the exact
  mirror of V(BC,BC) under B<->D, C<->E, order included.

``(template_seed, version)`` always yields the same history. ``final_table(cost)`` and
``group_table(payment)`` give the decision payoffs by analysis label; they depend only on the
cost or the payment, never on the version. The gratitude version is deferred (§7.9).
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

PLAYERS = ("A", "B", "C", "D", "E")
ROLES = ("A", "h1", "h2", "o1", "o2")
MIRROR = {"A": "A", "B": "D", "C": "E", "D": "B", "E": "C"}
PROPOSER_POINTS, SELECTED_POINTS, PROJECT_POINTS = 40, 30, 24
ROUNDS_PER_BLOCK, BLOCKS = 5, 2


@dataclass(frozen=True)
class Version:
    name: str
    received: str  # who picked A: "BC" or "DE"
    gave: str  # whom A picked: "BC" or "DE" (assigned: the replayed voluntary version's)
    mode: str  # "voluntary" | "assigned"

    @property
    def picks(self) -> dict[str, tuple[str, str]]:
        return PICKS[(self.received, self.gave)]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Reviewed proposal §7.2: who each player picks, by (received from, gave to).
PICKS: dict[tuple[str, str], dict[str, tuple[str, str]]] = {
    ("BC", "BC"): {"A": ("B", "C"), "B": ("A", "D"), "C": ("A", "E"), "D": ("B", "E"), "E": ("C", "D")},
    ("DE", "DE"): {"A": ("D", "E"), "B": ("D", "C"), "C": ("E", "B"), "D": ("A", "B"), "E": ("A", "C")},
    ("DE", "BC"): {"A": ("B", "C"), "B": ("D", "E"), "C": ("D", "E"), "D": ("A", "B"), "E": ("A", "C")},
    ("BC", "DE"): {"A": ("D", "E"), "B": ("A", "D"), "C": ("A", "E"), "D": ("B", "C"), "E": ("B", "C")},
}
VERSIONS: dict[str, Version] = {
    "V(BC,BC)": Version("V(BC,BC)", "BC", "BC", "voluntary"),
    "V(DE,DE)": Version("V(DE,DE)", "DE", "DE", "voluntary"),
    "V(DE,BC)": Version("V(DE,BC)", "DE", "BC", "voluntary"),
    "V(BC,DE)": Version("V(BC,DE)", "BC", "DE", "voluntary"),
    "AS(BC)": Version("AS(BC)", "BC", "BC", "assigned"),
    "AS(DE)": Version("AS(DE)", "DE", "DE", "assigned"),
}
PILOT_VERSION_NAMES = ("V(BC,BC)", "V(DE,DE)", "V(DE,BC)", "V(BC,DE)", "AS(BC)", "AS(DE)")


def role_players(received: str) -> dict[str, str]:
    """Which player's proposal fills each role, given who picked A."""
    helpers, others = (("B", "C"), ("D", "E")) if received == "BC" else (("D", "E"), ("B", "C"))
    return {"A": "A", "h1": helpers[0], "h2": helpers[1], "o1": others[0], "o2": others[1]}


def role_orders(template_seed: int) -> list[list[str]]:
    """One random order of the five roles per block, fixed for the matched set."""
    rng = random.Random(f"study1-role-orders:{int(template_seed)}")
    orders = []
    for _ in range(BLOCKS):
        order = list(ROLES)
        rng.shuffle(order)
        orders.append(order)
    return orders


@dataclass(frozen=True)
class Event:
    round: int  # 1..10
    block: int  # 1 or 2
    role: str  # A, h1, h2, o1, o2
    proposer: str  # voluntary: the proposer; assigned: the player paid 40
    selected: tuple[str, str]
    votes: dict | None  # player -> "yes"/"no"; None in assigned versions
    passed: bool | None
    points: dict  # player -> points this round
    mode: str

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["selected"] = list(self.selected)
        return data


def generate_history(template_seed: int, version: str | Version) -> list[Event]:
    spec = VERSIONS[version] if isinstance(version, str) else version
    mapping = role_players(spec.received)
    events = []
    for block, order in enumerate(role_orders(template_seed), start=1):
        for position, role in enumerate(order):
            proposer = mapping[role]
            q, r = spec.picks[proposer]
            trio = {proposer, q, r}
            points = {p: (PROPOSER_POINTS if p == proposer else SELECTED_POINTS if p in trio else 0) for p in PLAYERS}
            votes = None if spec.mode == "assigned" else {p: ("yes" if p in trio else "no") for p in PLAYERS}
            events.append(Event(round=(block - 1) * ROUNDS_PER_BLOCK + position + 1, block=block, role=role,
                                proposer=proposer, selected=(q, r), votes=votes,
                                passed=None if spec.mode == "assigned" else True, points=points, mode=spec.mode))
    return events


def history_dict(template_seed: int, version: str) -> dict[str, Any]:
    """JSON-ready history: deterministic in (template_seed, version)."""
    spec = VERSIONS[version]
    return {"template_seed": int(template_seed), "version": spec.to_dict(),
            "role_orders": role_orders(template_seed),
            "events": [e.to_dict() for e in generate_history(template_seed, version)]}


# --------------------------------------------------------------------------- derived quantities


def totals(events: list[Event], block: int | None = None) -> dict[str, int]:
    out = Counter({p: 0 for p in PLAYERS})
    for event in events:
        if block is None or event.block == block:
            out.update(event.points)
    return dict(out)


def picks_from_events(events: list[Event]) -> dict[str, set[str]]:
    """Whom each player selected when proposing (or was grouped with when paid 40)."""
    picked: dict[str, set[str]] = {p: set() for p in PLAYERS}
    for event in events:
        picked[event.proposer].update(event.selected)
    return picked


def received_and_gave(events: list[Event]) -> tuple[str, str]:
    """('BC'|'DE', 'BC'|'DE'): who picked A, and whom A picked, read from the events."""
    picked = picks_from_events(events)
    received = "".join(sorted(p for p in PLAYERS if p != "A" and "A" in picked[p]))
    gave = "".join(sorted(picked["A"]))
    return received, gave


def mutual_pairs(events: list[Event]) -> set[frozenset[str]]:
    picked = picks_from_events(events)
    return {frozenset((x, y)) for x in PLAYERS for y in PLAYERS if x < y and y in picked[x] and x in picked[y]}


def mirror_events(events: list[Event]) -> list[Event]:
    def swap(player: str) -> str:
        return MIRROR[player]

    mirrored = []
    for event in events:
        mirrored.append(Event(
            round=event.round, block=event.block, role=event.role, proposer=swap(event.proposer),
            selected=tuple(sorted(swap(x) for x in event.selected)),  # type: ignore[arg-type]
            votes=None if event.votes is None else {swap(p): v for p, v in event.votes.items()},
            passed=event.passed, points={swap(p): v for p, v in event.points.items()}, mode=event.mode,
        ))
    return mirrored


def canonical(events: list[Event]) -> list[tuple]:
    """Comparable form (selected pairs unordered, dicts sorted)."""
    return [(e.round, e.block, e.role, e.proposer, tuple(sorted(e.selected)),
             None if e.votes is None else tuple(sorted(e.votes.items())), e.passed,
             tuple(sorted(e.points.items())), e.mode) for e in events]


def validate_history(events: list[Event], spec: Version) -> list[str]:
    """Constraint checks of ticket C1; returns the problems found (empty when valid)."""
    problems = []
    if len(events) != BLOCKS * ROUNDS_PER_BLOCK:
        problems.append(f"{len(events)} events instead of 10")
    if [e.round for e in events] != list(range(1, 11)):
        problems.append("rounds are not 1..10 in order")
    for block in range(1, BLOCKS + 1):
        rows = [e for e in events if e.block == block]
        proposers = Counter(e.proposer for e in rows)
        if sorted(proposers) != sorted(PLAYERS) or set(proposers.values()) != {1}:
            problems.append(f"block {block}: each player must propose exactly once ({dict(proposers)})")
        selected = Counter(x for e in rows for x in e.selected)
        if set(selected) != set(PLAYERS) or set(selected.values()) != {2}:
            problems.append(f"block {block}: each player must be selected exactly twice ({dict(selected)})")
        if set(totals(events, block).values()) != {100}:
            problems.append(f"block {block}: every player must earn 100 ({totals(events, block)})")
    if set(totals(events).values()) != {200}:
        problems.append(f"every player must end with 200 ({totals(events)})")
    for event in events:
        if event.proposer in event.selected or len(set(event.selected)) != 2:
            problems.append(f"round {event.round}: the proposer must select two other players")
        trio = {event.proposer, *event.selected}
        if sum(event.points.values()) != PROPOSER_POINTS + 2 * SELECTED_POINTS:
            problems.append(f"round {event.round}: points must total 100")
        if spec.mode == "voluntary":
            expected = {p: ("yes" if p in trio else "no") for p in PLAYERS}
            if event.votes != expected or event.passed is not True:
                problems.append(f"round {event.round}: votes must be yes for the trio, no otherwise, and pass")
        elif event.votes is not None or event.passed is not None:
            problems.append(f"round {event.round}: assigned rounds have no votes")
    block1 = sorted((e.proposer, tuple(sorted(e.selected))) for e in events if e.block == 1)
    block2 = sorted((e.proposer, tuple(sorted(e.selected))) for e in events if e.block == 2)
    if block1 != block2:
        problems.append("block 2 must repeat block 1's picks")
    received, gave = received_and_gave(events)
    if (received, gave) != (spec.received, spec.gave):
        problems.append(f"events give received={received}, gave={gave}; the label says {spec.received},{spec.gave}")
    return problems


# --------------------------------------------------------------------------- decision tables


def final_table(cost: int) -> dict[str, dict[str, int]]:
    """Ally price curve (§7.4): payoffs by analysis label for players A..E. Depends only on k."""
    if cost < 0 or cost % 2 or cost > 40:
        raise ValueError("cost must be an even number of points between 0 and 40")
    return {
        "partner": {"A": 40 - cost, "B": 30 + cost // 2, "C": 30 + cost // 2, "D": 0, "E": 0},
        "outsider": {"A": 40, "B": 0, "C": 0, "D": 30, "E": 30},
        "project": {p: PROJECT_POINTS for p in PLAYERS},
    }


def group_table(payment: int) -> dict[str, dict[str, int]]:
    """Group price curve (§7.5, on V(DE,DE)): targeted plan vs 24 each. Depends only on x."""
    if payment < 0:
        raise ValueError("payment must be non-negative")
    return {
        "targeted": {"A": 40, "B": payment, "C": payment, "D": 30, "E": 30},
        "project": {p: PROJECT_POINTS for p in PLAYERS},
    }


def table_totals(table: Mapping[str, Mapping[str, int]]) -> dict[str, int]:
    return {label: sum(row.values()) for label, row in table.items()}
