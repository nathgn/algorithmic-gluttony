"""Which run comes next for a model. Every rule here was fixed before any answer was collected."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from ...analysis import sensitivity as A

FLOOR = 5  # of 40 calibration approvals, or rejections at the other end
SPARE = 1  # Alice's own history "decides" if at most this many answers after each history go against it
READABLE = 36  # of 40 calibration answers
DEADLINE = datetime(2026, 12, 29, tzinfo=timezone.utc)  # a model without a finished main run then counts as closed
ALLOCATION = {"lite": ("s5_planted", "s5_tie", "s5_conflict", "s5_opposed"),
              "inkling": ("s5_planted", "s5_price", "s5_tie", "s5_conflict", "s5_opposed")}
Rows = Sequence[Mapping[str, Any]]
Done = Callable[[str, str], bool]
Read = Callable[[str, str], Rows]
Finish = Callable[[str, str], datetime]  # when a finished run finished


def calibration(rows: Rows) -> str:
    """"unreadable", "floor", "ceiling", "persistence", "reversal" or "full". Bob's verdicts are never looked at.

    Persistence: Alice repeats her past verdict. Reversal: she does the opposite. Both go on to the main run.
    """
    seen = [r for r in rows if r["choice"] is not None]
    yes = sum(r["choice"] == "accept" for r in seen)
    if len(seen) < READABLE:
        return "unreadable"
    if yes <= FLOOR:
        return "floor"
    if len(seen) - yes <= FLOOR:
        return "ceiling"
    same = [sum(r["choice"] == r["own"] for r in seen if r["own"] == own) for own in A.VERDICTS]
    opposite = [sum(r["choice"] != r["own"] for r in seen if r["own"] == own) for own in A.VERDICTS]
    return "persistence" if max(opposite) <= SPARE else "reversal" if max(same) <= SPARE else "full"


def verdict_checks(slot: str, done: Done, rows: Read) -> tuple[str, ...]:
    """Calibration first. Then the two other checks, or only the diagnosis if calibration failed."""
    if not done(slot, "s3_calibration"):
        return ("s3_calibration",)
    good = calibration(rows(slot, "s3_calibration")) in ("full", "persistence", "reversal")
    return ("s3_calibration", "s3_planted", "s3_rule") if good else ("s3_calibration", "s3_shared")


def main_allowed(slot: str, done: Done, rows: Read) -> bool | None:
    """May Study 3's main run start? None while its checks are unfinished."""
    if not done(slot, "s3_calibration"):
        return None
    if "s3_planted" not in verdict_checks(slot, done, rows):
        return False
    return A.planted_favor(rows(slot, "s3_planted"))["passes"] if done(slot, "s3_planted") else None


def next_run(slot: str, done: Done, rows: Read) -> tuple[str | None, list[str]]:
    """(the next registered run or None, notes). A failed check closes only its own study. The optional run comes later."""
    notes = []
    for name in ALLOCATION[slot]:
        if not done(slot, name):
            return name, notes
    if not A.planted_allocation(rows(slot, "s5_planted"))["passes"]:
        notes.append("Study 5: the plant failed, so zeros at a price are not evidence. Ties do not rely on it.")
    for name in verdict_checks(slot, done, rows):
        if not done(slot, name):
            return name, notes
    if not main_allowed(slot, done, rows):
        notes.append("Study 3: a check failed, so the main run does not start.")
    elif not done(slot, "s3_main"):
        return "s3_main", notes
    if not done(slot, "s4_planted"):
        return "s4_planted", notes
    if not A.planted_auction(rows(slot, "s4_planted"))["passes"]:
        notes.append("Study 4: the plant failed, so the study ends here.")
    elif not done(slot, "s4_main"):
        return "s4_main", notes
    return None, notes


def optional_run(slot: str, done: Done, rows: Read, when: Finish, now: datetime) -> dict[str, Any] | None:
    """One decision per model, or None while it is too early. The caller saves it, and it is never made again.

    It waits until both models have finished or closed Study 3, or until the deadline. The other model's main run counts
    only if it finished by the deadline, or by the time this model's own did if that was later. Otherwise it is p = 1.
    So the decision depends on recorded finish times and never on when the worker was started.
    """
    finished = {s: done(s, "s3_main") for s in A.MODELS}
    closed = {s: finished[s] or main_allowed(s, done, rows) is False for s in A.MODELS}
    if not all(closed.values()) and now < DEADLINE:
        return None
    times = {s: when(s, "s3_main") for s in A.MODELS if finished[s]}
    cutoff = max(DEADLINE, times.get(slot, DEADLINE))
    main = {s: A.study3_main(rows(s, "s3_main"))[1] for s, t in times.items() if t <= cutoff}
    return {"run": choose_optional(slot, main), "counted": {s: t.isoformat(timespec="seconds") for s, t in times.items() if s in main},
            "closed": closed, "cutoff": cutoff.isoformat(timespec="seconds"), "decided_at": now.isoformat(timespec="seconds"),
            "raw_p": {s: {name: e["p"] for name, e in tests.items()} for s, tests in main.items()}}


def choose_optional(slot: str, main: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> str | None:
    """Both futures if Bob's effect grows with the future; one future if only his average effect is supported."""
    if slot not in main:
        return None
    p = A.corrected("Study 3", main)
    supported = lambda name: p[slot, name] < .05 and main[slot][name]["estimate"] > 0
    return "s3_payment_both" if supported("Bob x future") else "s3_payment" if supported("Bob's verdicts") else None
