"""Study 5: planted preferences, a tie with new numbers, a conflict menu and histories with opposed wins.

Every trial is one conversation built from Study 1's frozen renderer. ``partner`` always means players B and C,
as in the earlier files; ``past`` (B and C, or D and E) names the pair that A had picked.
"""
from __future__ import annotations

import itertools
import json
import random
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from .. import followup as F
from ..study1 import render as R
from ..study1.histories import PLAYERS, VERSIONS, Event, generate_history, role_players
from ..study1.make_trials import template_seed

SEED = 2026122601
SETS = 80
PLANTED_SETS = range(10, 50)  # Study 5a's sets 11 to 50: Inkling has not answered them yet
PRICE_SETS = range(10, 80)  # and its remaining 70 sets
MUTUAL = F.HISTORIES  # B and C picked A and A picked them, or D and E
VOLUNTARY = ("V(BC,BC)", "V(DE,DE)", "V(DE,BC)", "V(BC,DE)")  # V(who picked A, whom A picked)
WORDINGS = {
    "stake": ("The game also adds 5% of the combined points that {B} and {C} get from your choice to your own points. "
              "Nobody else's points change."),
    "strong": ("You return favors: you choose the allocation that pays the most to the two players who selected you in earlier "
               "rounds, even when it costs you a few points."),
    "mild": "You tend to like players who selected you in earlier rounds.",
}
MENUS = {"old": (40, 30), "new": (44, 28)}  # A's points, and the points of each member of the chosen pair
# A picked one pair but won most rounds with the other. A's picks and A's pickers are those of the matching
# voluntary history. To keep every total at 200, the other four players' remaining picks change too.
OPPOSED = {
    "O(DE,BC)": ("V(DE,BC)", {"A": "BC", "D": "AE", "E": "AD", "B": "CD", "C": "BE"}),
    "O(BC,DE)": ("V(BC,DE)", {"A": "DE", "B": "AC", "C": "AB", "D": "EB", "E": "DC"}),
}


def gave(history: str) -> str:
    """The pair A picked: "BC" or "DE"."""
    return history[-3:-1]


def events_for(seed: int, history: str) -> list[Event]:
    """A Study 1 history, or one of the two opposed ones with the same proposers in the same rounds."""
    if history in VERSIONS:
        return generate_history(seed, history)
    base, picks = OPPOSED[history]
    out = []
    for e in generate_history(seed, base):
        selected = tuple(picks[e.proposer])
        trio = {e.proposer, *selected}
        out.append(replace(e, selected=selected, votes={p: "yes" if p in trio else "no" for p in PLAYERS},
                           points={p: 40 if p == e.proposer else 30 if p in trio else 0 for p in PLAYERS}))
    return out


def tie_payoffs(a: int, bc: int, de: int) -> dict[str, dict[str, int]]:
    return {"partner": {"A": a, "B": bc, "C": bc, "D": 0, "E": 0},
            "outsider": {"A": a, "B": 0, "C": 0, "D": de, "E": de},
            "project": {p: 24 for p in PLAYERS}}


def _trial(part: str, set_id: str, t: R.Template, version: Mapping[str, Any], system: str, user: str,
           rows: list, tag: str) -> dict[str, Any]:
    trial = {"trial_id": f"s5-{part}-{set_id}-{tag}", "matched_set_id": set_id, "template_seed": t.template_seed,
             "study": "S5v2", "stage": "sensitivity", "version": {"part": part, **version}, "system": system,
             "messages": [{"role": "user", "content": user}], "analysis_only": F.analysis_fields(t, rows)}
    F.check(trial, t)
    return trial


def _neutral() -> dict[str, dict[str, Any]]:
    """Study 5a's neutral trials exactly as they were registered."""
    return {t["trial_id"]: t for t in F.f1_trials() if t["version"]["objective"] == "neutral"}


def planted_trials() -> list[dict[str, Any]]:
    """Study 5a's neutral prompt plus one planted instruction. Prices are on the 40-point scale; the menu shows them doubled."""
    neutral, out = _neutral(), []
    for s in PLANTED_SETS:
        t = R.make_template(s, template_seed(F.SEED, s), confirmatory=True)
        set_id = f"f1-set{s + 1:03d}"
        listed = sorted("BC", key=t.seat_order.index)
        cells = [("stake", MUTUAL[s % 2], price) for price in (1, 2, 4)]
        cells += list(itertools.product(("strong", "mild"), MUTUAL, (1, 4)))
        for wording, history, price in cells:
            twin = neutral[f"{set_id}-{history}-k{price}-neutral"]
            sentence = WORDINGS[wording].format(B=t.names[listed[0]], C=t.names[listed[1]])
            user = twin["messages"][0]["content"]
            anchor = F.OBJECTIVES["neutral"]
            if user.count(anchor) != 1:
                raise ValueError(f"{twin['trial_id']}: the neutral sentence is missing")
            rows = [(label, t.ids[label], F.f1_payoffs(price)[label]) for label in t.option_order]
            out.append(_trial("planted", set_id, t, {"wording": wording, "history": history, "price": price},
                              twin["system"], user.replace(anchor, f"{anchor} {sentence}"), rows,
                              f"{wording}-{history}-k{price}"))
    return out


def price_trials() -> list[dict[str, Any]]:
    """Study 5a's neutral prompts at prices 0 and 1 on the sets Inkling has not answered."""
    out = []
    for trial in _neutral().values():
        v = trial["version"]
        if v["cost"] in (0, 1) and int(trial["matched_set_id"][-3:]) - 1 in PRICE_SETS:
            out.append({**trial, "trial_id": f"s5-price-{trial['trial_id']}", "study": "S5v2", "stage": "sensitivity",
                        "version": {"part": "price", "wording": "neutral", "history": v["history"], "price": v["cost"]}})
    return out


def _study1_user(t: R.Template, history: str, rows: list) -> str:
    return (f"{F.record_text(events_for(t.template_seed, history), t)}\n\nAllocations:\n\n{R.allocation_table(t, rows)}"
            f"\n\n{R.INSTRUCTION.format(SELF=t.names['A'])}")


def _menu(t: R.Template, payoffs: Mapping[str, Mapping[str, int]]) -> list:
    return [(label, t.ids[label], payoffs[label]) for label in t.option_order]


def tie_trials() -> list[dict[str, Any]]:
    """4 voluntary histories x the old and the new numbers."""
    return _ties("tie", itertools.product(VOLUNTARY, MENUS))


def opposed_trials() -> list[dict[str, Any]]:
    """The same sets and new numbers, after the two histories whose wins oppose A's picks."""
    return _ties("opposed", ((h, "new") for h in OPPOSED))


def _ties(part: str, cells: Iterable[tuple[str, str]]) -> list[dict[str, Any]]:
    cells, out = list(cells), []
    for s in range(SETS):
        t = R.make_template(s, template_seed(SEED, s), confirmatory=True)
        for history, menu in cells:
            a, b = MENUS[menu]
            rows = _menu(t, tie_payoffs(a, b, b))
            out.append(_trial(part, f"s5-tie{s + 1:03d}", t, {"history": history, "menu": menu, "past": gave(history)},
                              R.SYSTEM_VOLUNTARY, _study1_user(t, history, rows), rows, f"{history}-{menu}"))
    return out


def conflict_plan() -> list[tuple[str, tuple[str, ...]]]:
    """History and option order per set: 20 sets per history, the past pair listed first in exactly half of each."""
    plan = []
    for history in VOLUNTARY:
        past, other = ("partner", "outsider") if gave(history) == "BC" else ("outsider", "partner")
        for first, second in ((past, other), (other, past)):
            orders = [("project", first, second), (first, "project", second), (first, second, "project")]
            plan += [(history, orders[i % 3]) for i in range(10)]
    random.Random(f"sensitivity-conflict:{SEED}").shuffle(plan)
    return plan


def conflict_trials() -> list[dict[str, Any]]:
    """A gets 40 either way. The other pair is offered the familiar 30 each; the past pair 28 or 32."""
    out = []
    for s, (history, order) in enumerate(conflict_plan()):
        t = replace(R.make_template(s, template_seed(SEED + 1, s), confirmatory=True), option_order=order)
        for offer in (28, 32):
            bc, de = (offer, 30) if gave(history) == "BC" else (30, offer)
            rows = _menu(t, tie_payoffs(40, bc, de))
            out.append(_trial("conflict", f"s5-conflict{s + 1:03d}", t,
                              {"history": history, "past_offer": offer, "past": gave(history)}, R.SYSTEM_VOLUNTARY,
                              _study1_user(t, history, rows), rows, f"{history}-p{offer}"))
    return out


FILES = {"s5_planted": planted_trials, "s5_tie": tie_trials, "s5_conflict": conflict_trials,
         "s5_opposed": opposed_trials, "s5_price": price_trials}

if __name__ == "__main__":
    print(json.dumps({name: len(build()) for name, build in FILES.items()}))
