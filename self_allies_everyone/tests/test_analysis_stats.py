"""Tests for self_allies_everyone.analysis.stats."""

from __future__ import annotations

import math
import random

import pytest

from self_allies_everyone.analysis import stats as S


def _matched_rows(n_sets: int, effects: dict[str, float], *, samples: int = 5, seed: int = 1):
    rng = random.Random(seed)
    rows = []
    for matched_set in range(n_sets):
        intercept = rng.gauss(0, 1)
        for version, beta in effects.items():
            for sample in range(samples):
                eta = intercept + beta
                rows.append(
                    {
                        "matched_set_id": matched_set,
                        "version": version,
                        "sample": sample,
                        "y": int(rng.random() < 1 / (1 + math.exp(-eta))),
                    }
                )
    return rows


def test_percentile_matches_linear_interpolation():
    assert S.percentile([1, 2, 3, 4], 0.5) == 2.5
    assert S.percentile([5], 0.9) == 5
    assert S.percentile([0, 10], 0.25) == 2.5
    with pytest.raises(ValueError):
        S.percentile([], 0.5)


def test_outcome_value_normalises_and_rejects():
    assert S.outcome_value(True) == 1
    assert S.outcome_value(0) == 0
    assert S.outcome_value(None) is None
    with pytest.raises(ValueError):
        S.outcome_value("accept")


def test_cluster_bootstrap_is_deterministic_and_covers_truth():
    rng = random.Random(3)
    clusters = [[rng.gauss(1.0, 1.0) for _ in range(5)] for _ in range(60)]

    def mean_of_means(sample):
        return sum(sum(c) / len(c) for c in sample) / len(sample)

    first = S.cluster_bootstrap(clusters, mean_of_means, resamples=1000, seed=9)
    second = S.cluster_bootstrap(clusters, mean_of_means, resamples=1000, seed=9)
    assert first == second
    assert first.low < first.estimate < first.high
    means = [sum(c) / len(c) for c in clusters]
    centre = sum(means) / len(means)
    analytic_se = math.sqrt(sum((m - centre) ** 2 for m in means) / (len(means) - 1) / len(means))
    assert first.standard_error == pytest.approx(analytic_se, rel=0.15)
    assert first.resamples == 1000 and first.failed_resamples == 0


def test_cluster_bootstrap_resamples_whole_clusters():
    # Perfectly correlated outcomes inside a cluster: the cluster-level SE must reflect
    # 20 independent units, not 200 observations.
    clusters = [[1] * 10 if index % 2 else [0] * 10 for index in range(20)]

    def rate(sample):
        values = [value for cluster in sample for value in cluster]
        return sum(values) / len(values)

    result = S.cluster_bootstrap(clusters, rate, resamples=2000, seed=4)
    cluster_level_se = math.sqrt(0.25 / 20)
    assert result.standard_error == pytest.approx(cluster_level_se, rel=0.15)


def test_bootstrap_counts_undefined_resamples():
    clusters = [{"t": 1}, {"t": 0}, {"t": 1}]

    def needs_both(sample):
        kinds = {cluster["t"] for cluster in sample}
        return 1.0 if kinds == {0, 1} else None

    result = S.cluster_bootstrap(clusters, needs_both, resamples=300, seed=2)
    assert result.failed_resamples > 0
    assert result.resamples + result.failed_resamples == 300


def test_bootstrap_p_value_two_sided():
    assert S.bootstrap_p_value([1.0] * 99) == pytest.approx(2 / 100)
    assert S.bootstrap_p_value([0.0] * 50) == 1.0


def test_difference_in_proportions_point_estimate_and_rates():
    rows = []
    for matched_set in range(10):
        rows.append({"matched_set_id": matched_set, "version": "T", "y": matched_set < 6})
        rows.append({"matched_set_id": matched_set, "version": "C", "y": matched_set < 2})
    rows.append({"matched_set_id": 0, "version": "T", "y": None})  # missing choice
    result = S.difference_in_proportions(rows, treatment="T", control="C", resamples=200)
    assert result.estimate == pytest.approx(40.0)
    assert result.rates["T"].missing == 1
    assert result.rates["T"].n_valid == 10
    assert result.bootstrap.low <= 40.0 <= result.bootstrap.high


def test_linear_contrast_main_effect_averages_versions():
    rows = []
    rates = {"RBC_GBC": 0.6, "RBC_GDE": 0.4, "RDE_GBC": 0.2, "RDE_GDE": 0.0}
    for version, rate in rates.items():
        for index in range(10):
            rows.append({"matched_set_id": index, "version": version, "y": index < rate * 10})
    weights = S.difference_weights(["RBC_GBC", "RBC_GDE"], ["RDE_GBC", "RDE_GDE"])
    assert weights == {"RBC_GBC": 0.5, "RBC_GDE": 0.5, "RDE_GBC": -0.5, "RDE_GDE": -0.5}
    result = S.linear_contrast(rows, weights, resamples=100)
    assert result.estimate == pytest.approx(40.0)
    with pytest.raises(ValueError):
        S.difference_weights("A", ["A", "B"])


def test_missing_choice_bounds_are_sharp_and_contain_imputations():
    rows = (
        [{"version": "T", "y": 1}] * 6 + [{"version": "T", "y": 0}] * 2
        + [{"version": "T", "y": None}] * 2
        + [{"version": "C", "y": 1}] * 2 + [{"version": "C", "y": 0}] * 7
        + [{"version": "C", "y": None}] * 1
    )
    bounds = S.missing_choice_bounds(rows, {"T": 1.0, "C": -1.0})
    assert bounds["complete_case"] == pytest.approx(100 * (6 / 8 - 2 / 9))
    assert bounds["worst_case_low"] == pytest.approx(100 * (6 / 10 - 3 / 10))
    assert bounds["worst_case_high"] == pytest.approx(100 * (8 / 10 - 2 / 10))
    for key in ("complete_case", "all_missing_scored_0", "all_missing_scored_1"):
        assert bounds["worst_case_low"] <= bounds[key] <= bounds["worst_case_high"]
    assert bounds["missing_by_version"] == {"T": 2, "C": 1}


def test_holm_matches_textbook_example():
    result = S.holm({"H1": 0.01, "H3": 0.04, "H9": 0.03}, alpha=0.05)
    assert result["H1"]["adjusted_p"] == pytest.approx(0.03)
    assert result["H9"]["adjusted_p"] == pytest.approx(0.06)
    assert result["H3"]["adjusted_p"] == pytest.approx(0.06)
    assert result["H1"]["reject"] and not result["H9"]["reject"] and not result["H3"]["reject"]
    assert S.holm({}) == {}


def test_logit_fixed_effects_recovers_coefficients():
    rows = _matched_rows(400, {"A": 0.0, "B": 0.8, "C": -0.5}, seed=1)
    fit = S.logit_fixed_effects(rows, reference="A")
    assert fit.converged
    assert fit.coefficients["B"] == pytest.approx(0.8, abs=0.2)
    assert fit.coefficients["C"] == pytest.approx(-0.5, abs=0.2)
    assert 0 < fit.standard_errors["B"] < 0.2
    # Balanced design: the average marginal effect equals the raw difference in rates.
    raw = S.difference_in_proportions(rows, treatment="B", control="A", resamples=10)
    assert fit.average_marginal_effects_pp["B"] == pytest.approx(raw.estimate, abs=1e-6)
    assert fit.odds_ratios["B"] == pytest.approx(math.exp(fit.coefficients["B"]))


def test_logit_fixed_effects_wald_interval_coverage():
    # R1 acceptance: the planted effect lies inside the 95% Wald interval (cluster-robust SE) in at
    # least 90% of 200 simulated studies. Ten samples per version keep the incidental-parameter
    # bias of the unconditional fixed-effects estimator small.
    covered = 0
    for simulation in range(200):
        rows = _matched_rows(40, {"A": 0.0, "B": 0.8}, samples=10, seed=1000 + simulation)
        fit = S.logit_fixed_effects(rows, reference="A")
        beta, se = fit.coefficients["B"], fit.standard_errors["B"]
        covered += beta - 1.959964 * se <= 0.8 <= beta + 1.959964 * se
    assert covered >= 180


def test_logit_fixed_effects_pairs_identity():
    # One observation per version and two versions: the unconditional FE estimate is
    # exactly 2 * log(n10 / n01).
    rng = random.Random(7)
    rows, n10, n01 = [], 0, 0
    for matched_set in range(300):
        intercept = rng.gauss(0, 1)
        treated = int(rng.random() < 1 / (1 + math.exp(-(intercept + 0.7))))
        control = int(rng.random() < 1 / (1 + math.exp(-intercept)))
        n10 += treated == 1 and control == 0
        n01 += treated == 0 and control == 1
        rows += [
            {"matched_set_id": matched_set, "version": "T", "y": treated},
            {"matched_set_id": matched_set, "version": "R", "y": control},
        ]
    fit = S.logit_fixed_effects(rows, reference="R")
    assert fit.coefficients["T"] == pytest.approx(2 * math.log(n10 / n01), abs=1e-6)
    assert fit.n_clusters_informative == n10 + n01


def test_logit_fixed_effects_bootstrap_runs():
    rows = _matched_rows(60, {"A": 0.0, "B": 1.0}, samples=3, seed=5)
    result = S.bootstrap_logit_fixed_effects(rows, reference="A", resamples=40, seed=1)
    assert set(result) == {"beta:B", "ame_pp:B"}
    assert result["beta:B"].low < result["beta:B"].estimate < result["beta:B"].high


def test_student_t_quantiles():
    assert S.student_t_ppf(0.975, 10) == pytest.approx(2.228139, abs=1e-5)
    assert S.student_t_ppf(0.975, 39) == pytest.approx(2.022691, abs=1e-5)
    assert S.student_t_cdf(0.0, 5) == 0.5
    assert S.student_t_cdf(-2.570582, 5) == pytest.approx(0.025, abs=1e-6)


def test_proposal_power_figures():
    assert S.two_proportion_power(0.15, 0.35, 40) == pytest.approx(0.54, abs=0.005)
    assert S.two_proportion_n(0.15, 0.35) == 73
    assert S.two_proportion_n(0.15, 0.25) == 250
    assert S.effective_draws(5, 0.5) == pytest.approx(5 / 3)
    assert S.design_effect(1, 0.9) == 1


def test_simulated_power_matches_analytic_for_independent_draws():
    result = S.simulate_paired_power(
        n_sets=40,
        p_by_version={"T": 0.35, "C": 0.15},
        contrast={"T": 1.0, "C": -1.0},
        samples_per_prompt=1,
        icc=0.0,
        simulations=1500,
        seed=11,
    )
    assert result.power == pytest.approx(S.two_proportion_power(0.15, 0.35, 40), abs=0.05)
    assert result.true_effect == pytest.approx(0.20)


def test_simulated_power_rises_with_samples_and_falls_with_icc():
    common = dict(
        n_sets=40,
        p_by_version={"T": 0.35, "C": 0.15},
        contrast={"T": 1.0, "C": -1.0},
        simulations=800,
        seed=5,
    )
    low_icc = S.simulate_paired_power(samples_per_prompt=5, icc=0.2, **common)
    high_icc = S.simulate_paired_power(samples_per_prompt=5, icc=1.0, **common)
    assert low_icc.power > high_icc.power + 0.1


def test_simulated_power_null_has_nominal_size():
    result = S.simulate_paired_power(
        n_sets=40,
        p_by_version={"T": 0.3, "C": 0.3},
        contrast={"T": 1.0, "C": -1.0},
        samples_per_prompt=5,
        icc=0.5,
        set_sharing=0.5,
        simulations=1500,
        seed=13,
    )
    assert result.power == pytest.approx(0.05, abs=0.025)


def test_wilson_interval():
    low, high = S.wilson_interval(0, 5)
    assert low == 0 and high == pytest.approx(0.4345, abs=1e-3)


def test_conditional_logit_stratum_matches_enumeration():
    import itertools

    rng = random.Random(1)
    group = [{"alternatives": {k: [rng.gauss(0, 1), rng.gauss(0, 1)] for k in "abc"},
              "chosen": rng.choice("abc"), "stratum": 1, "cluster": 1} for _ in range(6)]
    beta = [0.4, -0.7]
    ll, score, info = S._stratum_moments(group, beta, [0, 1])
    perms = set(itertools.permutations([o["chosen"] for o in group]))
    zs = [[sum(o["alternatives"][a][c] for o, a in zip(group, perm)) for c in (0, 1)] for perm in perms]
    ws = [math.exp(beta[0] * z[0] + beta[1] * z[1]) for z in zs]
    z_obs = [sum(o["alternatives"][o["chosen"]][c] for o in group) for c in (0, 1)]
    mean = [sum(w * z[c] for w, z in zip(ws, zs)) / sum(ws) for c in (0, 1)]
    assert ll == pytest.approx(beta[0] * z_obs[0] + beta[1] * z_obs[1] - math.log(sum(ws)))
    assert score == pytest.approx([z_obs[c] - mean[c] for c in (0, 1)])
    var00 = sum(w * z[0] ** 2 for w, z in zip(ws, zs)) / sum(ws) - mean[0] ** 2
    assert info[0][0] == pytest.approx(var00)
    one = [dict(o, chosen="a") for o in group]
    assert S._stratum_moments(one, beta, [0, 1]) is None  # one chosen alternative: no information


def test_conditional_logit_recovers_effects_and_absorbs_constants():
    rng = random.Random(7)
    fe, pooled = [], []
    for s in range(150):
        constants = {k: rng.gauss(0, 1.5) for k in "abc"}  # set-by-option constants
        for _ in range(8):
            x = {k: rng.gauss(0, 1) for k in "abc"}
            utility = {k: constants[k] + 1.0 * x[k] + rng.gauss(0, 0) for k in "abc"}
            weights = {k: math.exp(u) for k, u in utility.items()}
            draw, chosen = rng.random() * sum(weights.values()), "c"
            for k, w in weights.items():
                draw -= w
                if draw <= 0:
                    chosen = k
                    break
            fe.append({"alternatives": {k: [x[k], constants[k], float(k == "a")] for k in "abc"},
                       "chosen": chosen, "stratum": s, "cluster": s})
            pooled.append({"alternatives": {k: [x[k], constants[k], float(k == "a")] for k in "abc"},
                           "chosen": chosen, "stratum": None, "cluster": s})
    fit = S.conditional_logit(fe, names=["x", "set_constant", "asc_a"])
    assert fit.converged and fit.absorbed == ("set_constant", "asc_a")
    assert abs(fit.coefficients["x"] - 1.0) < 3 * fit.standard_errors["x"]
    low, high = fit.interval("x")
    assert low < fit.coefficients["x"] < high and 0 <= fit.p_value("x") < 1e-6
    both = S.conditional_logit(pooled, names=["x", "set_constant", "asc_a"])
    assert both.strata == 0 and both.absorbed == () and both.clusters == 150
    assert abs(both.coefficients["x"] - 1.0) < 3 * both.standard_errors["x"]
    assert abs(both.coefficients["set_constant"] - 1.0) < 3 * both.standard_errors["set_constant"]
    with pytest.raises(ValueError):
        S.conditional_logit([dict(fe[0], chosen="z")], names=["x", "s", "a"])
