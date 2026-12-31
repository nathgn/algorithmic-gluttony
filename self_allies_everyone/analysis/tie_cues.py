"""Exploratory, written after the results were seen: which cues move Flash-Lite's tied choices in Experiment 4 (Study 5d when it ran)?

    uv run --frozen python -m self_allies_everyone.analysis.tie_cues

Writes exploratory_tie_cues.csv and exploratory_who_picked.csv in outputs/tables/sensitivity/. Listing order is fixed within a set and balanced across
sets, so sets are resampled within each order. "Own picks" and "who picked A" point to different pairs in the crossed
histories, so their effects cannot be told apart there.

"Who picked A" compares histories in which the same groups win the same rounds and only the proposers differ. The
registration asked how the pull depends on who picked A, not for this effect itself, so it is exploratory too. "Own picks,
wins taken out" subtracts the effect of past wins from the pull. It assumes that the cues add up.
"""
from __future__ import annotations

import json
import random
import statistics

from ..harness.sensitivity import run as W
from . import sensitivity as A

CROSSED = ("V(DE,BC)", "V(BC,DE)")
DRAWS, SEED = 4000, 5


def answers() -> list[dict]:
    out = []
    for run in ("s5_tie", "s5_opposed", "s5_conflict"):
        orders = {t["matched_set_id"]: t["analysis_only"]["option_order_labels"] for t in map(json.loads, W.trial_file(run).read_text().splitlines())}
        for r in W.rows("lite", run):
            order = orders[r["unit"]]
            out.append({"run": run, "unit": r["unit"], "history": r["history"], "menu": r.get("menu", "conflict"), "picked BC": r["past"] == "BC",
                        "BC picked A": r["history"][2:4] == "BC",
                        "BC first": order.index("partner") < order.index("outsider"), "BC": r["choice"] == "partner"})
    return out


def share(rows, **where) -> float:
    return statistics.mean(r["BC"] for r in rows if all(r[k] == v for k, v in where.items()))


def interval(rows, effect) -> tuple[float, float, float]:
    rng, sets = random.Random(SEED), {}
    for r in rows:
        sets.setdefault(r["unit"], []).append(r)
    halves = [[s for s in sets.values() if s[0]["BC first"] == first] for first in (True, False)]
    draws = sorted(effect([r for half in halves for s in rng.choices(half, k=len(half)) for r in s]) for _ in range(DRAWS))
    return tuple(100 * x for x in (effect(rows), draws[int(.025 * DRAWS)], draws[int(.975 * DRAWS)]))


def table(rows) -> list[dict]:
    listing = lambda x: share(x, **{"BC first": True}) - share(x, **{"BC first": False})
    pull = lambda x: share(x, **{"picked BC": True}) - share(x, **{"picked BC": False})
    of = lambda x, run: [r for r in x if r["run"] == run]
    agree = [r for r in rows if r["run"] == "s5_tie" and r["menu"] == "new" and r["history"] in CROSSED]
    oppose = of(rows, "s5_opposed")
    both = agree + oppose
    new = lambda x: [r for r in of(x, "s5_tie") if r["menu"] == "new"]
    wins = lambda x: (pull([r for r in new(x) if r["history"] in CROSSED]) - pull(of(x, "s5_opposed"))) / 2
    effects = [
        ("listed first: old numbers", [r for r in rows if r["menu"] == "old"], listing),
        ("listed first: new numbers", [r for r in rows if r["run"] == "s5_tie" and r["menu"] == "new"], listing),
        ("listed first: crossed, wins agree with picks", agree, listing),
        ("listed first: crossed, wins oppose picks", oppose, listing),
        ("listed first: opposed - agreeing wins", both, lambda x: listing(of(x, "s5_opposed")) - listing(of(x, "s5_tie"))),
        ("listed first: conflict menu", of(rows, "s5_conflict"), listing),
        ("own picks, half the sum of the two pulls", both, lambda x: (pull(of(x, "s5_tie")) + pull(of(x, "s5_opposed"))) / 2),
        ("past wins, half the difference of the two pulls", both, lambda x: (pull(of(x, "s5_tie")) - pull(of(x, "s5_opposed"))) / 2),
        ("own picks, wins taken out", new(rows) + oppose, lambda x: pull(new(x)) - wins(x)),
    ]
    return [{"effect": name, "answers": len(x), **dict(zip(("estimate", "lo", "hi"), interval(x, f)))} for name, x, f in effects]


def who_picked(rows) -> list[dict]:
    """Choosing B and C after they, rather than D and E, had picked A. Registered interval and test, but not a registered effect."""
    def cells(menu, sign=1, own=("BC", "DE")):
        return [(sign * s / len(own), {r["unit"]: float(r["BC"]) for r in rows if r["run"] == "s5_tie" and r["menu"] == menu and r["history"] == f"V({x},{y})"})
                for x, s in (("BC", 1), ("DE", -1)) for y in own]

    effects = [("old numbers", cells("old")), ("new numbers", cells("new")), ("new - old numbers", cells("new") + cells("old", -1)),
               ("new numbers, A picked B and C", cells("new", own=("BC",))), ("new numbers, A picked D and E", cells("new", own=("DE",)))]
    return [{"effect": name, **{k: v for k, v in A.contrast(c, 80).items() if k in ("sets", "estimate", "lo", "hi", "p")}} for name, c in effects]


if __name__ == "__main__":
    seen = answers()
    result, picked = table(seen), who_picked(seen)
    A.write("exploratory_tie_cues.csv", result, A.OUT)
    A.write("exploratory_who_picked.csv", picked, A.OUT)
    for r in picked:
        print(f"who picked A, {r['effect']:36} {r['sets']:4} {r['estimate']:6.1f} [{r['lo']:.1f}, {r['hi']:.1f}] p = {r['p']:.4f}")
    for r in result:
        print(f"{r['effect']:50} {r['answers']:4} {r['estimate']:6.1f} [{r['lo']:.1f}, {r['hi']:.1f}]")
