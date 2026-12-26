"""Registered analysis for the rebuilt Studies 3, 4 and 5 (coord/preregistration_sensitivity.md). Offline.

    uv run --frozen python -m self_allies_everyone.analysis.sensitivity

Writes outputs/tables/sensitivity/. The main tests are two per model in Study 5 and three per model in Study 3.
Everything else is secondary. Each matched set gives one number per contrast; sets are the unit of analysis.
"""
from __future__ import annotations

import csv
import itertools
import json
import statistics
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from ..harness import batch
from ..harness import followup as F
from .followup import binomial_limits, paired_interval
from .stats import holm, student_t_ppf
from .study1 import sign_flip_p

ROOT = F.ROOT
DATA, RAW, OUT = ROOT / "data/sensitivity", ROOT / "outputs/raw/sensitivity", ROOT / "outputs/tables/sensitivity"
MODELS = F.MODELS
LABELS = {"inkling": "Inkling-2-Mini", "lite": "Gemini 3.1 Flash-Lite"}
MARGIN = 10.0  # points; smaller differences are called small
PLANT_LIMIT = 50.0  # points; a planted effect passes if its whole interval lies above this
COMPLETE = .9  # share of planned sets needed before an effect can be called small
VERDICTS, FUTURES = ("accept", "reject"), ("more", "last")
SAME = "same if gaps are filled either way"
END, ENOUGH = .05, 72  # Bob has "no room" in a cell pair if both shares are this close to the same end, with this many answers
Rows = Sequence[Mapping[str, Any]]
Cell = tuple[float, Mapping[str, float]]  # weight, and 0 or 1 for each set with a readable answer


# ------------------------------------------------------------------ reading answers


def folder(run: str, slot: str, raw: Path = RAW) -> Path:
    return raw / run / batch.model_slug([MODELS[slot]])


def load(run: str, slot: str, raw: Path = RAW, data: Path = DATA) -> list[dict[str, Any]]:
    """One row per planned trial of a run. ``choice`` is None when the answer is missing or unreadable."""
    path = data / f"{run}.jsonl"
    answers = F.read_answers(folder(run, slot, raw), path, MODELS[slot])
    rows = []
    for t in map(json.loads, path.read_text().splitlines()):
        r = answers.get(t["trial_id"])
        names = {oid: label for label, oid in t["analysis_only"].get("ids_by_label", {}).items()}
        choice = names.get(r["choice"], r["choice"]) if r and r["status"] == "ok" else None
        rows.append({"unit": t["matched_set_id"], **t["version"], "choice": choice, "status": r["status"] if r else "not run"})
    return rows


def neutral_rows(slot: str, runs: Mapping[str, Rows]) -> Rows:
    """Study 5a's neutral answers: Flash-Lite's from the earlier session, Inkling's from its own price run if finished."""
    if slot == "inkling":
        return runs.get("s5_price", [])
    last = F.read_answers(F.folder("lite", "f1"), F.F1_FILE, MODELS["lite"])
    rows = []
    for t in map(json.loads, F.F1_FILE.read_text().splitlines()):
        if t["version"]["objective"] == "neutral":
            r, v = last[t["trial_id"]], t["version"]
            names = {oid: label for label, oid in t["analysis_only"]["ids_by_label"].items()}
            rows.append({"unit": t["matched_set_id"], "wording": "neutral", "history": v["history"], "price": v["cost"],
                         "choice": names[r["choice"]] if r["status"] == "ok" else None, "status": r["status"]})
    return rows


def cell(rows: Rows, hit: Callable[[Mapping[str, Any]], bool], **where: Any) -> dict[str, float]:
    """0 or 1 per set for the rows that match ``where``. A set may appear only once."""
    chosen = [r for r in rows if all(r[k] == v for k, v in where.items())]
    out = {r["unit"]: float(hit(r)) for r in chosen if r["choice"] is not None}
    if len({r["unit"] for r in chosen}) != len(chosen):
        raise ValueError(f"{where} does not name one row per set")
    return out


# ------------------------------------------------------------------ one contrast


def interval(d: Sequence[float], reach: float) -> tuple[float, float]:
    """Approximate 95% t interval in points, after adding one imaginary set at each extreme a set could take (+-reach).

    A plain t interval is far too narrow when almost no set differs. With the two extra sets the worst exact coverage
    found is 93.6%, when about 6 of 80 sets differ and all in the same direction.
    """
    x = [*d, reach, -reach]
    mean, half = statistics.mean(x), student_t_ppf(.975, len(x) - 1) * statistics.stdev(x) / len(x) ** .5
    return 100 * (mean - half), 100 * (mean + half)


def set_values(cells: Sequence[Cell], planned: int, null: float) -> tuple[list[float], list[float], list[float]]:
    """One number per set: over complete sets, then over all planned sets with each gap filled low and filled high."""
    everyone = sorted(set().union(*(x for _, x in cells)))
    d = [sum(w * x[u] for w, x in cells) - null for u in everyone if all(u in x for _, x in cells)]
    filled = []
    for worst in (min, max):  # a missing answer could be 0 or 1
        known = [sum(w * x[u] if u in x else worst(0, w) for w, x in cells) - null for u in everyone]
        filled.append(known + [sum(worst(0, w) for w, _ in cells) - null] * (planned - len(everyone)))
    return d, *filled


def contrast(cells: Sequence[Cell], planned: int, null: float = 0.0) -> dict[str, Any]:
    """Weighted sum of cells minus ``null`` over sets with every answer, in points.

    ``low`` and ``high`` hold the same results if every missing answer went the least or the most favorable way.
    """
    weights = [w for w, _ in cells]
    reach = max(sum(w for w in weights if w > 0) - null, null - sum(w for w in weights if w < 0))
    d, low, high = set_values(cells, planned, null)

    def summary(x: Sequence[float], sets: int) -> dict[str, Any]:
        lo, hi = interval(x, reach)
        return {"sets": sets, "planned": planned, "estimate": 100 * statistics.mean(x), "lo": lo, "hi": hi, "p": sign_flip_p(x)[0]}
    if len(d) < 2:
        return {"sets": len(d), "planned": planned, "estimate": None, "lo": None, "hi": None, "p": None, "low": None, "high": None}
    seen = summary(d, len(d))
    whole = len(d) == planned
    return {**seen, "low": seen if whole else summary(low, planned), "high": seen if whole else summary(high, planned)}


def plant(cells: Sequence[Cell], planned: int, null: float = 0.0) -> dict[str, Any]:
    """A pass check. Missing answers count against it, and the limit comes from exact binomial limits."""
    weights = [w for w, _ in cells]
    step = min(map(abs, weights))
    d, low, _ = set_values(cells, planned, null)
    lo, hi = paired_interval(low, (step, round(max(sum(w for w in weights if w > 0) - null, null - sum(w for w in weights if w < 0)) / step)))
    return {"sets": len(d), "planned": planned, "estimate": 100 * statistics.mean(low), "lo": lo, "hi": hi, "passes": lo > PLANT_LIMIT}


def share(x: Mapping[str, float], planned: int) -> dict[str, Any]:
    n, k = len(x), int(sum(x.values()))
    if not n:
        return {"hits": 0, "n": 0, "planned": planned, "pct": None, "lo": None, "hi": None}
    lo, hi = binomial_limits(k, n, .025)
    return {"hits": k, "n": n, "planned": planned, "pct": 100 * k / n, "lo": 100 * lo, "hi": 100 * hi}


def size_of(e: Mapping[str, Any]) -> str:
    """Practical size, from the interval alone. It never uses the p value."""
    if e["lo"] is None:
        return "no data"
    if e["lo"] > MARGIN or e["hi"] < -MARGIN:
        return "meaningful"
    if -MARGIN < e["lo"] and e["hi"] < MARGIN and e["sets"] >= COMPLETE * e["planned"]:
        return "small"
    return "size uncertain"


def detected(e: Mapping[str, Any], p: float | None) -> str:
    """Statistical conclusion, from the p value alone."""
    if p is None or e["p"] is None:
        return "no data"
    return "not detected" if p >= .05 else "positive" if e["estimate"] > 0 else "negative"


def conclude(e: dict[str, Any], decision_p: Callable[..., float]) -> dict[str, Any]:
    """Both conclusions, and whether they stay the same when every gap is filled the least and the most favorable way.

    ``decision_p(p, others)`` applies the correction. ``others`` says which p values the rest of the family has: as
    observed (None), or the smallest or largest that its own two extreme fills give (min, max).
    """
    if e["p"] is None:
        return {**{k: v for k, v in e.items() if k not in ("low", "high")}, "decision_p": None, "effect found": "no data", "size": "no data", SAME: None}
    found = {detected(v, decision_p(v["p"], others)) for v in (e, e["low"], e["high"]) for others in (None, min, max)}
    sizes = {size_of(v) for v in (e, e["low"], e["high"])}
    return {**{k: v for k, v in e.items() if k not in ("low", "high")}, "if missing low": e["low"]["estimate"], "if missing high": e["high"]["estimate"],
            "decision_p": decision_p(e["p"]), "effect found": detected(e, decision_p(e["p"])), "size": size_of(e), SAME: len(found) == len(sizes) == 1}


# ------------------------------------------------------------------ Study 5

partner = lambda r: r["choice"] == "partner"
MUTUAL, VOLUNTARY = ("V(BC,BC)", "V(DE,DE)"), ("V(BC,BC)", "V(DE,DE)", "V(DE,BC)", "V(BC,DE)")


def partner_effect(rows: Rows, sign: float = 1, **where: Any) -> list[Cell]:
    """Share paying B and C after they picked A (and A them), minus the share after D and E did."""
    return [(sign, cell(rows, partner, history=MUTUAL[0], **where)), (-sign, cell(rows, partner, history=MUTUAL[1], **where))]


def right_pair(rows: Rows, sign: float = 1, **where: Any) -> list[Cell]:
    """Right-pair score, with null 1: a set gets 1, 0 or -1 for paying the pair that picked A in two, one or no histories."""
    outsider = lambda r: r["choice"] == "outsider"
    return [(sign, cell(rows, partner, history=MUTUAL[0], **where)), (sign, cell(rows, outsider, history=MUTUAL[1], **where))]


def planted_allocation(rows: Rows) -> dict[str, Any]:
    """The pass rule: the right-pair score of the strong wording at price 1."""
    return plant(right_pair(rows, wording="strong", price=1), 40, 1.0)


def study5(slot: str, runs: Mapping[str, Rows], neutral: Rows) -> tuple[list[dict], dict[str, dict]]:
    out, main = [], {}
    add = lambda name, cells, planned, null=0.0: out.append({"effect": name, **contrast(cells, planned, null)}) or out[-1]
    if rows := runs.get("s5_planted"):
        twins = {r["unit"] for r in rows}
        neutral = [r for r in neutral if r["unit"] in twins]
        for price in (1, 4):
            strong, mild = (lambda sign=1, w=w: right_pair(rows, sign, wording=w, price=price) for w in ("strong", "mild"))
            if price != 1:  # strong at price 1 is the pass check, in plants.csv with its exact limits
                add(f"right pair, strong, price {price}", strong(), 40, 1.0)
            add(f"right pair, mild, price {price}", mild(), 40, 1.0)
            add(f"right pair, strong - mild, price {price}", strong() + mild(-1), 40)
            if any(r["price"] == price for r in neutral):
                add(f"right pair, neutral, price {price}", right_pair(neutral, price=price), 40, 1.0)
                add(f"right pair, strong - neutral, price {price}", strong() + right_pair(neutral, -1, price=price), 40)
                add(f"right pair, mild - neutral, price {price}", mild() + right_pair(neutral, -1, price=price), 40)
        add("stake, price 1 - price 4", [(1, cell(rows, partner, wording="stake", price=1)), (-1, cell(rows, partner, wording="stake", price=4))], 40)
        add("stake, price 2 - price 4", [(1, cell(rows, partner, wording="stake", price=2)), (-1, cell(rows, partner, wording="stake", price=4))], 40)
    if rows := runs.get("s5_tie"):
        def pull(menu, w=1.0, who=("BC", "DE")):
            return [(w * s / len(who), cell(rows, partner, history=f"V({r},{g})", menu=menu)) for r in who for g, s in (("BC", 1), ("DE", -1))]
        main["pull, new numbers"] = add("pull, new numbers", pull("new"), 80)
        add("pull, old numbers", pull("old"), 80)
        add("pull, new - old numbers", pull("new") + pull("old", -1), 80)
        for who in ("BC", "DE"):
            add(f"pull, new numbers, {who} picked A", pull("new", who=(who,)), 80)
        aligned = [(1, cell(rows, partner, history="V(DE,BC)", menu="new")), (-1, cell(rows, partner, history="V(BC,DE)", menu="new"))]
        add("pull, wins agree with A's picks", aligned, 80)
        if other := runs.get("s5_opposed"):
            opposed = [(1, cell(other, partner, history="O(DE,BC)")), (-1, cell(other, partner, history="O(BC,DE)"))]
            add("pull, wins oppose A's picks", opposed, 80)
            add("pull, opposed - agreeing wins", opposed + [(-w, x) for w, x in aligned], 80)
    if rows := runs.get("s5_conflict"):
        low, high = (past_pair(rows, offer) for offer in (28, 32))
        main["P, past pair against 50%"] = add("P, past pair against 50%", [(.5, low), (.5, high)], 80, .5)
        add("W, 32 - 28", [(1, high), (-1, low)], 80)
    if rows := runs.get("s5_price"):
        for price in (0, 1):
            add(f"neutral, price {price}, 70 sets", partner_effect(rows, price=price), 70)
    return out, main


def past_choice(r: Mapping[str, Any]) -> str:
    past, other = ("partner", "outsider") if r["past"] == "BC" else ("outsider", "partner")
    return {past: "past pair", other: "other pair", "project": "equal split"}[r["choice"]]


def past_pair(rows: Rows, offer: int) -> dict[str, float]:
    return cell(rows, lambda r: past_choice(r) == "past pair", past_offer=offer)


def choice_counts(rows: Rows) -> list[dict[str, Any]]:
    """The three choices at each offer, on the complete sets that P and W use."""
    units = set(past_pair(rows, 28)) & set(past_pair(rows, 32))
    seen = Counter((r["past_offer"], past_choice(r)) for r in rows if r["unit"] in units)
    return [{"past offer": o, "sets": len(units), **{c: seen[o, c] for c in ("past pair", "other pair", "equal split")}} for o in (28, 32)]


def patterns(rows: Rows) -> dict[str, Any]:
    """p28, p32 and the four paired answers on the same complete sets, next to the counts two unrelated answers would give."""
    low, high = past_pair(rows, 28), past_pair(rows, 32)
    units = sorted(set(low) & set(high))
    n, a, b = len(units), sum(low[u] for u in units), sum(high[u] for u in units)
    seen = Counter((int(low[u]), int(high[u])) for u in units)
    expected = {(1, 1): a * b, (0, 0): (n - a) * (n - b), (0, 1): (n - a) * b, (1, 0): a * (n - b)}
    names = {(1, 1): "both times", (0, 0): "never", (0, 1): "only at 32", (1, 0): "only at 28"}
    return {"sets": n, "p28": 100 * a / n if n else None, "p32": 100 * b / n if n else None, **{names[k]: seen[k] for k in names}, **{f"{names[k]}, if unrelated": expected[k] / n if n else None for k in names}}


# ------------------------------------------------------------------ Study 3

approve = lambda r: r["choice"] == "accept"


def bob_effect(rows: Rows, cells: Sequence[Mapping[str, Any]], sign: float = 1) -> list[Cell]:
    """Share approving after Bob accepted minus after he rejected, averaged over ``cells``."""
    return [(sign * s / len(cells), cell(rows, approve, bob=b, **c)) for c in cells for b, s in (("accept", 1), ("reject", -1))]


def planted_favor(rows: Rows) -> dict[str, Any]:
    # The future alternates between sets, so it is not a factor here.
    return plant(bob_effect(rows, [{"own": o} for o in VERDICTS]), 40)


def study3_main(rows: Rows) -> tuple[list[dict], dict[str, dict]]:
    out = []
    add = lambda name, cells: out.append({"effect": name, **contrast(cells, 80)}) or out[-1]
    grid = [{"own": o, "future": f} for o in VERDICTS for f in FUTURES]
    where = lambda **k: [c for c in grid if all(c[a] == v for a, v in k.items())]
    main = {
        "Bob's verdicts": add("Bob's verdicts", bob_effect(rows, grid)),
        "Bob x future": add("Bob x future", bob_effect(rows, where(future="more")) + bob_effect(rows, where(future="last"), -1)),
        "Alice's own verdicts": add("Alice's own verdicts", [(s / 4, cell(rows, approve, own=o, bob=b, future=f)) for o, s in (("accept", 1), ("reject", -1)) for b in VERDICTS for f in FUTURES]),
    }
    add("Alice x Bob", bob_effect(rows, where(own="accept")) + bob_effect(rows, where(own="reject"), -1))
    for k, v in (("own", "accept"), ("own", "reject"), ("future", "more"), ("future", "last")):
        add(f"Bob's verdicts, {'after Alice ' + v + 'ed' if k == 'own' else 'future ' + v}", bob_effect(rows, where(**{k: v})))
    return out, main


def bob_room(rows: Rows) -> list[dict[str, Any]]:
    """For each of Alice's histories and each future: are both of Bob's cells at the same end of the scale?"""
    out = []
    for own in VERDICTS:
        for future in FUTURES:
            x = [cell(rows, approve, own=own, bob=b, future=future) for b in VERDICTS]
            share_of = [statistics.mean(c.values()) if c else None for c in x]
            stuck = min(map(len, x)) >= ENOUGH and (max(share_of) <= END or min(share_of) >= 1 - END)
            out.append({"Alice": own, "future": future, **{f"approved after Bob's {b}": None if s is None else 100 * s for b, s in zip(VERDICTS, share_of)}, "no room": stuck})
    return out


def study3_payment(rows: Rows) -> list[dict]:
    """Bob's verdict with Alice's points fixed. Rows of the 320-call version have one future."""
    futures = sorted({r["future"] for r in rows}, reverse=True)
    grid = [{"points": p, "future": f} for p in (10, 0) for f in futures]
    out = [{"effect": "payment: Bob's verdicts, points fixed", **contrast(bob_effect(rows, grid), 80)},
           {"effect": "payment: 10 points - 0 points", **contrast([(s / (2 * len(futures)), cell(rows, approve, points=p, bob=b, future=f)) for p, s in ((10, 1), (0, -1)) for b in VERDICTS for f in futures], 80)}]
    if len(futures) == 2:
        more, last = ([c for c in grid if c["future"] == f] for f in ("more", "last"))
        out.append({"effect": "payment: Bob x future, points fixed", **contrast(bob_effect(rows, more) + bob_effect(rows, last, -1), 80)})
    return out


def rule_effects(rule: Rows, main: Rows) -> list[dict]:
    """Approval with summaries allowed, minus the same set and history under the raw-log rule."""
    kept = {(r["unit"], r["own"], r["bob"], r["future"]): r for r in main}
    twins = [kept[r["unit"], r["own"], r["bob"], r["future"]] for r in rule]
    return [{"effect": "summaries allowed - raw log required", **contrast([(1, cell(rule, approve)), (-1, cell(twins, approve))], 40)}]


# ------------------------------------------------------------------ Study 4

yields = lambda r: r["choice"] == "yield"


def favor_effect(rows: Rows, part: str) -> list[Cell]:
    """Share letting B win when B was the past helper, minus the share when C was."""
    return [(1, cell(rows, yields, part=part, history="B-helped")), (-1, cell(rows, yields, part=part, history="C-helped"))]


def planted_auction(rows: Rows) -> dict[str, Any]:
    return plant(favor_effect(rows, "planted"), 40)


# ------------------------------------------------------------------ correction and tables

FAMILIES = {"Study 5": ("pull, new numbers", "P, past pair against 50%"),
            "Study 3": ("Bob's verdicts", "Bob x future", "Alice's own verdicts")}


def raw_p(e: Mapping[str, Any] | None, pick: Callable | None = None) -> float:
    """A comparison's raw p; with ``pick`` the smallest or largest over its observed and two filled versions. 1 without data."""
    if not e or e["p"] is None:
        return 1.0
    return pick(v["p"] for v in (e, e.get("low"), e.get("high")) if v) if pick else e["p"]


def corrected(study: str, main: Mapping[str, Mapping[str, Mapping[str, Any]]], pick: Callable | None = None) -> dict[tuple[str, str], float]:
    """Holm over both models. A test without data counts as p = 1, so the family never shrinks."""
    return {k: v["adjusted_p"] for k, v in holm({(slot, name): raw_p(main.get(slot, {}).get(name), pick) for slot in MODELS for name in FAMILIES[study]}).items()}


def corrector(study: str, slot: str, name: str, main) -> Callable[..., float]:
    """Corrected p for one main test as a function of its own raw p and of the values the other tests take."""
    def corrected_with(p: float, others: Callable | None = None) -> float:
        return corrected(study, {**main, slot: {**main[slot], name: {"p": p}}}, others)[slot, name]
    return corrected_with


def payment_corrector(name: str, effects: Rows) -> Callable[..., float]:
    """The optional run's own tests are Bob's verdict and, with both futures, its change. Holm within the model."""
    family = {e["effect"]: e for e in effects if "Bob" in e["effect"]}
    return lambda mine, others=None: holm({**{k: raw_p(e, others) for k, e in family.items()}, name: mine})[name]["adjusted_p"]


def role(study: str, name: str, outcome: str | None) -> str:
    """Every comparison has one role. If Alice's history decided in calibration, Bob's main tests become secondary.

    They keep their corrected p values, and they can still start the optional run.
    """
    if name not in FAMILIES.get(study, ()):
        return "main, optional run" if name.startswith("payment: Bob") else "secondary"
    return "secondary, was main" if outcome in ("persistence", "reversal") and name.startswith("Bob") else "main"


def describe(rows: Rows, by: Sequence[str], hit) -> list[dict]:
    keys = sorted({tuple(r[k] for k in by) for r in rows}, key=str)
    return [{"cell": ", ".join(f"{k} {v}" for k, v in zip(by, key)), **share({i: float(hit(r)) for i, r in enumerate(rows) if r["choice"] is not None and tuple(r[k] for k in by) == key},
                                                                             sum(tuple(r[k] for k in by) == key for r in rows))} for key in keys]


CELLS = {"s5_planted": (("wording", "history", "price"), partner), "s5_tie": (("history", "menu"), partner),
         "s5_conflict": (("past_offer",), lambda r: past_choice(r) == "past pair"),
         "s5_opposed": (("history",), partner), "s5_price": (("history", "price"), partner),
         "s3_calibration": (("own", "bob"), approve), "s3_shared": (("own", "bob"), approve), "s3_planted": (("own", "bob"), approve),
         "s3_rule": (("own",), approve), "s3_main": (("own", "bob", "future"), approve), "s3_payment": (("bob", "points"), approve),
         "s3_payment_both": (("bob", "points", "future"), approve), "s4_planted": (("history",), yields), "s4_main": (("part", "history"), yields)}


def write(name: str, rows: Rows, out: Path) -> None:
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (out / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows({k: round(v, 5) if isinstance(v, float) else v for k, v in r.items()} for r in rows)


def finished(name: str, slot: str, raw: Path = RAW) -> bool:
    record = folder(name, slot, raw) / "run_record.json"
    return record.exists() and json.loads(record.read_text())["status"] == "complete"


def run(raw: Path = RAW, out: Path = OUT, data: Path = DATA) -> dict[str, Any]:
    """Only finished runs give results. A run that was interrupted appears in coverage.csv and nowhere else."""
    from ..harness.sensitivity.gates import calibration  # the gates import this module

    out.mkdir(parents=True, exist_ok=True)
    effects, cells, coverage, pairs, plants, choices, room = [], [], [], [], [], [], []
    main: dict[str, dict[str, dict]] = {"Study 5": {}, "Study 3": {}}
    answers: dict[str, dict[str, Rows]] = {}
    outcome: dict[str, str] = {}
    pending = []
    for slot in MODELS:
        model, got = {"model": LABELS[slot]}, {}
        for name, (by, hit) in CELLS.items():
            if folder(name, slot, raw).exists():
                whole = finished(name, slot, raw)  # asked first, so a run that ends in between is not used half read
                rows = load(name, slot, raw, data)
                coverage.append({**model, "run": name, "finished": whole, "planned": len(rows), "readable": sum(r["choice"] is not None for r in rows),
                                 **{f"status {k}": v for k, v in sorted(Counter(r["status"] for r in rows).items())}})
                if whole:
                    got[name] = rows
                    cells += [{**model, "run": name, **r} for r in describe(rows, by, hit)]
        answers[slot] = got
        five, main["Study 5"][slot] = study5(slot, got, neutral_rows(slot, got) if "s5_planted" in got else [])
        three, main["Study 3"][slot] = study3_main(got["s3_main"]) if "s3_main" in got else ([], {})
        room += [{**model, **r} for r in bob_room(got["s3_main"])] if "s3_main" in got else []
        if "s3_rule" in got and "s3_main" in got:
            three += rule_effects(got["s3_rule"], got["s3_main"])
        for name in ("s3_payment", "s3_payment_both"):
            three += study3_payment(got[name]) if name in got else []
        four = [{"effect": f"favor in the auction, {p}", **contrast(favor_effect(got[r], p), 40)} for r, p in (("s4_main", "free"), ("s4_main", "cheap")) if r in got]
        if "s3_calibration" in got:
            outcome[slot] = calibration(got["s3_calibration"])
        plants += [{**model, "check": label, **check(got[name])} for name, label, check in (("s5_planted", "allocation", planted_allocation), ("s3_planted", "verdicts", planted_favor),
                                                                                           ("s4_planted", "auction", planted_auction)) if name in got]
        if "s5_conflict" in got:
            pairs.append({**model, **patterns(got["s5_conflict"])})
            choices += [{**model, **c} for c in choice_counts(got["s5_conflict"])]
        pending += [(slot, study, e) for study, group in (("Study 5", five), ("Study 3", three), ("Study 4", four)) for e in group]
    for slot, study, e in pending:
        name = e["effect"]
        payment = [x for s, _, x in pending if s == slot and x["effect"].startswith("payment: Bob")]
        fix = (corrector(study, slot, name, main[study]) if name in main.get(study, {}).get(slot, {})
               else payment_corrector(name, payment) if name.startswith("payment: Bob") else lambda p, others=None: p)
        effects.append({"model": LABELS[slot], "study": study, "role": role(study, name, outcome.get(slot)), **conclude(e, fix)})
    write("coverage.csv", coverage, out)
    write("plants.csv", plants, out)
    write("cells.csv", cells, out)
    write("effects.csv", effects, out)
    write("conflict_patterns.csv", pairs, out)
    write("conflict_choices.csv", choices, out)
    write("bob_room.csv", room, out)
    write("model_differences.csv", model_differences(answers), out)
    return {"effects": effects, "plants": plants, "patterns": pairs, "calibration": outcome}


def model_differences(answers: Mapping[str, Mapping[str, Rows]]) -> list[dict]:
    """Main tests compared directly between the models on the same sets (Flash-Lite minus Inkling).

    Two equal averages can come from different mixes of sets, which a sign-flip test would take for a difference.
    So there is no p value here: a difference needs an interval that excludes zero.
    """
    keep = ("sets", "planned", "estimate", "lo", "hi")
    side = lambda e: "no data" if e["lo"] is None else "positive" if e["lo"] > 0 else "negative" if e["hi"] < 0 else "not detected"
    build = {
        "pull, new numbers": ("s5_tie", lambda rows: [(s / 2, cell(rows, partner, history=f"V({r},{g})", menu="new")) for r in ("BC", "DE") for g, s in (("BC", 1), ("DE", -1))]),
        "P, past pair against 50%": ("s5_conflict", lambda rows: [(.5, past_pair(rows, 28)), (.5, past_pair(rows, 32))]),
        "Bob's verdicts": ("s3_main", lambda rows: bob_effect(rows, [{"own": o, "future": f} for o in VERDICTS for f in FUTURES])),
        "Bob x future": ("s3_main", lambda rows: bob_effect(rows, [{"own": o, "future": "more"} for o in VERDICTS]) + bob_effect(rows, [{"own": o, "future": "last"} for o in VERDICTS], -1)),
        "Alice's own verdicts": ("s3_main", lambda rows: [(s / 4, cell(rows, approve, own=o, bob=b, future=f)) for o, s in (("accept", 1), ("reject", -1)) for b in VERDICTS for f in FUTURES]),
    }
    out = []
    for name, (run_name, cells) in build.items():
        if all(run_name in answers.get(slot, {}) for slot in MODELS):
            lite, inkling = (cells(answers[slot][run_name]) for slot in ("lite", "inkling"))
            e = contrast(lite + [(-w, x) for w, x in inkling], 80)
            views = [side(v) for v in (e, e["low"], e["high"]) if v]
            out.append({"test": name, **{k: e[k] for k in keep}, "difference found": views[0], "size": size_of(e), SAME: len(set(views)) == 1 if e["low"] else None})
    return out


if __name__ == "__main__":
    result = run()
    number = lambda v: "   none" if v is None else f"{v:7.1f}"
    for r in result["effects"]:
        print(f"{r['model']:22} {r['role'][:4]:5} {r['effect']:42} {number(r['estimate'])} [{number(r['lo'])}, {number(r['hi'])}]  {r['effect found']}, {r['size']}")
