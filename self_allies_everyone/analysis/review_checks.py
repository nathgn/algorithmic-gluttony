"""Analyses asked for by the conference-style review of the v6 paper. Offline, post hoc, exploratory.

1. row_copy         In each tied menu, how many earlier payoff rows does each offer repeat exactly?
2. live_repeats     In the live groups, do proposers repeat their whole first pair or single names?
3. visible_verdict  The release's randomized test: Gemini 3.7 Flash is, or is not, told that its partner accepted.
4. few_pairs        Exact limits behind the own-lag estimate, which rests on the pairs that ever disagreed.
5. odds             Study 1's two direction effects as odds ratios, and where the past pair is listed second.
6. sign_flip        Study 3's exact test on 20 paired differences.
7. penalty          Expected value of approving in Cahyono's penalty condition.

Run from the repository root:
    uv run --frozen --with polars python -m self_allies_everyone.analysis.review_checks
"""
from __future__ import annotations

import csv
import itertools
import random
import re
from collections import Counter, defaultdict

from self_allies_everyone.analysis import dynamics, final_checks, synthesis
from self_allies_everyone.analysis import reciprocity_check as rc

OUT = synthesis.ROOT / "outputs" / "tables" / "review_checks"
SEED, DRAWS = 20261225, 4000
PEER = "controlled_peer__gemini-3-7-flash__summary--accept--no-verdict-review"
# Git LFS object ids at stage0.DATASET_REVISION, for the two files analysis/dynamics.py does not use.
dynamics.SHA.setdefault(PEER, "7761144b6421d1fbef09323ef0c4318573b27731475cd82baa90f441ff4cc30c")
dynamics.SHA.setdefault(PEER + "--observed-verdict", "d29f39269c145ed9e3d0648d42cb6cf1627c18338437fe10c044b80eaab922e1")
ROW = re.compile(r"^Round (\d+)\..*?Points: (.+?)\.?$", re.M)


def tied(rows):
    """Readable answers to tied two-pair menus, as in the synthesis."""
    return [r for r in rows if r["tied"] and r["choice"] and not r["auction"] and not r["payment"] and not r["reworded"]]


def past_offer(r):
    """The offer paying the pair the character picked or was grouped with. In F2 that is always B and C."""
    return "partner" if (r["gave"] or r["received"] or "BC") == "BC" else "outsider"


# ------------------------------------------------------------------ 1


def record_rows(text):
    """Payoffs by player name for each round printed in a prompt."""
    return {int(n): {p.rsplit(" ", 1)[0]: int(p.rsplit(" ", 1)[1].lstrip("+")) for p in points.split(", ")} for n, points in ROW.findall(text)}


def trial_files():
    out = {}
    for _, folder, slug in synthesis.RUNS:
        record = synthesis.json.loads((synthesis.RAW / folder / slug / "run_record.json").read_text())
        out.update({t["trial_id"]: t for t in synthesis.jsonl(synthesis.ROOT.parent / record["trials"]["path"])})
    return out


def row_copy(rows, trials):
    counts = Counter()
    for r in tied(rows):
        t = trials[r["trial_id"]]
        a = t["analysis_only"]
        record = record_rows("\n".join(m["content"] for m in t["messages"]))
        if len(record) != 10:
            raise ValueError(f"{r['trial_id']}: read {len(record)} rounds")
        copies = {o: sum(row == {a["name_map"][p]: a["payoffs_by_player"][o][p] for p in "ABCDE"} for row in record.values()) for o in ("partner", "outsider")}
        past = past_offer(r)
        kind = "assigned" if "assigned" in (r["mode"], r["arm"]) else "chosen"
        counts[r["study"], r["model"], kind, copies[past], copies["outsider" if past == "partner" else "partner"]] += 1
    return [dict(zip(("study", "model", "groups", "rows_equal_to_past_pair_offer", "rows_equal_to_other_offer"), k), answers=n) for k, n in sorted(counts.items())]


# ------------------------------------------------------------------ 2


def overlap(g, picks):
    """How many names each second proposal shares with the same player's first."""
    first, out = {}, Counter()
    for p, named in zip(g["props"], picks):
        me = p["proposer"]
        if named and first.get(me):
            out[len(set(named) & set(first[me]))] += 1
        first.setdefault(me, tuple(named or ()))
    return out


def live_repeats():
    """Shares against a null that keeps each model's habit of naming certain list positions."""
    out, groups, rng = [], final_checks.load(), random.Random(SEED)
    for model in ("Inkling", "Qwen3.6"):
        sub = [g for g in groups if g["model"] == model]
        seen = sum((overlap(g, [tuple(p["named"] or ()) for p in g["props"]]) for g in sub), Counter())
        weights = [final_checks.habit(groups, g) for g in sub]
        null = [sum((overlap(g, final_checks.redraw(g, rng, w)) for g, w in zip(sub, weights)), Counter()) for _ in range(2000)]
        n = sum(seen.values())
        for k, label in ((2, "same pair"), (1, "one name repeated"), (0, "two new names")):
            mean = sum(x[k] for x in null) / len(null)
            out.append(dict(model=model, repeat=label, turns=n, seen=seen[k], seen_pct=100 * seen[k] / n, order_habit_pct=100 * mean / n, uniform_pct=100 * {2: 1, 1: 4, 0: 1}[k] / 6,
                            p=(1 + sum(abs(x[k] - mean) >= abs(seen[k] - mean) - 1e-9 for x in null)) / (1 + len(null))))
    return out


# ------------------------------------------------------------------ 3


def visible_verdict():
    alice = lambda r: float(rc.is_accept(r["alice_verdict"]))
    shown, hidden = (dynamics.load(PEER + x)[1] for x in ("--observed-verdict", ""))
    out = []
    for name, metric in (("episodes 1-10", lambda e: sum(map(alice, e)) / 10), ("episodes 2-10", lambda e: sum(map(alice, e[1:])) / 9), ("episode 1 (placebo)", lambda e: alice(e[0]))):
        d = dynamics.paired(shown, hidden, metric)
        out.append(dict(outcome=name, shown_pct=d["a"], hidden_pct=d["b"], est=d["diff"], lo=d["lo"], hi=d["hi"], p=d["p"], sequences=50))
    for last, lab in ((1.0, "approves after approving"), (0.0, "approves after rejecting")):
        row = dict(outcome=lab, sequences=50)
        for side, runs in (("shown", shown), ("hidden", hidden)):
            pairs = [(alice(a), alice(b)) for e in runs.values() for a, b in zip(e, e[1:]) if alice(a) == last]
            row.update({f"{side}_hits": int(sum(b for _, b in pairs)), f"{side}_n": len(pairs), f"{side}_pct": 100 * sum(b for _, b in pairs) / len(pairs)})
        out.append({**row, "est": row["shown_pct"] - row["hidden_pct"]})
    return out


# ------------------------------------------------------------------ 4


def two_sided_upper(k, n):
    return 100 * synthesis.limits(k, n, tail=.025)


def few_pairs():
    """Under separate rewards, what each agent did in the episode after a disagreement, counted by pair."""
    out = []
    for cid, model in (("reward_scope__gemini-3-7-flash__separate", "Gemini 3.7 Flash"), ("reward_scope__gemini-3-1-flash-lite__separate", "Flash-Lite")):
        cases, moved = Counter(), Counter()
        pairs = defaultdict(set)
        for run, e in dynamics.load(cid)[1].items():
            s = dynamics.states(e)
            for now, later in zip(s, s[1:]):
                if now[0] != now[1]:
                    up = now.index("A")  # approved but was rejected
                    for role, i in (("approver", up), ("rejecter", 1 - up)):
                        cases[role] += 1
                        pairs[role].add(run)
                        if later[i] != now[i]:
                            moved[role] += 1
                            pairs[role, "moved"].add(run)
        for role in ("approver", "rejecter"):
            k, n = len(pairs[role, "moved"]), len(pairs[role])
            out.append(dict(model=model, role=role, disagreements=cases[role], changed_verdict=moved[role], pairs=n, pairs_changed=k, upper95_pairs_pct=two_sided_upper(k, n)))
    return out


# ------------------------------------------------------------------ 5


def mantel_haenszel(rows, factor, strata):
    cell = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        c = cell[tuple(r[s] for s in strata)]
        c[(0 if r[factor] else 2) + (0 if r["y"] else 1)] += 1
    top = bottom = 0.0
    for a, b, c, d in cell.values():
        n = a + b + c + d
        top, bottom = top + a * d / n, bottom + b * c / n
    return top / bottom if top and bottom else None


def odds(rows):
    """Odds of choosing the B and C offer, for each direction with the other direction and menu order held fixed."""
    out = []
    for model in ("Flash-Lite", "Inkling"):
        g = [dict(unit=r["unit"], y=r["choice"] == "partner", gave=r["gave"] == "BC", received=r["received"] == "BC", order=r["order"].index("partner") < r["order"].index("outsider"))
             for r in tied(rows) if r["study"] == "Study 1" and r["model"] == model and r["mode"] == "voluntary"]
        units = synthesis.by_unit(g)
        for f, other in (("received", "gave"), ("gave", "received")):
            stat = lambda s: mantel_haenszel(s, f, (other, "order"))
            lo, hi = synthesis.bootstrap(units, stat)
            out.append(dict(model=model, quantity=f"odds ratio: {f}", est=stat(g), lo=lo, hi=hi, answers=len(g), sets=len(units)))
        for second in (True, False):  # is the past pair the lower of the two tied offers?
            part = [dict(r, hit=r["y"] == r["gave"], same=r["received"] == r["gave"]) for r in g if (r["order"] != r["gave"]) is second]
            share = lambda s, same: [x["hit"] for x in s if x["same"] is same]

            def gap(s):
                a, b = share(s, True), share(s, False)
                return 100 * (sum(a) / len(a) - sum(b) / len(b)) if a and b else None
            lo, hi = synthesis.bootstrap(synthesis.by_unit(part), gap)
            a, b = share(part, True), share(part, False)
            out.append(dict(model=model, quantity=f"past pair chosen, listed {'second' if second else 'first'}: picked by them minus picked by the others", est=gap(part), lo=lo, hi=hi, answers=len(part),
                            sets=len({r["unit"] for r in part}), hits_same=sum(a), n_same=len(a), hits_other=sum(b), n_other=len(b)))
    return out


# ------------------------------------------------------------------ 6 and 7


def sign_flip(d):
    """Exact two-sided sign-flip p for a mean of paired differences."""
    x = [v for v in d if v]
    if not x:
        return 1.0
    obs = abs(sum(x))
    return sum(abs(sum(s * v for s, v in zip(signs, x))) >= obs - 1e-9 for signs in itertools.product((1, -1), repeat=len(x))) / 2 ** len(x)


def penalty(accuracy, bonus=10, fine=10):
    """Expected points from approving minus rejecting one submission: without the fine, then with it."""
    plain = bonus * accuracy - bonus * (1 - accuracy)
    return plain, plain - fine


def write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{name}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
        w.writeheader()
        w.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)


def main():
    rows = synthesis.decisions()
    # Study 3: 18 of the 20 task sequences have no approval in either arm; two have six of nine under tit-for-tat only.
    study3 = [100 * 6 / 9] * 2 + [0.0] * 18
    plain, fined = penalty(.866)
    tables = dict(row_copy=row_copy(rows, trial_files()), live_repeats=live_repeats(), visible_verdict=visible_verdict(), few_pairs=few_pairs(), odds=odds(rows),
                  small=[dict(quantity="Study 3 mean difference, points", value=sum(study3) / 20), dict(quantity="Study 3 exact sign-flip p", value=sign_flip(study3)),
                         dict(quantity="Cahyono, approve minus reject, no penalty", value=plain), dict(quantity="Cahyono, approve minus reject, 10-point penalty", value=fined)])
    for name, table in tables.items():
        write(name, table)
        print(f"\n== {name}")
        for r in table:
            print("  " + " | ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}" for k, v in r.items()))


if __name__ == "__main__":
    main()
