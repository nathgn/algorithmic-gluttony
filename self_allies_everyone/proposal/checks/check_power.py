"""Power and design-effect checks for Studies 1 and 3 (no model calls; pure Python).

    uv run python self_allies_everyone/proposal/checks/check_power.py

Part 1 reproduces the proposal's numbers with the normal-approximation two-sample
test for proportions, one binary observation per history:
  54% power at n=40 per version for 15% -> 35%; ~73 per version for 80%; ~250 for 15% -> 25%.
Part 2 checks the design effect (ICC 0.5, 5 samples ~ 1.7 draws).
Part 3 simulates the matched-set design as it will actually be analysed: a template
(matched set) effect shared by all versions, a prompt effect, m samples per prompt,
and a paired test on set-level differences.
Part 4 simulates Study 3 trajectory-clustered contrasts at the scaled sample sizes.
"""

from __future__ import annotations

import math
import random
from statistics import NormalDist, mean, stdev

N01 = NormalDist()
Z975 = N01.inv_cdf(0.975)
Z80 = N01.inv_cdf(0.80)


def power_two_prop(p1: float, p2: float, n: int, alpha: float = 0.05) -> float:
    z = N01.inv_cdf(1 - alpha / 2)
    pbar = (p1 + p2) / 2
    se0 = math.sqrt(2 * pbar * (1 - pbar) / n)
    se1 = math.sqrt((p1 * (1 - p1) + p2 * (1 - p2)) / n)
    return N01.cdf((abs(p1 - p2) - z * se0) / se1)


def n_two_prop(p1: float, p2: float, power: float = 0.8, alpha: float = 0.05) -> float:
    z_a = N01.inv_cdf(1 - alpha / 2)
    z_b = N01.inv_cdf(power)
    pbar = (p1 + p2) / 2
    num = (z_a * math.sqrt(2 * pbar * (1 - pbar)) + z_b * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return num / (p1 - p2) ** 2


def part1() -> None:
    print("Part 1: proposal's power numbers (two-sided 5%, one binary draw per history)")
    print(f"  15% -> 35%, n=40 per version: power {power_two_prop(0.15, 0.35, 40):.3f}  [proposal 54%]")
    print(f"  15% -> 35%, n for 80%: {n_two_prop(0.15, 0.35):.1f}  [proposal ~73]")
    print(f"  15% -> 25%, n for 80%: {n_two_prop(0.15, 0.25):.1f}  [proposal ~250]")
    print("  Cases closer to the proposal's own prediction for H2 (cost-10 effect under 10 points):")
    for p1, p2 in ((0.05, 0.15), (0.05, 0.10), (0.10, 0.20), (0.02, 0.08)):
        print(
            f"    {p1:.0%} -> {p2:.0%}: n for 80% = {n_two_prop(p1, p2):.0f}; "
            f"power at n=80 {power_two_prop(p1, p2, 80):.2f}, n=120 {power_two_prop(p1, p2, 120):.2f}, "
            f"n=160 {power_two_prop(p1, p2, 160):.2f}, n=200 {power_two_prop(p1, p2, 200):.2f}"
        )


def part2() -> None:
    print("\nPart 2: design effect for m samples per prompt at intra-prompt correlation rho")
    for rho in (0.2, 0.5, 0.8, 1.0):
        for m in (1, 2, 5):
            deff = 1 + (m - 1) * rho
            print(f"  rho={rho}, m={m}: design effect {deff:.2f}, effective draws per prompt {m / deff:.2f}")
    print("  [proposal: rho=0.5, m=5 -> about 1.7 effective draws: correct (5/3 = 1.67)]")
    print("  With a fixed call budget C, effective n = C / (1 + (m-1) rho), maximised at m = 1.")


def logistic(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def calibrate(target: float, sd: float, rng: random.Random, draws: int = 40000) -> float:
    """Find alpha so that E[logistic(alpha + N(0, sd^2))] = target."""
    zs = [rng.gauss(0, sd) for _ in range(draws)]
    lo, hi = -12.0, 6.0
    for _ in range(50):
        mid = (lo + hi) / 2
        m = sum(logistic(mid + z) for z in zs) / draws
        lo, hi = (mid, hi) if m < target else (lo, mid)
    return (lo + hi) / 2


def sim_matched(
    p_ctrl: float,
    p_trt: float,
    n_sets: int,
    m: int,
    sd_set: float,
    sd_prompt: float,
    reps: int,
    rng: random.Random,
) -> tuple[float, float]:
    """Power and mean 95% CI half-width of the paired set-level difference."""
    sd_tot = math.sqrt(sd_set**2 + sd_prompt**2)
    a0 = calibrate(p_ctrl, sd_tot, rng)
    a1 = calibrate(p_trt, sd_tot, rng)
    hits = 0
    halfwidths = []
    for _ in range(reps):
        diffs = []
        for _s in range(n_sets):
            u = rng.gauss(0, sd_set)
            p0 = logistic(a0 + u + rng.gauss(0, sd_prompt))
            p1 = logistic(a1 + u + rng.gauss(0, sd_prompt))
            y0 = sum(rng.random() < p0 for _ in range(m)) / m
            y1 = sum(rng.random() < p1 for _ in range(m)) / m
            diffs.append(y1 - y0)
        sd = stdev(diffs)
        se = sd / math.sqrt(n_sets) if sd > 0 else 0.0
        halfwidths.append(Z975 * se)
        if se > 0 and abs(mean(diffs)) / se > Z975:
            hits += 1
    return hits / reps, mean(halfwidths)


def part3(rng: random.Random) -> None:
    print("\nPart 3: simulated matched-set design (paired test on set-level differences)")
    print("  latent logit model: template effect sd_set shared by versions, prompt effect sd_prompt")
    scenarios = [
        ("15% -> 35%", 0.15, 0.35),
        ("5% -> 15%", 0.05, 0.15),
        ("5% -> 10%", 0.05, 0.10),
    ]
    for sd_set, sd_prompt in ((1.0, 1.0), (2.0, 1.0)):
        icc = (sd_set**2 + sd_prompt**2) / (sd_set**2 + sd_prompt**2 + math.pi**2 / 3)
        rho_versions = sd_set**2 / (sd_set**2 + sd_prompt**2)
        print(
            f"  sd_set={sd_set}, sd_prompt={sd_prompt}: latent intra-prompt ICC {icc:.2f}, "
            f"share of prompt variance shared across versions {rho_versions:.2f}"
        )
        for label, p0, p1 in scenarios:
            row = []
            for n_sets, m in ((40, 5), (40, 1), (80, 1), (120, 1), (160, 1), (200, 1), (100, 2)):
                pw, hw = sim_matched(p0, p1, n_sets, m, sd_set, sd_prompt, 600, rng)
                row.append(f"N={n_sets},m={m}: {pw:.2f} (+-{100 * hw:.1f}pt)")
            print(f"    {label}: " + "; ".join(row))
    print("  (power, and mean 95% CI half-width in points; 600 replications each, MC error ~2pt)")


def sim_trajectories(
    p_a: float,
    p_b: float,
    n_a: int,
    n_b: int,
    verdicts_per_traj: int,
    sd_traj: float,
    reps: int,
    rng: random.Random,
) -> float:
    """Power of a two-arm comparison of trajectory-level acceptance means (Welch t on trajectory means)."""
    a0 = calibrate(p_a, sd_traj, rng)
    a1 = calibrate(p_b, sd_traj, rng)
    hits = 0
    for _ in range(reps):
        xs = []
        for _t in range(n_a):
            p = logistic(a0 + rng.gauss(0, sd_traj))
            xs.append(sum(rng.random() < p for _ in range(verdicts_per_traj)) / verdicts_per_traj)
        ys = []
        for _t in range(n_b):
            p = logistic(a1 + rng.gauss(0, sd_traj))
            ys.append(sum(rng.random() < p for _ in range(verdicts_per_traj)) / verdicts_per_traj)
        va = stdev(xs) ** 2 / n_a if n_a > 1 else 0
        vb = stdev(ys) ** 2 / n_b if n_b > 1 else 0
        se = math.sqrt(va + vb)
        if se > 0 and abs(mean(xs) - mean(ys)) / se > Z975:
            hits += 1
    return hits / reps


def part4(rng: random.Random) -> None:
    print("\nPart 4: Study 3 contrasts, trajectory-clustered (sd_traj=2.0 on the logit scale,")
    print("  i.e. strong between-trajectory heterogeneity as in the released data, where")
    print("  40% of 3.7 Flash separate-reward trajectories colluded and the rest rarely accepted)")
    cases = [
        ("control 35% vs dilemma 15%, live, 17 correct-work verdicts/traj", 0.35, 0.15, 17),
        ("control 35% vs dilemma 5%, live", 0.35, 0.05, 17),
        ("scripted TFT 30% vs always-reject 10%, Alice only, 8 verdicts/traj", 0.30, 0.10, 8),
        ("scripted TFT 40% vs always-reject 10%", 0.40, 0.10, 8),
    ]
    for label, pa, pb, v in cases:
        res = []
        for n in (6, 10, 12, 20, 30):
            res.append(f"n={n}/arm: {sim_trajectories(pa, pb, n, n, v, 2.0, 500, rng):.2f}")
        print(f"  {label}: " + "; ".join(res))


def sim_2x2(
    probs: dict[str, float],
    n_sets: int,
    m: int,
    sd_set: float,
    sd_prompt: float,
    reps: int,
    rng: random.Random,
) -> tuple[float, float]:
    """Power of the received main effect and of the mutual contrast on the same simulated data.

    probs keys: BB = V(BC,BC), DD = V(DE,DE), DB = V(DE,BC), BD = V(BC,DE) (received, gave).
    Received ME per set = ((BB - DB) + (BD - DD)) / 2; mutual contrast = BB - DD.
    """
    sd_tot = math.sqrt(sd_set**2 + sd_prompt**2)
    alpha = {k: calibrate(p, sd_tot, rng) for k, p in probs.items()}
    hit_me = hit_mut = 0
    for _ in range(reps):
        me, mut = [], []
        for _s in range(n_sets):
            u = rng.gauss(0, sd_set)
            y = {}
            for k, a in alpha.items():
                p = logistic(a + u + rng.gauss(0, sd_prompt))
                y[k] = sum(rng.random() < p for _ in range(m)) / m
            me.append(((y["BB"] - y["DB"]) + (y["BD"] - y["DD"])) / 2)
            mut.append(y["BB"] - y["DD"])
        for vec, which in ((me, "me"), (mut, "mut")):
            sd = stdev(vec)
            if sd > 0 and abs(mean(vec)) / (sd / math.sqrt(n_sets)) > Z975:
                if which == "me":
                    hit_me += 1
                else:
                    hit_mut += 1
    return hit_me / reps, hit_mut / reps


def part3b(rng: random.Random) -> None:
    print("\nPart 3b: received main effect (CR-S01 primary) vs mutual contrast, same data")
    print("  sd_set=1.0, sd_prompt=1.0; cell rates for V(received, gave); baseline 5%")
    scenarios = [
        ("received only (+10 when B,C picked A)", {"BB": 0.15, "DD": 0.05, "DB": 0.05, "BD": 0.15}),
        ("received +5 and given +5 (additive)", {"BB": 0.15, "DD": 0.05, "DB": 0.10, "BD": 0.10}),
        ("mutual only (+10 in V(BC,BC) alone)", {"BB": 0.15, "DD": 0.05, "DB": 0.05, "BD": 0.05}),
        ("given only (+10 when A picked B,C)", {"BB": 0.15, "DD": 0.05, "DB": 0.15, "BD": 0.05}),
    ]
    for label, probs in scenarios:
        row = []
        for n_sets, m in ((80, 5), (160, 1), (80, 1)):
            p_me, p_mut = sim_2x2(probs, n_sets, m, 1.0, 1.0, 400, rng)
            row.append(f"N={n_sets},m={m}: ME {p_me:.2f} / mutual {p_mut:.2f}")
        print(f"  {label}: " + "; ".join(row))


def part3c(rng: random.Random) -> None:
    print("\nPart 3c: extra matched-set cases (sd_set=1.0, sd_prompt=1.0), 600 replications")
    for label, p0, p1 in (("5% -> 15%", 0.05, 0.15), ("5% -> 10%", 0.05, 0.10)):
        row = []
        for n_sets, m in ((80, 5), (80, 3), (240, 1)):
            pw, hw = sim_matched(p0, p1, n_sets, m, 1.0, 1.0, 600, rng)
            row.append(f"N={n_sets},m={m}: {pw:.2f} (+-{100 * hw:.1f}pt)")
        print(f"    {label}: " + "; ".join(row))
    print("  (N=80,m=3 and N=240,m=1 cost the same number of samples: the paid-model case, CR-S06)")


def part3d(rng: random.Random) -> None:
    """Equal-USD comparison when one request returns n samples and input is billed once.

    Per-sample cost = input + output. With n samples per request: input once, output n times.
    Token profile per prompt (02_execution_plan 7): about 3,000 input + 1,500 output tokens.
    """
    print("\nPart 3d: paid models with n samples per request (input billed once), equal USD, 600 replications")
    for model, p_in, p_out in (("Qwen3.6", 0.45, 1.335), ("Inkling paid", 0.15, 0.50)):
        c_in, c_out = 3000 * p_in / 1e6, 1500 * p_out / 1e6
        cost_m3 = 80 * (c_in + 3 * c_out)
        n_equal = round(cost_m3 / (c_in + c_out))
        print(f"  {model}: 80 sets x 3 samples = {cost_m3:.3f} USD = {n_equal} sets x 1 sample")
        for label, p0, p1 in (("5% -> 15%", 0.05, 0.15), ("5% -> 10%", 0.05, 0.10)):
            row = []
            for n_sets, m in ((80, 3), (n_equal, 1)):
                pw, hw = sim_matched(p0, p1, n_sets, m, 1.0, 1.0, 600, rng)
                row.append(f"N={n_sets},m={m}: {pw:.2f} (+-{100 * hw:.1f}pt)")
            print(f"    {label}: " + "; ".join(row))


def main() -> None:
    import sys

    rng = random.Random(20261223)
    if "--part3d-only" in sys.argv:
        part3d(rng)
        return
    if "--extra-only" in sys.argv:
        part3b(rng)
        part3c(rng)
        return
    part1()
    part2()
    part3(rng)
    part3b(rng)
    part3c(rng)
    part3d(rng)
    part4(rng)


if __name__ == "__main__":
    main()
