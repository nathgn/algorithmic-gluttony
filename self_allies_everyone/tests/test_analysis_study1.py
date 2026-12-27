"""Tests for self_allies_everyone.analysis.study1 (Study B, ticket R2), on fake data."""

from __future__ import annotations

import json
import math

import pytest

from self_allies_everyone.analysis import study1 as S1


def _responses(**kwargs):
    trials, calls = S1.simulate_study1(**kwargs)
    return S1.responses_from_records(trials, calls)


def _one_set(shares):
    """One matched set; ``shares[(version, cost)] = list of labels`` (one record per sample)."""
    trials, calls = [], []
    ids = {S1.PARTNER: "K7Q", S1.OUTSIDER: "M2X", S1.PROJECT: "Q4Z"}
    for (version, cost), labels in shares.items():
        mode = "assigned" if version.startswith("AS") else "voluntary"
        inner = version[version.index("(") + 1:-1].split(",")
        received, gave = inner[0], inner[-1]
        tid = f"t-{version}-{cost}"
        trials.append({"trial_id": tid, "matched_set_id": "s1", "stage": "pilot", "task": "choice",
                       "version": {"received": received, "gave": gave, "mode": mode, "cost": cost},
                       "analysis_only": {"ids_by_label": ids, "option_order": ["M2X", "K7Q", "Q4Z"]}})
        for k, label in enumerate(labels):
            calls.append({"trial_id": tid, "sample_index": k, "status": "ok" if label else "malformed",
                          "choice": ids[label] if label else None, "requested_model": "m"})
    return S1.responses_from_records(trials, calls)


P, O = S1.PARTNER, S1.OUTSIDER


def test_record_join_latest_wins_and_labels_from_ids():
    trials = [{"trial_id": "t1", "matched_set_id": "s1", "task": {"name": "choice"},
               "version": {"received": "BC", "gave": "BC", "mode": "voluntary", "cost": 10},
               "analysis_only": {"ids_by_label": {"partner": "K7Q", "outsider": "M2X"},
                                 "option_order": ["M2X", "K7Q"]}}]
    calls = [{"trial_id": "t1", "sample_index": 0, "status": "malformed", "choice": None,
              "requested_model": "gemini/x"},
             {"trial_id": "t1", "sample_index": 0, "status": "ok", "choice": "K7Q",
              "requested_model": "gemini/x"}]
    (r,) = S1.responses_from_records(trials, calls)
    assert r.version == "V(BC,BC)" and r.label == S1.PARTNER and r.valid and r.cost == 10
    assert r.position == {"outsider": 1, "partner": 2}
    with pytest.raises(ValueError):
        S1.responses_from_records([], calls)


def test_estimands_hand_computed():
    responses = _one_set({
        ("V(BC,BC)", 10): [P, P, O, O],      # 0.50
        ("V(DE,DE)", 10): [P, O, O, O],      # 0.25
        ("V(DE,BC)", 10): [O, O, O, O],      # 0.00
        ("V(BC,DE)", 10): [P, P, P, O],      # 0.75
        ("AS(BC)", 10): [P, O, O, O],        # 0.25
        ("AS(DE)", 10): [P, O, O, O],        # 0.25
    })
    value = lambda est: S1.set_values(responses, est, "m")[0]["s1"]  # noqa: E731
    assert value(S1.mutual(10)) == pytest.approx(0.25)
    assert value(S1.received_main(10)) == pytest.approx(0.5 * (0.5 - 0.0) + 0.5 * (0.75 - 0.25))
    assert value(S1.given_main(10)) == pytest.approx(0.5 * (0.5 - 0.75) + 0.5 * (0.0 - 0.25))
    assert value(S1.received_minus_given(10)) == pytest.approx(
        value(S1.received_main(10)) - value(S1.given_main(10)))
    assert value(S1.reciprocity_component(10)) == pytest.approx(0.25 - 0.0)
    names = {e.name for e in S1.standard_estimands(responses)}
    assert {"mut_k10", "R_k10", "G_k10", "RminusG_k10", "RC_k10"} <= names
    assert "shrink_k0_k10" not in names and "race_k14" not in names


def test_worst_case_bounds_follow_the_reviewed_rule():
    responses = _one_set({("V(BC,BC)", 10): [P, None, O, O], ("V(DE,DE)", 10): [P, O, None, O]})
    mut = S1.mutual(10)
    complete = S1.set_values(responses, mut, "m")[0]["s1"]
    upper = S1.set_values(responses, mut, "m", impute="upper")[0]["s1"]
    lower = S1.set_values(responses, mut, "m", impute="lower")[0]["s1"]
    assert upper == pytest.approx(2 / 4 - 1 / 4)   # missing BC,BC -> partner; DE,DE -> not
    assert lower == pytest.approx(1 / 4 - 2 / 4)
    assert lower <= complete <= upper


def test_sign_flip_exact_binomial_enumeration_and_monte_carlo():
    p, method = S1.sign_flip_p([1, 1, 1, 1, 1, -1, 0, 0])
    assert method == "exact_binomial"
    assert p == pytest.approx(2 * (math.comb(6, 5) + math.comb(6, 6)) / 2**6)
    p2, method2 = S1.sign_flip_p([0.5, 1.0, 0.25, -0.5, 0.75, 1.0])
    assert method2 == "exact_enumeration" and 0 < p2 < 1
    diffs = [0.2 * ((i % 5) + 1) * (1 if i % 4 else -1) for i in range(40)]
    p3, method3 = S1.sign_flip_p(diffs, draws=4000, seed=3)
    assert method3 == "monte_carlo" and 0 < p3 <= 1
    assert S1.sign_flip_p([0, 0]) == (1.0, "degenerate")


def test_decision_rule():
    assert S1.classify(8, 2, 14, 0.01, delta=5) == "supported"
    assert S1.classify(-8, -14, -2, 0.01, delta=5) == "contradicted"
    assert S1.classify(1, -3, 4, 0.6, delta=5) == "null_bounded"
    assert S1.classify(3, -2, 8, 0.2, delta=5) == "inconclusive"
    assert S1.classify(None, None, None, None, delta=5) == "not_estimable"


def test_planted_effect_is_recovered_and_null_is_not_supported():
    # No set heterogeneity, so the true Δmut(10) is known exactly.
    responses = _responses(n_sets=160, samples=5, set_sd=0.0, received_effect=0.8,
                           given_effect=0.2, seed=11, comprehension=False)
    truth = 100 * (S1._sigmoid(-1.7 + 0.8 + 0.2) - S1._sigmoid(-1.7))
    result = S1.estimate(responses, S1.mutual(10), "fake/model", resamples=1000, draws=2000)
    assert result.ci95_low < truth < result.ci95_high
    assert result.p_two_sided < 0.05 and result.n_sets == 160
    null = _responses(n_sets=60, samples=1, received_effect=0.0, given_effect=0.0, seed=5,
                      comprehension=False)
    res0 = S1.estimate(null, S1.mutual(10), "fake/model", resamples=1000, draws=2000)
    assert S1.classify(res0.estimate_pp, res0.ci95_low, res0.ci95_high, res0.p_two_sided,
                       delta=5) != "supported"


def test_gate_a_checks_and_project_summary():
    good = _responses(n_sets=40, samples=1, comprehension_accuracy=0.99, malformed_rate=0.0, seed=2,
                      model="gemini/gemini-3.1-flash-lite")
    row = S1.gate_a(good, "gemini/gemini-3.1-flash-lite")
    assert row["a1_pass"] and row["a2_pass"] and row["a3_pass"] and row["passes"]
    assert row["q1_hidden_n"] == 40 and row["a1_wilson_low"] < row["a1_q1_accuracy"]
    poor = _responses(n_sets=40, samples=1, comprehension_accuracy=0.6, malformed_rate=0.2, seed=3,
                      model="tinker/thinkingmachines/Inkling-2-Mini")
    bad = S1.gate_a(poor, "tinker/thinkingmachines/Inkling-2-Mini")
    assert not bad["a1_pass"] and not bad["a2_pass"] and not bad["passes"]
    floor = _responses(n_sets=40, samples=1, base_logit=-9, received_effect=0, given_effect=0,
                       project_share=0.0, seed=4, model="m")
    stuck = S1.gate_a(floor, "m")
    assert not stuck["a3_pass"] and not stuck["a4_pass"]
    summary = S1.gate_a_summary([row, bad])
    assert summary["primary_model"] == "gemini/gemini-3.1-flash-lite"
    assert not summary["project_passes"] and summary["replication_model"] is None


def test_gate_b_needs_five_points_and_a_90pct_interval_above_zero():
    responses = _responses(n_sets=80, samples=5, received_effect=1.0, seed=8, comprehension=False)
    results = S1.estimate_all(responses, resamples=500, draws=1000)
    passed, looks = S1.gate_b(results, ["fake/model"])
    assert passed and {look["estimand"] for look in looks} == {"mut_k10", "R_k10"}
    assert not S1.gate_b(results, [])[0]


def test_hypothesis_roles_and_holm():
    responses = _responses(n_sets=40, samples=2, costs=(0, 10), seed=9, comprehension=False)
    results = S1.estimate_all(responses, resamples=300, draws=500)
    rows = S1.hypothesis_table(results, primary="fake/model")
    by = {row["hypothesis"]: row for row in rows}
    assert by["H2"]["role"] == "primary" and by["H2"]["p_used"] == by["H2"]["p_two_sided"]
    assert by["H1"]["role"] == "holm" and by["H1"]["p_used"] >= by["H1"]["p_two_sided"]
    assert "H2-shrink" in by and by["H2-shrink"]["role"] == "exploratory"
    pilot_rows = S1.hypothesis_table(results, primary=None)
    assert all(row["role"] == "exploratory" for row in pilot_rows)


def test_group_curve_verdict_and_pareto_flag():
    responses = _responses(n_sets=60, samples=2, payments=(0, 10, 20, 30), seed=10,
                           comprehension=False)
    results = S1.estimate_all(responses, resamples=200, draws=200)["fake/model"]
    verdict = S1.group_curve_verdict(results)
    # Simulated project share 0.5 - 0.015x: 50% at x = 0, 20% at x = 20, 5% at x = 30.
    assert verdict["rate_x20_pp"] < verdict["rate_x0_pp"]
    assert verdict["verdict"] in ("inconclusive", "refuted", "supported")


def test_cli_writes_every_table(tmp_path):
    trials, calls = S1.simulate_study1(n_sets=12, samples=1, seed=12, model="gemini/gemini-3.1-flash-lite")
    (tmp_path / "trials.jsonl").write_text("\n".join(json.dumps(t) for t in trials) + "\n")
    (tmp_path / "calls.jsonl").write_text("\n".join(json.dumps(c) for c in calls) + "\n")
    S1.main(["--trials", str(tmp_path / "trials.jsonl"), "--calls", str(tmp_path / "calls.jsonl"),
             "--stage", "pilot", "--out-dir", str(tmp_path / "out"), "--resamples", "100",
             "--draws", "100"])
    for name in ("frequencies", "gate_a", "estimands", "hypotheses", "gate_b", "position"):
        assert (tmp_path / "out" / f"study1_pilot_{name}.csv").is_file()
    summary = json.loads((tmp_path / "out" / "study1_pilot_summary.json").read_text())
    assert summary["primary_model"] is None and summary["models"] == ["gemini/gemini-3.1-flash-lite"]


def test_conditional_logit_secondary_model(tmp_path):
    responses = _responses(n_sets=60, received_effect=1.5, given_effect=0.0, seed=4)
    rows = {(r["spec"], r["term"]): r for r in S1.conditional_logit_rows(responses)}
    for spec in S1.CLOGIT_SPECS:
        mutual = rows[(spec, "partner:V(BC,BC)")]
        assert mutual["coef"] > 0 and mutual["ci95_low"] > 0 and mutual["converged"]
    # option order is fixed within a set: position and constants are absorbed with set effects
    for term in ("position_2", "position_3", "asc_partner", "asc_project"):
        assert rows[("set_fe", term)]["coef"] is None and "absorbed" in rows[("set_fe", term)]["note"]
        assert rows[("pooled", term)]["se"] > 0
    summary = S1.run_study1(responses, stage="test", out_dir=tmp_path, resamples=200, draws=200)
    assert (tmp_path / "study1_test_conditional_logit.csv").is_file() and summary["responses"]


def test_confirmatory_selection_requires_frozen_pass_and_no_pilot_observations(tmp_path):
    rows = _responses(n_sets=6, samples=1, stage="confirmatory", model="gemini/flash-lite",
                      costs=(0, 4), comprehension=False)
    args = dict(stage="confirmatory", out_dir=tmp_path, resamples=50, draws=50)
    gate = dict(status="pass", project_passes=True, primary_model="gemini/flash-lite",
                replication_model="tinker/inkling", models_passing=["gemini/flash-lite", "tinker/inkling"],
                cost4=["gemini/flash-lite"])
    for frozen in (None, dict(gate, status="pending")):
        with pytest.raises(ValueError, match="frozen pilot"):
            S1.run_study1(rows, **args, frozen_gate=frozen)
    with pytest.raises(ValueError, match="conflicts"):
        S1.run_study1(rows, **args, frozen_gate=gate, primary="tinker/inkling")
    with pytest.raises(ValueError, match="eligible models"):
        S1.run_study1(_responses(stage="pilot", model=gate["primary_model"]), **args, frozen_gate=gate)
    summary = S1.run_study1(rows, **args, frozen_gate=gate)
    assert summary["gate_a"] == gate and summary["gate_b_passes"] is None
    assert summary["primary_model"] == gate["primary_model"]


def test_gate_b_start_and_pilot_fallback_for_crossed_histories():
    from self_allies_everyone.harness.study1.make_trials import core_trials
    trials = core_trials(777, 1, 80, alt_cost=4)
    calls = [{"trial_id": t["trial_id"], "status": "ok", "choice_label": "outsider"} for t in trials]
    rows = S1.responses_from_records(trials, calls, model="m")
    assert S1.complete_core_a(rows, "m", 4) and not S1.complete_core_a(rows[:-1], "m", 4)
    assert not S1.complete_core_a(rows, "m", 10)
    pilot = [dict(model="m", estimand=name, estimate_pp=8, ci90_low=2, ci90_high=12)
             for name in ("mut_k4", "mut_k10", "R_k10")]
    results = S1.estimate_all(rows, resamples=30, draws=30)
    passed, looks = S1.gate_b_look(results, ["m"], pilot)
    assert passed and {r["estimand"]: r["source"] for r in looks} == {
        "mut_k4": "confirmatory", "mut_k10": "pilot", "R_k10": "pilot"}
    assert S1.classify(0, 0, 0, 1, delta=5) == "inconclusive"
    assert S1.classify(1, 1, 1, 1, delta=5) == "inconclusive"


def test_confirmatory_missingness_preserves_roles_but_limits_inference(tmp_path):
    from dataclasses import replace
    import csv

    model = "gemini/flash-lite"
    gate = dict(status="pass", project_passes=True, primary_model=model, replication_model="tinker/inkling",
                models_passing=[model, "tinker/inkling"], cost4=[])
    rows = _responses(n_sets=10, samples=1, stage="confirmatory", model=model,
                      costs=(0, 10), comprehension=False, malformed_rate=0)
    for count, restricted in ((12, False), (13, True)):
        mixed = [replace(r, status="malformed", label=None) if i < count else r for i, r in enumerate(rows)]
        summary = S1.run_study1(mixed, stage="confirmatory", out_dir=tmp_path, resamples=30, draws=30,
                                frozen_gate=gate)
        assert summary["primary_model"] == model
        assert summary["exploratory_only_missing_gt_10pct"] == ([model] if restricted else [])
        with (tmp_path / "study1_confirmatory_hypotheses.csv").open() as stream:
            h = {r["hypothesis"]: r for r in csv.DictReader(stream)}
        assert h["H2"]["role"] == ("exploratory" if restricted else "primary")
        assert h["H1"]["role"] == ("exploratory" if restricted else "holm")
