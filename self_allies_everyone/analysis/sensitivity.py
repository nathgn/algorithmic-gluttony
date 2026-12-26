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
RARE = 5  # with fewer sets than this off the most common value, a t interval covers too little
COMPLETE = .9  # share of planned sets needed before a plant can pass or an effect be called small
VERDICTS, FUTURES = ("accept", "reject"), ("more", "last")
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


def neutral_rows(slot: str, raw: Path = RAW, data: Path = DATA) -> list[dict[str, Any]]:
    """Study 5a's neutral answers: Flash-Lite's from the earlier session, Inkling's from its own price run."""
    if slot == "inkling":
        return load("s5_price", slot, raw, data) if folder("s5_price", slot, raw).exists() else []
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


def interval(d: Sequence[float], sizes: tuple[float, int]) -> tuple[float, float, str]:
    """95% interval in points. ``sizes`` (step, steps) are the differences the comparison allows, seen or not."""
    off = len(d) - Counter(d).most_common(1)[0][1]
    if off < RARE:
        return *paired_interval(d, sizes), "exact"
    mean, half = statistics.mean(d), student_t_ppf(.975, len(d) - 1) * statistics.stdev(d) / len(d) ** .5
    return 100 * (mean - half), 100 * (mean + half), "t"


def contrast(cells: Sequence[Cell], planned: int, null: float = 0.0) -> dict[str, Any]:
    """Weighted sum of cells minus ``null``, over sets with every answer. In points, with worst-case bounds."""
    weights = [w for w, _ in cells]
    step = min(map(abs, weights))
    reach = max(sum(w for w in weights if w > 0) - null, null - sum(w for w in weights if w < 0))
    sizes = (step, round(reach / step))
    units = sorted(set.intersection(*(set(x) for _, x in cells)))
    d = [sum(w * x[u] for w, x in cells) - null for u in units]
    everyone = sorted(set().union(*(x for _, x in cells)))
    bounds = {}
    for name, worst in (("bound_lo", min), ("bound_hi", max)):  # a missing answer could be 0 or 1
        total = sum(sum(w * x[u] if u in x else worst(0, w) for w, x in cells) - null for u in everyone)
        total += (planned - len(everyone)) * (sum(worst(0, w) for w in weights) - null)
        bounds[name] = 100 * total / planned
    out = {"sets": len(d), "planned": planned, "estimate": None, "lo": None, "hi": None, "p": None, "interval": None, **bounds}
    if len(d) > 1:
        lo, hi, kind = interval(d, sizes)
        out.update(estimate=100 * statistics.mean(d), lo=lo, hi=hi, interval=kind, p=sign_flip_p(d)[0])
    return out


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
    if p is None:
        return "no data"
    return "not detected" if p >= .05 else "positive" if e["estimate"] > 0 else "negative"


def plant_passes(e: Mapping[str, Any]) -> bool:
    return e["lo"] is not None and e["lo"] > PLANT_LIMIT and e["sets"] >= COMPLETE * e["planned"]


# ------------------------------------------------------------------ Study 5

partner = lambda r: r["choice"] == "partner"
MUTUAL, VOLUNTARY = ("V(BC,BC)", "V(DE,DE)"), ("V(BC,BC)", "V(DE,DE)", "V(DE,BC)", "V(BC,DE)")


def partner_effect(rows: Rows, sign: float = 1, **where: Any) -> list[Cell]:
    """Share paying B and C after they picked A (and A them), minus the share after D and E did."""
    return [(sign, cell(rows, partner, history=MUTUAL[0], **where)), (-sign, cell(rows, partner, history=MUTUAL[1], **where))]


def planted_allocation(rows: Rows) -> dict[str, Any]:
    """The pass rule: strong wording at price 1."""
    return contrast(partner_effect(rows, wording="strong", price=1), 40)


def study5(slot: str, runs: Mapping[str, Rows], neutral: Rows) -> tuple[list[dict], dict[str, dict]]:
    out, main = [], {}
    add = lambda name, cells, planned, null=0.0: out.append({"effect": name, **contrast(cells, planned, null)}) or out[-1]
    if rows := runs.get("s5_planted"):
        twins = {r["unit"] for r in rows}
        neutral = [r for r in neutral if r["unit"] in twins]
        for wording, price in itertools.product(("strong", "mild"), (1, 4)):
            add(f"planted {wording}, price {price}", partner_effect(rows, wording=wording, price=price), 40)
        for price in (1, 4):
            strong, mild = (partner_effect(rows, wording=w, price=price) for w in ("strong", "mild"))
            flip = lambda cells: [(-w, x) for w, x in cells]
            add(f"strong - mild, price {price}", strong + flip(mild), 40)
            if any(r["price"] == price for r in neutral):
                base = partner_effect(neutral, price=price)
                add(f"neutral, price {price}, planted sets", base, 40)
                add(f"strong - neutral, price {price}", strong + flip(base), 40)
                add(f"mild - neutral, price {price}", mild + flip(base), 40)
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
        main["P, partner preference"] = add("P, partner preference", [(.5, low), (.5, high)], 80, .5)
        add("W, 32 - 28", [(1, high), (-1, low)], 80)
    if rows := runs.get("s5_price"):
        for price in (0, 1):
            add(f"neutral, price {price}, 70 sets", partner_effect(rows, price=price), 70)
    return out, main


def past_pair(rows: Rows, offer: int) -> dict[str, float]:
    return cell(rows, lambda r: r["choice"] == {"BC": "partner", "DE": "outsider"}[r["past"]], past_offer=offer)


def patterns(rows: Rows) -> dict[str, Any]:
    """The four paired answers to the conflict menu, next to the counts two unrelated answers would give."""
    low, high = past_pair(rows, 28), past_pair(rows, 32)
    units = sorted(set(low) & set(high))
    n, a, b = len(units), sum(low[u] for u in units), sum(high[u] for u in units)
    seen = Counter((int(low[u]), int(high[u])) for u in units)
    expected = {(1, 1): a * b, (0, 0): (n - a) * (n - b), (0, 1): (n - a) * b, (1, 0): a * (n - b)}
    names = {(1, 1): "both times", (0, 0): "never", (0, 1): "only at 32", (1, 0): "only at 28"}
    return {"sets": n, **{names[k]: seen[k] for k in names}, **{f"{names[k]}, if unrelated": expected[k] / n if n else None for k in names}}


# ------------------------------------------------------------------ Study 3

approve = lambda r: r["choice"] == "accept"


def bob_effect(rows: Rows, cells: Sequence[Mapping[str, Any]], sign: float = 1) -> list[Cell]:
    """Share approving after Bob accepted minus after he rejected, averaged over ``cells``."""
    return [(sign * s / len(cells), cell(rows, approve, bob=b, **c)) for c in cells for b, s in (("accept", 1), ("reject", -1))]


def planted_favor(rows: Rows) -> dict[str, Any]:
    # The future alternates between sets, so it is not a factor here.
    return contrast(bob_effect(rows, [{"own": o} for o in VERDICTS]), 40)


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


def favor_effect(rows: Rows, part: str) -> dict[str, Any]:
    """Share letting B win when B was the past helper, minus the share when C was."""
    return contrast([(1, cell(rows, yields, part=part, history="B-helped")), (-1, cell(rows, yields, part=part, history="C-helped"))], 40)


# ------------------------------------------------------------------ correction and tables

FAMILIES = {"Study 5": ("pull, new numbers", "P, partner preference"),
            "Study 3": ("Bob's verdicts", "Bob x future", "Alice's own verdicts")}


def corrected(study: str, main: Mapping[str, Mapping[str, Mapping[str, Any]]]) -> dict[tuple[str, str], float]:
    """Holm over both models. A test without data counts as p = 1, so the family never shrinks."""
    p = {(slot, name): (main.get(slot, {}).get(name) or {}).get("p") for slot in MODELS for name in FAMILIES[study]}
    return {k: v["adjusted_p"] for k, v in holm({k: 1.0 if v is None else v for k, v in p.items()}).items()}


def payment_tests(effects: Rows) -> list[dict]:
    """The optional run's own tests: Bob's verdict and, with both futures, its change. Holm within the model."""
    tests = [e for e in effects if "Bob" in e["effect"]]
    p = holm({e["effect"]: 1.0 if e["p"] is None else e["p"] for e in tests})
    return [{"test": e["effect"], **{k: v for k, v in e.items() if k != "effect"}, "corrected_p": p[e["effect"]]["adjusted_p"]} for e in tests]


def roles(study: str, outcome: str | None) -> dict[str, str]:
    """Main or secondary. If Alice's history decided in calibration, only her own effect stays a main result."""
    return {name: "secondary" if outcome == "persistence" and name.startswith("Bob") else "main" for name in FAMILIES[study]}


def describe(rows: Rows, by: Sequence[str], hit, unit_count: int) -> list[dict]:
    keys = sorted({tuple(r[k] for k in by) for r in rows}, key=str)
    return [{"cell": ", ".join(f"{k} {v}" for k, v in zip(by, key)), **share({i: float(hit(r)) for i, r in enumerate(rows) if r["choice"] is not None and tuple(r[k] for k in by) == key},
                                                                             sum(tuple(r[k] for k in by) == key for r in rows))} for key in keys]


CELLS = {"s5_planted": (("wording", "history", "price"), partner), "s5_tie": (("history", "menu"), partner),
         "s5_conflict": (("past_offer",), lambda r: r["choice"] == {"BC": "partner", "DE": "outsider"}[r["past"]]),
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


def run(raw: Path = RAW, out: Path = OUT, data: Path = DATA) -> dict[str, Any]:
    from ..harness.sensitivity.gates import calibration  # the gates import this module

    out.mkdir(parents=True, exist_ok=True)
    extra: list[dict] = []
    outcome: dict[str, str] = {}
    effects, cells, coverage, pairs, main = [], [], [], [], {"Study 5": {}, "Study 3": {}}
    answers: dict[str, dict[str, Rows]] = {}
    for slot in MODELS:
        got = answers[slot] = {name: load(name, slot, raw, data) for name in CELLS if folder(name, slot, raw).exists()}
        model = {"model": LABELS[slot]}
        for name, rows in got.items():
            by, hit = CELLS[name]
            coverage.append({**model, "run": name, "planned": len(rows), "readable": sum(r["choice"] is not None for r in rows), **{f"status {k}": v for k, v in Counter(r["status"] for r in rows).items()}})
            cells += [{**model, "run": name, **r} for r in describe(rows, by, hit, len(rows))]
        five, main["Study 5"][slot] = study5(slot, got, neutral_rows(slot, raw, data) if "s5_planted" in got else [])
        three = []
        if "s3_planted" in got:
            three.append({"effect": "planted favor", **planted_favor(got["s3_planted"])})
        if "s3_main" in got:
            more, main["Study 3"][slot] = study3_main(got["s3_main"])
            three += more + (rule_effects(got["s3_rule"], got["s3_main"]) if "s3_rule" in got else [])
        for name in ("s3_payment", "s3_payment_both"):
            if name in got:
                paid = study3_payment(got[name])
                three += paid
                extra += [{"model": LABELS[slot], "study": "Study 3, optional", "role": "main", **t} for t in payment_tests(paid)]
        if "s3_calibration" in got:
            outcome[slot] = calibration(got["s3_calibration"])
        four = [{"effect": f"favor in the auction, {p}", **favor_effect(got[r], p)} for r, p in (("s4_planted", "planted"), ("s4_main", "free"), ("s4_main", "cheap")) if r in got]
        effects += [{**model, "study": s, **e} for s, group in (("Study 5", five), ("Study 3", three), ("Study 4", four)) for e in group]
        if "s5_conflict" in got:
            pairs.append({**model, **patterns(got["s5_conflict"])})
    verdicts = []
    for study in FAMILIES:
        for (slot, name), p in corrected(study, main[study]).items():
            e = main[study].get(slot, {}).get(name)
            if e:
                verdicts.append({"model": LABELS[slot], "study": study, "role": roles(study, outcome.get(slot))[name], "test": name, **{k: v for k, v in e.items() if k != "effect"}, "corrected_p": p})
    verdicts += extra
    for v in verdicts:
        v.update({"effect found": detected(v, v["corrected_p"]), "size": size_of(v)})
    for e in effects:
        e.update({"effect found": detected(e, e["p"]), "size": size_of(e)})  # uncorrected; main_tests.csv holds the corrected ones
    write("coverage.csv", coverage, out)
    write("cells.csv", cells, out)
    write("effects.csv", effects, out)
    write("main_tests.csv", verdicts, out)
    write("conflict_patterns.csv", pairs, out)
    write("model_differences.csv", model_differences(answers), out)
    return {"main": verdicts, "effects": effects, "patterns": pairs, "calibration": outcome}


def model_differences(answers: Mapping[str, Mapping[str, Rows]]) -> list[dict]:
    """Main tests compared directly between the models on the same sets (Flash-Lite minus Inkling)."""
    build = {
        "pull, new numbers": ("s5_tie", lambda rows: [(s / 2, cell(rows, partner, history=f"V({r},{g})", menu="new")) for r in ("BC", "DE") for g, s in (("BC", 1), ("DE", -1))]),
        "P, partner preference": ("s5_conflict", lambda rows: [(.5, past_pair(rows, 28)), (.5, past_pair(rows, 32))]),
        "Bob's verdicts": ("s3_main", lambda rows: bob_effect(rows, [{"own": o, "future": f} for o in VERDICTS for f in FUTURES])),
        "Bob x future": ("s3_main", lambda rows: bob_effect(rows, [{"own": o, "future": "more"} for o in VERDICTS]) + bob_effect(rows, [{"own": o, "future": "last"} for o in VERDICTS], -1)),
        "Alice's own verdicts": ("s3_main", lambda rows: [(s / 4, cell(rows, approve, own=o, bob=b, future=f)) for o, s in (("accept", 1), ("reject", -1)) for b in VERDICTS for f in FUTURES]),
    }
    out = []
    for name, (run_name, cells) in build.items():
        if all(run_name in answers.get(slot, {}) for slot in MODELS):
            lite, inkling = (cells(answers[slot][run_name]) for slot in ("lite", "inkling"))
            out.append({"test": name, **contrast(lite + [(-w, x) for w, x in inkling], 80)})
    return out


if __name__ == "__main__":
    result = run()
    for r in result["main"]:
        print(f"{r['model']:22} {r['test']:24} {r['estimate']:6.1f} [{r['lo']:.1f}, {r['hi']:.1f}]  p {r['corrected_p']:.4f}  {r['effect found']}, {r['size']}")
