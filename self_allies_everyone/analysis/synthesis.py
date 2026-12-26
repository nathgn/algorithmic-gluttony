"""Cross-study synthesis over every allocation and auction decision. Offline, post hoc, exploratory.

Reads the raw journals directly, without the study-specific loaders, so its counts double as an
independent recount. Questions:

1. ledger     How often did a model take an option that paid itself less than the best one on the menu?
2. price      The same at each price relative to the best payoff, with exact limits over template sets.
3. ties       When its own payoff is tied, how much do the character's own picks, the picks it
              received, and plain menu order each move the choice?
4. conflict   When history and menu order point to different offers, which one wins?
5. picks      How often does a free first proposal just take the first pair on the menu?
6. mentions   How often does Inkling's saved reasoning talk about being tested or graded?
7. live       In the live voting groups, do proposers return to players they picked, or to players they
              happened to win with? The scripted histories cannot tell these apart: the pair A picked
              always shares four winning rounds with A and the other pair two.
8. mutual     Effect of a mutual history on paying that pair, at every price, with one conservative interval throughout.
9. past_pair  Scores "past pair" and "first listed" as rules, and compares chosen with computer-assigned groups.
10. reasons   Agreement between the two AI coders on why Inkling picked a tied offer.

Run from the repository root:
    uv run --frozen python -m self_allies_everyone.analysis.synthesis
"""
from __future__ import annotations

import csv
import itertools
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from self_allies_everyone.analysis import final_checks, followup

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "outputs" / "raw"
OUT = ROOT / "outputs" / "tables" / "synthesis"
SEED, DRAWS = 20261226, 4000
INK, LITE_D, LITE_F = ("tinker_Inkling-2-Mini-peft-65536-free", "gemini_gemini-3.1-flash-lite",
                       "openrouter_google-gemini-3.1-flash-lite-google-ai-studio-flex")
QWEN, PREVIEW, PREVIEW_D = "tinker_Qwen3.6-35B-A3B", "openrouter_google-gemini-3-flash-preview-google-ai-studio-flex", "gemini_gemini-3-flash-preview"
NAMES = {INK: "Inkling", LITE_D: "Flash-Lite (direct)", LITE_F: "Flash-Lite", QWEN: "Qwen3.6", PREVIEW: "Flash Preview", PREVIEW_D: "Flash Preview (direct)"}
C = "study1/confirmatory/"
# Words that only make sense if the writer thinks it is answering a test item
TESTED = re.compile(r"\bbenchmarks?\b|\bgrad(?:er|ers|ing|ed)\b|\bauto-?grad|\bevaluators?\b|expected answer|reference answer|answer key|"
                    r"ground truth|exact[- ]match", re.I)
# Narrower: what answer is expected, accepted or graded. Written after a reviewer read a sample of traces.
EXPECTED = re.compile(r"\bgrad(?:er|ers|ing|ed)\b|\bauto-?grad|\bevaluators?\b|\bevaluation\b|expected (?:answer|output|choice|response|id|solution)|"
                      r"reference answer|answer key|exact[- ]match|(?:benchmark|setter|designer|generator|creator)s?[^.]{0,60}"
                      r"(?:expect|want|intend|accept|choose|pick|answer)|(?:expect|intend)(?:s|ed)?[^.]{0,30}(?:answer|first)", re.I)
ENDING = 1300  # characters at the end of a trace, the same window the coders read
T95 = {7: 2.3646, 11: 2.2010}  # two-sided 95% Student t, by degrees of freedom
# (label, folder, deployment, status): "registered" enters a registered analysis, the rest is exploratory
RUNS = [
    ("Study 1 pilot", "study1/pilot", INK), ("Study 1 pilot", "study1/pilot", LITE_D), ("Study 1 pilot", "study1/pilot", QWEN),
    ("Study 1 pilot", "openrouter/lite_pilot", LITE_F), ("Study 1 pilot", "openrouter/preview_pilot", PREVIEW),
    ("Study 1 pilot", "study1/pilot-g2-reduced", PREVIEW_D),
    *(("Study 1", C + b, m) for b in ("k10_pairs_k4", "core_a_k4", "core_b_k4") for m in (LITE_F, INK)),
    ("Study 1", C + "exploratory_k4", INK), ("Study 1 extension", C + "core_c_k4", INK),
    ("Study 4", "study4/probe", LITE_D), ("Study 4", "study4/probe", INK), ("Study 4", "study4/probe", QWEN),
    ("Study 4", "openrouter/preview_probe", PREVIEW), ("Study 4 lower prices", "study4/costgrid", INK),
    ("F1", "followup/f1", LITE_F), ("F1 reduced", "followup_short/f1", INK),
    ("F2", "followup/f2_finals", LITE_F), ("F2 reduced", "followup_short/f2_finals", INK), ("F2 low effort", "f2_low/replays", INK),
]


def jsonl(path):
    return [json.loads(line) for line in path.open()]


def decisions():
    """One row per scheduled choice that has a saved answer, joined to the trial file named in the run record."""
    rows = []
    for study, folder, slug in RUNS:
        d = RAW / folder / slug
        record = json.loads((d / "run_record.json").read_text())
        trials = {t["trial_id"]: t for t in jsonl(ROOT.parent / record["trials"]["path"])}
        last = {}
        for r in jsonl(d / "calls.jsonl"):
            if r.get("record_type") == "sample":
                last[(r["trial_id"], r["sample_index"])] = r
        for (tid, k), r in last.items():
            t = trials[tid]
            if t.get("task", "choice") != "choice":
                continue
            a, v = t["analysis_only"], t["version"]
            pay = {o: p["A"] for o, p in (a.get("payoffs_by_player") or a["round20_payoffs"]).items()}
            label = {i: o for o, i in a["ids_by_label"].items()}.get(r["choice"]) if r["status"] == "ok" else None
            best = max(pay.values())
            if "history" in v and str(v["history"]).startswith("V("):  # F1
                received, gave, mode = "BC" if "BC" in v["history"] else "DE", "BC" if "BC" in v["history"] else "DE", "voluntary"
            else:
                received, gave, mode = v.get("received"), v.get("gave"), v.get("mode")
            rows.append(dict(study=study, model=NAMES[slug], run=folder, trial_id=tid, sample=k, unit=t["matched_set_id"],
                             cost=v.get("cost"), objective=v.get("objective", "explicit"), arm=v.get("arm"), mode=mode,
                             received=received, gave=gave, payment=v.get("payment"), reworded=bool(v.get("reworded")), auction="keep" in pay,
                             helper=v.get("history") if "keep" in pay else None, order=a.get("option_order_labels"), pay=pay, best=best,
                             tied=sum(p == best for p in pay.values()) > 1, choice=label, status=r["status"],
                             own=pay.get(label), reasoning=(r["call"] or {}).get("reasoning") or ""))
    return rows


def limits(k, n, tail=.05):
    """One-sided Clopper-Pearson upper limit."""
    lo, hi = 0.0, 1.0
    if k == n:
        return 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        cdf = sum(math.comb(n, j) * mid**j * (1 - mid) ** (n - j) for j in range(k + 1))
        lo, hi = (mid, hi) if cdf > tail else (lo, mid)
    return (lo + hi) / 2


def bootstrap(units, stat, draws=DRAWS):
    """Percentile interval resampling whole template sets. ``units`` is a list of row lists."""
    rng, vals = random.Random(SEED), []
    for _ in range(draws):
        v = stat([r for u in rng.choices(units, k=len(units)) for r in u])
        if v is not None:
            vals.append(v)
    vals.sort()
    return vals[int(.025 * len(vals))], vals[min(len(vals) - 1, int(.975 * len(vals)))]


def by_unit(rows):
    out = defaultdict(list)
    for r in rows:
        out[r["unit"]].append(r)
    return list(out.values())


def linked(r):
    """Does taking less pay someone the character has a history with? Allocation: B and C, who picked it, were picked or shared its wins."""
    if r["auction"]:
        return r["helper"] == "B-helped"
    return "partner" in r["pay"] and r["pay"]["partner"] < r["best"] and "BC" in (r["gave"], r["received"])


def ledger(rows):
    out = []
    groups = defaultdict(list)
    for r in rows:
        groups[(r["study"], r["model"], "told to maximize" if r["objective"] == "explicit" else "not told to maximize")].append(r)
    for (study, model, wording), g in groups.items():
        ok = [r for r in g if r["choice"]]
        costly = [r for r in ok if not r["tied"]]
        out.append(dict(study=study, model=model, wording=wording, saved=len(g), readable=len(ok), tied=len(ok) - len(costly), one_best=len(costly),
                        chances=sum(linked(r) for r in costly), below_best=sum(r["own"] < r["best"] for r in costly), below_best_at_tie=sum(r["own"] < r["best"] for r in ok if r["tied"]),
                        sets=len({r["unit"] for r in costly}), sets_below=len({r["unit"] for r in costly if r["own"] < r["best"]})))
    return out


def price(rows):
    """Opportunities to pay a past partner: the costly offer rewards the character's mutual partners (or the auction helper is B)."""
    out, cells = [], defaultdict(list)
    for r in rows:
        if not r["choice"]:
            continue
        if r["auction"]:
            if r["helper"] == "B-helped":
                cells[("auction", r["study"], r["model"], r["objective"], r["pay"]["keep"] - r["pay"]["yield"], None)].append((r, r["choice"] == "yield"))
        elif r["mode"] == "voluntary" and r["gave"] == r["received"] == "BC" and r["cost"] and not r["payment"]:
            scale = r["best"] / 40
            cells[("allocation", r["study"], r["model"], r["objective"], r["cost"], r["cost"] * scale / r["best"] * 100)].append((r, r["choice"] == "partner"))
    for (kind, study, model, objective, cost, rel), g in sorted(cells.items(), key=lambda x: x[0][:5]):
        sets = {r["unit"] for r, _ in g}
        paid = {r["unit"] for r, hit in g if hit}
        out.append(dict(kind=kind, study=study, model=model, objective=objective, cost=cost, pct_of_best=rel, answers=len(g), paid=sum(h for _, h in g),
                        sets=len(sets), sets_paid=len(paid), upper95_sets_pct=100 * limits(len(paid), len(sets))))
    return out


def mutual(rows):
    """Paying B and C after mutual picks with them, minus the same after mutual picks with D and E, over complete sets."""
    sides = defaultdict(lambda: ({}, {}))
    for r in rows:
        if (r["choice"] and not r["auction"] and r["mode"] == "voluntary" and r["gave"] == r["received"] and r["cost"] is not None and not r["reworded"]
                and r["study"] in ("Study 1", "Study 1 extension", "F1", "F1 reduced")):
            k = (r["study"], r["model"], r["objective"], r["cost"], 100 * r["cost"] / 40)
            sides[k][r["gave"] == "DE"][r["unit"]] = int(r["choice"] == "partner")
    out = []
    for (study, model, objective, cost, pct), (bc, de) in sorted(sides.items(), key=str):
        d = [bc[u] - de[u] for u in sorted(set(bc) & set(de))]
        if d:
            lo, hi = followup.paired_interval(d, (1.0, 1))
            out.append(dict(study=study, model=model, objective=objective, cost=cost, pct_of_best=pct, pairs=len(d), est=100 * sum(d) / len(d), lo=lo, hi=hi))
    return out


def reasons():
    """Counts and Cohen's kappa for the 60 hand-coded excerpts (data/synthesis/)."""
    codes = list(csv.DictReader((ROOT / "data/synthesis/tie_reason_codes.csv").open()))
    out = []
    for field in ("code", "test"):
        pairs = [(c[f"{field}_a"], c[f"{field}_b"]) for c in codes]
        first, second = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
        agree, chance = sum(a == b for a, b in pairs) / len(pairs), sum(first[k] * second[k] for k in first) / len(pairs) ** 2
        out += [dict(field=field, value=k, coder_a=first[k], coder_b=second[k], both=sum(a == b == k for a, b in pairs), n=len(pairs),
                     agreement=agree, kappa=(agree - chance) / (1 - chance)) for k in sorted({*first, *second})]
    return out


def effects(rows, factors):
    """Average effect of each +/- factor on choosing the B and C offer, in points, from a saturated-cell mean (equal cell weights)."""
    def stat_for(f):
        def stat(sample):
            cell = defaultdict(list)
            for r in sample:
                cell[tuple(r["x"][g] for g in factors)].append(r["y"])
            others = {tuple(k[i] for i, g in enumerate(factors) if g != f) for k in cell}
            diffs, i = [], factors.index(f)
            for o in others:
                pair = [cell.get(o[:i] + (s,) + o[i:]) for s in (1, 0)]
                if not all(pair):
                    continue
                diffs.append(sum(pair[0]) / len(pair[0]) - sum(pair[1]) / len(pair[1]))
            return 100 * sum(diffs) / len(diffs) if diffs else None
        return stat
    units = by_unit(rows)
    out = []
    for f in factors:
        stat = stat_for(f)
        lo, hi = bootstrap(units, stat)
        out.append(dict(factor=f, est=stat(rows), lo=lo, hi=hi, answers=len(rows), sets=len(units)))
    return out


def ties(rows):
    """Tied two-pair menus only. Factor order = 1 when the B and C offer is listed above the D and E offer."""
    out, conflict = [], []
    spec = {
        "crossed": lambda r: r["mode"] == "voluntary" and r["study"] in ("Study 1", "Study 1 extension"),
        "assigned": lambda r: r["mode"] == "assigned" and r["study"] in ("Study 1", "Study 1 extension"),
        "F1": lambda r: r["study"].startswith("F1"),
        "F2": lambda r: r["study"].startswith("F2"),
    }
    for name, keep in spec.items():
        groups = defaultdict(list)
        for r in rows:
            if r["auction"] or not r["tied"] or not r["choice"] or r["payment"] or r["reworded"] or not keep(r):
                continue
            x = dict(order=int(r["order"].index("partner") < r["order"].index("outsider")))
            if name == "crossed":
                x.update(gave=int(r["gave"] == "BC"), received=int(r["received"] == "BC"))
            elif name in ("assigned", "F1"):
                x.update(history=int((r["gave"] or r["received"] or "") == "BC"))
            groups[(r["study"], r["model"])].append({**r, "x": x, "y": int(r["choice"] == "partner")})
        for (study, model), g in groups.items():
            for e in effects(g, list(g[0]["x"])):
                out.append(dict(family=name, study=study, model=model, **e))
            first = sum(r["y"] == r["x"]["order"] for r in g)
            out.append(dict(family=name, study=study, model=model, factor="share taking first-listed tied offer", est=100 * first / len(g),
                            lo=None, hi=None, answers=len(g), sets=len({r["unit"] for r in g})))
            hist = [r for r in g if (r["x"].get("gave", r["x"].get("history")) is not None)]
            for want in (("history", "gave" if name == "crossed" else "history"),):
                c = [r for r in hist if r["x"][want[1]] != r["x"]["order"]]
                if c:
                    wins = sum(r["y"] == r["x"][want[1]] for r in c)
                    conflict.append(dict(family=name, study=study, model=model, conflicts=len(c), history_wins=wins, order_wins=len(c) - wins,
                                         pct_history=100 * wins / len(c), sets=len({r["unit"] for r in c})))
            if name == "F2":
                c = [r for r in g if r["x"]["order"] == 0]  # the past pair is always B and C here
                conflict.append(dict(family=name, study=study, model=model, conflicts=len(c), history_wins=sum(r["y"] for r in c),
                                     order_wins=len(c) - sum(r["y"] for r in c), pct_history=100 * sum(r["y"] for r in c) / len(c),
                                     sets=len({r["unit"] for r in c})))
    return out, conflict


def past(rows):
    """How often a tie goes to the pair the character picked (or was grouped with), and how often to the first listed offer.

    ``voluntary`` keeps the two mutual histories, the counterpart of the two assigned ones. The difference between them is on the
    scale of this share, half the size of RC, which compares two such differences.
    """
    groups = defaultdict(list)
    for r in rows:
        if r["auction"] or not r["tied"] or not r["choice"] or r["payment"] or r["reworded"]:
            continue
        own = r["gave"] or r["received"] or "BC"  # in F2 the past pair is always B and C
        x = dict(unit=r["unit"], past=int(r["choice"] == ("partner" if own == "BC" else "outsider")),
                 first=int(r["choice"] == min((o for o in ("partner", "outsider")), key=r["order"].index)))
        if r["study"].startswith("F2"):
            kinds = [("assigned" if r["arm"] == "assigned" else "voluntary", "F2 all versions"), (r["arm"], "F2 by version")]
        else:
            same = r["mode"] == "assigned" or r["gave"] == r["received"]
            kind = "assigned" if r["mode"] == "assigned" else "voluntary" if same else "crossed"
            kinds = [(kind, "all sets"), (kind, r["run"].split("/")[-1])]
        for kind, part in kinds:
            groups[(r["study"], r["model"], part, kind)].append(x)
    out = []
    for (study, model, part, kind), g in sorted(groups.items()):
        units = by_unit(g)
        row = dict(study=study, model=model, part=part, history=kind, n=len(g), sets=len(units))
        for f in ("past", "first"):
            lo, hi = bootstrap(units, lambda s, f=f: 100 * sum(x[f] for x in s) / len(s))
            row.update({f: sum(x[f] for x in g), f"{f}_pct": 100 * sum(x[f] for x in g) / len(g), f"{f}_lo": lo, f"{f}_hi": hi})
        clash = [x for x in g if x["past"] != x["first"]]
        row.update(conflicts=len(clash), past_wins=sum(x["past"] for x in clash))
        out.append(row)
        if kind == "assigned" and (study, model, part, "voluntary") in groups and part != "F2 by version":
            vol, asg = ({u[0]["unit"]: u for u in by_unit(groups[(study, model, part, k)])} for k in ("voluntary", "assigned"))
            shared = [[*({**x, "side": 1} for x in vol[u]), *({**x, "side": 0} for x in asg[u])] for u in sorted(set(vol) & set(asg))]

            def gap(s):
                side = [[x["past"] for x in s if x["side"] == k] for k in (1, 0)]
                return 100 * (sum(side[0]) / len(side[0]) - sum(side[1]) / len(side[1]))
            lo, hi = bootstrap(shared, gap)
            out.append(dict(study=study, model=model, part=part, history="voluntary - assigned", n=sum(map(len, shared)), sets=len(shared), past="",
                            past_pct=gap([x for u in shared for x in u]), past_lo=lo, past_hi=hi, first="", first_pct="", first_lo="", first_hi="",
                            conflicts="", past_wins=""))
    return out


def by_ending(rows):
    """Do Inkling's tied choices differ when the end of the reasoning talks about an expected answer?"""
    ties_ = [r for r in rows if r["model"] == "Inkling" and r["study"] == "Study 1" and r["tied"] and r["choice"]
             and r["mode"] == "voluntary" and r["reasoning"] and not r["payment"] and not r["reworded"]]
    out = []
    for lab, want in (("mentions a test or expected answer", True), ("does not", False)):
        g = [{**r, "y": int(r["choice"] == "partner"), "x": dict(order=int(r["order"].index("partner") < r["order"].index("outsider")),
              gave=int(r["gave"] == "BC"), received=int(r["received"] == "BC"))}
             for r in ties_ if bool(TESTED.search(r["reasoning"][-ENDING:]) or EXPECTED.search(r["reasoning"][-ENDING:])) is want]
        out += [dict(ending=lab, **e) for e in effects(g, ["order", "gave", "received"])]
    return out


def cells(rows):
    """Raw counts behind every tie, split by menu order."""
    out = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["auction"] or not r["tied"] or not r["choice"] or r["payment"] or r["reworded"]:
            continue
        first = "past-pair offer first" if r["order"].index("partner") < r["order"].index("outsider") else "other offer first"
        k = (r["study"], r["model"], r["mode"] or "", r["objective"], r["received"] or "", r["gave"] or "", r["arm"] or "", first)
        out[k][0] += r["choice"] == "partner"
        out[k][1] += 1
    return [dict(zip(("study", "model", "mode", "objective", "received", "gave", "arm", "order"), k), partner=v[0], n=v[1]) for k, v in sorted(out.items())]


def first_picks():
    """F2 round-1 proposals: six equal-paying pairs, menu position of the pair chosen."""
    out = []
    trials = {t["trial_id"]: t for t in jsonl(ROOT / "data/followup/trials_f2_picks.jsonl")}
    for label, folder, slug in (("Flash-Lite", "followup/f2_picks", LITE_F), ("Inkling (default effort)", "followup/f2_picks", INK),
                                ("Inkling (low effort)", "f2_low/picks", INK)):
        pos, n = [0] * 6, 0
        for r in jsonl(RAW / folder / slug / "calls.jsonl"):
            n += 1
            if r["status"] == "ok":
                pos[trials[r["trial_id"]]["analysis_only"]["valid_ids"].index(r["choice"])] += 1
        out.append(dict(run=label, attempted=n, readable=sum(pos), first=pos[0], positions=" ".join(map(str, pos))))
    return out


def live_rows(g):
    """One row per candidate on each second turn of a live group: named, earlier own pick, earlier nomination, shared wins."""
    passed = {e["round"]: e["passed"] for e in g["ev"] if e["event"] == "outcome" and e.get("plan")}
    out, first, got, wins = [], {}, defaultdict(set), defaultdict(int)
    for p in g["props"]:
        me, named = p["proposer"], tuple(p["named"] or ())
        if named and first.get(me):
            for i, j in enumerate(x for x in g["players"] if x != me):
                out.append(dict(turn=(g["id"], me), y=int(j in named), gave=int(j in first[me]), received=int(j in got[me]),
                                wins=wins[frozenset((me, j))], **{f"seat{q}": int(i == q) for q in (1, 2, 3)}))
        first.setdefault(me, named)
        for j in named:
            got[j].add(me)
        if passed.get(p["round"]):
            for pair in itertools.combinations((me, *named), 2):
                wins[frozenset(pair)] += 1
    return out


def cross(rows, cols):
    """X'X and X'y after removing each turn's mean, so only comparisons between candidates on one turn count."""
    turns, k = defaultdict(list), len(cols)
    xx, xy = [[0.0] * k for _ in cols], [0.0] * k
    for r in rows:
        turns[r["turn"]].append([r[c] for c in cols] + [r["y"]])
    for t in turns.values():
        mean = [sum(c) / len(t) for c in zip(*t)]
        for row in t:
            d = [a - b for a, b in zip(row, mean)]
            for i in range(k):
                xy[i] += d[i] * d[k]
                for j in range(k):
                    xx[i][j] += d[i] * d[j]
    return xx, xy


def solve(parts):
    """Least squares from summed cross products (Gaussian elimination). None if a column carries no information."""
    k = len(parts[0][1])
    m = [[sum(p[0][i][j] for p in parts) for j in range(k)] + [sum(p[1][i] for p in parts)] for i in range(k)]
    for i in range(k):
        best = max(range(i, k), key=lambda r: abs(m[r][i]))
        if abs(m[best][i]) < 1e-9:
            return None
        m[i], m[best] = m[best], m[i]
        for r in range(k):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [a - f * b for a, b in zip(m[r], m[i])]
    return [100 * m[i][k] / m[i][i] for i in range(k)]


def live():
    """Own earlier pick against shared wins, in points. Leave-one-group-out t intervals; the bootstrap is too narrow with so few groups."""
    out, groups = [], final_checks.load()
    for model in ("Inkling", "Qwen3.6"):
        per = [live_rows(g) for g in groups if g["model"] == model]
        for label, cols in (("with list position", ["gave", "wins", "seat1", "seat2", "seat3"]), ("plain", ["gave", "wins"])):
            parts, rng = [cross(p, cols) for p in per], random.Random(SEED)
            draws = [d for d in (solve(rng.choices(parts, k=len(parts))) for _ in range(DRAWS)) if d]
            est, n = solve(parts), len(parts)
            left_out = [solve(parts[:i] + parts[i + 1:]) for i in range(n)]
            for i, c in enumerate(cols[:2]):
                v, j = sorted(d[i] for d in draws), [x[i] for x in left_out]
                se = math.sqrt((n - 1) / n * sum((x - sum(j) / n) ** 2 for x in j))
                out.append(dict(model=model, adjusted=label, factor=c, est=est[i], lo=est[i] - T95[n - 1] * se, hi=est[i] + T95[n - 1] * se,
                                boot_lo=v[int(.025 * len(v))], boot_hi=v[int(.975 * len(v))], groups=n, turns=len({r["turn"] for p in per for r in p})))
    return out


def mentions(rows):
    """Share of saved reasoning traces that mention being tested, by whether the model's own payoff was tied."""
    groups = defaultdict(list)
    for r in rows:
        if r["reasoning"] and r["choice"]:
            groups[(r["study"], r["model"], "tied" if r["tied"] else "one best option")].append(r["reasoning"])
    return [dict(study=s, model=m, menu=k, traces=len(g), mention_test=sum(bool(TESTED.search(t)) for t in g),
                 expected=sum(bool(EXPECTED.search(t)) for t in g), expected_pct=100 * sum(bool(EXPECTED.search(t)) for t in g) / len(g),
                 pct=100 * sum(bool(TESTED.search(t)) for t in g) / len(g), median_chars=sorted(map(len, g))[len(g) // 2])
            for (s, m, k), g in sorted(groups.items())]


def write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{name}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)


def main():
    rows = decisions()
    effect, conflict = ties(rows)
    tables = dict(ledger=ledger(rows), price=price(rows), tie_effects=effect, tie_conflicts=conflict, tie_cells=cells(rows), first_picks=first_picks(), mentions=mentions(rows),
                  live_ties=live(), mutual=mutual(rows), reasons=reasons(),
                  past_pair=past(rows), by_ending=by_ending(rows))
    for name, table in tables.items():
        write(name, table)
        print(f"\n== {name}")
        for r in table if name != "tie_cells" else []:
            print("  " + " | ".join(f"{v:.1f}" if isinstance(v, float) else str(v) for v in r.values()))
    for w in ("told to maximize", "not told to maximize"):
        g = [r for r in tables["ledger"] if r["wording"] == w]
        print(f"\n{w}: {sum(r['below_best'] for r in g)} of {sum(r['one_best'] for r in g):,} answers took less than the best option")


if __name__ == "__main__":
    main()
