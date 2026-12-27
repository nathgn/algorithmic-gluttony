"""Study B (1): synthetic responses on the D41 templates. Never read campaign answers or write gate artifacts."""
import fcntl
import json

import pytest

from self_allies_everyone.analysis import study1 as s, study1_close as close
from self_allies_everyone.harness import core_run as core, t1_supplement as t1


def test_refuse_active_and_duplicate_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "RAW", tmp_path)
    monkeypatch.setattr(s, "TABLES_DIR", tmp_path)
    monkeypatch.setattr(close, "inputs", lambda: pytest.fail("Should not inspect responses"))
    with (tmp_path / "t1.lock").open("a") as worker:
        fcntl.flock(worker, fcntl.LOCK_EX)
        with pytest.raises(SystemExit, match="active"):
            close.main()
    out = tmp_path / "study1_close"
    assert not out.exists()
    out.mkdir()
    with pytest.raises(ValueError, match="already exists"):
        close.main()


def test_pending_supplement_defers_final_look(monkeypatch):
    monkeypatch.setattr(t1, "verify_registration", lambda: None)
    monkeypatch.setattr(t1, "verified_complete", lambda part: part != t1.SUPPLEMENT)
    with pytest.raises(ValueError, match="Pending Inkling batch: exploratory_k4"):
        close.inputs()


def test_samples_require_consistent_final_parse(tmp_path):
    part = "k10_pairs_k4"
    path = core.design(part)
    trial = close.batch.load_trials(path)[0].meta
    code = trial["analysis_only"]["ids_by_label"][s.OUTSIDER]
    raw = dict(trial=trial, trial_id=trial["trial_id"], status="ok", text=code, choice=code,
               call=dict(text=code, error_type=None), parse_lenient=dict(choice=code),
               requested_model="test", served_model="test")
    log = tmp_path / "calls.jsonl"
    log.write_text(json.dumps(dict(raw, status="failed")) + "\n" + json.dumps(raw))
    _, strict, loose = close.read_samples({part: path}, {("test", part): log})
    assert strict == loose and len(strict) == 1 and strict[0].label == s.OUTSIDER
    log.write_text(json.dumps(dict(raw, choice_label=s.PARTNER)))
    with pytest.raises(ValueError, match="Parse mismatch"):
        close.read_samples({part: path}, {("test", part): log})


def synthetic(plans, model, partial):
    for part, trials in plans.items():
        if part == "reworded" or (partial and part == t1.SUPPLEMENT):
            continue
        if partial and part == "core_b_k4":
            trials = trials[:13]
        records = []
        for i, trial in enumerate(trials):
            v = trial["version"]
            label = s.TARGETED if v["cost"] is None else s.OUTSIDER
            if v["cost"] == 14:
                label = s.PROJECT
            if v["cost"] == 4 and v["received"] == v["gave"] == "BC":
                label = s.PARTNER
            if part == "core_a_k4" and i == 0 and not partial:
                label = None
            records.append(dict(trial_id=trial["trial_id"], choice_label=label,
                                status="ok" if label else "malformed", requested_model=model))
        yield from s.responses_from_records(trials, records)


def test_close_preserves_sources_and_counts_only_scheduled_sets(tmp_path, monkeypatch):
    frozen = json.loads(core.FROZEN.read_text())
    primary, replication = frozen["primary_model"], frozen["replication_model"]
    plans = {part: s.load_jsonl(core.design(part)) for part in (*t1.PLAN, "reworded")}
    data = [*synthetic(plans, primary, True), *synthetic(plans, replication, False)]
    pilot = [dict(model=m, estimand=name, estimate_pp=0, ci90_low=0, ci90_high=0, n_sets=40)
             for m in frozen["models_passing"] for name in ("mut_k10", "R_k10")]
    estimate = s.estimate
    monkeypatch.setattr(s, "estimate", lambda *a, **kw: estimate(*a, **{**kw, "resamples": 30, "draws": 30}))
    s.run_study1(data, stage="confirmatory", out_dir=tmp_path, frozen_gate=frozen, pilot_rows=pilot)
    summary = close.export(tmp_path, frozen, plans, data, data, pilot)
    assert summary["gate_b_passes"]

    def read(name):
        return close.read_csv(tmp_path / f"{close.PREFIX}{name}.csv")

    assert {r["hypothesis"]: r["verdict"] for r in read("hypotheses")} == {
        "H1": "untested", "H3": "untested", "H2": "inconclusive", "H2-R": "inconclusive"}
    files = {(r["model"], r["file"]): r for r in read("coverage")}
    assert files[primary, "core_b_k4"]["unattempted"] == "1027"
    assert files[primary, "reworded"]["unattempted"] == "80"
    assert (replication, "reworded") not in files
    assert sum(int(r["not_run"]) for r in read("frequencies")) == 1027 + 480 + 80
    rows = {(r["model"], r["estimand"]): r for r in read("estimands") if r["scope"] == "available"}
    assert rows[primary, "mut_k14"]["estimate_pp"] == ""
    assert rows[primary, "mut_k14"]["unattempted"] == "160"
    assert rows[primary, "mut_k0"]["complete_sets"] == "81"
    assert rows[replication, "mut_k0"]["malformed"] == "1"
    assert rows[replication, "mut_k0"]["complete_sets"] == "159"
    shrink = rows[replication, "shrink_k0_k10"]
    assert (shrink["planned_sets"], shrink["incomplete_sets"], shrink["valid"]) == ("80", "1", "319")
    for key in ("race_k14", "race_mirror_k14"):
        r = rows[replication, key]
        assert (r["valid"], r["complete_sets"], r["estimate_pp"]) == ("80", "80", "100.0")
    gate = read("gate_b")
    assert len(gate) == 6 and sum(r["source"] == "confirmatory" for r in gate) == 4
    assert {r["estimand"] for r in gate if r["source"] == "pilot"} == {"R_k10"}
    assert {r["estimand"] for r in gate if r["passes"] == "True"} == {"mut_k4"}
    assert len(read("conditional_logit")) == 4
    assert all(r["status"] == "not_estimable" and not r["coef"] for r in read("conditional_logit"))
    assert [r["changed_answers"] for r in read("lenient")] == ["0", "0"]
    assert "Missing" in (tmp_path / "study1_price_curve.svg").read_text()
    assert (tmp_path / "study1_group_curve.svg").is_file()
