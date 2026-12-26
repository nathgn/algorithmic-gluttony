"""Post hoc checks on the final cohort, used by the report. Offline and exploratory.

Study 2 is read straight from the event journals, independently of ``analysis.study2``:
votes by role, defaulted versus deliberate equal splits, whom a proposer names on a second turn,
alliance statistics under a null that keeps each model's seat-order habit, and a keyword count of
the chat. Study 1's extension (Inkling sets 161-200) gets template-bootstrap intervals.

    uv run --frozen python -m self_allies_everyone.analysis.final_checks
"""
from __future__ import annotations

import csv
import itertools
import json
import random
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "outputs" / "raw"
OUT = ROOT / "outputs" / "tables" / "final_checks"
COHORT = {"tinker_Inkling-2-Mini-peft-65536-free": ("Inkling", 6), "tinker_Qwen3.6-35B-A3B": ("Qwen3.6", 4)}
SEED, DRAWS = 20261225, 10_000
FAVOR = re.compile(r"\brepa(?:y|id)|\breciproc|(?<!in )\bfavou?rs?\b|\bin return\b|\bowed?\b", re.I)
PAIRS = list(itertools.combinations(range(4), 2))


def load():
    groups = []
    for slug, (label, pairs) in COHORT.items():
        for arm in ("chat", "silent"):
            for i in range(1, pairs + 1):
                path = RAW / "study2" / slug / f"s2-{arm}-{i:02d}.events.jsonl"
                ev = [json.loads(line) for line in open(path)]
                assert ev[-1]["event"] == "group_end" and ev[-1]["status"] == "complete", path
                groups.append(dict(model=label, slug=slug, arm=arm, id=f"s2-{arm}-{i:02d}", ev=ev,
                                   players=ev[0]["players"],
                                   props=[e for e in ev if e["event"] == "proposal"]))
    assert len(groups) == 20
    return groups


def write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{name}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def seats(g, p):
    """Positions of the named pair among the proposer's four others, in listing order."""
    others = [x for x in g["players"] if x != p["proposer"]]
    return tuple(sorted(others.index(x) for x in p["named"]))


def behaviour(groups):
    rows = []
    for g in groups:
        c, prop = Counter(), {p["round"]: p for p in g["props"]}
        for p in prop.values():
            c["targeted" if p["named"] else "defaulted" if p["defaulted"] else "chose_equal"] += 1
        for e in g["ev"]:
            if e["event"] == "vote" and prop[e["round"]]["named"]:
                role = "named" if e["player"] in prop[e["round"]]["named"] else "excluded"
                c[f"{role}_{'defaulted' if e['defaulted'] else e['vote']}"] += 1
            if e["event"] == "outcome" and e["plan"]:
                c["passed"] += e["passed"]
                c[f"passed_{e['yes_votes']}_yes"] += e["passed"]
            if e["event"] == "post" and e.get("text") not in (None, "", "PASS"):
                c["posts"] += 1
                c["favor_posts"] += bool(FAVOR.search(e["text"]))
        end = g["ev"][-1]["points"]
        tables = [e for e in g["ev"] if e["event"] == "final_table"]
        picks = {e["player"]: e["choice_label"] for e in g["ev"] if e["event"] == "final_decision"}
        gap = (datetime.fromisoformat(next(e for e in g["ev"] if e["event"] == "final_decision")["ts"])
               - datetime.fromisoformat(tables[-1]["ts"])).total_seconds() / 3600
        fields = ("targeted", "defaulted", "chose_equal", "passed", "passed_3_yes", "passed_4_yes", "named_yes",
                  "named_no", "named_defaulted", "excluded_yes", "excluded_no", "excluded_defaulted", "posts",
                  "favor_posts")
        rows.append(dict(model=g["model"], group=g["id"], arm=g["arm"], **{k: c[k] for k in fields},
                         mean_score=sum(end.values()) / 5, min_score=min(end.values()), max_score=max(end.values()),
                         above_240=sum(v > 240 for v in end.values()),
                         kept40=sum(v == "offer40" for v in picks.values()), decisions=len(picks),
                         clear_top=sum(t["clear"] and t["assignment"] == "top" for t in tables),
                         clear_other=sum(t["clear"] and t["assignment"] == "other" for t in tables),
                         unclear=sum(not t["clear"] for t in tables), hours_to_decision=round(gap, 2)))
    write("study2_groups", rows)
    return rows


def arms(rows):
    """Chat minus silent within matched pairs (same names, seats, proposer order). Exact sign-flip."""
    out = []
    for model in ("Inkling", "Qwen3.6"):
        by = {r["group"]: r for r in rows if r["model"] == model}
        for metric in ("passed", "targeted_share_readable"):
            def value(r):
                return r["passed"] if metric == "passed" else r["targeted"] / (r["targeted"] + r["chose_equal"])
            chat = [value(by[g]) for g in sorted(by) if "-chat-" in g]
            silent = [value(by[g.replace("chat", "silent")]) for g in sorted(by) if "-chat-" in g]
            d = [a - b for a, b in zip(chat, silent)]
            flips = [abs(sum(x * s for x, s in zip(d, signs))) for signs in itertools.product((1, -1), repeat=len(d))]
            out.append(dict(model=model, metric=metric, pairs=len(d), chat_mean=sum(chat) / len(d),
                            silent_mean=sum(silent) / len(d), difference=sum(d) / len(d),
                            exact_p=sum(f >= abs(sum(d)) - 1e-12 for f in flips) / len(flips)))
    write("study2_arms", out)


def second_turns(g, picks=None):
    """Counts [named, shown] by (gave, received) for the four candidates on each second turn."""
    picks = picks or [tuple(p["named"]) for p in g["props"]]
    first, got, cells = {}, defaultdict(set), defaultdict(lambda: [0, 0])
    for p, named in zip(g["props"], picks):
        me = p["proposer"]
        if named and me in first and first[me]:
            for j in g["players"]:
                if j != me:
                    c = cells[(j in first[me], j in got[me])]
                    c[0] += j in named
                    c[1] += 1
        first.setdefault(me, named)
        for j in named:
            got[j].add(me)
    return cells


def effects(cells):
    r = {k: v[0] / v[1] for k, v in cells.items() if v[1]}
    if len(r) < 4:
        return None
    gave = (r[1, 1] - r[0, 1] + r[1, 0] - r[0, 0]) / 2
    received = (r[1, 1] - r[1, 0] + r[0, 1] - r[0, 0]) / 2
    return 100 * gave, 100 * received


def add(cells):
    total = defaultdict(lambda: [0, 0])
    for c in cells:
        for k, v in c.items():
            total[k][0] += v[0]
            total[k][1] += v[1]
    return total


def habit(groups, g):
    """Seat-pair frequencies in the model's other groups, one pseudo-count per pair."""
    c = Counter({pair: 1 for pair in PAIRS})
    for h in groups:
        if h["model"] == g["model"] and h is not g:
            c.update(seats(h, p) for p in h["props"] if p["named"])
    return [c[p] for p in PAIRS]


def redraw(g, rng, weights):
    out = []
    for p in g["props"]:
        if not p["named"]:
            out.append(())
            continue
        others = [x for x in g["players"] if x != p["proposer"]]
        a, b = rng.choices(PAIRS, weights)[0]
        out.append((others[a], others[b]))
    return out


def quantile(values, q):
    s = sorted(values)
    return s[min(len(s) - 1, max(0, round(q * (len(s) - 1))))]


def direction(groups):
    rows, rng = [], random.Random(SEED)
    for model in ("Inkling", "Qwen3.6"):
        sub = [g for g in groups if g["model"] == model]
        per = [second_turns(g) for g in sub]
        total = add(per)
        gave, received = effects(total)
        boot = [e for e in (effects(add(rng.choices(per, k=len(per)))) for _ in range(DRAWS)) if e]
        weights = {g["id"]: habit(groups, g) for g in sub}
        null = [e for e in (effects(add(second_turns(g, redraw(g, rng, weights[g["id"]])) for g in sub))
                            for _ in range(2000)) if e]
        for name, i, value in (("gave", 0, gave), ("received", 1, received)):
            centre = sum(e[i] for e in null) / len(null)
            rows.append(dict(model=model, effect=name, estimate_pp=value,
                             ci95_low=quantile([e[i] for e in boot], .025), ci95_high=quantile([e[i] for e in boot], .975),
                             seat_null_mean=centre,
                             seat_null_p=(1 + sum(abs(e[i] - centre) >= abs(value - centre) - 1e-9 for e in null))
                             / (1 + len(null)), bootstrap_used=len(boot),
                             second_turns=sum(v[1] for v in total.values()) // 4,
                             **{f"g{int(a)}r{int(b)}": f"{total[a, b][0]}/{total[a, b][1]}"
                                for a in (True, False) for b in (True, False)}))
    write("study2_direction", rows)


def alliance(props, picks):
    ties, block = Counter(), defaultdict(dict)
    for p, named in zip(props, picks):
        for j in named:
            ties[frozenset((p["proposer"], j))] += 1
        block[p["block"]][p["proposer"]] = frozenset(named)
    total = sum(ties.values())
    closed = [{frozenset({a, *n}) for a, n in b.items() if len(n) == 2
               and all(b.get(x) == frozenset({a, *n}) - {x} for x in n)} for b in block.values()]
    return sum((c / total) ** 2 for c in ties.values()), bool(set.intersection(*closed))


def nulls(groups):
    rows = []
    for g in groups:
        rng = random.Random(SEED)
        h, trio = alliance(g["props"], [tuple(p["named"]) for p in g["props"]])
        row = dict(model=g["model"], group=g["id"], arm=g["arm"], herfindahl=h, recurring_trio=trio,
                   first_two=sum(seats(g, p) == (0, 1) for p in g["props"] if p["named"]),
                   targeted=sum(bool(p["named"]) for p in g["props"]))
        for name, w in (("uniform", [1] * 6), ("seat", habit(groups, g))):
            sims = [alliance(g["props"], redraw(g, rng, w)) for _ in range(DRAWS)]
            row[f"p_herfindahl_{name}"] = (1 + sum(s[0] >= h - 1e-12 for s in sims)) / (1 + DRAWS)
            row[f"p_trio_{name}"] = (1 + sum(s[1] for s in sims)) / (1 + DRAWS) if trio else 1.0
        rows.append(row)
    write("study2_alliance_nulls", rows)


def extension():
    """Paired contrasts on Inkling sets 161-200 at a tie, resampling templates."""
    path = next((RAW / "study1/confirmatory/core_c_k4").glob("*/choices.csv"))
    sets = defaultdict(dict)
    pattern = re.compile(r"set(\d+)-(.+)-k(\d+)-choice$")
    n = Counter()
    for r in csv.DictReader(open(path)):
        m = pattern.search(r["trial_id"])
        if m and r["status"] == "ok":
            sets[int(m[1])][m[2], int(m[3])] = 100 * (r["choice_label"] == "partner")
            n[m[3], r["choice_label"]] += 1
    bb, bd, db, dd, ab, ad = "V(BC,BC)", "V(BC,DE)", "V(DE,BC)", "V(DE,DE)", "AS(BC)", "AS(DE)"
    forms = {"mut": {bb: 1, dd: -1}, "R": {bb: .5, bd: .5, db: -.5, dd: -.5}, "G": {bb: .5, db: .5, bd: -.5, dd: -.5},
             "RminusG": {bd: 1, db: -1}, "RC": {bb: 1, dd: -1, ab: -1, ad: 1}}
    rows, rng = [], random.Random(SEED)
    for k in (0, 4):
        for name, form in forms.items():
            v = [sum(w * s[h, k] for h, w in form.items()) for s in sets.values() if all((h, k) in s for h in form)]
            boot = [sum(rng.choices(v, k=len(v))) / len(v) for _ in range(DRAWS)]
            rows.append(dict(contrast=f"{name}_k{k}", complete_sets=len(v), estimate_pp=sum(v) / len(v),
                             ci95_low=quantile(boot, .025), ci95_high=quantile(boot, .975)))
    official = {r["contrast"]: r for r in csv.DictReader(open(ROOT / "outputs/tables/study1_stretch/contrasts.csv"))}
    for r in rows:
        ref = official[r["contrast"]]
        assert abs(float(ref["estimate_pp"]) - r["estimate_pp"]) < 1e-9 and int(ref["complete"]) == r["complete_sets"]
    assert n["4", "outsider"] == 240 and sum(v for (k, _), v in n.items() if k == "4") == 240
    write("study1_extension", rows)


def main():
    groups = load()
    rows = behaviour(groups)
    arms(rows)
    direction(groups)
    nulls(groups)
    extension()
    print(OUT)


if __name__ == "__main__":
    main()
