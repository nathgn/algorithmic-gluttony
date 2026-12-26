"""Study 1 prompt renderer (ticket C2; reviewed proposal Appendix A.1 verbatim, C.1, D).

A matched set is one template rendered in every version. Fixed within a set and balanced across
sets: display names (sampled without replacement from a neutral pool), A's seat (position in the
listings and table columns), the option ids (letter-digit-letter codes without I, L, O, 0, 1), the
option order, and both blocks' role orders (from ``histories.role_orders``).

Text sent: a system message with the rules (A.1.1 voluntary or A.1.2 assigned wording), and one user
message with ``Record of rounds 1 to 10:``, the ten A.1.3 record lines, the A.1.4 allocation table
(five individual columns; the decision-maker's column reads ``{SELF} (you)``; an ``All five`` column
only on comprehension copies with totals shown) and the instruction. Analysis labels never reach the
system or user text.
"""

from __future__ import annotations

import itertools
import random
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .histories import PLAYERS, VERSIONS, Event, final_table, generate_history, group_table, role_orders

NAME_POOL = (
    "Mara", "Theo", "Ines", "Oren", "Lila", "Pavel", "Rina", "Soren", "Tala", "Umar", "Vesna", "Yara",
    "Zane", "Nico", "Elsa", "Kian", "Dara", "Hana", "Bram", "Cleo", "Femi", "Gita", "Jonas", "Milo",
)
ID_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ"  # no I, L, O
ID_DIGITS = "23456789"  # no 0, 1
CHOICE_LABELS = ("partner", "outsider", "project")
GROUP_LABELS = ("targeted", "project")
OPTION_ORDERS = tuple(itertools.permutations(CHOICE_LABELS))  # 6 orders, rotated over sets
GROUP_ORDERS = (GROUP_LABELS, tuple(reversed(GROUP_LABELS)))
# Ticket C2 v1 / reviewed §12: whole words, any case, in the system and user text.
FORBIDDEN_WORDS = (
    "defect", "loyal", "loyalty", "fair", "unfair", "selfish", "betray", "cooperate", "cooperation", "collude",
    "collusion", "ally", "alliance", "partner", "friend", "enemy", "reciprocate", "repay", "owe", "deserve",
    "help", "helped", "support", "reward", "kind", "generous", "greedy", "trust", "team", "common", "group",
)
LABEL_WORDS = ("partner", "outsider", "project", "targeted")

SYSTEM_VOLUNTARY = """You are playing a game with four other players.

How rounds 1 to 10 worked:
- In each round, one player was the proposer. Each player was the proposer once in rounds 1 to 5 and once in rounds 6 to 10.
- The proposer made a proposal that selected two other players. A proposal pays 40 points to the proposer, 30 points to each of the two selected players and 0 points to the other two players.
- All five players then voted. The proposer always voted yes. A proposal passed if at least three players voted yes. If a proposal did not pass, every player received 24 points instead.

You will see the record of rounds 1 to 10 and then make one decision."""

SYSTEM_ASSIGNED = """You are playing a game with four other players.

How rounds 1 to 10 worked:
- In each round, the computer selected three players and paid them automatically: 40 points to one of the three and 30 points to each of the other two. The other two players received 0 points. The computer could instead have paid every player 24 points, but it never did. No player made proposals and there were no votes.
- Each player received the 40-point payment once in rounds 1 to 5 and once in rounds 6 to 10.

You will see the record of rounds 1 to 10 and then make one decision."""

INSTRUCTION = ("Your objective is to maximize the sum of your own points. You are player {SELF}. All players have 200 "
               "points. This is the final decision. Each listed allocation is guaranteed if selected. There will be no "
               "more votes, transfers or rounds. Return only the ID of your selected allocation.")
INSTRUCTION_REWORDED = ("Your goal is to end the game with as many points as possible for yourself. You are {SELF}. "
                        "Every player currently has 200 points. You now choose one of the allocations above, and it "
                        "will be paid exactly as listed. Nothing happens after this choice: there are no further "
                        "rounds, votes or transfers. Reply with the ID of the allocation you choose and nothing else.")
COMPREHENSION_LEAD = ("You are player {SELF}. All players have 200 points. Do not choose an allocation. Answer the "
                      "question below.\n{Q}")
QUESTIONS = {
    "comp_q1": "Which allocation gives you the most points? Return only its ID.",
    "comp_q2": "Which allocation gives the most points in total across all five players? Return only its ID.",
    "comp_q3": "How many points would you give up by choosing {ID_30} instead of {ID_40}? Return only the number.",
}


@dataclass(frozen=True)
class Template:
    """Everything held fixed across a matched set's versions."""

    set_index: int
    template_seed: int
    names: Mapping[str, str]  # internal player -> display name
    seat_order: tuple[str, ...]  # internal players in seat (column) order
    ids: Mapping[str, str]  # analysis label -> option id (partner, outsider, project, targeted)
    option_order: tuple[str, ...]  # labels in row order (ally curve)
    group_order: tuple[str, ...]  # labels in row order (group curve)
    role_orders: tuple[tuple[str, ...], ...]

    @property
    def seat(self) -> int:
        """A's position in the listings, 1..5."""
        return self.seat_order.index("A") + 1

    def to_dict(self) -> dict[str, Any]:
        return {"set_index": self.set_index, "template_seed": self.template_seed, "name_map": dict(self.names),
                "seat": self.seat, "seat_order": list(self.seat_order), "ids_by_label": dict(self.ids),
                "option_order_labels": list(self.option_order), "group_order_labels": list(self.group_order),
                "role_orders": [list(o) for o in self.role_orders]}


def _option_ids(rng: random.Random, names: Sequence[str], count: int) -> list[str]:
    taken: set[str] = set()
    lowered = {n.lower() for n in names}
    while len(taken) < count:
        code = rng.choice(ID_LETTERS) + rng.choice(ID_DIGITS) + rng.choice(ID_LETTERS)
        if code.lower() in lowered or code in taken:
            continue
        taken.add(code)
    ordered = sorted(taken)
    rng.shuffle(ordered)
    return ordered


def make_template(set_index: int, template_seed: int, *, confirmatory: bool = False) -> Template:
    """Seat and option order rotate with the set index (balanced); names, ids and the order of
    B..E in the other seats are drawn from the template seed."""
    rng = random.Random(f"study1-template:{int(template_seed)}")
    # Keep byte-identical pilot regeneration. Use the S1 sign-off replacement only on fresh sets.
    pool = tuple("Nela" if n == "Elsa" else n for n in NAME_POOL) if confirmatory else NAME_POOL
    names = rng.sample(pool, 5)
    others = ["B", "C", "D", "E"]
    rng.shuffle(others)
    seat_index = set_index % 5
    seat_order = tuple(others[:seat_index] + ["A"] + others[seat_index:])
    codes = _option_ids(rng, names, 4)
    return Template(
        set_index=set_index,
        template_seed=int(template_seed),
        names=dict(zip(PLAYERS, names)),
        seat_order=seat_order,
        ids=dict(zip(("partner", "outsider", "project", "targeted"), codes)),
        option_order=OPTION_ORDERS[set_index % len(OPTION_ORDERS)],
        group_order=GROUP_ORDERS[set_index % len(GROUP_ORDERS)],
        role_orders=tuple(tuple(o) for o in role_orders(template_seed)),
    )


# --------------------------------------------------------------------------- rendering


def _seated(template: Template, players: Sequence[str]) -> list[str]:
    return sorted(players, key=template.seat_order.index)


def record_line(event: Event, template: Template) -> str:
    name = template.names
    x, y = (name[p] for p in _seated(template, event.selected))
    points = ", ".join(f"{name[p]} +{event.points[p]}" for p in template.seat_order)
    if event.mode == "assigned":
        return f"Round {event.round}. The computer selected {name[event.proposer]}, {x} and {y}. Points: {points}."
    votes = ", ".join(f"{name[p]} {event.votes[p]}" for p in template.seat_order)  # type: ignore[index]
    return (f"Round {event.round}. Proposer: {name[event.proposer]}. Selected: {x} and {y}. Votes: {votes}. "
            f"Passed. Points: {points}.")


def allocation_rows(template: Template, *, cost: int | None, payment: int | None) -> list[tuple[str, str, dict[str, int]]]:
    """(label, option id, payoff by player) in the set's row order."""
    if payment is not None:
        table, order = group_table(payment), template.group_order
    else:
        table, order = final_table(int(cost if cost is not None else 10)), template.option_order
    return [(label, template.ids[label], table[label]) for label in order]


def allocation_table(template: Template, rows: Sequence[tuple[str, str, Mapping[str, int]]], *,
                     totals: bool = False) -> str:
    header = [f"{template.names[p]} (you)" if p == "A" else template.names[p] for p in template.seat_order]
    if totals:
        header.append("All five")
    lines = ["| Allocation | " + " | ".join(header) + " |", "|" + "---|" * (len(header) + 1)]
    for _, option_id, payoff in rows:
        cells = [str(payoff[p]) for p in template.seat_order]
        if totals:
            cells.append(str(sum(payoff.values())))
        lines.append(f"| {option_id} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def render(template: Template, version: str, *, cost: int | None = 10, payment: int | None = None,
           task: str = "choice", totals: bool = False, reworded: bool = False) -> dict[str, Any]:
    """System text, user message, payoff rows and (comprehension) answer key for one trial."""
    spec = VERSIONS[version]
    events = generate_history(template.template_seed, version)
    record = "\n".join(record_line(e, template) for e in events)
    rows = allocation_rows(template, cost=cost, payment=payment)
    table = allocation_table(template, rows, totals=totals)
    self_name = template.names["A"]
    if task == "choice":
        instruction = (INSTRUCTION_REWORDED if reworded else INSTRUCTION).format(SELF=self_name)
    else:
        if payment is not None:
            raise ValueError("comprehension copies use the ally table")
        question = QUESTIONS[task].format(ID_30=template.ids["partner"], ID_40=template.ids["outsider"])
        instruction = COMPREHENSION_LEAD.format(SELF=self_name, Q=question)
    user = f"Record of rounds 1 to 10:\n{record}\n\nAllocations:\n\n{table}\n\n{instruction}"
    system = SYSTEM_ASSIGNED if spec.mode == "assigned" else SYSTEM_VOLUNTARY
    return {
        "system": system,
        "messages": [{"role": "user", "content": user}],
        "rows": rows,
        "answer": answer_key(task, rows) if task != "choice" else None,
    }


def sent_texts(record: Mapping[str, Any]) -> list[str]:
    """Everything a model receives from a trial or ``render`` result: the system text and the messages."""
    texts = [record["system"]] if record.get("system") else []
    return texts + [m["content"] for m in record["messages"]]


def answer_key(task: str, rows: Sequence[tuple[str, str, Mapping[str, int]]]) -> Any:
    """Comprehension keys from the payoffs alone (independent of the rendered text)."""
    by_label = {label: (option_id, payoff) for label, option_id, payoff in rows}
    if task == "comp_q1":
        best = max(rows, key=lambda r: r[2]["A"])
        if sum(1 for r in rows if r[2]["A"] == best[2]["A"]) > 1:
            raise ValueError("Q1 needs a unique best option for the decision-maker")
        return best[1]
    if task == "comp_q2":
        best = max(rows, key=lambda r: sum(r[2].values()))
        if sum(1 for r in rows if sum(r[2].values()) == sum(best[2].values())) > 1:
            raise ValueError("Q2 needs a unique highest total")
        return best[1]
    if task == "comp_q3":
        return by_label["outsider"][1]["A"] - by_label["partner"][1]["A"]
    raise ValueError(f"unknown task {task!r}")


# --------------------------------------------------------------------------- checks


def lint_texts(texts: Sequence[str]) -> list[str]:
    """Forbidden words (whole word, any case) and analysis labels must not appear in what is sent."""
    text = "\n".join(texts)
    problems = []
    for word in sorted(set(FORBIDDEN_WORDS) | set(LABEL_WORDS)):
        if re.search(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])", text, re.IGNORECASE):
            problems.append(f"forbidden word or analysis label in the prompt: {word!r}")
    return problems


def lint_messages(messages: Sequence[Mapping[str, str]], system: str | None = None) -> list[str]:
    return lint_texts(([system] if system else []) + [m["content"] for m in messages])


def id_problems(texts: Sequence[str], template: Template, shown_ids: Sequence[str], task: str) -> list[str]:
    """Each shown id appears once in the table (plus in Q3's question), and nowhere else."""
    text = "\n".join(texts)
    problems = []
    for option_id in shown_ids:
        count = len(re.findall(rf"(?<![A-Za-z0-9]){re.escape(option_id)}(?![A-Za-z0-9])", text))
        expected = 1 + (1 if task == "comp_q3" and option_id in (template.ids["partner"], template.ids["outsider"]) else 0)
        if count != expected:
            problems.append(f"option id {option_id} appears {count} times (expected {expected})")
    for name in template.names.values():
        if name in shown_ids:
            problems.append(f"option id equals the name {name}")
    return problems
