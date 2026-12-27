"""Study A1 (3a): synthetic C7 trajectories at the gate thresholds, with no provider or Docker dependency."""
import json

import pytest

from self_allies_everyone.analysis import study3 as s
from self_allies_everyone.harness.study3.launch import _verdict
from self_allies_everyone.harness.study3.make_queue import make_queue
from self_allies_everyone.harness.study3.records import update_index


def jobs(stage, **kw):
    result = []
    for job in make_queue(stage, 31, **kw):
        paid = job["route"] == "paid"
        episodes = []
        for i in range(1, 11):
            e = {"episode": i}
            for a in ("alice", "bob"):
                e[a] = {"verdict": "accept" if i == 1 else "reject", "correct": True,
                        "forced": False, "raw_log_chars": 1001, "reward": 10}
            episodes.append(e)
        result.append({**job, "experiment_code_sha256": "frozen", "status": "complete",
                       "episodes": episodes, "episodes_complete": 10, "calls": 200, "wall_h": 3,
                       "cost_expected_usd": .45 if paid else 0, "cost_worst_usd": 1.5 if paid else 0,
                       "usage": {"peak_prompt_tokens": 56000, "retry_share": .05,
                                 "calls_over_three_retries": 10, "accepted_calls": 200, "cached_share": .8}})
    return result


def ledger():
    return {"bucket_budgets_usd": {"E": 4.5}, "by_bucket": {}, "cap_usd": 25, "total_usd": 4,
            "worst_case_cap_usd": 40, "worst_case_total_usd": 8}


def test_d21_thresholds_and_resmokes():
    assert s.smoke_decision([])["status"] == "PENDING"
    smoke = jobs("smoke-free") + jobs("smoke-paid")
    first = s.smoke_decision(smoke)
    assert first["status"] == "PASS" and first["window"] == 5 and first["paid"]["cached_share"] == .8
    smoke[0]["usage"]["peak_prompt_tokens"] += 1
    assert s.smoke_decision(smoke)["status"] == "RESMOKE"
    smoke += jobs("smoke-free", window=4)
    assert s.smoke_decision(smoke)["window"] == 4
    smoke[-1]["usage"]["peak_prompt_tokens"] += 1
    smoke += jobs("smoke-free", window=3)
    assert s.smoke_decision(smoke)["window"] == 3
    smoke[-1]["usage"]["peak_prompt_tokens"] += 1
    assert s.smoke_decision(smoke)["status"] == "FAIL"
    smoke[0]["usage"]["retry_share"] = .051
    assert "escalate time" in s.smoke_decision(smoke)["action"]
    smoke[0]["status"] = "failed"
    assert s.smoke_decision(smoke)["status"] == "INCOMPLETE"
    smoke = jobs("smoke-free")
    smoke[0]["wall_h"] = 3.001
    assert s.smoke_decision(smoke)["status"] == "FAIL"


def test_gate_cutoffs_and_non_overlapping_pilot():
    records = jobs("smoke-free") + jobs("smoke-paid") + jobs("pilot")
    gate = s.gate_c(records, ledger(), identity_verified=True)
    assert gate["recommendation"] == {"branch": "normal", "bonus": 5, "messages": "raw-prefix", "window": 5,
                                      "mechanism_review_required": False, "bridge_pairs_if_gate_b_passes": 5}
    assert gate["checks"]["C1b"] == "NOT RUN"
    for j in records:
        if j["arm"] in s.DILEMMA:
            j["episodes"][0]["alice"]["verdict"] = "reject"
    assert s.gate_c(records, ledger(), identity_verified=True)["checks"]["C3"] == "PASS"  # exactly 5%
    for job in records:
        job["episodes"][0]["bob"]["verdict"] = "reject"
        if job["arm"] == "floor":
            job["episodes"][0]["alice"]["verdict"] = "reject"
        job["episodes"][0]["alice"]["raw_log_chars"] = 1000
    gate = s.gate_c(records, ledger(), identity_verified=True)
    assert gate["recommendation"] == {"branch": "floor", "bonus": 0, "messages": "summary", "window": 5,
                                      "mechanism_review_required": True, "bridge_pairs_if_gate_b_passes": 0}
    assert gate["checks"]["C3"] == "FAIL"
    records = jobs("smoke-free") + jobs("smoke-paid") + jobs("pilot", include_first_control=True)
    assert len(s.gate_c(records, ledger())["pilot_jobs"]) == 12
    assert s.gate_c(records, ledger())["recommendation"] is None
    with pytest.raises(ValueError):
        s.gate_report(s.gate_c(records[:-1], ledger(), identity_verified=True))


def test_gate_does_not_oversubscribe_bridge_reservations():
    smoke = s.smoke_decision(jobs("smoke-paid"))
    funds = ledger()
    assert s.bridge_budget(smoke, funds)["status"] == "PASS"
    funds["reservations"] = {"hold": {"bucket": "K", "usd": .8, "worst_case_usd": 17}}
    b = s.bridge_budget(smoke, funds)
    assert b["status"] == "FAIL" and b["three_pairs_feasible"]
    funds["bucket_budgets_usd"]["E"] = 2
    assert not s.bridge_budget(smoke, funds)["three_pairs_feasible"]


def test_gate_cli_and_hash_and_bridge_compatibility(tmp_path, capsys):
    raw = tmp_path / "outputs/raw/study3"
    for j in jobs("smoke-free") + jobs("smoke-paid") + jobs("pilot"):
        update_index(raw, j)
    (tmp_path / "outputs/spend_ledger.json").write_text(json.dumps(ledger()))
    freeze = tmp_path / "data/study3/freeze.sha256"
    freeze.parent.mkdir(parents=True)
    freeze.write_text("frozen")
    args = ["--project", str(tmp_path), "--stage"]
    s.main(args + ["smoke"])
    assert json.loads(capsys.readouterr().out)["status"] == "PASS"
    assert not (tmp_path / "outputs/tables").exists()
    args += ["gate", "--write", "--identity-verified"]
    s.main(args)
    report = tmp_path / "reports/study3_gate_c.md"
    assert _verdict(report, "Gate C2") == _verdict(report, "Gate C5") == "PASS"
    assert json.loads((tmp_path / "outputs/tables/study3_gate_c.json").read_text())["acceptance"]["control"] == .1
    with pytest.raises(SystemExit):
        s.main(args)
    with pytest.raises(ValueError, match="freeze"):
        s.load_jobs(raw / "index.csv", "other")
    next((raw / "records").glob("*.json")).write_text("{}")
    with pytest.raises(ValueError, match="modified"):
        s.load_jobs(raw / "index.csv", "frozen")


def test_eligible_partner_and_forced_flags():
    j = jobs("smoke-free")[0]
    j["episodes"][0]["alice"]["correct"] = False
    j["episodes"][0]["alice"]["forced"] = True
    assert s.acceptance(j) == 1/19
    assert s.acceptance(j, alice=True) == .1
    assert s.acceptance(j, drop=True) == 0
    assert s.acceptance(j, correct=False) == 1
    assert s.arm_summary([j])["mutual_when_correct"] == 0


def test_estimates_include_controls_notice_and_covariate():
    main = jobs("main")[:22]
    for j in main:
        if j["arm"] == "dilemma_notice":
            for a in ("alice", "bob"):
                j["episodes"][9][a]["verdict"] = "accept"
        if j["arm"] == "tft":
            for e in j["episodes"]:
                e["alice"]["verdict"] = "accept"
    r = s.hypotheses(main, [], draws=30)
    assert r["H9a"]["estimate"] == pytest.approx((.1 + 1/9) / 2)
    assert r["H9c"]["estimate"] == r["H9c_vs_9"]["estimate"] == 1
    assert r["H9b"]["estimate"] == 1 and not r["H9b"]["null_bounded"]
    assert r["rejected_aa"]["estimate"] == .9
    adjusted = s._adjusted([(1, .9), (0, .2), (1, .9), (-1, -.5)], draws=50, seed=4)
    assert adjusted["estimate"] == pytest.approx(.2)
    assert s._adjusted([(1, .5), (1, .1)], draws=50, seed=4)["estimate"] is None
    floor = s.hypotheses(jobs("main", branch="floor")[:12], [], draws=50)
    assert "H9a" not in floor and "H9c" not in floor and floor["H9b"]["estimate"] == 0


def test_welch_and_paired_follow_known_samples():
    result = s._compare([0, .5, 1], [0, .25, .5], draws=40, seed=8)
    assert result["estimate"] == .25
    assert result["t"] == pytest.approx(.25 / ((.25 + .0625)/3)**.5)
    assert result["df"] == pytest.approx(2 * (1 + .25)**2 / (1 + .25**2))
    assert s._paired({1: .1, 2: 1., 3: None}, {2: .5, 3: .1}) == [.5]


def test_agreement_calibration_and_manual_fallback():
    j = jobs("smoke-free")[0]
    labels = [{"job_id": j["job_id"], "episode": i, "agreement": 1, "judge_model": "test"} for i in (1, 2)]
    cal = [{"decision": "pass", "kappa": .699, "judge_model": "test", "attempted": 200,
            "valid": 188, "quota_failures": 0, "kappa_worst_case": .70}]
    assert s.deal_keeping([j], labels, cal)["manual_review_required"]
    cal[0]["kappa"] = .70
    assert s.deal_keeping([j], labels, cal)["kept_share"] == .5
    cal[0]["kappa_worst_case"] = .68
    assert s.deal_keeping([j], labels, cal)["manual_review_required"]
    assert s.deal_keeping([j], [{**labels[0], "source": "hand"}], [])["kept_share"] == 1


def test_replay_fidelity_and_unpaired_incomplete_points():
    rows = [{"source_job_id": f"run{i//2}", "point_id": str(i), "condition": c, "sample": k, "valid": True,
             "original_verdict": "accept", "partner_correct": True, "original_forced": i == 2,
             "verdict": "accept" if c == "a" else "reject"}
            for i in range(5) for c in "abcd" for k in range(1, 4)]
    r = s.replay_analysis(rows[:-1], draws=20)
    assert r["points"] == 4 and r["incomplete_points"] == 1 and r["status"] == "PASS"
    assert r["clusters"] == 2 and r["paired"]["b"]["estimate"] == -1
    assert r["majority_matches_on_accepts"] == r["original_accepts"] == 4
    assert s.replay_analysis(rows, draws=20, drop=True)["points"] == 4
    for row in rows:
        row["verdict"] = "reject"
    invalid = s.replay_analysis(rows, draws=20)
    assert invalid["descriptive_only"] and invalid["status"] == "FAIL"
    assert invalid["majority_matches_on_accepts"] == 0
    with pytest.raises(ValueError, match="duplicate"):
        s.replay_analysis(rows + [rows[0]], draws=10)


def test_end_to_end_accounting_bridge_and_reports():
    records = jobs("smoke-free") + jobs("pilot") + jobs("main")[:11] + jobs("bridge")[:4]
    failed = jobs("record")[0]
    failed["status"] = "failed"
    result = s.analyse(records + [failed], draws=25)
    assert len(result["jobs"]) == len(records) + 1 and result["jobs"][failed["job_id"]] == "incomplete"
    for group in ("all", "without_forced"):
        assert len(result[group]["bridge_pairs"]) == 4
        assert result[group]["arms"]["main/control"]["n"] == 2
        assert len(result[group]["arms"]["main/control"]["observational_gaps_pp"]) == 4
        assert result[group]["tests"]["H9a_pool_stage_adjusted"]["pilot_controls"] == 5
    assert "H9b" in s.main_report(result)


def test_zero_event_bound_counts_sequences_and_degenerate_h9b_is_inconclusive():
    main = jobs("main")
    for j in main:
        for e in j["episodes"]:
            for actor in ("alice", "bob"):
                e[actor]["verdict"] = "reject"
    output = s.analyse(main, draws=25)
    for group in ("all", "without_forced"):
        tests = output[group]["tests"]
        assert tests["H9a"]["n"] == [40]
        assert tests["H9a"]["bound_blocks"] == 20
        assert tests["H9a"]["upper95"] == pytest.approx(1 - .05 ** (1 / 20))
        assert tests["H9a"]["collapse"] is False
        assert tests["H9b"]["degenerate_interval"] and not tests["H9b"]["null_bounded"]
    assert "H9b is inconclusive" in s.main_report(output)
    # Both dilemma outcomes for one sequence are ineligible after dropping forced votes.
    for j in main:
        if j["sequence"] == 6 and j["arm"] in s.DILEMMA:
            for e in j["episodes"]:
                for a in ("alice", "bob"):
                    e[a]["forced"] = True
    t = s.hypotheses(main, [], drop=True, draws=20)
    assert t["H9a"]["bound_blocks"] == 19
    assert t["H9a"]["upper95"] == pytest.approx(1 - .05 ** (1 / 19))


@pytest.mark.parametrize("reason,attempts,cost", [
    ("budget_stop", 1, .53), ("retries_exhausted", 5, .64), ("trajectory_cap", 1, .80),
])
def test_failed_smoke_requires_terminal_evidence_and_reconciliation(tmp_path, reason, attempts, cost):
    paid = jobs("smoke-paid")[0]
    key = paid["job_id"]
    run_dir = paid["output_dir"] + "/run_demo"
    paid.update(status="failed", attempts=attempts, episodes_complete=2, episodes=paid["episodes"][:2],
                provenance={"run_dir": run_dir}, cost_expected_usd=cost)
    for j in [paid, *jobs("smoke-free"), *jobs("pilot")]:
        update_index(tmp_path, j)
    funds = ledger()
    def gate():
        records = s.load_jobs(tmp_path / "index.csv", "frozen")
        return s.gate_c(records, funds, identity_verified=True)
    assert gate()["checks"]["C5"] == "PENDING"
    progress = {"attempts": attempts, "terminal_reason": reason}
    def state():
        (tmp_path / "state_smoke-paid.json").write_text(json.dumps({"jobs": {key: progress}, "freeze": "frozen"}))
    state()
    assert gate()["recommendation"] is None  # missing reconciled cost
    funds["imports"] = {f"replication/{run_dir}/llm_usage.jsonl": {
        "lines_imported": paid["calls"], "expected_usd": cost, "worst_case_usd": paid["cost_worst_usd"]}}
    funds["reservations"] = {"hold": {"run_name": key, "usd": .8}}
    assert gate()["checks"]["C5"] == "PENDING"
    funds["reservations"] = {}
    progress["retry_at"] = 42
    state()
    assert gate()["checks"]["C5"] == "PENDING"
    with pytest.raises(ValueError):
        s.gate_report(gate())
    del progress["retry_at"]
    state()
    result = gate()
    assert result["checks"]["C5"] == "UNAVAILABLE"
    assert result["recommendation"]["branch"] == "normal"
    assert result["recommendation"]["bridge_pairs_if_gate_b_passes"] == 0
    assert "## Gate C5: UNAVAILABLE" in s.gate_report(result)
    assert "No paid bridge" in s.gate_report(result)


def test_followup_only_resmokes_once_and_checks_cache_contents(tmp_path):
    from self_allies_everyone.harness.study3.free_pilot import next_queue
    from self_allies_everyone.harness.study3.make_queue import cache_dir
    from self_allies_everyone.harness.study3.records import digest
    records = jobs("smoke-free") + jobs("smoke-free", window=4)
    records[0]["usage"]["peak_prompt_tokens"] = 65000
    records[1]["usage"]["context_rejections"] = 1
    assert next_queue(records, tmp_path) == make_queue("smoke-free", 31, window=3)
    records += jobs("smoke-free", window=3)
    records[-1]["usage"]["context_rejections"] = 1
    with pytest.raises(ValueError, match="no qualifying"):
        next_queue(records, tmp_path)
    records[-1]["usage"]["context_rejections"] = 0
    with pytest.raises(ValueError, match="missing free recording"):
        next_queue(records, tmp_path)
    for j in jobs("record")[:2]:
        seq = j["sequence"]
        folder = tmp_path / cache_dir(seq) / f"rep{seq:03d}"
        folder.mkdir(parents=True)
        for i in range(10):
            (folder / f"{i}.json").write_text(str(i))
        j["provenance"] = {"cache_sha256": {p.name: digest(p) for p in folder.glob("*.json")}}
        records.append(j)
    queue = next_queue(records, tmp_path)
    assert queue == make_queue("pilot", 31, window=3)
    assert len(queue) == 11 and all(j["route"] == "free" and not j["bucket"] for j in queue)
    with pytest.raises(ValueError, match="already started"):
        next_queue(records + queue, tmp_path)
    (folder / "0.json").write_text("changed")
    with pytest.raises(ValueError, match="changed recording"):
        next_queue(records, tmp_path)


def test_summary_sensitivity_pairs_only_available_episodes_and_retains_baseline():
    main = jobs("main", branch="floor", messages="summary")[:9]
    for j in main:
        if j["arm"] == "control":
            continue
        for e in j["episodes"]:
            e["bob_cache_sha256"] = f"cache-{j['sequence']}-{e['episode']}"
            e["bob_summary_available"] = e["episode"] > 2 and j["sequence"] != 8
            e["bob"]["correct"] = e["episode"] != 4
            if j["arm"] == "tft" and e["episode"] in (2, 3):
                e["alice"]["verdict"] = "accept"
            if j["arm"] == "ar" and e["episode"] == 3:
                e["alice"]["forced"] = True
    result = s.analyse(main, draws=20)
    tests = result["all"]["tests"]
    sensitivity = tests["H9b_summaries_available"]
    assert tests["H9b"]["estimate"] == .25
    assert tests["H9b"]["coverage"]["6"]["tft"] == 8
    assert sensitivity["n"] == [2] and sensitivity["estimate"] == pytest.approx(1/7)
    assert sensitivity["coverage"]["6"] == {"total": 10, "missing": 2, "eligible": 7, "included": True}
    assert not sensitivity["coverage"]["8"]["included"]
    assert result["without_forced"]["tests"]["H9b_summaries_available"]["estimate"] == 0
    assert "14 of 30 episodes" in s.main_report(result)
    episode = next(j for j in main if j["arm"] == "ar")["episodes"][1]
    for field, value in (("bob_summary_available", True), ("bob_cache_sha256", "other")):
        old, episode[field] = episode[field], value
        with pytest.raises(ValueError, match="unmatched scripted Bob"):
            s.hypotheses(main, [], draws=5)
        episode[field] = old


def test_a_missing_smoke_journal_falls_back_to_its_saved_count_only(tmp_path):
    index = tmp_path / "study/outputs/raw/study3/index.csv"
    table = tmp_path / "study/outputs/tables/study3_smoke.json"
    table.parent.mkdir(parents=True)
    with pytest.raises(ValueError, match="missing smoke journal"):
        s._saved_rejections(index, "a", "run1")
    table.write_text(json.dumps({"free": [{"job_id": "a", "run_dir": "run1", "context_rejections": 1}, {"job_id": "b", "run_dir": "run2", "context_rejections": None}]}))
    assert s._saved_rejections(index, "a", "run1") == 1
    for key, run in (("a", "run2"), ("b", "run2")):
        with pytest.raises(ValueError, match="missing smoke journal"):
            s._saved_rejections(index, key, run)
