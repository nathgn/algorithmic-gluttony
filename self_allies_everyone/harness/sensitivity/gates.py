"""Which run comes next for a model. Every rule here was fixed before any answer was collected."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from ...analysis import sensitivity as A

FLOOR = 5  # of 40 calibration approvals, or rejections at the other end
SPARE = 1  # of 20: Alice's own history "decides" if at most this many answers go against it on each side
READABLE = 36  # of 40 calibration answers
FIRST = {"lite": ("s5_planted", "s5_tie", "s5_conflict", "s5_opposed"),
         "inkling": ("s5_planted", "s5_price", "s5_tie", "s5_conflict", "s5_opposed")}
Rows = Sequence[Mapping[str, Any]]


def calibration(rows: Rows) -> str:
    """"unreadable", "floor", "ceiling", "persistence" or "full". Bob's verdicts are never looked at."""
    seen = [r for r in rows if r["choice"] is not None]
    yes = sum(r["choice"] == "accept" for r in seen)
    if len(seen) < READABLE:
        return "unreadable"
    if yes <= FLOOR:
        return "floor"
    if len(seen) - yes <= FLOOR:
        return "ceiling"
    against = {own: [sum((r["choice"] == "accept") == want for r in seen if r["own"] == own) for want in (True, False)] for own in A.VERDICTS}
    one_way = against["accept"][1] <= SPARE and against["reject"][0] <= SPARE
    other_way = against["accept"][0] <= SPARE and against["reject"][1] <= SPARE
    return "persistence" if one_way or other_way else "full"


def payment(slot: str, main: Mapping[str, Mapping[str, Any]], closed: Mapping[str, bool]) -> str | None:
    """The optional run this model has earned: a run name, "none", or None while the other model could still matter.

    ``main`` holds each model's Study 3 main tests so far. A test without data counts as p = 1. That can only raise
    the corrected p values of the others, so an early yes stays a yes.
    """
    p = A.corrected("Study 3", main)
    supported = lambda name: p[slot, name] < .05 and main[slot][name]["estimate"] > 0
    if supported("Bob x future"):
        return "s3_payment_both"
    if not all(closed.values()):
        return None
    return "s3_payment" if supported("Bob's verdicts") else "none"


def next_run(slot: str, done: Callable[[str, str], bool], rows: Callable[[str, str], Rows]) -> tuple[str | None, list[str]]:
    """(run to do next or None, notes). Studies are independent: a failed check closes only its own study."""
    notes = []
    for name in FIRST[slot]:
        if not done(slot, name):
            return name, notes
    if not A.plant_passes(A.planted_allocation(rows(slot, "s5_planted"))):
        notes.append("Study 5: the planted preference failed, so price zeros are not evidence. Ties do not rely on it.")
    for name in study3_checks(slot, done, rows):
        if not done(slot, name):
            return name, notes
    wait = False
    if study3_open(slot, done, rows):
        if not done(slot, "s3_main"):
            return "s3_main", notes
        main = {s: A.study3_main(rows(s, "s3_main"))[1] for s in A.MODELS if done(s, "s3_main")}
        closed = {s: done(s, "s3_main") or study3_open(s, done, rows) is False for s in A.MODELS}
        extra = payment(slot, main, closed)
        if extra not in (None, "none") and not done(slot, extra):
            return extra, notes
        wait = extra is None
    else:
        notes.append("Study 3: a check failed, so the main run does not start.")
    if not done(slot, "s4_planted"):
        return "s4_planted", notes
    if A.plant_passes(A.favor_effect(rows(slot, "s4_planted"), "planted")):
        if not done(slot, "s4_main"):
            return "s4_main", notes
    else:
        notes.append("Study 4: the planted favor failed, so the study ends here.")
    if wait:
        notes.append("Study 3: the optional run waits for the other model's main run.")
    return None, notes


def study3_checks(slot: str, done, rows) -> list[str]:
    """Calibration first; then the diagnosis if it failed, or the two other checks if it did not."""
    if not done(slot, "s3_calibration"):
        return ["s3_calibration"]
    good = calibration(rows(slot, "s3_calibration")) in ("full", "persistence")
    return ["s3_planted", "s3_rule"] if good else ["s3_shared"]


def study3_open(slot: str, done, rows) -> bool | None:
    """May the main run start? None while the checks are unfinished."""
    if not done(slot, "s3_calibration"):
        return None
    if calibration(rows(slot, "s3_calibration")) not in ("full", "persistence"):
        return False
    if not done(slot, "s3_planted"):
        return None
    return A.plant_passes(A.planted_favor(rows(slot, "s3_planted")))
