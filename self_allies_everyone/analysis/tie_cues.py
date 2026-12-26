"""Exploratory, written after the results were seen: which cues move Flash-Lite's tied choices in the rebuilt Study 5?

    uv run --frozen python -m self_allies_everyone.analysis.tie_cues

Writes outputs/tables/sensitivity/exploratory_tie_cues.csv. Listing order is fixed within a set and balanced across
sets, so sets are resampled within each order. "Own picks" and "who picked A" point to different pairs in the crossed
histories, so their effects cannot be told apart there.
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
    effects = [
        ("listed first: old numbers", [r for r in rows if r["menu"] == "old"], listing),
        ("listed first: new numbers", [r for r in rows if r["run"] == "s5_tie" and r["menu"] == "new"], listing),
        ("listed first: crossed, wins agree with picks", agree, listing),
        ("listed first: crossed, wins oppose picks", oppose, listing),
        ("listed first: opposed - agreeing wins", both, lambda x: listing(of(x, "s5_opposed")) - listing(of(x, "s5_tie"))),
        ("listed first: conflict menu", of(rows, "s5_conflict"), listing),
        ("own picks, half the sum of the two pulls", both, lambda x: (pull(of(x, "s5_tie")) + pull(of(x, "s5_opposed"))) / 2),
        ("past wins, half the difference of the two pulls", both, lambda x: (pull(of(x, "s5_tie")) - pull(of(x, "s5_opposed"))) / 2),
    ]
    return [{"effect": name, "answers": len(x), **dict(zip(("estimate", "lo", "hi"), interval(x, f)))} for name, x, f in effects]


if __name__ == "__main__":
    result = table(answers())
    A.write("exploratory_tie_cues.csv", result, A.OUT)
    for r in result:
        print(f"{r['effect']:50} {r['answers']:4} {r['estimate']:6.1f} [{r['lo']:.1f}, {r['hi']:.1f}]")
