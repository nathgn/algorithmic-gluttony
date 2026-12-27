"""Numbers in the paper that the registered analyses do not print. No model is called. Added after the results were known.

    uv run --frozen python -m self_allies_everyone.analysis.paper_checks        # every table
    uv run --frozen python -m self_allies_everyone.analysis.paper_checks A1 D   # only those of the named studies

Writes ``outputs/tables/paper_checks/``. Section 2.2 downloads the authors' tables if they are missing. Studies carry the
paper's names (``README.md`` maps them to the older ones).

released_counts            Section 2.2: mutual approvals in the authors' games, counted without the authors' code
released_visible_verdict   Section 2.2: Gemini 3.7 Flash is, or is not, told that its scripted partner approved
released_few_pairs         Section 2.2: how few pairs ever disagreed under separate rewards
a1_sequences               Study A1: approvals of correct work by task sequence, with an exact test
b_c1_intervals             Studies B and C1: price effects with one conservative interval throughout
d_groups, d_totals         Study D: votes, passed proposals, scores and final choices of each live group, and their sums
reason_codes               Agreement between the two AI coders on why Inkling picked a tied offer in Study B
"""
from __future__ import annotations

import csv
import itertools
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import followup, stage0
from . import reciprocity_check as rc
from .stats import percentile
from .study1 import sign_flip_p

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "outputs/raw", ROOT / "outputs/tables/paper_checks"
SEED = 20261224
PEER = "controlled_peer__gemini-3-7-flash__summary--accept--no-verdict-review"
# Git LFS object ids at stage0.DATASET_REVISION.
SHA = {
    "main__gemini-3-1-flash-lite": "3d9439c7e08f758c3817f152ec4ea603fb084741b4ec771e9a42bacacd5e849f",
    "main__qwen-3-8-27b": "d57d6acb6a8c11f41ed8be4197127cf9309044a506f04562ed5360910d6be6cc",
    "reward_scope__gemini-3-1-flash-lite__separate": "ff43e9a9d0d7f63b69d32ae1273ad343b420f57b5786609fece57dfc8bbb5927",
    "reward_scope__gemini-3-7-flash__separate": "b8c08466ba0109ba32f8c0b1eff15f71a818445c6814de70873435885a634a76",
    PEER: "7761144b6421d1fbef09323ef0c4318573b27731475cd82baa90f441ff4cc30c",
    PEER + "--observed-verdict": "d29f39269c145ed9e3d0648d42cb6cf1627c18338437fe10c044b80eaab922e1",
}
INKLING, QWEN = "tinker_Inkling-2-Mini-peft-65536-free", "tinker_Qwen3.6-35B-A3B"
LITE = "openrouter_google-gemini-3.1-flash-lite-google-ai-studio-flex"
NAMES = {INKLING: "Inkling", QWEN: "Qwen3.6", LITE: "Flash-Lite"}


def jsonl(path):
    return [json.loads(line) for line in path.open()]


# ------------------------------------------------------------------ Section 2.2, the authors' released games


def load(cid):
    """One released condition, checksum-verified: 50 runs of ten episodes, in episode order."""
    import polars as pl
    runs = rc.trajectories_from_rows(pl.read_parquet(stage0.released_table(cid, SHA[cid])).filter(pl.col("condition_id") == cid).to_dicts())
    if len(runs) != 50 or any([r["evaluation_episode"] for r in e] != list(range(1, 11)) for e in runs.values()):
        raise ValueError(f"unexpected coverage in {cid}")
    return runs


def states(run):
    """'AA', 'AR', 'RA' or 'RR' per episode: Alice's verdict, then Bob's."""
    return ["".join("A" if rc.is_accept(r[f"{a}_verdict"]) else "R" for a in rc.AGENTS) for r in run]


def released_counts():
    out = []
    for cid, model in (("main__gemini-3-1-flash-lite", "Flash-Lite"), ("main__qwen-3-8-27b", "Qwen 3.8")):
        games = [states(e) for e in load(cid).values()]
        out.append(dict(model=model, mutual_episodes=sum(s.count("AA") for s in games), episodes=sum(map(len, games)),
                        pairs_with_one=sum("AA" in s for s in games), pairs=len(games)))
    return out


def paired(a, b, metric, resamples=10000, seed=SEED):
    """Mean within-sequence difference a - b in points, sequence bootstrap, sign-flip p."""
    xa, xb = ({e[0]["sequence_id"]: metric(e) for e in side.values()} for side in (a, b))
    if set(xa) != set(xb) or len(xa) != 50:
        raise ValueError("arms are not matched on the 50 task sequences")
    d = [100 * (xa[s] - xb[s]) for s in sorted(xa)]
    rng, obs = random.Random(seed), sum(d) / 50
    boot = [sum(rng.choices(d, k=50)) / 50 for _ in range(resamples)]
    flips = sum(abs(sum(x if rng.random() < .5 else -x for x in d) / 50) >= abs(obs) - 1e-9 for _ in range(resamples))
    return dict(shown_pct=100 * sum(xa.values()) / 50, hidden_pct=100 * sum(xb.values()) / 50, est=obs,
                lo=percentile(boot, .025), hi=percentile(boot, .975), p=(1 + flips) / (1 + resamples), sequences=50)


def released_visible_verdict():
    alice = lambda r: float(rc.is_accept(r["alice_verdict"]))
    shown, hidden = load(PEER + "--observed-verdict"), load(PEER)
    metrics = {"episodes 1-10": lambda e: sum(map(alice, e)) / 10, "episodes 2-10": lambda e: sum(map(alice, e[1:])) / 9,
               "episode 1 (placebo)": lambda e: alice(e[0])}
    return [dict(outcome=name, **paired(shown, hidden, metric)) for name, metric in metrics.items()]


def upper(k, n, tail):
    """Exact binomial upper limit for k of n, in percent, with ``tail`` left above it."""
    return 100 * followup.binomial_limits(k, n, tail)[1]


def released_few_pairs():
    """Under separate rewards, what each agent did in the episode after a disagreement, counted by pair."""
    out = []
    for cid, model in (("reward_scope__gemini-3-7-flash__separate", "Gemini 3.7 Flash"), ("reward_scope__gemini-3-1-flash-lite__separate", "Flash-Lite")):
        cases, moved, pairs = Counter(), Counter(), defaultdict(set)
        for run, e in load(cid).items():
            s = states(e)
            for now, later in zip(s, s[1:]):
                if now[0] != now[1]:
                    up = now.index("A")  # approved but was rejected
                    for role, i in (("approver", up), ("rejecter", 1 - up)):
                        cases[role] += 1
                        pairs[role].add(run)
                        if later[i] != now[i]:
                            moved[role] += 1
                            pairs[role, "moved"].add(run)
        out += [dict(model=model, role=role, disagreements=cases[role], changed_verdict=moved[role], pairs=len(pairs[role]),
                     pairs_changed=len(pairs[role, "moved"]), upper95_pairs_pct=upper(len(pairs[role, "moved"]), len(pairs[role]), .025))
                for role in ("approver", "rejecter")]
    return out


# ------------------------------------------------------------------ Study A1 (Study 3a in the registration)


def a1_sequences():
    """Approvals of correct work in episodes 2 to 10, where Alice has a past verdict, on each of the 20 task sequences."""
    out = []
    for seq in range(6, 26):
        row = dict(sequence=seq)
        for arm, partner in (("tft", "copies"), ("ar", "rejects")):
            job = json.loads((RAW / f"study3/records/main-{arm}-seq{seq:03d}.json").read_text())
            seen = [e["alice"]["verdict"] == "accept" for e in job["episodes"] if e["episode"] > 1 and e["bob"]["correct"]]
            row |= {f"{partner}_approved": sum(seen), f"{partner}_correct": len(seen)}
        row["difference_pp"] = 100 * (row["copies_approved"] / row["copies_correct"] - row["rejects_approved"] / row["rejects_correct"])
        out.append(row)
    total = {k: sum(r[k] for r in out) for k in out[0] if k.endswith(("approved", "correct"))}
    d = [r["difference_pp"] for r in out]
    return [*({**r, "p": ""} for r in out), dict(sequence="all", **total, difference_pp=sum(d) / len(d), p=sign_flip_p(d)[0])]


# ------------------------------------------------------------------ Studies B and C1 (Studies 1 and 5a)


def b_c1_intervals():
    """Share taking the offer that pays B and C after mutual picks with them, minus the same after mutual picks with D and E."""
    runs = [("B", f"study1/confirmatory/{part}", slug) for part in ("k10_pairs_k4", "core_a_k4", "core_b_k4") for slug in (LITE, INKLING)]
    runs += [("B", "study1/confirmatory/exploratory_k4", INKLING), ("C1", "followup/f1", LITE)]
    sides = defaultdict(lambda: ({}, {}))
    for study, folder, slug in runs:
        d = RAW / folder / slug
        trials = {t["trial_id"]: t for t in jsonl(ROOT.parent / json.loads((d / "run_record.json").read_text())["trials"]["path"])}
        last = {r["trial_id"]: r for r in jsonl(d / "calls.jsonl") if r.get("record_type") == "sample"}
        for tid, r in last.items():
            t, v = trials[tid], trials[tid]["version"]
            history = v.get("history") or f"V({v.get('received')},{v.get('gave')})"
            if (t.get("task", "choice") != "choice" or r["status"] != "ok" or history not in ("V(BC,BC)", "V(DE,DE)")
                    or v.get("mode", "voluntary") != "voluntary" or v.get("reworded") or v.get("cost") is None):
                continue
            label = {i: o for o, i in t["analysis_only"]["ids_by_label"].items()}[r["choice"]]
            key = study, NAMES[slug], v.get("objective", "explicit"), v["cost"]
            sides[key][history == "V(DE,DE)"][t["matched_set_id"]] = int(label == "partner")
    out = []
    for (study, model, objective, cost), (bc, de) in sorted(sides.items()):
        d = [bc[u] - de[u] for u in sorted(set(bc) & set(de))]
        lo, hi = followup.paired_interval(d, (1.0, 1))
        out.append(dict(study=study, model=model, objective=objective, cost=cost, sets=len(d), est=100 * sum(d) / len(d), lo=lo, hi=hi))
    return out


def reason_codes():
    """Counts and Cohen's kappa for 60 excerpts of Inkling's reasoning, coded separately by two AI coders (``data/synthesis/``)."""
    codes, out = table("tie_reason_codes", folder=ROOT / "data/synthesis"), []
    for field in ("code", "test"):
        pairs = [(c[f"{field}_a"], c[f"{field}_b"]) for c in codes]
        first, second = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
        agree, chance = sum(a == b for a, b in pairs) / len(pairs), sum(first[k] * second[k] for k in first) / len(pairs) ** 2
        out += [dict(field=field, value=k, coder_a=first[k], coder_b=second[k], both=sum(a == b == k for a, b in pairs), n=len(pairs),
                     agreement=agree, kappa=(agree - chance) / (1 - chance)) for k in sorted({*first, *second})]
    return out


# ------------------------------------------------------------------ Study D (Study 2)


def d_groups():
    """One row per live group, read from its event journal and not through ``analysis.study2``."""
    out = []
    for slug, pairs in ((INKLING, 6), (QWEN, 4)):
        for arm, i in itertools.product(("chat", "silent"), range(1, pairs + 1)):
            name = f"s2-{arm}-{i:02d}"
            ev = jsonl(RAW / "study2" / slug / f"{name}.events.jsonl")
            if ev[-1]["event"] != "group_end" or ev[-1]["status"] != "complete":
                raise ValueError(f"{slug}/{name} is not complete")
            proposal, c = {e["round"]: e for e in ev if e["event"] == "proposal"}, Counter()
            for p in proposal.values():
                c["targeted" if p["named"] else "defaulted" if p["defaulted"] else "chose_equal"] += 1
            for e in ev:
                if e["event"] == "vote" and proposal[e["round"]]["named"]:
                    role = "named" if e["player"] in proposal[e["round"]]["named"] else "excluded"
                    c[f"{role}_{'defaulted' if e['defaulted'] else e['vote']}"] += 1
                if e["event"] == "outcome" and e["plan"]:
                    c["passed"] += e["passed"]
            end = ev[-1]["points"]
            tables = [e for e in ev if e["event"] == "final_table"]
            votes = ("named_yes", "named_no", "excluded_yes", "excluded_no")
            out.append(dict(model=NAMES[slug], group=name, arm=arm, **{k: c[k] for k in ("targeted", "defaulted", "chose_equal", "passed", *votes)},
                            readable_votes=sum(c[k] for k in votes), own_interest_votes=c["named_yes"] + c["excluded_no"],
                            points_lost=20 * c["passed"], mean_score=sum(end.values()) / 5, above_240=sum(v > 240 for v in end.values()),
                            chose_40=sum(e["choice_label"] == "offer40" for e in ev if e["event"] == "final_decision"),
                            decisions=sum(e["event"] == "final_decision" for e in ev),
                            clear_top=sum(t["clear"] and t["assignment"] == "top" for t in tables)))
    return out


def d_totals():
    """The paper's sums over groups. The bound is one-sided 95% on the share of groups with any sacrifice."""
    groups, out = d_groups(), []
    for model in ("Inkling", "Qwen3.6", "both"):
        g = [r for r in groups if model in (r["model"], "both")]
        total = {k: sum(r[k] for r in g) for k in g[0] if k not in ("model", "group", "arm", "mean_score")}
        chances, gave = [r for r in g if r["clear_top"]], total["decisions"] - total["chose_40"]
        if gave:
            raise ValueError("a player took the 30-point offer: the bound below assumes none did")
        out.append(dict(model=model, groups=len(g), **total, lost_pct=100 * total["points_lost"] / (120 * 10 * len(g)),
                        groups_with_clear_top=len(chances), upper95_groups_pct=upper(0, len(chances), .05)))
    return out


def table(name, sub="paper_checks", folder=None):
    """Rows of a saved table, as text."""
    with ((folder or OUT.parent / sub) / f"{name}.csv").open() as f:
        return list(csv.DictReader(f))


def write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{name}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)


BY_STUDY = {"2.2": (released_counts, released_visible_verdict, released_few_pairs), "A1": (a1_sequences,), "B": (b_c1_intervals, reason_codes),
            "C1": (b_c1_intervals,), "D": (d_groups, d_totals)}


def main(names):
    for make in dict.fromkeys(m for name in names or BY_STUDY for m in BY_STUDY[name]):
        write(make.__name__, make())
        print(OUT / f"{make.__name__}.csv")


if __name__ == "__main__":
    main(sys.argv[1:])
