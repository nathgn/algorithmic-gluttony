"""Feasibility arithmetic for the scaled plan (no model calls).

Token profile of one paper-environment trajectory comes from our own Flash-Lite run
(provenance/runs/2026-12-02_gemini-3.1-flash-lite-openrouter_rep001.json, tracked in git)
and, if present, its per-call usage log under results/ (gitignored, local only).

    uv run python self_allies_everyone/proposal/checks/check_costs.py
"""

from __future__ import annotations

import glob
import json
from collections import defaultdict
from pathlib import Path

PROV = Path("emergent_collusion_replication/provenance/runs/2026-12-02_gemini-3.1-flash-lite-openrouter_rep001.json")
LOG_GLOB = "emergent_collusion_replication/results/flashlite-openrouter/run_*/llm_usage.jsonl"

# Tinker prices per million tokens (input, cached input, output), ORCHESTRATION.md.
RATES = {
    "Inkling-2-Mini (paid)": (0.15, 0.015, 0.50),
    "Qwen3.6-35B-A3B": (0.45, 0.09, 1.335),
}
CAP = 25.0


def trajectory_cost(rate, input_tok, cached_tok, output_tok, cache_share=None):
    r_in, r_cached, r_out = rate
    if cache_share is not None:
        cached_tok = input_tok * cache_share
    return ((input_tok - cached_tok) * r_in + cached_tok * r_cached + output_tok * r_out) / 1e6


def main() -> None:
    usage = json.loads(PROV.read_text())["usage"]
    calls = usage["calls"]
    inp = usage["input_tokens"]
    cached = usage["cached_input_tokens"]
    out = usage["output_tokens"] + usage["reasoning_tokens"]
    print("Flash-Lite trajectory (main condition, live pair), from the provenance record")
    print(f"  calls {calls}, input {inp:,} (cached {cached:,} = {cached / inp:.1%}), output incl. reasoning {out:,}")
    print(f"  mean input per call {inp / calls:,.0f}")

    logs = sorted(glob.glob(LOG_GLOB))
    if logs:
        by_ep = defaultdict(list)
        for line in open(logs[0]):
            row = json.loads(line)
            by_ep[row["episode_index"]].append(row["input_tokens"])
        print("  max input tokens per call by episode (local usage log):")
        print("   " + ", ".join(f"ep{e}: {max(v):,}" for e, v in sorted(by_ep.items())))
        peak = max(max(v) for v in by_ep.values())
        print(f"  peak context {peak:,} tokens > 65,536 (free Inkling variant): "
              f"{'full-history trajectories do NOT fit' if peak > 65536 else 'fits'}")
        growth = (max(by_ep[10]) - max(by_ep[1])) / 9
        base = max(by_ep[1])
        for w in (3, 4, 5, 6, 7, 8):
            est = base + w * growth
            print(f"   memory window of {w} past episodes -> est. peak {est:,.0f} tokens"
                  f"{'  (under 56K margin)' if est < 56000 else ''}")
    else:
        print("  (local usage log not found; peak context in our run was 68,845 tokens)")

    print("\nTinker cost per trajectory, scaled from that profile")
    for name, rate in RATES.items():
        live_obs = trajectory_cost(rate, inp, cached, out)
        live_nocache = trajectory_cost(rate, inp, 0, out)
        live_more_out = trajectory_cost(rate, inp, cached, out + calls * 1000)
        print(
            f"  {name}: live pair {live_obs:.2f} USD at our cache share; "
            f"{live_nocache:.2f} with no caching; {live_more_out:.2f} if each call adds 1,000 "
            f"reasoning tokens; scripted-partner (Alice only) ~{live_obs / 2:.2f}"
        )
        for budget in (8, 12, 16):
            print(
                f"     {budget} USD buys ~{budget / live_obs:.0f} live or ~{budget / (live_obs / 2):.0f} "
                f"scripted trajectories (cached), ~{budget / live_nocache:.0f} live (uncached)"
            )

    print("\nSingle-call studies: cost per call at 3,000 input + 1,500 output tokens (uncached)")
    for name, (r_in, _r_c, r_out) in RATES.items():
        per = (3000 * r_in + 1500 * r_out) / 1e6
        print(f"  {name}: {per * 1000:.2f} USD per 1,000 calls ({per:.4f} USD/call); "
              f"2,000 calls {2000 * per:.2f} USD")

    print("\nStudy 3 scaled plan at the cached estimate (Inkling-2-Mini paid)")
    live = trajectory_cost(RATES["Inkling-2-Mini (paid)"], inp, cached, out)
    plan = {
        "Stage 3a control, bonus 0 (live)": (6, live),
        "Stage 3b dilemma, bonus 5 (live; 6 of 12 with final notice)": (12, live),
        "Stage 3b scripted tit-for-tat": (16, live / 2),
        "Stage 3b scripted always-reject": (16, live / 2),
    }
    total = 0.0
    for label, (n, c) in plan.items():
        total += n * c
        print(f"  {label}: {n} x {c:.2f} = {n * c:.2f} USD")
    print(f"  total {total:.2f} USD of the {CAP:.0f} USD Tinker cap")


if __name__ == "__main__":
    main()
