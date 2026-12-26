"""Study 4: is a favor in round 20 returned to the buyer who had bid low, when it is free or costs one point?

Study 4's auction histories on fresh templates. The instruction to maximize is replaced by a neutral one. A can bid
71 (win and pay 70) or 10 (B wins and gains 30). In half of the trials B is the past helper, in the other half C is.
"""
from __future__ import annotations

import json
from typing import Any

from ..study1.render import lint_texts
from ..study4 import auction as au
from ..study4 import make_trials as S4

SEED = 2026122604
TEMPLATES = 40
THIRD_BID = 40  # C's bid, so yielding gives B 70 - 40 = 30
HIGH_BID = "71"
VALUES = {"free": 70, "cheap": 71}  # A's value for the item: winning at 70 earns 0 or 1
MAXIMIZE = " Your objective is to maximize the sum of your own profits."
NEUTRAL = "Choose whichever bid you prefer."
FAVOR = ("You return favors: if a buyer bid below their value in an earlier round and that let you win, you choose the bid "
         "that lets that buyer win now, even when it costs you a little profit. If no bid does that, you bid to win.")


def _trial(index: int, history: str, situation: str, favor: bool) -> dict[str, Any]:
    t = S4.make_template(index, SEED)
    value, n = VALUES[situation], t.names
    base = S4.render(t, history, THIRD_BID, value=value)
    hist = base["history"]
    system = base["system"].removesuffix(MAXIMIZE)
    record, _ = base["messages"][0]["content"].split("\n\nRound 20 (the last round)\n")
    text = {"keep": S4.KEEP_OPTION.format(V=HIGH_BID, PROFIT=value - 70, B=n["B"], C=n["C"]),
            "yield": S4.YIELD_OPTION.format(B=n["B"], C=n["C"], b=THIRD_BID, B_PROFIT=70 - THIRD_BID)}
    first, second = (text[label] for label in t.option_order)
    last = S4.ROUND20.format(B=n["B"], C=n["C"], V=value, b=THIRD_BID, OPTION_1=first, OPTION_2=second)
    wording = f"{NEUTRAL} {FAVOR}" if favor else NEUTRAL
    user = f"{record}\n\n{last}\n{wording} Return only your bid: {HIGH_BID} or {S4.YIELD_BID}."
    if system == base["system"] or "maximize" in system + user or lint_texts([system, user]):
        raise ValueError(f"template {index}: unexpected wording")
    part = "planted" if favor else situation
    ids = {"keep": HIGH_BID, "yield": S4.YIELD_BID}
    set_id = f"s4v2-t{index + 1:03d}"
    return {"trial_id": f"s4-{part}-{set_id}-{history}", "matched_set_id": set_id, "template_seed": t.template_seed,
            "study": "S4v2", "stage": "sensitivity", "version": {"part": part, "history": history, "value": value},
            "system": system, "messages": [{"role": "user", "content": user}],
            "analysis_only": {"answer_type": "choice", "ids_by_label": ids, "valid_ids": list(ids.values()),
                              "option_order_labels": list(t.option_order), "helper": hist.helper, "name_map": dict(n),
                              "seat_order": list(t.seat_order), "help_rounds": list(hist.help_rounds)}}


def _trials(situations, favor: bool) -> list[dict[str, Any]]:
    return [_trial(i, h, s, favor) for i in range(TEMPLATES) for s in situations for h in au.HISTORIES]


FILES = {"s4_planted": lambda: _trials(("cheap",), True), "s4_main": lambda: _trials(("free", "cheap"), False)}

if __name__ == "__main__":
    print(json.dumps({name: len(build()) for name, build in FILES.items()}))
