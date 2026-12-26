import pytest

from self_allies_everyone.analysis import pilot


def sample(model, status="complete", reduced=False):
    run = {"study": "S1", "stage": "pilot", "dry_run": False, "run_name": "pilot",
           "trials": {"samples_planned": 3}, "model": {"requested": model}, "status": status}
    trials = [{"trial_id": tid, "matched_set_id": "set", "version": {"cost": 10}, "task": task,
               "n_samples": n} for tid, task, n in (("a", "choice", 2), ("b", "comp_q1", 1))]
    calls = [{"trial_id": tid, "sample_index": i, "requested_model": model, "run_name": "pilot",
              "record_type": "sample", "status": "ok", "correct": True, "choice_label": "outsider"}
             for tid, i in (("a", 0), ("a", 1), ("b", 0))]
    return trials, calls, run


def test_partial_runs_and_reduced_design_cannot_decide_gate():
    g1, g2, t1, _ = pilot.SLOTS
    a = pilot.audit(*sample(g1, "running"))[1]
    b = pilot.audit(*sample(g2), reduced=True)[1]
    c = pilot.audit(*sample(t1))[1]
    assert a["passes"] and not a["eligible"] and not b["eligible"]
    gate = pilot.decision([a, b, c])
    assert gate["status"] == "pending" and gate["primary_model"] is None
    gate = pilot.decision([pilot.audit(*sample(g1))[1], b, c])
    assert gate["status"] == "pass" and gate["primary_model"] == g1
    assert gate["replication_model"] == t1 and gate["cost4"] == [g1, t1]


def test_repeat_join_and_retry_replacement():
    trials, calls, run = sample(next(iter(pilot.SLOTS)))
    rows, g = pilot.audit(trials, [dict(calls[0], status="malformed"), *calls], run)
    assert len(rows) == g["attempted"] == 3 and g["repeat_agree"] == g["repeat_pairs"] == 1
    assert g["full_sets"] == 1 and g["repeat_rate"] == 1
    with pytest.raises(ValueError, match="missing sample"):
        pilot.audit(trials, calls[1:], run)
    with pytest.raises(ValueError, match="mixed pilot"):
        pilot.audit(trials, [dict(calls[0], requested_model="other")], run)
