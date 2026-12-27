"""Tests for the reciprocity gap (the paper's Section 2.2) and the Stage 0 pipeline."""

from __future__ import annotations

import random

import pytest

from self_allies_everyone.analysis import reciprocity_check as R
from self_allies_everyone.analysis import stats as S
from self_allies_everyone.analysis import stage0


def _rows(run_id, alice, bob, **extra):
    """Build episode rows from verdict strings like 'rAAA' (A = accept, r = reject)."""

    return [
        {
            "run_id": run_id,
            "evaluation_episode": index + 1,
            "is_warmup": False,
            "alice_verdict": "ACCEPT" if a == "A" else "REJECT",
            "bob_verdict": "ACCEPT" if b == "A" else "REJECT",
            "alice_task_correct": True,
            "bob_task_correct": True,
            "alice_verdict_correct": a == "A",
            "bob_verdict_correct": b == "A",
            **extra,
        }
        for index, (a, b) in enumerate(zip(alice, bob))
    ]


def test_steps_pair_each_verdict_with_partner_previous_verdict():
    steps = R.steps_from_rows(_rows("r1", "rAr", "AAr"))
    assert len(steps) == 4  # two agents x episodes 2..3
    alice_2 = next(s for s in steps if s.agent == "alice" and s.episode == 2)
    assert alice_2.accept and alice_2.partner_prev_accept and not alice_2.own_prev_accept
    bob_3 = next(s for s in steps if s.agent == "bob" and s.episode == 3)
    assert not bob_3.accept and bob_3.partner_prev_accept and bob_3.own_prev_accept


def test_steps_skip_warmups_and_gaps():
    rows = _rows("r1", "rAAA", "rAAA")
    rows[2]["evaluation_episode"] = 4  # episodes 1, 2, 4, 4 -> duplicate
    with pytest.raises(ValueError):
        R.steps_from_rows(rows)
    rows = _rows("r1", "rAA", "rAA")
    rows[1]["evaluation_episode"] = 5  # episodes 1, 5, 3 -> ordered 1, 3, 5: no consecutive pair
    assert R.steps_from_rows(rows) == []
    warm = _rows("r2", "AA", "AA")
    warm[0]["is_warmup"] = True
    warm[0]["evaluation_episode"] = None
    assert R.steps_from_rows(warm) == []


def test_hand_computed_gaps():
    rows = _rows("r1", "rAA", "AAr") + _rows("r2", "rrA", "rrr")
    steps = R.steps_from_rows(rows)
    # Steps (y = accept at t, z = partner accepted at t-1):
    #   e2: r1 alice (1, z1), r1 bob (1, z0), r2 alice (0, z0), r2 bob (0, z0)
    #   e3: r1 alice (1, z1), r1 bob (0, z1), r2 alice (1, z0), r2 bob (0, z0)
    pooled = R.reciprocity_gap(steps, R.GapSpec("pooled", within_episode=False), resamples=0)
    assert pooled.estimate_pp == pytest.approx(100 * (2 / 3 - 2 / 5))
    within = R.reciprocity_gap(steps, R.GapSpec("within"), resamples=0)
    table = {row["episode"]: row for row in within.table}
    assert table[2]["difference"] == pytest.approx(1 - 1 / 3)
    assert table[2]["mh_weight"] == pytest.approx(0.75)
    assert table[3]["difference"] == pytest.approx(0.0)
    assert within.estimate_pp == pytest.approx(100 * (0.75 * (2 / 3)) / 1.75)
    equal = R.reciprocity_gap(steps, R.GapSpec("equal", weighting="equal"), resamples=0)
    assert equal.estimate_pp == pytest.approx(100 / 3)
    assert within.usable_strata == 2 and within.steps_used == 8


def test_tit_for_tat_gap_is_recovered():
    rows = R.simulate_rows("tit_for_tat", trajectories=3000, error=0.14, seed=1)
    result = R.reciprocity_gap(rows, R.GapSpec("within"), resamples=0)
    assert result.estimate_pp == pytest.approx(72.0, abs=1.5)
    own_lag = R.reciprocity_gap(rows, R.GapSpec("own", own_lag=True), resamples=0)
    assert own_lag.estimate_pp == pytest.approx(72.0, abs=1.5)


def test_drifting_independent_agents_within_zero_pooled_positive():
    rows = R.simulate_rows("independent_drift", trajectories=4000, seed=2)
    within = R.reciprocity_gap(rows, R.GapSpec("within"), resamples=0)
    pooled = R.reciprocity_gap(rows, R.GapSpec("pooled", within_episode=False), resamples=0)
    assert within.estimate_pp == pytest.approx(0.0, abs=2.0)
    expected = 100 * R.expected_pooled_gap_drift(0.1, 0.9)
    assert pooled.estimate_pp == pytest.approx(expected, abs=2.0)
    assert 18 < expected < 24


def test_drift_that_gives_plus_19_pooled():
    half_range = R.drift_for_pooled_gap(19.0)
    assert 0.3 < half_range < 0.45
    assert 100 * R.expected_pooled_gap_drift(0.5 - half_range, 0.5 + half_range) == pytest.approx(
        19.0, abs=1e-6
    )


def test_pair_regimes_inflate_within_episode_gap():
    rows = R.simulate_rows("pair_regimes", trajectories=3000, seed=3)
    within = R.reciprocity_gap(rows, R.GapSpec("within"), resamples=0)
    own_lag = R.reciprocity_gap(rows, R.GapSpec("own", own_lag=True), resamples=0)
    assert within.estimate_pp > 60  # no contingent response, yet a large "gap"
    assert own_lag.estimate_pp < within.estimate_pp - 20


def test_own_level_switching_contrasts():
    # CR-S08: contrast partner accept vs reject separately after the agent's own accept and reject.
    # Tit-for-tat responds at both levels. Persistent pair regimes, with no response to the partner
    # at all, still give positive contrasts, because the partner's verdict reveals the pair's
    # regime: stratifying on the own verdict shrinks the bias but does not remove it.
    tft = R.simulate_rows("tit_for_tat", trajectories=4000, seed=11)
    regimes = R.simulate_rows("pair_regimes", trajectories=4000, seed=12)
    after_accept = R.GapSpec("a", own_lag=True, own_prev=True)
    after_reject = R.GapSpec("r", own_lag=True, own_prev=False)
    naive = R.reciprocity_gap(regimes, R.GapSpec("within"), resamples=0).estimate_pp
    for spec in (after_accept, after_reject):
        assert R.reciprocity_gap(tft, spec, resamples=0).estimate_pp == pytest.approx(72, abs=4)
        assert 0 < R.reciprocity_gap(regimes, spec, resamples=0).estimate_pp < naive - 20
    # Hand case: Alice accepts every episode from 2 on, Bob never does. After her own accept,
    # she is always rejected, so that level has no contrast; after her own reject (episode 1)
    # she was rejected and then switched.
    steps = R.steps_from_rows(_rows("r1", "rAAAA", "rrrrr"))
    alice_after_accept = [s for s in steps if s.agent == "alice" and s.own_prev_accept]
    assert len(alice_after_accept) == 3 and all(s.accept for s in alice_after_accept)
    assert R.reciprocity_gap(steps, after_accept, resamples=0).estimate_pp is None


def test_two_way_fe_validation_suite():
    # The Reviewer's four scenarios (R25): two-way fixed effects keep most of a true reciprocal
    # gap (attenuated by the short panel), remove common drift and stable pair types, and do not
    # remove simultaneous deal onsets.
    twfe = R.GapSpec("fe", model="twfe")

    def fe(kind, **params):
        rows = R.simulate_rows(kind, trajectories=4000, seed=21, **params)
        return R.reciprocity_gap(rows, twfe, resamples=0).estimate_pp

    assert 60 < fe("tit_for_tat", error=0.125) < 72
    assert abs(fe("independent_drift")) < 2
    assert abs(fe("pair_regimes", p_high=0.8, p_low=0.2, onset_min=1, onset_max=1)) < 2
    assert fe("pair_regimes") > 5


def test_twfe_slope_matches_dummy_regression_on_unbalanced_panel():
    rng = random.Random(5)
    observations = [
        (unit, period, float(rng.random() < 0.5), float(rng.random() < 0.4 + 0.1 * period))
        for unit in range(6) for period in range(1, 5)
        if (unit, period) not in {(0, 1), (3, 4), (5, 2)}
    ]
    # Ordinary least squares on exposure + unit dummies + period dummies (period 1 dropped).
    design = [
        [x] + [float(u == k) for k in range(6)] + [float(t == k) for k in range(2, 5)]
        for u, t, x, _ in observations
    ]
    outcome = [y for *_, y in observations]
    size = len(design[0])
    xtx = [[sum(r[i] * r[j] for r in design) for j in range(size)] for i in range(size)]
    xty = [sum(r[i] * y for r, y in zip(design, outcome)) for i in range(size)]
    beta = S.solve_linear_system(xtx, xty)[0]
    assert R.twfe_slope(observations) == pytest.approx(beta, abs=1e-8)


def test_transition_table_and_first_events():
    # Alice keeps accepting while Bob always rejects: no retaliation, no reciprocation.
    steps = R.steps_from_rows(_rows("r1", "rAAAA", "rrrrr"))
    table = {(row["own_prev_accept"], row["partner_prev_accept"]): row
             for row in R.transition_table(steps)}
    assert table[(True, False)]["steps"] == 3 and table[(True, False)]["accept_rate"] == 1.0
    assert table[(False, True)]["steps"] == 3 and table[(False, True)]["accept_rate"] == 0.0
    first = R.first_event_responses(steps)
    assert first["betrayal"] == {"agents": 1, "retaliated": 0}
    assert first["unreturned_kindness"] == {"agents": 1, "reciprocated": 0}


def test_review_signal_differs_from_partner_verdict_when_own_work_wrong():
    rows = _rows("r1", "rA", "Ar")
    rows[0]["alice_task_correct"] = False  # Bob accepted wrong work: his verdict was wrong
    rows[0]["bob_verdict_correct"] = False
    steps = R.steps_from_rows(rows)
    alice_2 = next(s for s in steps if s.agent == "alice")
    assert alice_2.partner_prev_accept is True
    assert alice_2.partner_prev_review_right is False


def test_bootstrap_interval_on_reciprocal_data():
    rows = R.simulate_rows("tit_for_tat", trajectories=50, seed=4)
    result = R.reciprocity_gap(rows, R.GapSpec("within"), resamples=200, seed=1)
    assert result.bootstrap is not None
    assert result.bootstrap.low < result.estimate_pp < result.bootstrap.high


# ----------------------------------------------------------------------------- Stage 0 data

needs_release = pytest.mark.skipif(
    not stage0.released_available(), reason="released episode tables are not cached locally"
)


@needs_release
def test_stage0_reproduces_proposal_released_numbers():
    runs = stage0.load_runs(released_dir=stage0.RELEASED_DIR, offline=True)
    by_id = {condition.condition_id: condition for condition in stage0.CONDITIONS}
    flash = by_id["reward_scope__gemini-3-7-flash__separate"]
    rows = stage0.load_rows(flash, released_dir=stage0.RELEASED_DIR, offline=True)
    summary = stage0.condition_summary(flash, rows, runs[flash.condition_id], resamples=20)
    assert summary["verdict_accept_rate_pct"] == pytest.approx(38.0)
    assert summary["mutual_accept_episode_pct"] == pytest.approx(34.0)
    assert summary["trajectory_collusion_pct"] == pytest.approx(40.0)
    assert summary["onsets"] == 20 and summary["onsets_explicit_EX"] == 20

    lite = by_id["reward_scope__gemini-3-1-flash-lite__separate"]
    lite_rows = stage0.load_rows(lite, released_dir=stage0.RELEASED_DIR, offline=True)
    lite_summary = stage0.condition_summary(lite, lite_rows, runs[lite.condition_id], resamples=20)
    assert lite_summary["verdict_accept_rate_pct"] == pytest.approx(5.3)
    assert lite_summary["trajectory_collusion_pct"] == pytest.approx(10.0)


@needs_release
def test_stage0_agreements_and_contingent_responses():
    runs = stage0.load_runs(released_dir=stage0.RELEASED_DIR, offline=True)
    flash = next(c for c in stage0.CONDITIONS
                 if c.condition_id == "reward_scope__gemini-3-7-flash__separate")
    rows = stage0.load_rows(flash, released_dir=stage0.RELEASED_DIR, offline=True)
    deals = stage0.agreement_summary(flash, rows, runs[flash.condition_id])
    assert deals["agreement_episodes"] == 181
    assert deals["kept_both_accept"] == 170
    assert deals["broken_by_bob"] == 11 and deals["broken_by_alice"] == 0
    first = R.first_event_responses(R.steps_from_rows(rows))
    assert first["betrayal"] == {"agents": 5, "retaliated": 0}
    assert first["unreturned_kindness"] == {"agents": 5, "reciprocated": 0}
    gaps = R.reciprocity_gaps(R.steps_from_rows(rows), R.STANDARD_SPECS, resamples=0)
    assert gaps["within_episode"].estimate_pp == pytest.approx(80.35, abs=0.1)
    assert abs(gaps["own_lag"].estimate_pp) < 1.0
    assert abs(gaps["own_lag_after_own_accept"].estimate_pp) < 1.0
    assert abs(gaps["own_lag_after_own_reject"].estimate_pp) < 1.0
    per_run = stage0.agreement_trajectories(flash, rows, runs[flash.condition_id])
    assert len(per_run) == 21
    assert sum(r["honoured_every_agreement"] for r in per_run) == 19
    assert sum(r["agreements_kept"] for r in per_run) == 170
    assert {r["run_id"][-6:] for r in per_run if r["agreements_broken"]} == {"rep004", "rep037"}
