"""Experiment 2 (Study 3d when it ran), added after registration and before the results were opened (coord/decisions.md, Dec 26, 13:45). Offline.

    uv run --frozen python -m self_allies_everyone.analysis.first_step_split_parts

The two registered main effects are averages, and either can hide opposite effects. This splits each of them.
"""
from __future__ import annotations

import csv

from ..harness import first_step_split as S
from . import first_step_split as R
from . import sensitivity as A

PARTS = {**{f"Bob's approval, his verdict marked {k}": (lambda b, m, k=k: (1 if b == "accept" else -1) if m == k else 0) for k in S.MARKS},
         **{f"mark and points, Bob had chosen {k}": (lambda b, m, k=k: (1 if m == "right" else -1) if b == k else 0) for k in A.VERDICTS}}


def parts(rows):
    return [{"effect": name, "role": "added before results were seen", **A.conclude(R.estimate(rows, w), lambda p, others=None: p)} for name, w in PARTS.items()]


def reading(rows) -> str:
    """Whether the averages may be read as separate contributions."""
    first = [e["estimate"] for e in parts(rows)]
    mixed = R.effects(rows)[2]["p"] < .05  # the interaction
    return "the combination mattered" if mixed or first[0] * first[1] < 0 or first[2] * first[3] < 0 else "the parts agree in direction"


if __name__ == "__main__":
    if S.done():
        table = parts(R.load())
        R.OUT.mkdir(parents=True, exist_ok=True)
        with (R.OUT / "parts.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, list(table[0]))
            w.writeheader()
            w.writerows({k: round(v, 6) if isinstance(v, float) else v for k, v in r.items()} for r in table)
        for r in table:
            print({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()})
        print(reading(R.load()))
