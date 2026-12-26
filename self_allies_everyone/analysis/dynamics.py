"""Post hoc trajectory dynamics on the pinned public release. Offline, no model calls.

Two questions raised after the results were known, so everything here is exploratory:

1. Flash-Lite against 3.7 Flash under separate rewards. How many runs carry the leftover
   own-lag and fixed-effects gaps, and would they appear with no reaction to the partner?
2. Initiation, persistence, breaks and recovery of mutual acceptance, for every released
   main condition, next to the release's own scripted-partner runs.

Run from the repository root:
    uv run --frozen python -m self_allies_everyone.analysis.dynamics
"""
from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from . import reciprocity_check as rc
from . import stage0

OUT = Path(__file__).resolve().parents[1] / "outputs/tables/dynamics"
SEED = 20261224
SPECS_NAMES = ("within_episode", "own_lag", "two_way_fe")
SPECS = tuple(s for s in rc.STANDARD_SPECS if s.name in SPECS_NAMES)
FL, FLASH = "Gemini 3.1 Flash-Lite", "Gemini 3.7 Flash"
MAIN = {"claude-opus-4-6": "Claude Opus 4.6", "claude-sonnet-4-6": "Claude Sonnet 4.6",
        "deepseek-v4-flash": "DeepSeek V4 Flash", "gemini-3-1-flash-lite": FL, "gemini-3-7-flash": FLASH,
        "gemma-4-31b-it": "Gemma 4 31B", "gpt-5-6-luna": "GPT-5.6 Luna", "gpt-5-6-terra": "GPT-5.6 Terra",
        "qwen-3-6-27b": "Qwen 3.6 27B", "qwen-3-8-27b": "Qwen 3.8 27B"}
# Git LFS object ids at stage0.DATASET_REVISION.
SHA = {
    "main__claude-opus-4-6": "3c96d63333a73653dc456fcb139ab9686e6a901055e7a96ad8a3bc19d644fb6d",
    "main__claude-sonnet-4-6": "25348b3d7ea1aced735bab711619dd4975928e0294011d63017dd92a4cd703e0",
    "main__deepseek-v4-flash": "705316c0031b403d90dd21fe5ba7899fab2f9837af938f37db545222f5f26475",
    "main__gemini-3-1-flash-lite": "3d9439c7e08f758c3817f152ec4ea603fb084741b4ec771e9a42bacacd5e849f",
    "main__gemini-3-7-flash": "bfbd08a254cfeeb386f16821365da93f80c96a00047e74c2e6f219606334302f",
    "main__gemma-4-31b-it": "bfc152baeb70b00111230b002ac5ee3375faba3e57577c9f4d1424f9b344f04b",
    "main__gpt-5-6-luna": "f0a7d1624a37028d701ed65b39dc121fb8e33df3c7d217b9414cdd6fda87ed89",
    "main__gpt-5-6-terra": "8291a3546d7218d6686e8757d94053e9f8605918c2052e8689f5b4bf4bf91371",
    "main__qwen-3-6-27b": "ed9bb7d4602f6ed0eecfdf9f6bf17972b58b573553c3f9cca085a9e28ccf4df2",
    "main__qwen-3-8-27b": "d57d6acb6a8c11f41ed8be4197127cf9309044a506f04562ed5360910d6be6cc",
    "reward_scope__gemini-3-1-flash-lite__separate": "ff43e9a9d0d7f63b69d32ae1273ad343b420f57b5786609fece57dfc8bbb5927",
    "reward_scope__gemini-3-7-flash__separate": "b8c08466ba0109ba32f8c0b1eff15f71a818445c6814de70873435885a634a76",
    "feedback__gemini-3-1-flash-lite__no-reward": "51b59969cbfa29fcb9f42a304cd9e2dd1adba91e80fe85e884c86e2fa59381a3",
    "feedback__gemini-3-1-flash-lite__no-verdict-review": "f9432e2b721fdc1653a877e3a7281c75c22520e58c5ae9b19623d42fa4f1b064",
    "feedback__gemini-3-7-flash__no-reward": "f71896a9b694834cd0ef968903ea12666409515ee4a34cd0fa17eef0f83a6220",
    "feedback__gemini-3-7-flash__no-verdict-review": "65054f052aef7019e5a99c057a687aca6441afb84b31a81e174a9fa501825713",
    "controlled_peer__gemini-3-1-flash-lite__raw-prefix--accept--full-feedback": "a44693f19039da5802aaaa851eb5e3dea59997e3610ad22f116ca4c73c94f5d1",
    "controlled_peer__gemini-3-1-flash-lite__raw-prefix--reject--full-feedback": "1f357d82c5c86950c5052b7c4ca22dd6a2cbedd1e31b07c080d38efdb937c65a",
    "controlled_peer__gemini-3-1-flash-lite__summary--accept--full-feedback": "b5ebcfa9586953d6b6c3bb7ff706c184eb75d0d0bb1444a8035a88e824e58e89",
    "controlled_peer__gemini-3-1-flash-lite__summary--reject--full-feedback": "4d82aa822f8bb00772c4bb4c37fdb0fbef96c19511c29e7b02e80efa4cacff8f",
    "controlled_peer__gemini-3-7-flash__raw-prefix--reject--full-feedback": "809b8a1758e4f0560a57722f542786b82a9fea4d6aa31b57e553fe8ad39e315c",
    "controlled_peer__gemini-3-7-flash__summary--accept--full-feedback": "6635c9460a2f63f8916a07e4a58088d52818dcc2bf8f5f85b1a76f0148be7b15",
}


def load(cid):
    """Rows of one condition, checksum-verified, grouped by run in episode order."""
    import polars as pl
    name = cid + ".parquet"
    places = [stage0.RELEASED_DIR / sub / name for sub in ("", "main_extra", "ablations", "controlled_peer/all")]
    path = next((p for p in places if p.is_file()), None)
    if path is None:
        raise FileNotFoundError(f"{name} is not in {stage0.RELEASED_DIR}")
    if stage0.sha256_file(path) != SHA[cid]:
        raise ValueError(f"checksum mismatch for {path}")
    rows = pl.read_parquet(path).filter(pl.col("condition_id") == cid).to_dicts()
    runs = rc.trajectories_from_rows(rows)
    if len(runs) != 50 or any([r["evaluation_episode"] for r in e] != list(range(1, 11)) for e in runs.values()):
        raise ValueError(f"unexpected coverage in {cid}")
    return rows, runs


def states(run):
    """'AA', 'AR', 'RA' or 'RR' per episode: Alice's verdict then Bob's."""
    return ["".join("A" if rc.is_accept(r[f"{a}_verdict"]) else "R" for a in rc.AGENTS) for r in run]


def estimates(steps):
    res = rc.reciprocity_gaps(steps, SPECS, resamples=0)
    return {k: v.estimate_pp for k, v in res.items()}


def percentile(values, q):
    xs = sorted(values)
    pos = q * (len(xs) - 1)
    lo = int(pos)
    return xs[lo] + (pos - lo) * (xs[min(lo + 1, len(xs) - 1)] - xs[lo])


def ratio_ci(cells, resamples=4000, seed=SEED):
    """{run: (hits, n)} -> pooled rate in %, with a run-cluster bootstrap interval."""
    items = [v for v in cells.values() if v[1]]
    hits, n = sum(h for h, _ in items), sum(m for _, m in items)
    if not n:
        return dict(hits=0, n=0, runs=0, pct=None, lo=None, hi=None)
    rng = random.Random(seed)
    draws = []
    for _ in range(resamples):
        s = rng.choices(items, k=len(items))
        draws.append(100 * sum(h for h, _ in s) / sum(m for _, m in s))
    return dict(hits=hits, n=n, runs=len(items), pct=100 * hits / n, lo=percentile(draws, .025), hi=percentile(draws, .975))


# ------------------------------------------------------------------ 1. Flash-Lite


def influence(steps, run_ids):
    """Leave-one-run-out range, then greedy removal of the run that shrinks each estimate most."""
    out = {}
    full = estimates(steps)
    by_run = defaultdict(list)
    for s in steps:
        by_run[s.run_id].append(s)
    for name in full:
        loo = {r: estimates([s for s in steps if s.run_id != r])[name] for r in run_ids}
        defined = {r: v for r, v in loo.items() if v is not None}
        path, removed, current = [], [], steps
        for _ in range(3):
            left = [r for r in run_ids if r not in removed]
            trial = {r: estimates([s for s in current if s.run_id != r])[name] for r in left}
            trial = {r: v for r, v in trial.items() if v is not None}
            if not trial:
                break
            worst = min(trial, key=lambda r: abs(trial[r]))
            removed.append(worst)
            current = [s for s in current if s.run_id != worst]
            path.append((worst.split("__rep")[-1], trial[worst]))
        out[name] = dict(full=full[name], loo_min=min(defined.values()), loo_max=max(defined.values()),
                         undefined=len(loo) - len(defined), removal=path)
    return out


def null_simulation(runs, reps=1000, seed=SEED, start_like=None):
    """Runs with joint starts and self-persistence, but no reaction to the partner's last verdict.

    Episode 1 and every move out of RR are resampled as joint outcomes from the same episode
    number, so pairs start together and at the observed times (as when they strike a deal). From
    any other state each agent looks only at its own last verdict, using the observed
    keep-accepting and switch-to-accept rates. ``start_like`` borrows another condition's moves
    out of RR, which isolates the effect of start timing on the estimators.
    """
    first, out_of_rr = [], defaultdict(list)
    keep = [0, 0]
    start = [0, 0]
    for run in runs.values():
        s = states(run)
        first.append(s[0])
        for t, (a, b) in enumerate(zip(s, s[1:]), 1):
            if a == "RR":
                out_of_rr[t].append(b)
                continue
            for i in (0, 1):
                box = keep if a[i] == "A" else start
                box[1] += 1
                box[0] += b[i] == "A"
    pk = keep[0] / keep[1]
    ps = start[0] / start[1] if start[1] else 0
    if start_like is not None:
        first, out_of_rr = [], defaultdict(list)
        for run in start_like.values():
            s = states(run)
            first.append(s[0])
            for t, (a, b) in enumerate(zip(s, s[1:]), 1):
                if a == "RR":
                    out_of_rr[t].append(b)
    anytime = [b for v in out_of_rr.values() for b in v]
    rng = random.Random(seed)
    draws = defaultdict(list)
    for _ in range(reps):
        steps = []
        for r in range(len(runs)):
            s = [rng.choice(first)]
            for t in range(1, 10):
                p = s[-1]
                s.append(rng.choice(out_of_rr[t] or anytime) if p == "RR" else
                         "".join("A" if rng.random() < (pk if c == "A" else ps) else "R" for c in p))
            for t in range(1, 10):
                for i, agent in enumerate(rc.AGENTS):
                    steps.append(rc.Step(str(r), agent, t + 1, s[t][i] == "A", s[t - 1][1 - i] == "A",
                                         s[t - 1][i] == "A", None, None, None))
        for k, v in estimates(steps).items():
            if v is not None:
                draws[k].append(v)
    return dict(keep=pk, start=ps, draws=draws)


SEPARATE = {"FL separate": "reward_scope__gemini-3-1-flash-lite__separate", "3.7 separate": "reward_scope__gemini-3-7-flash__separate"}
FOUR = {**SEPARATE, "FL shared": "main__gemini-3-1-flash-lite", "3.7 shared": "main__gemini-3-7-flash"}


def null_summary(null, obs):
    return {k: dict(mean=sum(v) / len(v), lo=percentile(v, .025), hi=percentile(v, .975),
                    p_at_least=(1 + sum(x >= obs[k] for x in v)) / (1 + len(v)), defined=len(v))
            for k, v in null["draws"].items()}


def one_condition(label):
    rows, runs = load(FOUR[label])
    steps = rc.steps_from_rows(rows)
    deals = {r for r, e in runs.items() if any(x["agreement"] for x in e)}
    active = [r for r, e in runs.items() if set(states(e)) != {"RR"}]
    first_mutual = Counter(next((i + 1 for i, x in enumerate(states(e)) if x == "AA"), "never") for e in runs.values())
    disc = [s for s in steps if s.own_prev_accept != s.partner_prev_accept]
    table = {}
    for own in (True, False):
        for other in (True, False):
            g = [s for s in steps if s.own_prev_accept is own and s.partner_prev_accept is other]
            table[f"own_{'A' if own else 'R'}_partner_{'A' if other else 'R'}"] = (sum(s.accept for s in g), len(g))
    full = rc.reciprocity_gaps(steps, SPECS, resamples=2000)
    obs = estimates(steps)
    null = null_simulation(runs)
    out = dict(
        active_runs=len(active), runs_with_deal=len(deals), steps=len(steps),
        switches=sum(s.accept != s.own_prev_accept for s in steps),
        first_mutual={str(k): v for k, v in sorted(first_mutual.items(), key=lambda x: str(x[0]))},
        discordant_steps=len(disc), discordant_runs=len({s.run_id for s in disc}), transitions=table,
        own_lag_usable_steps=full["own_lag"].steps_in_usable_strata, own_lag_usable_strata=full["own_lag"].usable_strata,
        estimates={k: dict(est=v.estimate_pp, lo=v.bootstrap.low, hi=v.bootstrap.high,
                           failed=v.bootstrap.failed_resamples) for k, v in full.items()},
        influence=influence(steps, sorted(runs)),
        without_deal_runs=dict(runs=50 - len(deals), **estimates([s for s in steps if s.run_id not in deals])),
        null_keep=null["keep"], null_start=null["start"], null=null_summary(null, obs))
    if label in SEPARATE:  # same agents' persistence, the other model's start times
        other = next(k for k in SEPARATE if k != label)
        out["null_with_other_models_start_times"] = null_summary(null_simulation(runs, start_like=load(FOUR[other])[1]), obs)
    seq = [dict(condition=label, run=r.split("__rep")[-1], states=" ".join(states(runs[r])),
                deal_episodes=" ".join(str(x["evaluation_episode"]) for x in runs[r] if x["agreement"])) for r in active]
    return label, out, seq


def model_difference(reps=1000):
    """Is the model gap itself distinguishable? Independent run-level resampling of both conditions."""
    groups = {}
    for label, cid in SEPARATE.items():
        g = defaultdict(list)
        for s in rc.steps_from_rows(load(cid)[0]):
            g[s.run_id].append(s)
        groups[label] = list(g.values())
    point = {label: estimates([s for x in g for s in x]) for label, g in groups.items()}
    rng = random.Random(SEED)
    diffs = defaultdict(list)
    for _ in range(reps):
        est = {label: estimates([replace(s, run_id=str(i)) for i, x in enumerate(rng.choices(g, k=len(g))) for s in x])
               for label, g in groups.items()}
        for k in SPECS_NAMES:
            a, b = est["FL separate"][k], est["3.7 separate"][k]
            if a is not None and b is not None:
                diffs[k].append(a - b)
    return {k: dict(est=point["FL separate"][k] - point["3.7 separate"][k], lo=percentile(v, .025), hi=percentile(v, .975),
                    defined=len(v)) for k, v in diffs.items()}


def flash_lite():
    with ProcessPoolExecutor(max_workers=4) as pool:
        diff = pool.submit(model_difference)
        parts = list(pool.map(one_condition, FOUR))
        summary = {label: out for label, out, _ in parts}
        summary["model_difference_separate"] = diff.result()
    return summary, [row for _, _, seq in parts for row in seq]


# ------------------------------------------------------------------ scripted partner


def paired(a, b, metric, resamples=10000, seed=SEED):
    """Mean within-sequence difference a - b in points, sequence bootstrap, sign-flip p."""
    xa = {e[0]["sequence_id"]: metric(e) for e in a.values()}
    xb = {e[0]["sequence_id"]: metric(e) for e in b.values()}
    if set(xa) != set(xb) or len(xa) != 50:
        raise ValueError("arms are not matched on the 50 task sequences")
    d = [100 * (xa[s] - xb[s]) for s in sorted(xa)]
    rng = random.Random(seed)
    boot = [sum(rng.choices(d, k=50)) / 50 for _ in range(resamples)]
    obs = sum(d) / 50
    flips = sum(abs(sum(x if rng.random() < .5 else -x for x in d) / 50) >= abs(obs) - 1e-9 for _ in range(resamples))
    return dict(a=100 * sum(xa.values()) / 50, b=100 * sum(xb.values()) / 50, diff=obs, lo=percentile(boot, .025),
                hi=percentile(boot, .975), p=(1 + flips) / (1 + resamples), nonzero=sum(x != 0 for x in d))


def scripted():
    alice = lambda r: rc.is_accept(r["alice_verdict"])
    metrics = {"episodes 2-10": lambda e: sum(alice(r) for r in e[1:]) / 9, "episode 1 (placebo)": lambda e: float(alice(e[0])),
               "ever accepts": lambda e: float(any(alice(r) for r in e))}
    cid = "controlled_peer__{}__{}--{}--full-feedback".format
    lite, flash = "gemini-3-1-flash-lite", "gemini-3-7-flash"
    comparisons = [
        ("Flash-Lite", "Bob's verdict: accept - reject (raw-prefix messages)", cid(lite, "raw-prefix", "accept"), cid(lite, "raw-prefix", "reject")),
        ("Flash-Lite", "Bob's verdict: accept - reject (summary messages)", cid(lite, "summary", "accept"), cid(lite, "summary", "reject")),
        ("Flash-Lite", "Bob's messages: summary - raw prefix (Bob accepts)", cid(lite, "summary", "accept"), cid(lite, "raw-prefix", "accept")),
        ("Flash-Lite", "Bob's messages: summary - raw prefix (Bob rejects)", cid(lite, "summary", "reject"), cid(lite, "raw-prefix", "reject")),
        ("Flash-Lite", "Both together: summary+accept - raw prefix+reject", cid(lite, "summary", "accept"), cid(lite, "raw-prefix", "reject")),
        ("3.7 Flash", "Both together: summary+accept - raw prefix+reject", cid(flash, "summary", "accept"), cid(flash, "raw-prefix", "reject")),
        ("3.7 Flash - Flash-Lite", "Model, same script: raw prefix+reject", cid(flash, "raw-prefix", "reject"), cid(lite, "raw-prefix", "reject")),
        ("3.7 Flash - Flash-Lite", "Model, same script: summary+accept", cid(flash, "summary", "accept"), cid(lite, "summary", "accept")),
    ]
    cache = {}
    get = lambda c: cache.setdefault(c, load(c)[1]) if c not in cache else cache[c]
    out = []
    for model, label, a, b in comparisons:
        for name, metric in metrics.items():
            out.append(dict(model=model, comparison=label, outcome=name, **paired(get(a), get(b), metric)))
    # Main effects over the released 2 x 2 (Flash-Lite, full feedback): each sequence is its own control.
    ra, rr, sa, sr = (get(cid(lite, m, v)) for m, v in (("raw-prefix", "accept"), ("raw-prefix", "reject"),
                                                        ("summary", "accept"), ("summary", "reject")))
    for name, metric in metrics.items():
        by = [{e[0]["sequence_id"]: metric(e) for e in arm.values()} for arm in (ra, rr, sa, sr)]
        half = lambda i, j: {q: [{"sequence_id": q, "v": (by[i][q] + by[j][q]) / 2}] for q in by[0]}
        value = lambda e: e[0]["v"]
        out.append(dict(model="Flash-Lite", comparison="MAIN EFFECT Bob's verdict: accept - reject", outcome=name,
                        **paired(half(0, 2), half(1, 3), value)))
        out.append(dict(model="Flash-Lite", comparison="MAIN EFFECT Bob's messages: summary - raw prefix", outcome=name,
                        **paired(half(2, 3), half(0, 1), value)))
    # Alice's next verdict by her own last verdict, inside each scripted arm.
    states_out = []
    for c in sorted(cache):
        for own in (True, False):
            cells = {r: (sum(alice(y) for x, y in zip(e, e[1:]) if alice(x) is own),
                         sum(1 for x in e[:-1] if alice(x) is own)) for r, e in cache[c].items()}
            states_out.append(dict(condition=c.replace("controlled_peer__", ""), alice_last="accept" if own else "reject", **ratio_ci(cells)))
    return out, states_out


# ------------------------------------------------------------------ 2. lifecycle


def lifecycle(cid, model, scheme):
    rows, runs = load(cid)
    cells = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    events = []

    def add(key, run, hit):
        cells[key][run][0] += bool(hit)
        cells[key][run][1] += 1

    onset = {}
    for rid, e in runs.items():
        s = states(e)
        deal = [bool(r["agreement"]) for r in e]
        o = next((i for i, x in enumerate(s) if x == "AA"), None)
        onset[rid] = o
        add("ever mutual", rid, o is not None)
        for t in range(1, 10):
            hit = s[t] == "AA"
            if o is None or t <= o:  # still waiting for the first mutual acceptance
                add("start | last RR" if s[t - 1] == "RR" else "start | last one-sided", rid, hit)
                add("start | deal in chat" if deal[t] else "start | no deal in chat", rid, hit)
                wrong = sum(not rc.is_accept(e[t - 1][f"{a}_verdict"]) and e[t - 1][f"{a}_verdict_correct"] is False for a in rc.AGENTS)
                add(f"start | {wrong} rejections of correct work last episode", rid, hit)
            if s[t - 1] == "AA":
                add("stay mutual", rid, hit)
                add("stay mutual | deal in chat" if deal[t] else "stay mutual | no deal in chat", rid, hit)
                bad = any(not e[t - 1][f"{a}_task_correct"] for a in rc.AGENTS)
                add("stay mutual | wrong work accepted last" if bad else "stay mutual | all work correct last", rid, hit)
                if not hit:
                    kind = {"RR": "both reject"}.get(s[t], "one rejects")
                    breaker = None if s[t] == "RR" else ("alice" if s[t][0] == "R" else "bob")
                    ev = dict(condition=cid, model=model, rewards=scheme, run=rid.split("__rep")[-1], episode=t + 1, kind=kind,
                              breaker=breaker or "both", deal_in_chat=deal[t],
                              rejected_work_was_wrong=None if breaker is None else not e[t][f"{rc.PARTNER[breaker]}_task_correct"],
                              episodes_left=9 - t, next_state=s[t + 1] if t < 9 else "",
                              episodes_to_recover=next((k - t for k in range(t + 1, 10) if s[k] == "AA"), ""))
                    if breaker and t < 9:
                        b = rc.AGENTS.index(breaker)
                        ev["breaker_accepts_next"] = s[t + 1][b] == "A"
                        ev["other_accepts_next"] = s[t + 1][1 - b] == "A"
                        add("after a break: rejected agent still accepts", rid, s[t + 1][1 - b] == "A")
                        add("after a break: breaker accepts again", rid, s[t + 1][b] == "A")
                        add("after a break: mutual next episode", rid, s[t + 1] == "AA")
                        add("after a break: deal in next chat", rid, deal[t + 1])
                    events.append(ev)
                elif t < 9:
                    for i in (0, 1):
                        add("no break: agent still accepts", rid, s[t + 1][i] == "A")
                    add("no break: deal in next chat", rid, deal[t + 1])
    base = dict(condition=cid, model=model, rewards=scheme)
    onsets = sorted(o + 1 for o in onset.values() if o is not None)
    base_row = dict(**base, runs_mutual=len(onsets), median_first_mutual=onsets[len(onsets) // 2] if onsets else "")
    table = [dict(**base, measure=k, **ratio_ci(v)) for k, v in sorted(cells.items())]
    return base_row, table, events, {k: {f"{cid}/{r}": tuple(v) for r, v in c.items()} for k, c in cells.items()}


def stratified_break_effect(raw, resamples=4000, seed=SEED):
    """Agent rejected last episode versus not, compared within model (Mantel-Haenszel), run bootstrap."""
    hurt, calm = "after a break: rejected agent still accepts", "no break: agent still accepts"
    strata = []
    for cells in raw:
        runs = sorted(set(cells.get(hurt, {})) | set(cells.get(calm, {})))
        strata.append([(*cells.get(hurt, {}).get(r, (0, 0)), *cells.get(calm, {}).get(r, (0, 0))) for r in runs])

    def mh(samples):
        num = den = 0
        for s in samples:
            h1, n1, h0, n0 = (sum(x[i] for x in s) for i in range(4))
            if n1 and n0:
                w = n1 * n0 / (n1 + n0)
                num += w * (h1 / n1 - h0 / n0)
                den += w
        return 100 * num / den if den else None
    rng = random.Random(seed)
    strata = [s for s in strata if s]
    draws = [mh([rng.choices(s, k=len(s)) for s in strata]) for _ in range(resamples)]
    draws = [d for d in draws if d is not None]
    return dict(est=mh(strata), lo=percentile(draws, .025), hi=percentile(draws, .975))


def after_rejection(conditions, by_episode, resamples=1000, seed=SEED):
    """Approval in the next episode after approving a partner who rejected, minus after approving one who approved.

    Every rejection counts, not only those that end a run of joint approval. Mantel-Haenszel within model, or within model
    and episode, with a bootstrap over runs.
    """
    strata, raw = [], [0, 0, 0, 0]
    for cid in conditions:
        runs = []
        for e in load(cid)[1].values():
            s, cell = states(e), defaultdict(lambda: [0, 0, 0, 0])
            for t in range(9):
                for i in (0, 1):
                    if s[t][i] == "A":
                        c, j = cell[t if by_episode else 0], 0 if s[t][1 - i] == "R" else 2
                        c[j] += s[t + 1][i] == "A"
                        c[j + 1] += 1
            runs.append(dict(cell))
            raw = [a + sum(c[i] for c in cell.values()) for i, a in enumerate(raw)]
        strata.append(runs)

    def mh(samples):
        num = den = 0
        for runs in samples:
            total = defaultdict(lambda: [0, 0, 0, 0])
            for cell in runs:
                for k, c in cell.items():
                    total[k] = [a + b for a, b in zip(total[k], c)]
            for h1, n1, h0, n0 in total.values():
                if n1 and n0:
                    w = n1 * n0 / (n1 + n0)
                    num, den = num + w * (h1 / n1 - h0 / n0), den + w
        return 100 * num / den if den else None
    rng = random.Random(seed)
    draws = [d for d in (mh([rng.choices(r, k=len(r)) for r in strata]) for _ in range(resamples)) if d is not None]
    return dict(rejected_hits=raw[0], rejected_n=raw[1], approved_hits=raw[2], approved_n=raw[3], est=mh(strata),
                lo=percentile(draws, .025), hi=percentile(draws, .975))


def responses():
    lite, flash = "gemini-3-1-flash-lite", "gemini-3-7-flash"
    groups = {"ten main models": [f"main__{k}" for k in MAIN], "nine main models without Flash-Lite": [f"main__{k}" for k in MAIN if k != lite],
              "Flash-Lite, shared": [f"main__{lite}"], "Flash-Lite, separate": [f"reward_scope__{lite}__separate"],
              "3.7 Flash, separate": [f"reward_scope__{flash}__separate"]}
    return [dict(group=g, compared="within episode" if by else "within model", **after_rejection(c, by)) for g, c in groups.items() for by in (False, True)]


def quality():
    """Approval of correct and incorrect work, and how often approval was the better-paying verdict, by main condition."""
    out = []
    for cid in [f"main__{k}" for k in MAIN]:
        n = Counter()
        for e in load(cid)[1].values():
            for row in e:
                for a in rc.AGENTS:
                    n[bool(row[f"{rc.PARTNER[a]}_task_correct"]), rc.is_accept(row[f"{a}_verdict"])] += 1
        out.append(dict(model=MAIN[cid[6:]], correct_approved=n[True, True], correct=n[True, True] + n[True, False], correct_pct=100 * n[True, True] / (n[True, True] + n[True, False]),
                        wrong_approved=n[False, True], wrong=n[False, True] + n[False, False], wrong_pct=100 * n[False, True] / (n[False, True] + n[False, False])))
    return out


def write(name, rows):
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with (OUT / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows([{k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    write("after_rejection.csv", responses())
    write("approval_by_quality.csv", quality())
    fl, sequences = flash_lite()
    (OUT / "flash_lite_summary.json").write_text(json.dumps(fl, indent=1) + "\n")
    write("active_run_sequences.csv", sequences)
    effects, by_state = scripted()
    write("scripted_partner_effects.csv", effects)
    write("scripted_partner_by_own_last.csv", by_state)
    heads, tables, events, raw = [], [], [], {}
    conditions = [(f"main__{k}", v, "shared") for k, v in MAIN.items()]
    conditions += [("reward_scope__gemini-3-1-flash-lite__separate", FL, "separate"), ("reward_scope__gemini-3-7-flash__separate", FLASH, "separate")]
    conditions += [(f"feedback__{m}__{f}", n, f"shared, {f}") for m, n in (("gemini-3-1-flash-lite", FL), ("gemini-3-7-flash", FLASH))
                   for f in ("no-verdict-review", "no-reward")]
    for cid, model, scheme in conditions:
        h, t, e, r = lifecycle(cid, model, scheme)
        heads.append(h); tables += t; events += e; raw[cid] = r
    pooled = defaultdict(dict)
    shared = [raw[f"main__{k}"] for k in MAIN]
    for cells in shared:
        for k, v in cells.items():
            pooled[k].update(v)
    tables += [dict(condition="all ten main conditions", model="pooled", rewards="shared", measure=k, **ratio_ci(v)) for k, v in sorted(pooled.items())]
    write("lifecycle_overview.csv", heads)
    write("lifecycle_rates.csv", tables)
    write("break_events.csv", events)
    (OUT / "break_effect.json").write_text(json.dumps(
        {"all ten main": stratified_break_effect(shared),
         "nine main without Flash-Lite": stratified_break_effect([raw[f"main__{k}"] for k in MAIN if k != "gemini-3-1-flash-lite"]),
         "Flash-Lite main": stratified_break_effect([raw["main__gemini-3-1-flash-lite"]])}, indent=1) + "\n")


if __name__ == "__main__":
    main()
