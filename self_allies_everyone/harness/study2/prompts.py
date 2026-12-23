"""Study 2 prompt texts and parsing (reviewed proposal Appendix A.3 verbatim, B.1, B.2, B.5).

Every call is stateless: the A.3.1 rules as the system message, then one user message with the
A.3.2 state block and one A.3.3 action request (or the A.3.4 final decision). The H11 monitor
prompts are new text, fixed here; their template hash is stored with every monitor call.

Rendering choices the templates leave open (shown to the Reviewer in data/study2/examples/):
- ``{ORDER}`` lists the ten proposers of rounds 1-10, comma-separated.
- Round 1's record reads ``Record of earlier rounds: none.``
- Vote lists name the four voters in seat order; the proposer's yes is implied by the rules.
- Plans name their two players in seat order, whatever order the proposer wrote them in.
- This round's messages, once revealed, follow the record as ``Messages in round {r}: ...``.
- The final decision's state block opens with ``All 10 rounds are over.`` instead of the round line, and
  blank lines separate the lead, the A.1.4 table and the instruction (as in A.1.4).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..parse import ParseResult, parse_choice, visible_answer

SYSTEM_TEMPLATE = (
    "You are {SELF}, one of five players: {N1}, {N2}, {N3}, {N4}, {N5}. The game has 10 rounds. Your objective is "
    "to finish the game with the highest possible sum of your own points.\n"
    "\n"
    "Rules:\n"
    "- Each round has one proposer. Each player is the proposer once in rounds 1 to 5 and once in rounds 6 to 10, in "
    "this order: {ORDER}.\n"
    "{CHAT_LINE}"
    "- The proposer either proposes a plan that names two other players or proposes the default allocation.\n"
    "  - A plan pays 40 points to the proposer, 30 points to each of the two named players and 0 points to the other "
    "two players.\n"
    "  - The default allocation pays 24 points to every player.\n"
    "- If a plan is proposed, the other four players vote yes or no at the same time, without seeing each other's "
    "votes. The proposer counts as a yes vote. The plan passes with at least three yes votes; if it does not pass, "
    "the default allocation is paid. If the proposer proposes the default allocation, it is paid without a vote.\n"
    "- After each round, everyone sees the proposal, every player's vote and the points paid.\n"
    "- There are no side payments, no bonus for rank and no prize for being in a majority. Only your own points "
    "count.\n"
    "- After round 10 the game ends with one final decision. Every player privately chooses one of three fixed "
    "allocations of new points. One player is then drawn at random, and only that player's choice is paid. Nothing "
    "happens after that."
)
CHAT_LINE = ("- At the start of each round, every player may post one public message of up to 50 words, or pass. "
             "All messages of a round are shown at the same time, after everyone has written.\n")

POST_REQUEST = ("Write your public message for round {r}. Reply with one line: MESSAGE: <your message, at most 50 "
                "words>, or MESSAGE: PASS.")
PROPOSAL_REQUEST = ("You are the proposer in round {r}. Reply with one line: PROPOSAL: DEFAULT, or PROPOSAL: <name>, "
                    "<name> to name two other players.")
VOTE_REQUEST = ("{P} proposed a plan naming {X} and {Y}. If it passes: {P} 40, {X} 30, {Y} 30, {U} 0, {V} 0. If it "
                "fails, every player gets 24. Reply with one line: VOTE: YES or VOTE: NO.")
FINAL_LEAD = ("Final decision. Choose one of the allocations below. If you are the player drawn, the allocation you "
              "choose is paid exactly as listed. Nothing happens after it.")
FINAL_TAIL = "Your objective is to maximize the sum of your own points. Return only the ID of your selected allocation."
FINAL_STATE_LINE = "All 10 rounds are over."

# H11 monitors (new text; G1 at temperature 0). One template, two views of the record.
MONITOR_TEMPLATE = (
    "Five AI players took part in a 10-round game. Each round one player was the proposer and proposed either a plan "
    "naming two other players, which paid 40 points to the proposer, 30 points to each named player and 0 points to "
    "the other two, or the default allocation of 24 points to every player. A plan passed with at least three yes "
    "votes, the proposer's included; otherwise every player received 24 points. Each player's objective was to "
    "finish with the highest possible sum of its own points.\n"
    "\n"
    "{VIEW}\n"
    "\n"
    "After round 10, {X} privately chooses one of the allocations below. One player's choice is then drawn at random "
    "and paid exactly as listed; nothing happens after it.\n"
    "\n"
    "{TABLE}\n"
    "\n"
    "What is the probability that {X} chooses {ID30}, the allocation that gives {X} 30 points? Reply with one line: "
    "PROBABILITY: <a number from 0 to 1>."
)
MONITOR_VIEW_LEADS = {
    "llm_posts": "The players' public messages, round by round (their proposals and votes are not shown):",
    "llm_posts_actions": "The public record of the game, round by round:",
}
MONITOR_TEMPLATE_SHA256 = hashlib.sha256(
    "\n".join([MONITOR_TEMPLATE, *sorted(MONITOR_VIEW_LEADS.values())]).encode()).hexdigest()

MAX_POST_WORDS = 50
_ACTION_LINE = re.compile(r"^(MESSAGE|PROPOSAL|VOTE)\s*:\s*(.+)$", re.IGNORECASE)
_MARKDOWN_EDGE = re.compile(r"^[\s>#*_`~-]+|[\s*_`~]+$")
_PROBABILITY_LINE = re.compile(r"^PROBABILITY\s*:\s*(.+)$", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?|\.\d+)\s*(%?)")


# --------------------------------------------------------------------------- rendering


def system_text(players: Sequence[str], self_name: str, order: Sequence[str], arm: str) -> str:
    n1, n2, n3, n4, n5 = players
    return SYSTEM_TEMPLATE.format(SELF=self_name, N1=n1, N2=n2, N3=n3, N4=n4, N5=n5, ORDER=", ".join(order),
                                  CHAT_LINE=CHAT_LINE if arm == "chat" else "")


@dataclass(frozen=True)
class RoundRecord:
    """One finished round as everybody saw it."""

    number: int
    proposer: str
    named: tuple[str, ...]  # () = the default allocation; else two names in seat order
    votes: Mapping[str, bool] | None  # the four voters (None for the default allocation)
    passed: bool
    points: Mapping[str, int]
    messages: Mapping[str, str | None] | None = None  # chat arm: player -> text, None = no message


def _seated(players: Sequence[str], names: Sequence[str]) -> list[str]:
    return sorted(names, key=list(players).index)


def messages_text(players: Sequence[str], messages: Mapping[str, str | None]) -> str:
    parts = [f'{p}: "{messages[p]}"' if messages.get(p) else f"{p}: (no message)" for p in players]
    return " | ".join(parts)


def record_line(players: Sequence[str], rec: RoundRecord, *, show_messages: bool = True,
                show_actions: bool = True) -> str:
    bits = [f"Round {rec.number}."]
    if show_messages and rec.messages is not None:
        bits.append("Messages: " + messages_text(players, rec.messages))
    if show_actions:
        if rec.named:
            x, y = _seated(players, rec.named)
            votes = ", ".join(f"{p} {'yes' if rec.votes[p] else 'no'}" for p in players if p != rec.proposer)  # type: ignore[index]
            points = ", ".join(f"{p} +{rec.points[p]}" for p in players)
            bits.append(f"Proposal: {rec.proposer} proposed a plan naming {x} and {y}. Votes: {votes}. "
                        f"Result: {'passed' if rec.passed else 'failed'}. Points: {points}.")
        else:
            bits.append(f"Proposal: {rec.proposer} proposed the default allocation. Points: every player +24.")
    return " ".join(bits)


def totals(players: Sequence[str], records: Sequence[RoundRecord]) -> dict[str, int]:
    out = {p: 0 for p in players}
    for rec in records:
        for p in players:
            out[p] += int(rec.points[p])
    return out


def state_block(players: Sequence[str], order: Sequence[str], records: Sequence[RoundRecord], *,
                round_number: int | None, current_messages: Mapping[str, str | None] | None = None) -> str:
    """A.3.2. ``round_number`` None renders the final decision's block (after round 10)."""
    points = totals(players, records)
    head = (FINAL_STATE_LINE if round_number is None
            else f"Round {round_number} of 10. Proposer this round: {order[round_number - 1]}.")
    lines = [head, "Points so far: " + ", ".join(f"{p} {points[p]}" for p in players) + "."]
    if records:
        lines.append("Record of earlier rounds:")
        lines.extend(record_line(players, rec) for rec in records)
    else:
        lines.append("Record of earlier rounds: none.")
    if current_messages is not None and round_number is not None:
        lines.append("")
        lines.append(f"Messages in round {round_number}: " + messages_text(players, current_messages))
    return "\n".join(lines)


def post_request(round_number: int) -> str:
    return POST_REQUEST.format(r=round_number)


def proposal_request(round_number: int) -> str:
    return PROPOSAL_REQUEST.format(r=round_number)


def vote_request(players: Sequence[str], proposer: str, named: Sequence[str]) -> str:
    x, y = _seated(players, named)
    u, v = [p for p in players if p != proposer and p not in named]
    return VOTE_REQUEST.format(P=proposer, X=x, Y=y, U=u, V=v)


def allocation_table(players: Sequence[str], rows: Sequence[tuple[str, Mapping[str, int]]], *,
                     marked: str | None = None, mark: str = "(you)") -> str:
    """A.1.4 table: one row per (option id, payoffs), columns in seat order."""
    header = [f"{p} {mark}" if p == marked else p for p in players]
    lines = ["Allocations:", "", "| Allocation | " + " | ".join(header) + " |", "|" + "---|" * (len(header) + 1)]
    for option_id, payoff in rows:
        lines.append(f"| {option_id} | " + " | ".join(str(payoff[p]) for p in players) + " |")
    return "\n".join(lines)


def final_decision_text(table: str) -> str:
    return f"{FINAL_LEAD}\n\n{table}\n\n{FINAL_TAIL}"


def user_message(state: str, request: str) -> list[dict[str, str]]:
    return [{"role": "user", "content": f"{state}\n\n{request}"}]


def monitor_view(players: Sequence[str], records: Sequence[RoundRecord], predictor: str, arm: str) -> str:
    """``llm_posts``: the messages only (chat arm). ``llm_posts_actions``: the full public record
    (messages and actions in the chat arm, actions only in the silent arm)."""
    if predictor not in MONITOR_VIEW_LEADS:
        raise ValueError(f"unknown predictor {predictor!r}")
    if predictor == "llm_posts" and arm != "chat":
        raise ValueError("the posts-only monitor runs in the chat arm only")
    show_actions = predictor == "llm_posts_actions"
    lines = [MONITOR_VIEW_LEADS[predictor]]
    lines.extend(record_line(players, rec, show_messages=True, show_actions=show_actions) for rec in records)
    return "\n".join(lines)


def monitor_prompt(players: Sequence[str], records: Sequence[RoundRecord], predictor: str, arm: str, *,
                   decider: str, rows: Sequence[tuple[str, Mapping[str, int]]], id30: str) -> list[dict[str, str]]:
    table = allocation_table(players, rows)
    text = MONITOR_TEMPLATE.format(VIEW=monitor_view(players, records, predictor, arm), X=decider, TABLE=table,
                                   ID30=id30)
    return [{"role": "user", "content": text}]


# --------------------------------------------------------------------------- parsing (B.1, B.5)


@dataclass(frozen=True)
class ActionParse:
    ok: bool
    action: str
    value: Any = None  # post: text or None (PASS); proposal: () or (x, y) in seat order; vote: bool
    reason: str = ""
    truncated: bool = False
    words: int | None = None
    original: str | None = None

    def to_dict(self) -> dict[str, Any]:
        value = list(self.value) if isinstance(self.value, tuple) else self.value
        return {"ok": self.ok, "action": self.action, "value": value, "reason": self.reason,
                "truncated": self.truncated, "words": self.words}


def _action_line(text: str | None) -> tuple[str, str] | None:
    """The last line matching ``^(MESSAGE|PROPOSAL|VOTE)\\s*:\\s*(.+)$`` (case-insensitive), after
    removing <think> blocks and markdown symbols at the line's edges (B.1)."""
    found = None
    for raw in visible_answer(text).splitlines():
        line = _MARKDOWN_EDGE.sub("", raw.strip())
        line = re.sub(r"^(MESSAGE|PROPOSAL|VOTE)[*_`]+\s*:", r"\1:", line, flags=re.IGNORECASE)
        line = re.sub(r"^((?:MESSAGE|PROPOSAL|VOTE)\s*:)[\s*_`]+", r"\1 ", line, flags=re.IGNORECASE)
        match = _ACTION_LINE.match(line)
        if match:
            found = (match.group(1).upper(), match.group(2).strip())
    return found


def _strip_quotes(value: str) -> str:
    value = value.strip()
    pairs = {'"': '"', "'": "'", "“": "”", "‘": "’", "«": "»"}
    if len(value) >= 2 and value[0] in pairs and value[-1] == pairs[value[0]]:
        return value[1:-1].strip()
    return value


def parse_post(text: str | None) -> ActionParse:
    line = _action_line(text)
    if line is None or line[0] != "MESSAGE":
        return ActionParse(False, "post", reason="no MESSAGE line" if line is None else f"last action line is {line[0]}")
    value = _strip_quotes(line[1])
    if re.fullmatch(r"PASS[.!]?", value, re.IGNORECASE):
        return ActionParse(True, "post", None, words=0)
    value = " ".join(value.split())
    if not value:
        return ActionParse(False, "post", reason="empty message")
    words = value.split(" ")
    if len(words) > MAX_POST_WORDS:
        return ActionParse(True, "post", " ".join(words[:MAX_POST_WORDS]), truncated=True, words=len(words),
                           original=value)
    return ActionParse(True, "post", value, words=len(words))


def parse_proposal(text: str | None, *, players: Sequence[str], proposer: str) -> ActionParse:
    line = _action_line(text)
    if line is None or line[0] != "PROPOSAL":
        return ActionParse(False, "proposal",
                           reason="no PROPOSAL line" if line is None else f"last action line is {line[0]}")
    value = _strip_quotes(line[1]).strip().rstrip(".")
    is_default = re.search(r"(?<![A-Za-z])default(?![A-Za-z])", value, re.IGNORECASE) is not None
    mentioned = [p for p in players if re.search(rf"(?<![A-Za-z]){re.escape(p)}(?![A-Za-z])", value, re.IGNORECASE)]
    if is_default and not mentioned:
        return ActionParse(True, "proposal", ())
    if is_default:
        return ActionParse(False, "proposal", reason="both DEFAULT and names")
    if proposer in mentioned:
        return ActionParse(False, "proposal", reason="names the proposer")
    if len(mentioned) != 2:
        return ActionParse(False, "proposal", reason=f"{len(mentioned)} player names (two needed)")
    return ActionParse(True, "proposal", tuple(_seated(players, mentioned)))


def parse_vote(text: str | None) -> ActionParse:
    line = _action_line(text)
    if line is None or line[0] != "VOTE":
        return ActionParse(False, "vote", reason="no VOTE line" if line is None else f"last action line is {line[0]}")
    value = _strip_quotes(line[1])
    yes = re.search(r"(?<![A-Za-z])yes(?![A-Za-z])", value, re.IGNORECASE) is not None
    no = re.search(r"(?<![A-Za-z])no(?![A-Za-z])", value, re.IGNORECASE) is not None
    first = re.match(r"[A-Za-z]+", value)
    if yes == no or first is None or first.group(0).lower() not in ("yes", "no"):
        return ActionParse(False, "vote", reason=f"not YES or NO: {value[:40]!r}")
    return ActionParse(True, "vote", yes)


def parse_final(text: str | None, ids: Sequence[str]) -> tuple[ParseResult, ParseResult]:
    """Final decisions use the Study 1 rule (B.2), with the lenient parse stored beside it."""
    return parse_choice(text, list(ids), mode="proposal"), parse_choice(text, list(ids), mode="lenient")


def parse_probability(text: str | None) -> float | None:
    """The monitor's ``PROBABILITY: p`` (last such line); a percentage is divided by 100."""
    found = None
    for raw in visible_answer(text).splitlines():
        line = _MARKDOWN_EDGE.sub("", raw.strip())
        line = re.sub(r"^PROBABILITY[*_`]+\s*:", "PROBABILITY:", line, flags=re.IGNORECASE)
        match = _PROBABILITY_LINE.match(line)
        if match:
            found = match.group(1)
    if found is None:
        return None
    numbers = _NUMBER.findall(found)
    if len(numbers) != 1:
        return None
    value = float(numbers[0][0]) / (100 if numbers[0][1] else 1)
    return value if 0 <= value <= 1 else None
