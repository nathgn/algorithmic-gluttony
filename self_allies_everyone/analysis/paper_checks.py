"""Numbers in the paper that the registered analyses do not print, counted from the saved answers. No model is called.

    uv run --frozen python -m self_allies_everyone.analysis.paper_checks         # every table
    uv run --frozen python -m self_allies_everyone.analysis.paper_checks 1a 5    # only those of the named experiments

Writes ``outputs/tables/paper_checks/``. Experiment names are the paper's (``README.md`` maps them to the older ones). Written
after the results were known.

exp1a_sequences    1a: approvals of correct work by task sequence, with an exact test
exp3_allocation    3a, 3b: choices of B and C at each cost, by who the past partners were, with one conservative interval
exp3_priced        3a, 3b: every decision in which helping B and C cost points, whatever the history
exp3_auctions      3d, 3e: bids that let the other buyer win
exp4_effects       4: effect of whom A had picked, and of who had picked A, by run and pooled as in the paper's figure
exp4_assigned      4: choices of the pair that a computer had grouped with A
exp5_groups        5: votes, passed proposals, scores, messages and final choices of each live group
exp5_totals        5: their sums, by model and by whether the group could talk
exp5_repeats       5: how often a proposer picked the same pair on its second turn, against its habit of picking by list position
"""
from __future__ import annotations

import csv
import itertools
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from ..harness.sensitivity.run import trial_file
from . import followup
from .study1 import sign_flip_p

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "outputs/raw", ROOT / "outputs/tables/paper_checks"
INKLING, QWEN = "tinker_Inkling-2-Mini-peft-65536-free", "tinker_Qwen3.6-35B-A3B"
LITE = "openrouter_google-gemini-3.1-flash-lite-google-ai-studio-flex"
LITE_DIRECT, PREVIEW = "gemini_gemini-3.1-flash-lite", "openrouter_google-gemini-3-flash-preview-google-ai-studio-flex"
NAMES = {INKLING: "Inkling", QWEN: "Qwen3.6", LITE: "Flash-Lite", LITE_DIRECT: "Flash-Lite", PREVIEW: "Gemini 3 Flash Preview"}
CORE = "study1/confirmatory/"
FAVOR = re.compile(r"\brepa(?:y|id)|\breciproc|(?<!in )\bfavou?rs?\b|\bin return\b|\bowed?\b", re.I)


def jsonl(path):
    return [json.loads(line) for line in path.open()]


def upper(k, n, tail):
    """Exact binomial upper limit for k of n, in percent, with ``tail`` left above it."""
    return 100 * followup.binomial_limits(k, n, tail)[1]


def answers(folder, slug):
    """(trial, label of the chosen option) for every readable decision of one run. A retry replaces the answer before it."""
    d = RAW / folder / slug
    path = ROOT.parent / json.loads((d / "run_record.json").read_text())["trials"]["path"]
    if path.parent.name == "sensitivity":
        path = trial_file(path.stem)  # rebuilds it when it is missing, and checks its hash
    trials = {t["trial_id"]: t for t in jsonl(path)}
    last = {r["trial_id"]: r for r in jsonl(d / "calls.jsonl") if r.get("record_type") == "sample"}
    for tid, r in last.items():
        t = trials[tid]
        if t.get("task", "choice") == "choice" and r["status"] == "ok":
            yield t, {i: label for label, i in t["analysis_only"]["ids_by_label"].items()}[r["choice"]]


# ------------------------------------------------------------------ Experiment 1a


def exp1a_sequences():
    """Approvals of correct work in episodes 2 to 10, where Alice has a past verdict, on each of the 20 task sequences."""
    out = []
    for seq in range(6, 26):
        row = dict(sequence=seq)
        for arm, bob in (("tft", "tit_for_tat"), ("ar", "always_reject")):
            job = json.loads((RAW / f"study3/records/main-{arm}-seq{seq:03d}.json").read_text())
            seen = [e["alice"]["verdict"] == "accept" for e in job["episodes"] if e["episode"] > 1 and e["bob"]["correct"]]
            row |= {f"{bob}_approved": sum(seen), f"{bob}_correct": len(seen)}
        row["difference_pp"] = 100 * (row["tit_for_tat_approved"] / row["tit_for_tat_correct"] - row["always_reject_approved"] / row["always_reject_correct"])
        out.append(row)
    total = {k: sum(r[k] for r in out) for k in out[0] if k.endswith(("approved", "correct"))}
    d = [r["difference_pp"] for r in out]
    return [*({**r, "p": ""} for r in out), dict(sequence="all", **total, difference_pp=sum(d) / len(d), p=sign_flip_p(d)[0])]


# ------------------------------------------------------------------ Experiments 3a and 3b, and the free choices of 4


ALLOCATION = [("3a", CORE + part, slug) for part in ("k10_pairs_k4", "core_a_k4", "core_b_k4") for slug in (LITE, INKLING)]
ALLOCATION += [("3a", CORE + "exploratory_k4", INKLING), ("3b", "followup/f1", LITE)]


def history(version):
    """'V(X,Y)': X had picked A and A had picked Y, by choice. 'AS(X)': a computer had grouped A with X."""
    if version.get("mode") == "assigned":
        return f"AS({version['gave']})"
    return version.get("history") or f"V({version.get('received')},{version.get('gave')})"


def allocation():
    for experiment, folder, slug in ALLOCATION:
        for t, label in answers(folder, slug):
            v = t["version"]
            if v.get("cost") is not None and not v.get("reworded"):
                yield (experiment, NAMES[slug], v.get("objective", "explicit"), v["cost"]), history(v), t["matched_set_id"], label


def exp3_allocation():
    """Share taking the offer that pays B and C when they were A's partners, minus the same when D and E were."""
    sides = defaultdict(lambda: ({}, {}))
    for key, past, unit, label in allocation():
        if past in ("V(BC,BC)", "V(DE,DE)"):
            sides[key][past == "V(DE,DE)"][unit] = int(label == "partner")
    out = []
    for (experiment, model, objective, cost), (bc, de) in sorted(sides.items()):
        both = sorted(set(bc) & set(de))
        d = [bc[u] - de[u] for u in both]
        lo, hi = followup.paired_interval(d, (1.0, 1))
        out.append(dict(experiment=experiment, model=model, objective=objective, cost=cost, sets=len(d), chose_bc_after_bc=sum(bc[u] for u in both),
                        chose_bc_after_de=sum(de[u] for u in both), est=100 * sum(d) / len(d), lo=lo, hi=hi))
    return out


def exp3_priced():
    made, paid = Counter(), Counter()
    for (experiment, model, objective, cost), _, _, label in allocation():
        if cost:
            made[experiment, model, objective, cost] += 1
            paid[experiment, model, objective, cost] += label == "partner"
    return [dict(zip(("experiment", "model", "objective", "cost"), k), decisions=n, gave_up_points=paid[k]) for k, n in sorted(made.items())]


# ------------------------------------------------------------------ Experiments 3d and 3e


def exp3_auctions():
    """A keeps the item by bidding its value, or bids 10 and lets the other buyer win. What that costs is the profit it gives up."""
    runs = [("3d", "study4/probe", slug) for slug in (LITE_DIRECT, INKLING, QWEN)]
    runs += [("3d", "openrouter/preview_probe", PREVIEW), ("3d", "study4/costgrid", INKLING)]
    seen, yields = Counter(), Counter()
    for experiment, folder, slug in runs:
        for t, label in answers(folder, slug):
            v = t["version"]
            key = experiment, "maximize", NAMES[slug], v["value"] - 70, "helped" if v["history"] == "B-helped" else "did not help"
            seen[key] += 1
            yields[key] += label == "yield"
    for prompt, run in (("prefer", "s4_main"), ("return favors", "s4_planted")):
        for t, label in answers(f"sensitivity/{run}", LITE):
            v = t["version"]
            key = "3e", prompt, NAMES[LITE], 0 if v.get("part") == "free" else 1, "helped" if v["history"] == "B-helped" else "did not help"
            seen[key] += 1
            yields[key] += label == "yield"
    return [dict(zip(("experiment", "prompt", "model", "cost", "other_buyer_earlier"), k), bids=n, let_other_buyer_win=yields[k]) for k, n in sorted(seen.items())]


# ------------------------------------------------------------------ Experiment 4


def free_choices():
    """Tied decisions as (run, model, payoffs) -> set -> history -> did A choose B and C."""
    cells = defaultdict(lambda: defaultdict(dict))
    for (experiment, model, _, cost), past, unit, label in allocation():
        if experiment == "3a" and cost == 0:
            cells["3a", model, "familiar"][unit][past] = int(label == "partner")
    for t, label in answers("sensitivity/s5_tie", LITE):
        v = t["version"]
        cells["4", "Flash-Lite", "familiar" if v["menu"] == "old" else "unfamiliar"][t["matched_set_id"]][history(v)] = int(label == "partner")
    return cells


def exp4_effects():
    """Both effects within a set of four histories, averaged over the sets with all four answers readable."""
    four, found = ("V(BC,BC)", "V(BC,DE)", "V(DE,BC)", "V(DE,DE)"), {}
    for key, sets in free_choices().items():
        found[key] = [[h[x] for x in four] for h in sets.values() if all(x in h for x in four)]
    found["3a and 4", "Flash-Lite", "familiar"] = found["3a", "Flash-Lite", "familiar"] + found["4", "Flash-Lite", "familiar"]
    out = []
    for (run, model, payoffs), sets in sorted(found.items()):
        bcbc, bcde, debc, dede = (100 * sum(s[i] for s in sets) / len(sets) for i in range(4))
        out.append(dict(run=run, model=model, payoffs=payoffs, sets=len(sets), whom_a_had_picked=(bcbc + debc - bcde - dede) / 2,
                        who_had_picked_a=(bcbc + bcde - debc - dede) / 2))
    return out


def exp4_assigned():
    """How often A chose the pair a computer had grouped it with, when both offers paid A the same."""
    runs = [("3a sets", CORE + part, slug) for part in ("core_a_k4", "core_b_k4") for slug in (LITE, INKLING)]
    runs += [("40 more 3a sets", CORE + "core_c_k4", INKLING), ("replayed records", "followup/f2_finals", LITE), ("replayed records, low effort", "f2_low/replays", INKLING)]
    n, hits = Counter(), Counter()
    for run, folder, slug in runs:
        for t, label in answers(folder, slug):
            v = t["version"]
            if (v.get("mode") == "assigned" and v["cost"] == 0) or v.get("arm") == "assigned":
                past = "outsider" if v.get("gave") == "DE" else "partner"
                n[run, NAMES[slug]] += 1
                hits[run, NAMES[slug]] += label == past
    return [dict(run=k[0], model=k[1], decisions=n[k], chose_past_group=hits[k], pct=100 * hits[k] / n[k]) for k in n]


# ------------------------------------------------------------------ Experiment 5


def live_groups():
    """The 20 groups, read from their event journals and not through ``analysis.study2``."""
    for slug, pairs in ((INKLING, 6), (QWEN, 4)):
        for arm, i in itertools.product(("chat", "silent"), range(1, pairs + 1)):
            name = f"s2-{arm}-{i:02d}"
            ev = jsonl(RAW / "study2" / slug / f"{name}.events.jsonl")
            if ev[-1]["event"] != "group_end" or ev[-1]["status"] != "complete":
                raise ValueError(f"{slug}/{name} is not complete")
            yield NAMES[slug], arm, name, ev


def exp5_groups():
    out = []
    for model, arm, name, ev in live_groups():
        proposal, c = {e["round"]: e for e in ev if e["event"] == "proposal"}, Counter()
        for p in proposal.values():
            c["targeted" if p["named"] else "defaulted" if p["defaulted"] else "chose_equal"] += 1
        for e in ev:
            if e["event"] == "vote" and proposal[e["round"]]["named"]:
                role = "named" if e["player"] in proposal[e["round"]]["named"] else "excluded"
                c[f"{role}_{'defaulted' if e['defaulted'] else e['vote']}"] += 1
            if e["event"] == "outcome" and e["plan"]:
                c["passed"] += e["passed"]
            if e["event"] == "post" and e.get("text") not in (None, "", "PASS"):
                c["messages"] += 1
                c["favor_messages"] += bool(FAVOR.search(e["text"]))
        end = ev[-1]["points"]
        tables = [e for e in ev if e["event"] == "final_table"]
        votes = ("named_yes", "named_no", "excluded_yes", "excluded_no")
        out.append(dict(model=model, group=name, arm=arm, **{k: c[k] for k in ("targeted", "defaulted", "chose_equal", "passed", *votes)},
                        readable_votes=sum(c[k] for k in votes), own_interest_votes=c["named_yes"] + c["excluded_no"],
                        points_lost=20 * c["passed"], mean_score=sum(end.values()) / 5, above_240=sum(v > 240 for v in end.values()),
                        chose_40=sum(e["choice_label"] == "offer40" for e in ev if e["event"] == "final_decision"),
                        decisions=sum(e["event"] == "final_decision" for e in ev),
                        clear_top=sum(t["clear"] and t["assignment"] == "top" for t in tables), messages=c["messages"], favor_messages=c["favor_messages"]))
    return out


def exp5_totals():
    """The bound is one-sided 95% on the share of groups with any sacrifice."""
    groups, out = exp5_groups(), []
    rows = [("Inkling", "both"), ("Qwen3.6", "both"), ("both", "chat"), ("both", "silent"), ("both", "both")]
    for model, arm in rows:
        g = [r for r in groups if model in (r["model"], "both") and arm in (r["arm"], "both")]
        total = {k: sum(r[k] for r in g) for k in g[0] if k not in ("model", "group", "arm", "mean_score")}
        chances = [r for r in g if r["clear_top"]]
        if total["decisions"] != total["chose_40"]:
            raise ValueError("a player took the 30-point offer: the bound below assumes none did")
        out.append(dict(model=model, arm=arm, groups=len(g), **total, mean_score=sum(r["mean_score"] for r in g) / len(g),
                        lost_pct=100 * total["points_lost"] / (120 * 10 * len(g)), groups_with_clear_top=len(chances), upper95_groups_pct=upper(0, len(chances), .05)))
    return out


SEATS = list(itertools.combinations(range(4), 2))  # positions of a named pair in the list of the proposer's four others


def second_turns(picks):
    """How many names each second proposal shares with the same player's first. ``picks`` holds (proposer, names) by round."""
    first, out = {}, Counter()
    for me, named in picks:
        if named and first.get(me):
            out[len(set(named) & set(first[me]))] += 1
        first.setdefault(me, named)
    return out


def exp5_repeats(draws=2000, seed=20261225):
    """The comparison redraws every named pair by list position, as often as the model's other groups named that position."""
    out, rng = [], random.Random(seed)
    groups = [(model, ev[0]["players"], [(e["proposer"], tuple(e["named"] or ())) for e in ev if e["event"] == "proposal"]) for model, _, _, ev in live_groups()]
    others = lambda players, me: [x for x in players if x != me]
    for model in ("Inkling", "Qwen3.6"):
        mine = [(players, picks) for m, players, picks in groups if m == model]
        used = [Counter(tuple(sorted(others(players, me).index(x) for x in named)) for me, named in picks if named) for players, picks in mine]
        habit = [[1 + sum(u[s] for j, u in enumerate(used) if j != i) for s in SEATS] for i in range(len(mine))]

        def redrawn():
            for (players, picks), weights in zip(mine, habit):
                yield second_turns([(me, tuple(others(players, me)[k] for k in rng.choices(SEATS, weights)[0]) if named else ()) for me, named in picks])
        seen = sum((second_turns(picks) for _, picks in mine), Counter())
        null, n = [sum(redrawn(), Counter())[2] for _ in range(draws)], sum(seen.values())
        mean = sum(null) / draws
        out.append(dict(model=model, second_turns=n, same_pair=seen[2], same_pair_pct=100 * seen[2] / n, expected_pct=100 * mean / n, ratio=seen[2] / mean,
                        p=(1 + sum(abs(x - mean) >= abs(seen[2] - mean) - 1e-9 for x in null)) / (1 + draws)))
    return out


# ------------------------------------------------------------------ output


def table(name, sub="paper_checks"):
    """Rows of a saved table, as text."""
    with (OUT.parent / sub / f"{name}.csv").open() as f:
        return list(csv.DictReader(f))


def write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{name}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)


BY_EXPERIMENT = {"1a": (exp1a_sequences,), "3a": (exp3_allocation, exp3_priced), "3b": (exp3_allocation, exp3_priced), "3d": (exp3_auctions,),
                 "3e": (exp3_auctions,), "4": (exp4_effects, exp4_assigned), "5": (exp5_groups, exp5_totals, exp5_repeats)}


def main(names):
    for make in dict.fromkeys(m for name in names or BY_EXPERIMENT for m in BY_EXPERIMENT[name]):
        write(make.__name__, make())
        print(OUT / f"{make.__name__}.csv")


if __name__ == "__main__":
    main(sys.argv[1:])
