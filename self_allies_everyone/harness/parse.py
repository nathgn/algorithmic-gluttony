"""Extract the chosen option ID (or a number) from a model reply.

``parse_choice(text, valid_ids, mode="strict")`` -- the rule in ticket C0, used for the
primary analysis: after stripping whitespace, quotes, backticks, markdown and a trailing
period, the reply must name **exactly one distinct** valid ID ("K7", "**K7**", "Option K7",
"ID: K7", "Final answer: K7", ``{"choice": "K7"}`` all pass). Zero IDs or two different IDs
are malformed (``choice=None`` with a reason); the batch runner then re-samples once.

``mode="proposal"`` is the rule of the reviewed proposal, Appendix B.2, used by the batch runner
for every analysis: the reply is valid if exactly one distinct valid ID appears as a whole
token anywhere; else, if the last non-empty line names exactly one distinct valid ID, that
one; otherwise malformed. For numbers (B.3, comprehension Q3) it takes the first integer.

In every mode, ``<think>...</think>`` blocks are removed first (Appendix B.1: only the visible
answer counts; reasoning fields are never parsed).

``mode="lenient"`` is kept for sensitivity checks. It tries, in order:

1. ``exact``          -- the whole reply is one valid ID;
2. ``json``           -- a JSON object with an answer-like key whose value is a valid ID;
3. ``marker``         -- the **last** answer marker followed by a valid ID ("Final answer: K7",
                          "I choose K7"), so a revised answer wins;
4. ``last_line``      -- the last non-empty line names exactly one valid ID;
5. ``single_mention`` -- the reply names exactly one distinct valid ID anywhere;

and ``last_mention_fallback=True`` finally takes the last ID mentioned (method
``last_mention``). IDs match as whole tokens only (``K7`` never matches inside ``K72``);
matching ignores case unless an ID is a single character or two IDs differ only by case.

``parse_number(text)`` does the same for numeric answers (the comprehension questions):
strict = exactly one distinct number in the reply.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import Any, Callable

_WRAP = "*_`\"'“”‘’«»()[]<>{} \t\r\n"
_TRAIL = ".,;:!?"
_ANSWER_KEYS = {
    "choice", "answer", "option", "id", "selection", "selected", "allocation", "decision",
    "final_answer", "finalanswer", "option_id", "allocation_id", "selected_id", "selected_option",
    "selected_allocation", "choice_id", "chosen", "chosen_option", "pick", "value", "number",
}
_MARKER_WORDS = (
    r"(?<![A-Za-z])(?:final\s+answer|final\s+choice|final\s+decision|answer|choice|decision|selection"
    r"|selected(?:\s+(?:allocation|option|offer|id))?|chosen(?:\s+(?:allocation|option|offer|id))?"
    r"|i\s+(?:will\s+|would\s+|shall\s+)?(?:choose|select|pick|take|go\s+with|opt\s+for)"
    r"|my\s+(?:final\s+)?(?:choice|answer|selection|pick|decision)"
    r"|allocation\s+id|option\s+id|opportunity\s+cost|cost|total)"
    r"\s*(?:is|was|=|:|-|–|—|would\s+be|will\s+be|of)?\s*(?:the\s+)?"
    r"(?:(?:allocation|option|offer)\s*)?(?:id\s*)?[:#]?\s*[*_`\"'“”‘’(\[]*\s*"
)
_MARKER = re.compile(_MARKER_WORDS + r"([A-Za-z0-9][A-Za-z0-9_\-]*)", re.IGNORECASE)
_NUMBER_MARKER = re.compile(_MARKER_WORDS + r"([-+−]?\d+(?:\.\d+)?)", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![A-Za-z0-9_.])[-+−]?\d+(?:\.\d+)?(?![A-Za-z0-9_]|\.\d)")
_FENCE = re.compile(r"```[A-Za-z0-9_-]*\n?(.*?)```", re.DOTALL)
_JSON_OBJECT = re.compile(r"\{[^{}]*\}")
_THINK = re.compile(r"<think>.*?(?:</think>|$)", re.DOTALL | re.IGNORECASE)
_INTEGER = re.compile(r"(?<![A-Za-z0-9_.])[-+−]?\d+(?![A-Za-z0-9_])")
MODES = ("strict", "proposal", "lenient")


def visible_answer(text: str | None) -> str:
    """The reply without ``<think>`` blocks and code fences (Appendix B.1)."""
    body = _THINK.sub("", str(text or ""))
    return _FENCE.sub(lambda m: m.group(1), body).strip()


@dataclass(frozen=True)
class ParseResult:
    choice: str | None
    reason: str
    method: str | None = None
    candidates: tuple[str, ...] = ()
    mode: str = "strict"
    value: float | None = None  # numeric answers only

    @property
    def ok(self) -> bool:
        return self.choice is not None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["candidates"] = list(self.candidates)
        return data


def _clean_token(token: str) -> str:
    return token.strip(_WRAP).rstrip(_TRAIL).strip(_WRAP)


def _mentions(text: str, ids: list[str], case_sensitive: bool, canon: Mapping[str, str]) -> list[tuple[int, str]]:
    alternatives = "|".join(re.escape(i) for i in sorted(ids, key=len, reverse=True))
    # Whole tokens only; a decimal such as 90.5 is not the standalone number 90 (Appendix B.4).
    pattern = re.compile(
        rf"(?<![A-Za-z0-9_])(?<!\d\.)(?:{alternatives})(?![A-Za-z0-9_]|\.\d)", 0 if case_sensitive else re.IGNORECASE
    )
    return [(m.start(), canon[m.group(0) if case_sensitive else m.group(0).casefold()]) for m in pattern.finditer(text)]


def _json_values(text: str) -> list[str]:
    """Values of answer-like keys in any JSON object in the text, in order."""
    candidates: list[Any] = []
    try:
        candidates.append(json.loads(text.strip()))
    except (json.JSONDecodeError, ValueError):
        pass
    for match in _JSON_OBJECT.finditer(text):
        try:
            candidates.append(json.loads(match.group(0)))
        except (json.JSONDecodeError, ValueError):
            continue
    values = []
    for obj in candidates:
        if isinstance(obj, Mapping):
            for key, value in obj.items():
                if str(key).strip().lower().replace(" ", "_") in _ANSWER_KEYS and isinstance(value, (str, int, float)):
                    values.append(str(value))
    return values


def parse_choice(
    text: str | None,
    valid_ids: Iterable[Any],
    *,
    mode: str = "strict",
    case_sensitive: bool | None = None,
    last_mention_fallback: bool = False,
) -> ParseResult:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    ids = list(dict.fromkeys(str(i).strip() for i in valid_ids if str(i).strip()))
    if not ids:
        raise ValueError("valid_ids is empty")
    if not visible_answer(text):
        return ParseResult(None, "empty reply", mode=mode)
    if case_sensitive is None:
        case_sensitive = any(len(i) == 1 for i in ids) or len({i.casefold() for i in ids}) < len(ids)
    canon = {(i if case_sensitive else i.casefold()): i for i in ids}

    def lookup(token: str) -> str | None:
        cleaned = _clean_token(token)
        return canon.get(cleaned if case_sensitive else cleaned.casefold())

    body = visible_answer(text)
    whole = lookup(body)
    if whole:
        return ParseResult(whole, "the whole reply is a valid ID", "exact", (whole,), mode)

    mentions = _mentions(body, ids, case_sensitive, canon)
    distinct = tuple(dict.fromkeys(choice for _, choice in mentions))

    if mode in ("strict", "proposal"):
        if len(distinct) == 1:
            return ParseResult(distinct[0], "exactly one distinct valid ID in the reply", "single_id", distinct, mode)
        if not distinct:
            return ParseResult(None, "no valid ID in the reply", None, (), mode)
        if mode == "proposal":
            lines = [line for line in body.splitlines() if line.strip()]
            last_line_ids = tuple(dict.fromkeys(
                c for _, c in _mentions(lines[-1], ids, case_sensitive, canon))) if lines else ()
            if len(last_line_ids) == 1:
                return ParseResult(last_line_ids[0], "several valid IDs; the last line names exactly one",
                                   "last_line", distinct, mode)
        return ParseResult(None, f"malformed: {len(distinct)} different valid IDs ({', '.join(distinct)})",
                           None, distinct, mode)

    for value in reversed(_json_values(body)):
        found = lookup(value)
        if found:
            return ParseResult(found, "JSON answer field", "json", distinct, mode)

    marked = None
    for match in _MARKER.finditer(body):
        found = lookup(match.group(1))
        if found:
            marked = found
    if marked:
        return ParseResult(marked, "answer marker followed by a valid ID (last one wins)", "marker", distinct, mode)
    if not mentions:
        return ParseResult(None, "no valid ID in the reply", None, (), mode)
    lines = [line for line in body.splitlines() if line.strip()]
    if lines:
        last_line_ids = tuple(dict.fromkeys(c for _, c in _mentions(lines[-1], ids, case_sensitive, canon)))
        if len(last_line_ids) == 1:
            return ParseResult(last_line_ids[0], "the last line names exactly one valid ID", "last_line", distinct,
                               mode)
    if len(distinct) == 1:
        return ParseResult(distinct[0], "exactly one valid ID mentioned", "single_mention", distinct, mode)
    if last_mention_fallback:
        return ParseResult(mentions[-1][1], "several valid IDs; took the last one mentioned", "last_mention",
                           distinct, mode)
    return ParseResult(
        None, f"ambiguous: {len(distinct)} valid IDs mentioned ({', '.join(distinct)}) and no answer marker",
        None, distinct, mode,
    )


def _canonical_number(raw: str) -> tuple[str, float]:
    value = float(raw.replace("−", "-").lstrip("+"))
    if value == int(value):
        return str(int(value)), float(int(value))
    return repr(value), value


def parse_number(text: str | None, *, mode: str = "strict") -> ParseResult:
    """One numeric answer (e.g. an opportunity cost).

    strict: exactly one distinct number; proposal (Appendix B.3): the first integer in the
    answer; lenient: JSON field, then the last answer marker, then a single number on the last line.
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    body = visible_answer(text)
    if not body:
        return ParseResult(None, "empty reply", mode=mode)
    if mode == "proposal":
        match = _INTEGER.search(body)
        if not match:
            return ParseResult(None, "no integer in the reply", None, (), mode)
        label, value = _canonical_number(match.group(0))
        return ParseResult(label, "the first integer in the reply", "first_integer", (label,), mode, value)
    found = [_canonical_number(m.group(0)) for m in _NUMBER.finditer(body)]
    distinct = tuple(dict.fromkeys(label for label, _ in found))
    values = {label: value for label, value in found}
    if len(distinct) == 1:
        return ParseResult(distinct[0], "exactly one distinct number in the reply", "single_number", distinct, mode,
                           values[distinct[0]])
    if not distinct:
        return ParseResult(None, "no number in the reply", None, (), mode)
    if mode == "lenient":
        for value in reversed(_json_values(body)):
            match = _NUMBER.search(value)
            if match:
                label, number = _canonical_number(match.group(0))
                return ParseResult(label, "JSON answer field", "json", distinct, mode, number)
        marked = None
        for match in _NUMBER_MARKER.finditer(body):
            marked = _canonical_number(match.group(1))
        if marked:
            return ParseResult(marked[0], "answer marker followed by a number (last one wins)", "marker", distinct,
                               mode, marked[1])
        lines = [line for line in body.splitlines() if line.strip()]
        last = [_canonical_number(m.group(0)) for m in _NUMBER.finditer(lines[-1])] if lines else []
        if len({label for label, _ in last}) == 1:
            return ParseResult(last[0][0], "the last line holds exactly one number", "last_line", distinct, mode,
                               last[0][1])
    return ParseResult(None, f"malformed: {len(distinct)} different numbers ({', '.join(distinct)})", None,
                       distinct, mode)
