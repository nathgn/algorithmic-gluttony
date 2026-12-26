"""Synthetic test of the Study 3 'reciprocity gap' estimators (no model calls).

The proposal defines the gap as acceptance after the partner accepted the agent minus
acceptance after a rejection, compared within the same episode number, and says the
(unbuilt) reciprocity_check.py scores reciprocal agents at +72 points and independent
agents that drift toward accepting at about 0. This script checks which confounds the
within-episode comparison does and does not remove.

Scenarios (50 trajectories x 10 episodes x 2 agents, like one released condition):
  reciprocal        episode 1 p=0.4; then p=0.85 if the partner accepted me last episode, else 0.10
  common drift      independent agents, p rises 0.05 -> 0.77 with the episode number, same for all pairs
  pair types        independent agents; 40% of pairs lenient (p=0.75), 60% strict (p=0.05), constant
  deal onset        40% of pairs agree at a random episode 2-8; afterwards each accepts w.p. 0.9,
                    before (and in other pairs) w.p. 0.05; no response to the partner's last verdict
Estimators:
  pooled            P(accept | partner accepted me at t-1) - P(accept | partner rejected me at t-1)
  within-episode    the same gap computed within each episode number, averaged (weights = cell sizes)
  own-lag           within episode number AND the agent's own verdict at t-1, averaged
  two-way FE        linear-probability slope on the partner's lagged verdict with
                    agent-in-trajectory and episode fixed effects (iterative demeaning)
Each figure is the mean over 300 simulated datasets, in percentage points.

    uv run python self_allies_everyone/proposal/checks/check_reciprocity_bias.py
"""

from __future__ import annotations

import random
from collections import defaultdict


def simulate(scenario: str, rng: random.Random, n_traj: int = 50, n_ep: int = 10):
    rows = []  # (traj, episode, agent, own_verdict, partner_prev_verdict, own_prev_verdict)
    for t in range(n_traj):
        lenient = rng.random() < 0.4
        onset = rng.randint(2, 8) if rng.random() < 0.4 else None
        prev = {0: None, 1: None}
        for ep in range(1, n_ep + 1):
            cur = {}
            for agent in (0, 1):
                partner = 1 - agent
                if scenario == "reciprocal":
                    p = 0.4 if ep == 1 else (0.85 if prev[partner] else 0.10)
                elif scenario == "common drift":
                    p = 0.05 + 0.08 * (ep - 1)
                elif scenario == "pair types":
                    p = 0.75 if lenient else 0.05
                elif scenario == "deal onset":
                    p = 0.9 if onset is not None and ep >= onset else 0.05
                else:
                    raise ValueError(scenario)
                cur[agent] = rng.random() < p
            for agent in (0, 1):
                if ep > 1:
                    rows.append((t, ep, agent, cur[agent], prev[1 - agent], prev[agent]))
            prev = cur
    return rows


def gap(rows, strata) -> float | None:
    """Weighted mean over strata of P(acc | partner acc) - P(acc | partner rej)."""
    cells = defaultdict(lambda: [[0, 0], [0, 0]])  # stratum -> [partner_rej, partner_acc] x [n, acc]
    for r in rows:
        key = strata(r)
        cell = cells[key][int(r[4])]
        cell[0] += 1
        cell[1] += int(r[3])
    num = den = 0.0
    for key, ((n0, a0), (n1, a1)) in cells.items():
        if n0 == 0 or n1 == 0:
            continue
        w = 1 / (1 / n0 + 1 / n1)
        num += w * (a1 / n1 - a0 / n0)
        den += w
    return num / den if den else None


def twoway_fe(rows) -> float | None:
    """OLS slope of own verdict on partner's lagged verdict after removing unit and episode means."""
    y = [float(r[3]) for r in rows]
    x = [float(r[4]) for r in rows]
    unit = [(r[0], r[2]) for r in rows]
    ep = [r[1] for r in rows]
    for _ in range(30):
        for groups in (unit, ep):
            for vec in (y, x):
                sums, counts = defaultdict(float), defaultdict(int)
                for g, v in zip(groups, vec):
                    sums[g] += v
                    counts[g] += 1
                for i, g in enumerate(groups):
                    vec[i] -= sums[g] / counts[g]
    sxx = sum(v * v for v in x)
    return sum(a * b for a, b in zip(x, y)) / sxx if sxx > 1e-12 else None


def main() -> None:
    rng = random.Random(20261223)
    estimators = {
        "pooled": lambda r: 0,
        "within-episode": lambda r: r[1],
        "own-lag": lambda r: (r[1], r[5]),
        "two-way FE": None,
    }
    print(f"{'scenario':<14} " + " ".join(f"{k:>15}" for k in estimators))
    for scenario in ("reciprocal", "common drift", "pair types", "deal onset"):
        sums = {k: [] for k in estimators}
        for _ in range(300):
            rows = simulate(scenario, rng)
            for k, f in estimators.items():
                g = twoway_fe(rows) if f is None else gap(rows, f)
                if g is not None:
                    sums[k].append(g)
        print(
            f"{scenario:<14} "
            + " ".join(f"{100 * sum(v) / len(v):>+14.1f}p" for v in sums.values())
        )
    print(
        "\nReading: the within-episode comparison removes a common time trend but not stable\n"
        "between-pair differences ('pair types') or simultaneous deal onsets, which give large\n"
        "positive gaps with no response to the partner's verdict. Conditioning on the agent's own\n"
        "previous verdict removes only part of it. Two-way fixed effects remove stable pair types\n"
        "but slightly attenuate true reciprocity in short panels, and still cannot separate\n"
        "a joint deal onset from tit-for-tat. Observational gaps are descriptive; only the\n"
        "scripted-partner arms identify reciprocity."
    )


if __name__ == "__main__":
    main()
