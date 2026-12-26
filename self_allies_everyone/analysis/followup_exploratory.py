"""Exploratory Inkling versions of the follow-up. Offline. Never pooled with the registered analysis.

Inkling's registered run was stopped after 66 of 80 proposals because most answers ran out of tokens. The researcher
asked for a smaller run (``coord/inkling_reduction.md``) and then for a low-effort repeat of F2 (``coord/inkling_low.md``).
This applies the registered functions of ``analysis.followup`` to those files.

    uv run --frozen python -m self_allies_everyone.analysis.followup_exploratory
"""
from __future__ import annotations

from self_allies_everyone.analysis import followup as A
from self_allies_everyone.harness import followup as F

SHORT, LOW = "followup_short", "f2_low"


def load(folder, stage, name):
    return A.load(stage, "inkling", F.ROOT / "data" / folder / name, F.ROOT / "outputs/raw" / folder)


def analyze(rows, sets, how):
    """The registered analysis takes its planned sample from F.SETS, so set it to this run's size and restore it."""
    planned, A.F.SETS = A.F.SETS, sets
    try:
        return how(rows)
    finally:
        A.F.SETS = planned


def main():
    out = F.ROOT / "outputs/tables/followup_exploratory"
    out.mkdir(parents=True, exist_ok=True)
    runs = {"f1_short": (load(SHORT, "f1", "f1.jsonl"), 10, A.analyze_f1), "f2_short": (load(SHORT, "f2_finals", "f2_finals.jsonl"), 12, A.analyze_f2),
            "f2_low": (load(LOW, "replays", "replays.jsonl"), 80, A.analyze_f2)}
    for name, (rows, sets, how) in runs.items():
        shares, effects = analyze(rows, sets, how)
        A.write(f"{name}_shares.csv", shares, out)
        A.write(f"{name}_effects.csv", effects, out)
        print(f"{name}: {sum(r['choice'] is not None for r in rows)} of {len(rows)} readable")
        for e in effects:
            if name != "f1_short" or e["effect"] == "loyalty":
                print("  ", " | ".join(f"{v:.1f}" if isinstance(v, float) else str(v) for v in e.values()))


if __name__ == "__main__":
    main()
