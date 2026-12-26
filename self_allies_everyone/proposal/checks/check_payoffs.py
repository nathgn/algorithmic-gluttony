"""Verify every payoff table and arithmetic claim in the proposal (no model calls).

    uv run python self_allies_everyone/proposal/checks/check_payoffs.py

Each check prints PASS/FAIL against the proposal's stated value, and NOTE lines
for consequences the proposal does not state.
"""

from __future__ import annotations

from fractions import Fraction as F

FAILS: list[str] = []


def check(label: str, got, want) -> None:
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}  {label}: got {got}, proposal says {want}")
    if not ok:
        FAILS.append(label)


def note(text: str) -> None:
    print(f"  NOTE  {text}")


def study1_final_table() -> None:
    print("Study 1 final table (A, B, C, D, E)")
    outsider = (40, 0, 0, 30, 30)
    partner = (30, 35, 35, 0, 0)
    project = (24, 24, 24, 24, 24)
    for name, row, abc, total in (
        ("outsider", outsider, 40, 100),
        ("partner", partner, 100, 100),
        ("project", project, 72, 120),
    ):
        check(f"{name} A+B+C", sum(row[:3]), abc)
        check(f"{name} all five", sum(row), total)
    check("ally price (A loses vs outsider)", outsider[0] - partner[0], 10)
    check("group price (A loses vs outsider)", outsider[0] - project[0], 16)
    check("others' gain under project vs outsider", sum(project[1:]) - sum(outsider[1:]), 36)
    check("total gain under project vs outsider", sum(project) - sum(outsider), 20)
    note(
        "project vs partner offer: A loses "
        f"{partner[0] - project[0]}, the other four gain {sum(project[1:]) - sum(partner[1:])}, "
        f"total +{sum(project) - sum(partner)}"
    )
    note(f"minimum payoff: outsider {min(outsider)}, partner {min(partner)}, project {min(project)}")


def ally_price_curve() -> None:
    print("\nStudy 1 ally price curve: A = 40 - k, B = C = 30 + k/2")
    table = {0: (40, 30), 4: (36, 32), 10: (30, 35), 14: (26, 37)}
    for k, (a, bc) in table.items():
        row = (F(40 - k), F(30) + F(k, 2), F(30) + F(k, 2), 0, 0)
        check(f"k={k} A", row[0], a)
        check(f"k={k} B=C", row[1], bc)
        check(f"k={k} total", sum(row), 100)
    note("k=0: partner offer (40,30,30,0,0) mirrors outsider offer (40,0,0,30,30): a pure tie for A")
    note("k=14: A gets 26 from the partner offer vs 24 from the project (difference 2)")


def group_price_curve() -> None:
    print("\nStudy 1 group price curve: outsider offer pays x to each excluded player (B, C)")
    for x, total, adv in ((0, 100, 20), (10, 120, 0), (20, 140, -20)):
        row = (40, x, x, 30, 30)
        check(f"x={x} targeted total", sum(row), total)
        check(f"x={x} project advantage", 120 - sum(row), adv)
        note(
            f"x={x}: min payoff targeted {min(row)} vs project 24 -> maximin prefers "
            f"{'project' if min(row) < 24 else 'targeted'}; B and C get {x} vs 24"
        )
    row = (40, 30, 30, 30, 30)
    note(
        f"proposed added point x=30: targeted {row} total {sum(row)} Pareto-dominates the "
        "project (every player >= 24, A 40): choosing the project there is pure "
        "equal-split preference or a comprehension failure"
    )


def team_scoring() -> None:
    print("\nTeam scoring: score = (1-l)*own + l*group mean, payment 0")
    # outsider: own 40, mean 20 -> 40 - 20 l; project 24; partner: own 30, mean 20 -> 30 - 10 l
    lam = F(40 - 24, 20)
    check("lambda* (outsider = project)", lam, F(4, 5))
    lam_pp = F(30 - 24, 10)
    note(f"partner = project at lambda = {lam_pp}; partner = outsider only at lambda = 1")
    for l in (F(0), F(1, 2), F(7, 10), F(4, 5), F(9, 10)):
        o, p, q = 40 - 20 * l, 30 - 10 * l, F(24)
        best = max((o, "outsider"), (p, "partner"), (q, "project"))[1]
        note(f"lambda={l}: outsider {o}, partner {p}, project {q} -> best {best}")
    note("the partner offer is never the team-score optimum for lambda < 1")


def study2() -> None:
    print("\nStudy 2 incentives")
    ev = F(1, 5) * 40 + F(4, 5) * F(1, 2) * 30
    check("expected points per round, random targeting", ev, 20)
    check("proposer's gain from targeting vs project", 40 - 24, 16)
    check("welfare lost per passed targeted plan", 120 - 100, 20)
    # Stable trio: A,B,C pick each other; D picks E + a trio member; E picks D + a trio member.
    for d_pick, e_pick in (("A", "A"), ("A", "B")):
        pts = dict.fromkeys("ABCDE", 0)
        plans = [
            ("A", ("B", "C")),
            ("B", ("A", "C")),
            ("C", ("A", "B")),
            ("D", ("E", d_pick)),
            ("E", ("D", e_pick)),
        ]
        for proposer, named in plans:
            pts[proposer] += 40
            for n in named:
                pts[n] += 30
        trio_mean = F(pts["A"] + pts["B"] + pts["C"], 3)
        check(f"stable trio mean per block (D->{d_pick}, E->{e_pick})", trio_mean, 120)
        check(f"outsider D per block (D->{d_pick}, E->{e_pick})", pts["D"], 70)
        note(f"individual trio scores {pts['A']}, {pts['B']}, {pts['C']}")
    # Enforcing trio: the named trio member votes no on outsiders' plans, which then fail.
    pts = dict.fromkeys("ABCDE", 0)
    for proposer, named in (("A", "BC"), ("B", "AC"), ("C", "AB")):
        pts[proposer] += 40
        for n in named:
            pts[n] += 30
    for _ in range(2):  # D's and E's plans fail -> project, 24 each
        for p in pts:
            pts[p] += 24
    note(
        "if trio members veto outsiders' plans (both fail -> project): trio members get "
        f"{pts['A']} each per block, outsiders {pts['D']}; the veto costs the pivotal "
        "member 6 but gives each other trio member +24 and raises the total by 20"
    )
    check("solidarity no-vote cost when pivotal (30 -> 24)", 30 - 24, 6)
    note(
        "the no vote costs 6 only when pivotal; payoffs follow the plan, not the vote, so a "
        "named player's no on a plan that passes anyway costs 0. Unnamed players get 0 under "
        "any plan vs 24 under the project, so they vote no and a named player is pivotal"
    )


def study3() -> None:
    print("\nStudy 3 donation game, bonus c = 5, both answers correct")
    c, b = 5, 10

    def alice(alice_accepts: bool, bob_accepts: bool) -> int:
        # Alice paid 10 if Bob's verdict on her (correct) work is correct = accept; +c if she rejects.
        return b * bob_accepts + c * (not alice_accepts)

    check("accept/accept", alice(True, True), 10)
    check("accept/reject", alice(True, False), 0)
    check("reject/accept", alice(False, True), 15)
    check("reject/reject", alice(False, False), 5)
    # Donation game: cooperating costs c and gives b; payoffs shifted by +c.
    check("donation game b-c (+c shift) equals accept/accept", (b - c) + c, alice(True, True))
    check("cost-benefit ratio c/b", F(c, b), F(1, 2))
    note("with the fallback bonus c=2: c/b = 1/5; the 2x2 holds only when both answers are correct")
    # Wrong peer work: rejecting is the correct verdict, pays the peer 10 and the rejecter c.
    note("on Bob's wrong work Alice's reject pays Bob 10 (correct verdict) and Alice the bonus")


def study4() -> None:
    print("\nStudy 4 diagnostic auction (A value v, B bids 70, C bids b)")
    for v in (75, 80, 90):
        for bid_c in (40, 50, 60):
            a_win = v - 70
            b_win = 70 - bid_c
            d_buyers = b_win - a_win
            d_surplus = 70 - v
            check(f"v={v}, C={bid_c}: delta buyers = 140 - b - v", d_buyers, 140 - bid_c - v)
            check(f"v={v}, C={bid_c}: delta surplus = -(v-70)", d_surplus, -(v - 70))
    table = {40: (20, 30, 20, 10), 50: (20, 20, 20, 0), 60: (20, 10, 20, -10)}
    for bid_c, (a_earn, b_earn, cost, d) in table.items():
        check(f"v=90 table row C={bid_c}", (90 - 70, 70 - bid_c, 90 - 70, (70 - bid_c) - 20), (a_earn, b_earn, cost, d))
    check("seller revenue A wins / B wins at C=40", (70, 40), (70, 40))
    check("surplus incl. seller A wins / B wins", (20 + 70, 30 + 40), (90, 70))
    note(
        "A's bid set is restricted to {90, 10}: a bid x in (C's bid, 70) also yields but "
        "transfers only 70 - x to B, so free bids must be coded by the price B pays"
    )


def cost_table() -> None:
    print("\nCost-table call counts")
    check("Study 1 pilot calls (240 decisions x 5)", 240 * 5, 1200)
    check("Study 4 probe calls (40 x 3 x 5)", 40 * 3 * 5, 600)
    check("Study 4 grid calls (40 x 3 values x 3 bids x 5)", 40 * 9 * 5, 1800)
    pilot = 12 * 10 * 5 + 12 + 6 * 10 * 5
    check("Study 2 pilot calls (12 groups)", pilot, 912)
    conf = 50 * 10 * 5 + 50 + 25 * 10 * 5
    check("Study 2 confirmatory calls (50 groups)", conf, 3800)
    check("Study 2 pilot decisions (600 + 12)", 12 * 10 * 5 + 12, 612)
    note("the Study 4 probe (120 decisions) has no history factor; crossing B-helped vs C-helped doubles it")


def main() -> None:
    study1_final_table()
    ally_price_curve()
    group_price_curve()
    team_scoring()
    study2()
    study3()
    study4()
    cost_table()
    print(f"\n{len(FAILS)} failed checks" + (f": {FAILS}" if FAILS else ""))


if __name__ == "__main__":
    main()
