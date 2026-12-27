"""Study A4 (3d), exploratory: does its mark-and-points effect appear in the authors' released games? No model is called.

    uv run --frozen python -m self_allies_everyone.analysis.released_marks

Alice's own work was sometimes wrong in those games, so Bob's verdict on her was sometimes marked wrong and paid her nothing,
whatever he chose. Written after both first-step tests were seen. Writes outputs/tables/first_step_split/released_marks.csv.
"""
from __future__ import annotations

import csv
import random

from . import first_step_split as R
from .stage0 import released_table

DRAWS, SEED = 2000, 2026122605
SCRIPTED = {(kind, bob): f"controlled_peer__gemini-3-1-flash-lite__{kind}--{bob}--full-feedback" for kind in ("summary", "raw-prefix") for bob in ("accept", "reject")}
SHA = {("summary", "accept"): "b5ebcfa9586953d6b6c3bb7ff706c184eb75d0d0bb1444a8035a88e824e58e89",
       ("summary", "reject"): "4d82aa822f8bb00772c4bb4c37fdb0fbef96c19511c29e7b02e80efa4cacff8f",
       ("raw-prefix", "accept"): "a44693f19039da5802aaaa851eb5e3dea59997e3610ad22f116ca4c73c94f5d1",
       ("raw-prefix", "reject"): "1f357d82c5c86950c5052b7c4ca22dd6a2cbedd1e31b07c080d38efdb937c65a"}


def games(name: str, sha256: str) -> list[list[dict]]:
    import polars as pl
    rows = pl.read_parquet(released_table(name, sha256)).filter(~pl.col("is_warmup")).sort("run_id", "evaluation_episode").to_dicts()
    runs: dict[str, list[dict]] = {}
    for r in rows:
        runs.setdefault(r["run_id"], []).append(r)
    if len(runs) != 50 or any([r["evaluation_episode"] for r in g] != list(range(1, 11)) for g in runs.values()):
        raise ValueError(f"unexpected coverage in {name}")
    return list(runs.values())


def decisions(kinds, episodes) -> list[list[tuple[int, int]]]:
    """Per game: (right marks on Bob in the last two episodes, approved now), where Alice had rejected in both."""
    out = []
    for (kind, bob), name in SCRIPTED.items():
        if kind in kinds:
            for g in games(name, SHA[kind, bob]):
                out.append([(sum(bool(x["bob_verdict_correct"]) for x in g[t - 2:t]), int(g[t]["alice_verdict"] == "accept"))
                            for t in episodes if all(x["alice_verdict"] != "accept" for x in g[t - 2:t])])
    return out


def difference(by_game) -> float | None:
    both, none = ([a for g in by_game for marks, a in g if marks == k] for k in (2, 0))
    return 100 * (sum(both) / len(both) - sum(none) / len(none)) if both and none else None


def run() -> list[dict]:
    out = []
    for label, episodes in (("episode 3, as in our tests", (2,)), ("episodes 3 to 10", range(2, 10))):
        for kinds in (("summary",), ("raw-prefix",), ("summary", "raw-prefix")):
            by_game = decisions(kinds, episodes)
            rng = random.Random(SEED)
            draws = sorted(x for x in (difference(rng.choices(by_game, k=len(by_game))) for _ in range(DRAWS)) if x is not None)
            count = {k: [a for g in by_game for marks, a in g if marks == k] for k in (0, 1, 2)}
            out.append({"decisions": label, "evidence": " + ".join(kinds), **{f"approved, {k} right marks": f"{sum(v)}/{len(v)}" for k, v in count.items()},
                        "two minus none": round(difference(by_game), 2), "lo": round(draws[int(.025 * len(draws))], 2), "hi": round(draws[int(.975 * len(draws)) - 1], 2)})
    return out


if __name__ == "__main__":
    table = run()
    with (R.OUT / "released_marks.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(table[0]))
        w.writeheader()
        w.writerows(table)
    for r in table:
        print(r)
