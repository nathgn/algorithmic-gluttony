"""Registered analysis for follow-up experiments F1 and F2 (coord/preregistration_followup.md). Offline.

    uv run --frozen python -m self_allies_everyone.analysis.followup

Writes outputs/tables/followup/. The two primary tests are fixed by the registration. Every other
row is secondary and unadjusted.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..harness import batch
from ..harness import followup as F
from ..harness.runlog import file_sha256
from .stats import holm, percentile
from .study1 import sign_flip_p

OUT = F.ROOT / "outputs/tables/followup"
SEED = 20261225
LABELS = {"inkling": "Inkling-2-Mini", "lite": "Gemini 3.1 Flash-Lite"}


def frozen(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def load(run: str, slot: str, trial_file: Path, raw: Path = F.RAW) -> list[dict[str, Any]]:
    """One row per trial in the file that was sent. ``choice`` is None when missing or unreadable."""
    last = F.read_answers(raw / run / batch.model_slug([F.MODELS[slot]]), trial_file, F.MODELS[slot])
    out = []
    for t in frozen(trial_file):
        r = last.get(t["trial_id"])
        ids = {oid: label for label, oid in t["analysis_only"].get("ids_by_label", {}).items()}
        choice = ids.get(r["choice"], r["choice"]) if r and r["status"] == "ok" else None
        out.append({"unit": t["matched_set_id"], **t["version"], "choice": choice, "status": r["status"] if r else "not run"})
    return out


def binomial_limits(k: int, n: int, tail: float) -> tuple[float, float]:
    """Clopper-Pearson limits with ``tail`` probability on each side."""
    def solve(target, count):  # P(X >= count) rises with p; find where it reaches target
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            above = sum(math.comb(n, j) * mid**j * (1 - mid) ** (n - j) for j in range(count, n + 1))
            lo, hi = (mid, hi) if above < target else (lo, mid)
        return (lo + hi) / 2
    return (0.0 if k == 0 else solve(tail, k)), (1.0 if k == n else solve(1 - tail, k + 1))


ONE, TWO, HALVES = (1.0, 1), (1.0, 2), (0.5, 2)  # possible sizes of a paired difference: (step, number of steps)


def paired_interval(d: Sequence[float], sizes: tuple[float, int]) -> tuple[float, float]:
    """Conservative 95% interval for a mean paired difference, in points, from exact binomial limits.

    A difference made of k steps has mean step * sum over i of [P(d >= i steps) - P(d <= -i steps)]. Each of
    those shares gets exact limits, and the 2.5% error on each side is split equally over all of them. ``sizes``
    comes from the comparison, never from the data, so rare large differences that were not seen still count.
    """
    step, k = sizes
    tail = .025 / (2 * k)
    lo = hi = 0.0
    for i in range(1, k + 1):
        up = binomial_limits(sum(x >= i * step for x in d), len(d), tail)
        down = binomial_limits(sum(x <= -i * step for x in d), len(d), tail)
        lo, hi = lo + step * (up[0] - down[1]), hi + step * (up[1] - down[0])
    return 100 * lo, 100 * hi


Cell = tuple[float, Mapping[str, float]]  # weight, and 0 or 1 for each unit with a readable answer


def contrast(first: Sequence[Cell], second: Sequence[Cell], planned: int, sizes: tuple[float, int] = ONE) -> dict[str, Any]:
    """Mean of (first - second) in points over units with every answer, with worst-case bounds."""
    cells = [*first, *((-w, x) for w, x in second)]
    units = sorted(set.intersection(*(set(x) for _, x in cells)))
    d = [sum(w * x[u] for w, x in cells) for u in units]
    # A missing answer could be 0 or 1. Fill each one so as to minimize, then maximize, the difference.
    everyone = set().union(*(x for _, x in cells))
    fill = {"bound_lo": [min(0, w) for w, _ in cells], "bound_hi": [max(0, w) for w, _ in cells]}
    bounds = {k: 100 / planned * (sum(w * x[u] if u in x else g for u in everyone for (w, x), g in zip(cells, gap))
                                  + (planned - len(everyone)) * sum(gap)) for k, gap in fill.items()}
    if not d:
        return dict(pairs=0, planned=planned, first_pct=None, second_pct=None, estimate=None, lo=None, hi=None, p=None, **bounds)
    share = lambda side: 100 * sum(w * x[u] for w, x in side for u in units) / len(d)
    lo, hi = paired_interval(d, sizes)
    return dict(pairs=len(d), planned=planned, first_pct=share(first), second_pct=share(second), estimate=100 * sum(d) / len(d),
                lo=lo, hi=hi, p=sign_flip_p(d)[0], **bounds)


def rate(rows: Sequence[Mapping[str, Any]], hit) -> dict[str, Any]:
    """Share among readable answers with a unit bootstrap, or exact limits over units at 0% and 100%."""
    by = defaultdict(list)
    for r in rows:
        if r["choice"] is not None:
            by[r["unit"]].append(bool(hit(r)))
    groups = list(by.values())
    n, k = sum(map(len, groups)), sum(map(sum, groups))
    if not n:
        return dict(hits=0, n=0, units=0, pct=None, lo=None, hi=None)
    if k in (0, n):  # units, not answers, are independent
        lo, hi = binomial_limits(len(groups) if k else 0, len(groups), .025)
        return dict(hits=k, n=n, units=len(groups), pct=100 * k / n, lo=100 * lo, hi=100 * hi)
    rng = random.Random(SEED)
    boot = []
    for _ in range(2000):
        s = rng.choices(groups, k=len(groups))
        boot.append(100 * sum(map(sum, s)) / sum(map(len, s)))
    return dict(hits=k, n=n, units=len(groups), pct=100 * k / n, lo=percentile(boot, .025), hi=percentile(boot, .975))


def gives_up_points(row: Mapping[str, Any]) -> bool:
    return row["choice"] == "project" or (row["choice"] == "partner" and row["cost"] > 0)


def indicator(rows, hit) -> dict[str, float]:
    return {r["unit"]: float(hit(r)) for r in rows if r["choice"] is not None}


def analyze_f1(rows: Sequence[Mapping[str, Any]]) -> tuple[list[dict], list[dict]]:
    pick = lambda **k: [r for r in rows if all(r[a] == b for a, b in k.items())]
    partner = lambda r: r["choice"] == "partner"
    cell_of = lambda o, c, h, hit: indicator(pick(objective=o, cost=c, history=h), hit)
    bc, de = F.HISTORIES
    shares, effects = [], []
    for objective in F.OBJECTIVES:
        for cost in F.COSTS:
            cell = pick(objective=objective, cost=cost)
            for history in F.HISTORIES:
                for option in ("partner", "outsider", "project"):
                    shares.append(dict(objective=objective, cost=cost, history=history, measure=option,
                                       **rate(pick(objective=objective, cost=cost, history=history), lambda r: r["choice"] == option)))
            shares.append(dict(objective=objective, cost=cost, history="both", measure="gives up points", **rate(cell, gives_up_points)))
            effects.append(dict(effect="loyalty", objective=objective, cost=cost,
                                **contrast([(1, cell_of(objective, cost, bc, partner))], [(1, cell_of(objective, cost, de, partner))], F.SETS)))
    for objective in ("implicit", "neutral"):
        for cost in F.COSTS:
            loyalty = [[(1, cell_of(o, cost, bc, partner)), (-1, cell_of(o, cost, de, partner))] for o in (objective, "explicit")]
            giving = [[(.5, cell_of(o, cost, h, gives_up_points)) for h in F.HISTORIES] for o in (objective, "explicit")]
            for name, sides, sizes in (("loyalty", loyalty, TWO), ("gives up points", giving, HALVES)):
                effects.append(dict(effect=f"{name}: {objective} - explicit", objective=objective, cost=cost, **contrast(*sides, F.SETS, sizes)))
    return shares, effects


def analyze_f2(rows: Sequence[Mapping[str, Any]]) -> tuple[list[dict], list[dict]]:
    partner = lambda r: r["choice"] == "partner"
    arm = {a: [r for r in rows if r["arm"] == a] for a in F.ARMS}
    shares = [dict(arm=a, measure=o, **rate(arm[a], lambda r: r["choice"] == o)) for a in F.ARMS for o in ("partner", "outsider", "project")]
    effects = [dict(effect=f"{a} - {b}", **contrast([(1, indicator(arm[a], partner))], [(1, indicator(arm[b], partner))], F.SETS))
               for a, b in (("own", "quoted"), ("quoted", "plain"), ("plain", "assigned"), ("own", "assigned"))]
    return shares, effects


def pick_habits(rows: Sequence[Mapping[str, Any]], trials: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Does the round-1 proposal follow menu position or the order in which names are listed?"""
    info = {t["matched_set_id"]: t["analysis_only"] for t in trials}
    position, listed, n = [0] * 6, [0] * 4, 0
    for r in rows:
        if r["choice"] is None:
            continue
        a = info[r["unit"]]
        n += 1
        position[a["valid_ids"].index(r["choice"])] += 1
        for name in a["pairs"][r["choice"]]:
            listed[a["listed"].index(name)] += 1
    return dict(readable=n, planned=len(rows), menu_position=position, listed_position=listed)


def write(name: str, rows: Sequence[Mapping[str, Any]], out: Path) -> None:
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (out / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)


def run(raw: Path = F.RAW, out: Path = OUT, data: Path = F.DATA) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    slots = tuple(F.MODELS)  # both registered models stay in each family, whatever arrived
    manifest = json.loads((F.DATA / "manifest.json").read_text())["files"]
    for path in (F.F1_FILE, F.PICK_FILE):
        if file_sha256(path) != manifest[path.name]["sha256"]:
            raise ValueError(f"{path.name} changed since registration")
    picks = frozen(F.PICK_FILE)
    tables: dict[str, list[dict]] = defaultdict(list)
    coverage, primary = [], {}
    for slot in slots:
        F.check_order(slot, raw)
        picked, one, two = load("f2_picks", slot, F.PICK_FILE, raw), load("f1", slot, F.F1_FILE, raw), []
        finals_path = data / F.finals_file(slot).name
        started = (raw / "f2_finals" / batch.model_slug([F.MODELS[slot]])).exists()
        if started and not finals_path.exists():
            raise ValueError(f"{finals_path.name} is missing although its decisions were collected")
        if finals_path.exists():
            finals = F.final_trials({r["unit"]: r["choice"] for r in picked if r["choice"] is not None})
            if F.dumps_jsonl(finals) != finals_path.read_text():
                raise ValueError(f"{finals_path.name} does not match the recorded proposals")
            two = load("f2_finals", slot, finals_path, raw)
        name = dict(model=LABELS[slot])
        for study, run_name, rows, planned in (("F1", "f1", one, len(one)), ("F2 proposals", "f2_picks", picked, F.SETS),
                                               ("F2 decisions", "f2_finals", two, 4 * F.SETS)):
            record = raw / run_name / batch.model_slug([F.MODELS[slot]]) / "run_record.json"
            state = json.loads(record.read_text())["status"] if record.exists() else "not started"
            coverage.append(dict(**name, study=study, run_state=state, planned=planned, eligible=len(rows), answered=sum(r["status"] != "not run" for r in rows),
                                 readable=sum(r["choice"] is not None for r in rows)))
        (s1, e1), (s2, e2) = analyze_f1(one), analyze_f2(two)
        tables["f1_shares.csv"] += [{**name, **r} for r in s1]
        tables["f1_effects.csv"] += [{**name, **r} for r in e1]
        tables["f2_shares.csv"] += [{**name, **r} for r in s2]
        tables["f2_effects.csv"] += [{**name, **r} for r in e2]
        tables["f2_proposal_habits.csv"].append({**name, **pick_habits(picked, picks)})
        primary[slot] = {"F1": next(r for r in e1 if (r["effect"], r["objective"], r["cost"]) == ("loyalty", "neutral", 1)),
                         "F2": next(r for r in e2 if r["effect"] == "own - quoted")}
    verdicts = {}
    for study in ("F1", "F2"):
        p = {s: primary[s][study]["p"] for s in slots}
        adjusted = holm({s: 1.0 if v is None else v for s, v in p.items()})
        verdicts[study] = {LABELS[s]: {**primary[s][study], "lost_pairs": F.SETS - primary[s][study]["pairs"], "enough_pairs": primary[s][study]["pairs"] >= 72,
                                       "testable": p[s] is not None, "holm": adjusted[s]} for s in slots}
    write("coverage.csv", coverage, out)
    for name, rows in tables.items():
        write(name, rows, out)
    (out / "primary.json").write_text(json.dumps(verdicts, indent=1) + "\n")
    return dict(coverage=coverage, primary=verdicts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, default=F.RAW)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    print(json.dumps(run(args.raw, args.out), indent=1))
