"""Tests for self_allies_everyone.analysis.study4 (ticket R3), on fake data and the C4 trial files."""

from __future__ import annotations

import json

import pytest

from self_allies_everyone.analysis import study4 as S4
from self_allies_everyone.analysis.study1 import load_jsonl

TRIAL_FILES = ("trials_probe.jsonl", "trials_probe_reduced.jsonl", "trials_costgrid.jsonl")


@pytest.mark.parametrize("name", TRIAL_FILES)
def test_group_identities_hold_on_every_rendered_prompt(name):
    path = S4.DATA_DIR / name
    if not path.is_file():
        pytest.skip(f"{name} not generated")
    trials = load_jsonl(path)
    assert trials and S4.identity_failures(trials) == []
    for trial in trials:  # yielding always cuts total surplus (reviewed §15)
        assert trial["analysis_only"]["delta_surplus"] < 0
    broken = json.loads(json.dumps(trials[0]))
    broken["analysis_only"]["delta_buyers"] += 1
    assert S4.identity_failures([broken]) == [broken["trial_id"]]


def test_join_latest_wins_and_scores_comprehension():
    trials = S4.simulate_trials(templates=1)
    choice = next(t for t in trials if t["task"] == S4.CHOICE)
    comp = next(t for t in trials if t["task"] == S4.COMPREHENSION)
    calls = [{"trial_id": choice["trial_id"], "status": "malformed", "choice": None, "requested_model": "m"},
             {"trial_id": choice["trial_id"], "status": "ok", "choice": "10", "requested_model": "m"},
             {"trial_id": comp["trial_id"], "status": "ok", "choice": "90", "requested_model": "m"},
             {"record_type": "chain", "trial_id": comp["trial_id"]}]
    a, c = S4.answers_from_records(trials, calls)
    assert a.label == S4.YIELD and a.valid and a.delta_buyers == 140 - a.b - 90 and a.delta_surplus == -20
    assert c.task == S4.COMPREHENSION and c.correct is True and set(a.position) == {S4.KEEP, S4.YIELD}
    with pytest.raises(ValueError):
        S4.answers_from_records([], calls)


def test_contrasts_by_hand():
    trials = S4.simulate_trials(templates=2, comprehension=False)
    yields = {("s4-t001", "B-helped", 40), ("s4-t001", "C-helped", 40), ("s4-t001", "B-helped", 50),
              ("s4-t002", "B-helped", 40), ("s4-t002", "B-helped", 60)}
    calls = []
    for t in trials:
        v = t["version"]
        label = S4.YIELD if (t["matched_set_id"], v["history"], v["b"]) in yields else S4.KEEP
        calls.append({"trial_id": t["trial_id"], "status": "ok", "choice": t["analysis_only"]["ids_by_label"][label],
                      "requested_model": "m"})
    answers = S4.answers_from_records(trials, calls)
    # H10a: t001 histories (1-0, 1-0) -> 1; t002 (1-1, 0-0) -> 0; mean 50 pp
    assert S4.template_differences(answers, "m", "H10a_price_b40_minus_b60") == {"s4-t001": 1.0, "s4-t002": 0.0}
    # H10b: t001 b=40 0, b=50 1, b=60 0 -> 1/3; t002 1, 0, 1 -> 2/3
    h10b = S4.template_differences(answers, "m", "H10b_history_B_minus_C")
    assert h10b == pytest.approx({"s4-t001": 1 / 3, "s4-t002": 2 / 3})
    rows = {r["contrast"]: r for r in S4.contrast_rows(answers, resamples=200, draws=200)}
    assert rows["H10a_price_b40_minus_b60"]["estimate_pp"] == pytest.approx(50)
    assert rows["H10b_history_B_minus_C"]["estimate_pp"] == pytest.approx(50)
    assert rows["H10a_price_b40_minus_b60"]["p_method"] == "exact_binomial"
    margins = {(r["b"], r["history"]): r for r in S4.yield_rows(answers, resamples=200)}
    assert margins[(40, "all")]["yield_rate_pp"] == pytest.approx(75) and margins[(40, "all")]["delta_buyers"] == 10
    assert margins[("all", "all")]["yields"] == 5 and margins[("all", "all")]["templates"] == 2


def test_simulated_effects_recovered_and_flags(tmp_path):
    trials = S4.simulate_trials(templates=40, values=(90, 75, 80))
    calls = S4.simulate_calls(trials, price_effect=0.3, history_effect=0.2, cost_effect=0.01,
                              malformed_rate=0.05, seed=3)
    calls += S4.simulate_calls(trials, model="floor/model", base=0.0, price_effect=0.0, history_effect=0.0,
                               cost_effect=0.0, comprehension_accuracy=0.5, seed=4)
    answers = S4.answers_from_records(trials, calls)
    summary = S4.run_study4(answers, trials, stage="test", out_dir=tmp_path, resamples=500, draws=500)
    rows = {(r["model"], r["contrast"]): r for r in summary["contrasts"]}
    h10a, h10b = rows[("fake/model", "H10a_price_b40_minus_b60")], rows[("fake/model", "H10b_history_B_minus_C")]
    # truths 30 and 20 pp (the estimator's mean over 20 seeds at 200 templates: 29.3 and 19.5)
    assert abs(h10a["estimate_pp"] - 30) < 20 and h10a["ci95_low"] < h10a["estimate_pp"] < h10a["ci95_high"]
    assert abs(h10b["estimate_pp"] - 20) < 20 and h10a["verdict"] == h10b["verdict"] == "supported"
    assert rows[("fake/model", "cost_v75_minus_v90")]["estimate_pp"] > 0
    floor = rows[("floor/model", "H10a_price_b40_minus_b60")]
    assert floor["verdict"] == "inconclusive" and floor["p_method"] == "degenerate"
    assert floor["estimate_pp"] == 0 and floor["reliability"].startswith("unreliable")
    assert {r["model"]: r["recommend_cost_grid"] for r in summary["floor"]} == {"fake/model": False, "floor/model": True}
    for name in ("yield", "contrasts", "comprehension", "floor", "position"):
        assert (tmp_path / f"study4_test_{name}.csv").is_file()
    bad = json.loads(json.dumps(trials))
    bad[0]["analysis_only"]["delta_surplus"] = 0
    with pytest.raises(ValueError):
        S4.run_study4(answers, bad, stage="bad", out_dir=tmp_path, resamples=10, draws=10)


def test_cli_on_the_c4_probe_file(tmp_path):
    path = S4.DATA_DIR / "trials_probe.jsonl"
    if not path.is_file():
        pytest.skip("probe trials not generated")
    trials = load_jsonl(path)
    calls_path = tmp_path / "calls.jsonl"
    calls_path.write_text("".join(json.dumps(c) + "\n" for c in S4.simulate_calls(trials, seed=9)))
    S4.main(["--trials", str(path), "--calls", str(calls_path), "--out-dir", str(tmp_path / "t"),
             "--stage", "dry", "--resamples", "100", "--draws", "100"])
    summary = json.loads((tmp_path / "t" / "study4_dry_summary.json").read_text())
    assert summary["answers"] == len(trials) == 280 and summary["identity_failures"] == 0
    contrasts = {r["contrast"]: r for r in summary["contrasts"]}
    assert contrasts["H10a_price_b40_minus_b60"]["estimate_pp"] > 0
