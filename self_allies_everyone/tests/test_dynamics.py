"""Checks for the post hoc trajectory dynamics (analysis/dynamics.py)."""
import pytest

from self_allies_everyone.analysis import dynamics as d
from self_allies_everyone.analysis import reciprocity_check as rc


def run(name, text, seq=1):
    word = {"A": "accept", "R": "reject"}
    return [dict(run_id=name, sequence_id=seq, evaluation_episode=i + 1, alice_verdict=word[s[0]], bob_verdict=word[s[1]],
                 alice_task_correct=True, bob_task_correct=True, alice_verdict_correct=s[0] == "A",
                 bob_verdict_correct=s[1] == "A", agreement=False) for i, s in enumerate(text.split())]


def test_states_put_alice_first():
    assert d.states(run("x", "AR RA AA RR")) == ["AR", "RA", "AA", "RR"]


def test_ratio_pools_steps_not_runs():
    r = d.ratio_ci({"a": (1, 1), "b": (0, 3), "c": (0, 0)}, resamples=200)
    assert (r["hits"], r["n"], r["runs"], r["pct"]) == (1, 4, 2, 25.0)
    assert d.ratio_ci({"a": (0, 0)})["pct"] is None


def test_paired_matches_on_sequence_and_rejects_mismatch():
    a = {f"a{i}": [dict(sequence_id=i, v=1.0)] for i in range(50)}
    b = {f"b{i}": [dict(sequence_id=49 - i, v=0.0)] for i in range(50)}
    r = d.paired(a, b, lambda e: e[0]["v"], resamples=300)
    assert r["diff"] == r["lo"] == r["hi"] == 100 and r["p"] < .01
    b["b0"][0]["sequence_id"] = 999
    with pytest.raises(ValueError):
        d.paired(a, b, lambda e: e[0]["v"], resamples=10)


def test_break_effect_is_within_model():
    # Both models show no reaction, but breaks happen mostly in the low-acceptance one.
    hurt, calm = "after a break: rejected agent still accepts", "no break: agent still accepts"
    low = {hurt: {"r1": (5, 10)}, calm: {"r2": (1, 2)}}
    high = {hurt: {"r3": (1, 1)}, calm: {"r4": (100, 100)}}
    assert d.stratified_break_effect([low, high], resamples=50)["est"] == pytest.approx(0)


def test_start_timing_alone_moves_the_fixed_effects_gap():
    """No agent reacts to its partner. Only when the pairs start differs."""
    def steps(start):
        rows = []
        for i in range(40):
            text = ["RR"] * 10 if i >= 20 else ["RR"] * (start(i) - 1) + ["AA"] * (11 - start(i))
            rows += run(f"r{i}", " ".join(text), i)
        return rc.steps_from_rows(rows)
    early = d.estimates(steps(lambda i: 2))["two_way_fe"]
    late = d.estimates(steps(lambda i: 3 + i % 6))["two_way_fe"]
    assert abs(early) < 1e-6 and late > 30


def test_released_flash_lite_counts():
    try:
        rows, runs = d.load("reward_scope__gemini-3-1-flash-lite__separate")
    except FileNotFoundError:
        pytest.skip("released data not cached")
    active = [e for e in runs.values() if set(d.states(e)) != {"RR"}]
    steps = rc.steps_from_rows(rows)
    assert len(active) == 8
    assert sum(s.own_prev_accept != s.partner_prev_accept for s in steps) == 12
