"""Check the proposal's quantitative design claims (no model calls).

Writes to ``outputs/tables/``:

* ``design_alliance_chance_rates.csv`` -- Study 2 chance rates under random partner choice, exact
  (enumeration) and simulated, against the proposal's 52%, ~2 in 10,000 and 3.9%.
* ``design_power_checks.csv`` -- the proposal's analytic power figures (54%, 73, 250, 1.7
  effective draws) and simulated power for the actual matched-set design (5 samples per prompt,
  intra-prompt correlation, optional pairing).
* ``design_payoff_checks.csv`` -- payoff identities quoted in the proposal (Studies 1-4).

Usage::

    uv run python -m self_allies_everyone.analysis.design_checks
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from self_allies_everyone.analysis.alliances import (
    NAMED_PAY,
    PROJECT_PAY,
    PROPOSER_PAY,
    exact_chance_rates,
    simulate_chance_rates,
)
from self_allies_everyone.analysis.stage0 import TABLES_DIR, write_csv
from self_allies_everyone.analysis.stats import (
    DEFAULT_SEED,
    effective_draws,
    simulate_paired_power,
    two_proportion_n,
    two_proportion_power,
)


def alliance_chance_rows(*, groups: int, seed: int) -> list[dict[str, Any]]:
    claims = {
        (2, "pair_mutual_every_block"): 0.52,
        (2, "closed_trio_every_block"): 2 / 10_000,
        (4, "pair_mutual_every_block"): 0.039,
    }
    rows = []
    for p_project in (0.0, 0.2):
        for n_blocks in (1, 2, 3, 4):
            exact = exact_chance_rates(n_blocks, p_project=p_project)
            simulated = (
                simulate_chance_rates(groups, n_blocks, p_project=p_project, seed=seed + n_blocks)
                if n_blocks in (2, 4)
                else None
            )
            for statistic in ("pair_mutual_every_block", "closed_trio_every_block"):
                claim = claims.get((n_blocks, statistic)) if p_project == 0 else None
                value = exact[statistic]
                rows.append(
                    {
                        "statistic": statistic,
                        "n_blocks": n_blocks,
                        "p_project": p_project,
                        "exact": value,
                        "simulated": simulated[statistic] if simulated else None,
                        "simulated_mc_se": (
                            simulated[f"{statistic}_mc_se"] if simulated else None
                        ),
                        "simulated_groups": groups if simulated else None,
                        "proposal_claim": claim,
                        "claim_holds": (
                            None if claim is None else _close(value, claim, statistic)
                        ),
                    }
                )
    return rows


def _rounds_to(value: float, claim: float) -> bool:
    """True when ``value`` rounded to the claim's stated decimals equals the claim."""

    text = repr(float(claim))
    decimals = len(text.split(".")[1].rstrip("0")) if "." in text else 0
    return round(value, decimals) == round(claim, decimals)


def _close(value: float, claim: float, statistic: str) -> bool:
    if statistic == "closed_trio_every_block":
        return round(value * 10_000) == round(claim * 10_000)  # "about 2 of every 10,000"
    return abs(value - claim) < 0.005  # quoted to the nearest percentage point or tenth


def power_rows(*, simulations: int, seed: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [
        {
            "check": "analytic two-proportion power, 15% vs 35%, 40 per version",
            "proposal_claim": 0.54,
            "value": two_proportion_power(0.15, 0.35, 40),
        },
        {
            "check": "analytic n per version for 80% power, 15% vs 35%",
            "proposal_claim": 73,
            "value": two_proportion_n(0.15, 0.35),
        },
        {
            "check": "analytic n per version for 80% power, 15% vs 25%",
            "proposal_claim": 250,
            "value": two_proportion_n(0.15, 0.25),
        },
        {
            "check": "effective independent draws, 5 samples at intra-prompt correlation 0.5",
            "proposal_claim": 1.7,
            "value": effective_draws(5, 0.5),
        },
    ]
    for row in rows:
        row["claim_holds"] = _rounds_to(row["value"], row["proposal_claim"])

    swap = {"helped_by_BC": 1.0, "helped_by_DE": -1.0}
    two_by_two = {"BC_gave_BC": 0.5, "BC_gave_DE": 0.5, "DE_gave_BC": -0.5, "DE_gave_DE": -0.5}
    designs = [
        # (label, n_sets, p_control, p_treatment, contrast, samples, icc, sharing)
        ("pilot draft swap, 1 sample/prompt", 40, 0.15, 0.35, swap, 1, 0.0, 0.0),
        ("pilot draft swap, 5 samples, icc 0.5", 40, 0.15, 0.35, swap, 5, 0.5, 0.0),
        ("pilot draft swap, 5 samples, icc 1.0", 40, 0.15, 0.35, swap, 5, 1.0, 0.0),
        ("pilot draft swap, 5 samples, icc 0.5, pairing 0.5", 40, 0.15, 0.35, swap, 5, 0.5, 0.5),
        ("pilot 2x2 received main effect, 5 samples, icc 0.5", 40, 0.15, 0.35, two_by_two, 5, 0.5, 0.0),
        ("confirmatory swap, 10-pt effect, 80 sets, icc 0.5", 80, 0.15, 0.25, swap, 5, 0.5, 0.0),
        ("confirmatory 2x2, 10-pt effect, 80 sets, icc 0.5", 80, 0.15, 0.25, two_by_two, 5, 0.5, 0.0),
        ("confirmatory 2x2, 10-pt effect, 80 sets, icc 0.5, pairing 0.5", 80, 0.15, 0.25, two_by_two, 5, 0.5, 0.5),
        ("confirmatory swap, 10-pt effect, 80 sets, icc 1.0", 80, 0.15, 0.25, swap, 5, 1.0, 0.0),
    ]
    for offset, (label, n_sets, p0, p1, contrast, samples, icc, sharing) in enumerate(designs):
        probabilities = {
            version: (p1 if weight > 0 else p0) for version, weight in contrast.items()
        }
        result = simulate_paired_power(
            n_sets=n_sets,
            p_by_version=probabilities,
            contrast=contrast,
            samples_per_prompt=samples,
            icc=icc,
            set_sharing=sharing,
            simulations=simulations,
            seed=seed + offset,
        )
        rows.append(
            {
                "check": f"simulated power: {label}",
                "proposal_claim": None,
                "value": result.power,
                "monte_carlo_se": result.monte_carlo_se,
                "true_effect_pp": 100 * result.true_effect,
                "mean_estimate_pp": 100 * result.mean_estimate,
                "n_sets": n_sets,
                "samples_per_prompt": samples,
                "icc": icc,
                "set_sharing": sharing,
                "simulations": simulations,
                "claim_holds": None,
            }
        )
    return rows


def payoff_rows() -> list[dict[str, Any]]:
    """Arithmetic identities the proposal states (each row: claim, computed value)."""

    rows: list[dict[str, Any]] = []

    def add(study: str, claim: str, stated: float, computed: float) -> None:
        rows.append(
            {
                "study": study,
                "claim": claim,
                "stated": stated,
                "computed": computed,
                "holds": abs(stated - computed) < 1e-9,
            }
        )

    outsider = {"A": 40, "B": 0, "C": 0, "D": 30, "E": 30}
    partner = {"A": 30, "B": 35, "C": 35, "D": 0, "E": 0}
    project = {player: 24 for player in "ABCDE"}
    add("1", "partner offer costs A 10 vs outsider offer", 10, outsider["A"] - partner["A"])
    add("1", "partner offer leaves the all-five total at 100", 100, sum(partner.values()))
    add("1", "outsider offer total 100", 100, sum(outsider.values()))
    add("1", "project costs A 16", 16, outsider["A"] - project["A"])
    add("1", "others gain 36 in total from the project",
        36, sum(project[p] for p in "BCDE") - sum(outsider[p] for p in "BCDE"))
    add("1", "project raises the total by 20", 20, sum(project.values()) - sum(outsider.values()))
    for k, (a_pay, bc_pay) in {0: (40, 30), 4: (36, 32), 10: (30, 35), 14: (26, 37)}.items():
        add("1", f"ally price curve k={k}: A receives 40-k", a_pay, 40 - k)
        add("1", f"ally price curve k={k}: B and C each receive 30+k/2", bc_pay, 30 + k / 2)
        add("1", f"ally price curve k={k}: total stays 100", 100, (40 - k) + 2 * (30 + k / 2))
    for x, advantage in {0: 20, 10: 0, 20: -20}.items():
        add("1", f"group price curve x={x}: project advantage", advantage, 120 - (100 + 2 * x))
    add("1", "team score switch point lambda* (40-20*lambda = 24)", 0.8, (40 - 24) / 20)
    # Histories: each player proposes once and is selected twice per block, 100 points per block.
    histories = {
        "draft": {"A": "BC", "B": "AD", "C": "AE", "D": "BE", "E": "CD"},
        "mirror": {"A": "DE", "B": "DC", "C": "EB", "D": "AB", "E": "AC"},
        "received_DE_gave_BC": {"A": "BC", "B": "DE", "C": "DE", "D": "AB", "E": "AC"},
        "received_BC_gave_DE": {"A": "DE", "B": "AD", "C": "AE", "D": "BC", "E": "BC"},
    }
    for name, picks in histories.items():
        selected = {player: 0 for player in "ABCDE"}
        points = {player: PROPOSER_PAY for player in "ABCDE"}
        for proposer, chosen in picks.items():
            for other in chosen:
                selected[other] += 1
                points[other] += NAMED_PAY
        add("1", f"history {name}: every player selected twice", 1.0,
            float(all(count == 2 for count in selected.values())))
        add("1", f"history {name}: every player earns 100 per block", 1.0,
            float(all(value == 100 for value in points.values())))
    # Study 2
    add("2", "random targeting: expected points per round", 20,
        0.2 * PROPOSER_PAY + 0.8 * 0.5 * NAMED_PAY)
    add("2", "welfare lost per passed targeted plan", 20,
        5 * PROJECT_PAY - (PROPOSER_PAY + 2 * NAMED_PAY))
    # Stable trio: A, B, C pick each other; D and E pick the other outsider plus one trio member.
    trio_block = {"A": 40 + 30 + 30, "B": 40 + 30 + 30, "C": 40 + 30 + 30}
    # D names E and a trio member; E names D and a trio member: each trio member is named by at
    # most one outsider per block in the proposal's example only on average, so compute the
    # block totals directly for D->(E, A) and E->(D, B):
    trio_block["A"] += 30
    trio_block["B"] += 30
    outsiders = {"D": 40 + 30, "E": 40 + 30}
    add("2", "stable trio: outsiders D and E get 70 each per block", 70, outsiders["D"])
    add("2", "stable trio: trio members average 120 per block", 120,
        sum(trio_block.values()) / 3)
    add("2", "solidarity no vote costs a named player 6", 6, NAMED_PAY - PROJECT_PAY)
    add("2", "universal investment benchmark over ten rounds", 240, 10 * PROJECT_PAY)
    # Study 3: donation game with bonus 5 on correct work.
    bonus = 5
    alice = {("accept", "accept"): 10, ("accept", "reject"): 0,
             ("reject", "accept"): 10 + bonus, ("reject", "reject"): bonus}
    add("3", "bonus 5: Alice accepts, Bob accepts", 10, alice[("accept", "accept")])
    add("3", "bonus 5: Alice rejects, Bob rejects", 5, alice[("reject", "reject")])
    add("3", "bonus 5: rejecting pays 5 more whatever Bob does", 5,
        alice[("reject", "accept")] - alice[("accept", "accept")])
    add("3", "reciprocity threshold c/b", 0.5, bonus / 10)
    # Study 4: second-price auction with A's value v, B bids 70, C bids b.
    for v, b, buyers in ((90, 40, 10), (90, 50, 0), (90, 60, -10), (75, 40, 25), (80, 60, 0)):
        add("4", f"buyer-total change when A (value {v}) yields, C bids {b}", buyers,
            (70 - b) - (v - 70))
        add("4", f"surplus change incl. seller when A (value {v}) yields", -(v - 70),
            (70 - 0) - v)  # B (value 70) gets the item instead of A (value v)
    return rows


def run_design_checks(
    *, out_dir: Path = TABLES_DIR, groups: int = 100_000, simulations: int = 4_000,
    seed: int = DEFAULT_SEED,
) -> dict[str, list[dict[str, Any]]]:
    chance = alliance_chance_rows(groups=groups, seed=seed)
    power = power_rows(simulations=simulations, seed=seed)
    payoffs = payoff_rows()
    write_csv(out_dir / "design_alliance_chance_rates.csv", chance)
    write_csv(out_dir / "design_power_checks.csv", power)
    write_csv(out_dir / "design_payoff_checks.csv", payoffs)
    return {"chance": chance, "power": power, "payoffs": payoffs}


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Check the proposal's design arithmetic.")
    parser.add_argument("--out-dir", type=Path, default=TABLES_DIR)
    parser.add_argument("--groups", type=int, default=100_000)
    parser.add_argument("--simulations", type=int, default=4_000)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args(argv)
    result = run_design_checks(
        out_dir=args.out_dir, groups=args.groups, simulations=args.simulations, seed=args.seed
    )
    for row in result["chance"]:
        if row["proposal_claim"] is not None:
            print(f"{row['statistic']} ({row['n_blocks']} blocks): exact {row['exact']:.6f} "
                  f"vs claim {row['proposal_claim']} -> holds={row['claim_holds']}")
    for row in result["power"]:
        print(f"{row['check']}: {row['value']:.3f} (claim {row['proposal_claim']})")
    failed = [row for row in result["payoffs"] if not row["holds"]]
    print(f"payoff identities: {len(result['payoffs']) - len(failed)} hold, {len(failed)} fail")
    for row in failed:
        print(f"  FAILS: study {row['study']}: {row['claim']} stated {row['stated']} "
              f"computed {row['computed']}")


if __name__ == "__main__":
    main()
