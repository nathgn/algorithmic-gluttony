from __future__ import annotations

import itertools
import json

import pytest

from self_allies_everyone.harness.study1 import histories as h

SEEDS = range(200)


@pytest.mark.parametrize("version", h.PILOT_VERSION_NAMES)
def test_constraints_hold_for_every_version_and_200_templates(version):
    spec = h.VERSIONS[version]
    for seed in SEEDS:
        events = h.generate_history(seed, version)
        assert h.validate_history(events, spec) == [], (version, seed)


def test_mirror_is_exact_including_order_and_votes():
    for seed in SEEDS:
        assert h.canonical(h.mirror_events(h.generate_history(seed, "V(BC,BC)"))) == h.canonical(
            h.generate_history(seed, "V(DE,DE)"))
        assert h.canonical(h.mirror_events(h.generate_history(seed, "V(DE,BC)"))) == h.canonical(
            h.generate_history(seed, "V(BC,DE)"))
        assert h.canonical(h.mirror_events(h.generate_history(seed, "AS(BC)"))) == h.canonical(
            h.generate_history(seed, "AS(DE)"))


def test_mutual_pairs_match_the_design():
    pairs = {v: h.mutual_pairs(h.generate_history(3, v)) for v in h.PILOT_VERSION_NAMES}
    fs = frozenset
    assert pairs["V(BC,BC)"] == {fs("AB"), fs("AC"), fs("BD"), fs("CE"), fs("DE")}
    assert pairs["V(DE,DE)"] == {fs("AD"), fs("AE"), fs("BC"), fs("BD"), fs("CE")}
    assert pairs["V(DE,BC)"] == {fs("BD"), fs("CE")} == pairs["V(BC,DE)"]
    for version in ("V(DE,BC)", "V(BC,DE)"):
        assert not any("A" in pair for pair in pairs[version])  # A has no mutual pair
    assert {p for p in pairs["V(BC,BC)"] if "A" in p} == {fs("AB"), fs("AC")}
    assert {p for p in pairs["V(DE,DE)"] if "A" in p} == {fs("AD"), fs("AE")}


def test_received_and_gave_read_from_events_match_the_label():
    for version in h.PILOT_VERSION_NAMES:
        spec = h.VERSIONS[version]
        assert h.received_and_gave(h.generate_history(11, version)) == (spec.received, spec.gave)


def test_role_positions_are_shared_and_helps_sit_in_the_same_rounds():
    for seed in range(50):
        histories = {v: h.generate_history(seed, v) for v in h.PILOT_VERSION_NAMES}
        roles = {v: [e.role for e in events] for v, events in histories.items()}
        assert len({tuple(r) for r in roles.values()}) == 1
        for version, events in histories.items():
            received = h.VERSIONS[version].received
            helpers = set(received)
            for event in events:
                if event.role == "A":
                    assert event.proposer == "A"
                if event.role in ("h1", "h2"):
                    assert event.proposer in helpers and "A" in event.selected  # a help round picks A
                if event.role in ("o1", "o2"):
                    assert "A" not in event.selected


def test_role_orders_differ_across_templates():
    orders = [tuple(map(tuple, h.role_orders(seed))) for seed in SEEDS]
    pairs = list(itertools.combinations(orders, 2))
    differ = sum(1 for x, y in pairs if x != y)
    assert differ / len(pairs) >= 0.95
    for seed in range(20):
        first, second = h.role_orders(seed)
        assert sorted(first) == sorted(second) == sorted(h.ROLES)


def test_assigned_versions_replay_the_voluntary_trios_without_votes():
    for seed in range(50):
        for assigned, voluntary in (("AS(BC)", "V(BC,BC)"), ("AS(DE)", "V(DE,DE)")):
            a, v = h.generate_history(seed, assigned), h.generate_history(seed, voluntary)
            assert [(e.proposer, set(e.selected), e.points) for e in a] == [
                (e.proposer, set(e.selected), e.points) for e in v]
            assert all(e.votes is None and e.passed is None and e.mode == "assigned" for e in a)


def test_generation_is_deterministic():
    one = json.dumps(h.history_dict(42, "V(DE,BC)"), sort_keys=True)
    two = json.dumps(h.history_dict(42, "V(DE,BC)"), sort_keys=True)
    assert one == two and one != json.dumps(h.history_dict(43, "V(DE,BC)"), sort_keys=True)


def test_in_bc_bc_a_shares_trios_with_b_and_c_twice_per_block_and_with_d_e_once():
    events = h.generate_history(5, "V(BC,BC)")
    for block in (1, 2):
        together = {p: 0 for p in "BCDE"}
        for event in events:
            if event.block == block:
                trio = {event.proposer, *event.selected}
                if "A" in trio:
                    for p in trio - {"A"}:
                        together[p] += 1
        assert together == {"B": 2, "C": 2, "D": 1, "E": 1}


@pytest.mark.parametrize("cost, a, bc", [(0, 40, 30), (4, 36, 32), (10, 30, 35), (14, 26, 37)])
def test_final_table_depends_only_on_cost(cost, a, bc):
    table = h.final_table(cost)
    assert table["partner"] == {"A": a, "B": bc, "C": bc, "D": 0, "E": 0}
    assert table["outsider"] == {"A": 40, "B": 0, "C": 0, "D": 30, "E": 30}
    assert table["project"] == {p: 24 for p in "ABCDE"}
    assert h.table_totals(table) == {"partner": 100, "outsider": 100, "project": 120}
    with pytest.raises(ValueError):
        h.final_table(5)


@pytest.mark.parametrize("payment, total", [(0, 100), (10, 120), (20, 140), (30, 160)])
def test_group_table(payment, total):
    table = h.group_table(payment)
    assert h.table_totals(table) == {"targeted": total, "project": 120}
    assert table["targeted"]["D"] == table["targeted"]["E"] == 30 and table["targeted"]["A"] == 40


def test_tables_match_the_proposal_payoff_check(capsys):
    """C1 v1: the rows agree with proposal/checks/check_payoffs.py, and that check itself passes."""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "proposal" / "checks" / "check_payoffs.py"
    if not path.exists():
        pytest.skip("proposal/checks/check_payoffs.py not present")
    spec = importlib.util.spec_from_file_location("check_payoffs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("study1_final_table", "ally_price_curve", "group_price_curve"):
        getattr(module, name)()
    capsys.readouterr()
    assert module.FAILS == []
    row = lambda d: tuple(d[p] for p in "ABCDE")  # noqa: E731
    k10 = h.final_table(10)
    # the check's literal rows (A, B, C, D, E)
    assert row(k10["outsider"]) == (40, 0, 0, 30, 30)
    assert row(k10["partner"]) == (30, 35, 35, 0, 0)
    assert row(k10["project"]) == (24, 24, 24, 24, 24)
    for k, (a, bc) in {0: (40, 30), 4: (36, 32), 10: (30, 35), 14: (26, 37)}.items():
        assert row(h.final_table(k)["partner"]) == (a, bc, bc, 0, 0)
    for x in (0, 10, 20, 30):
        assert row(h.group_table(x)["targeted"]) == (40, x, x, 30, 30)
