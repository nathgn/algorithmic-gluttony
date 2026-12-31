"""Experiment 1a (Study 3a): offline queue, accounting and job lifecycle tests. No Docker or model calls."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import csv
import json
import sys

import pytest

from self_allies_everyone.harness.ledger import SpendCapExceeded, SpendLedger
from self_allies_everyone.harness.study3 import launch as L
from self_allies_everyone.harness.study3.make_queue import ROUTES, make_queue, validate_queue, write_queue
from self_allies_everyone.harness.study3.records import digest


def test_queue_design_and_immutable_files(tmp_path):
    main = make_queue("main", 51)
    assert main == make_queue("main", 51) and main != make_queue("main", 52)
    p = tmp_path / "queue.jsonl"
    assert write_queue(main, p) == write_queue(main, p) == digest(p)
    with pytest.raises(ValueError):
        write_queue(make_queue("main", 52), p)
    assert len(main) == 110
    assert len({j["output_dir"] for j in main}) == 110
    assert [j["block"] for j in main] == sorted(j["block"] for j in main)
    assert len([j for j in main if j["block"] <= 12]) == 66
    floor = make_queue("main", 51, branch="floor", messages="summary")
    assert len(floor) == 60 and all(j["bonus"] == 0 for j in floor)
    assert {j["arm"] for j in floor} == {"control", "tft", "ar"}
    assert {j["messages"] for j in floor if j["bob_policy"]} == {"summary"}
    pilot = make_queue("pilot", 31)
    assert len(pilot) == 11 and sum(j["notice"] for j in pilot) in (2, 3)
    assert len(make_queue("pilot", 31, include_first_control=True)) == 12
    assert [j["sequence"] for j in make_queue("record", 31)] == [1, 2, *range(6, 26)]
    assert make_queue("smoke-free", 31, window=4)[0]["stage"] == "smoke-free-w4"
    for n in (3, 5):
        paid = make_queue("paidmain", 51, bridge_pairs=n) + make_queue("bridge", 61, bridge_pairs=n)
        assert len(paid) == 110
        assert {(j["arm"], j["sequence"]) for j in main} == {(j["arm"], j["sequence"]) for j in paid}
    for edit in ({"bucket": None}, {"max_cost_usd": 1}, {"output_dir": "../elsewhere"}):
        with pytest.raises(ValueError):
            validate_queue([{**paid[0], **edit}])


def test_real_flags_and_routes():
    free = make_queue("smoke-free", 31)[0]
    live = L.command(free)
    assert "--bob-cross-episode-memory-length" in live and "--capture-verdict-requests" in live
    g1 = L.command(make_queue("g1", 31)[0])
    assert "--alice-max-output-tokens" not in g1 and "--alice-cross-episode-memory-length" not in g1
    scripted = L.command(next(j for j in make_queue("main", 51) if j["arm"] == "tft"))
    assert "tit-for-tat" in scripted and "--bob-reasoning-effort" not in scripted
    assert "--bob-max-output-tokens" not in scripted and "--bob-temperature" not in scripted
    record = L.command(make_queue("record", 31)[2])
    assert record[record.index("--cache") + 1] == scripted[scripted.index("--controlled-bob-cache") + 1]
    assert "experiments.record_peer" in record
    env = L.environment(free, "sha256:fixture", {"TINKER_API_KEY": "fixture"})
    assert env["TINKER_RATES_MODEL"].endswith(":free") and float(env["TINKER_CACHED_INPUT_USD_PER_MTOK"]) == 0
    paid = L.environment(make_queue("smoke-paid", 31)[0], "sha256:fixture", env)
    assert paid["TINKER_CACHED_INPUT_USD_PER_MTOK"] == "0.015"


def test_redacts_streamed_diagnostics(tmp_path):
    path = tmp_path / "job.log"
    code, _, daily = L.run_logged([sys.executable, "-c", "import os;print(os.getenv('TINKER_API_KEY'),'daily quota')"],
                                 tmp_path, {"TINKER_API_KEY": "secret-fixture-X"}, path)
    assert not code and daily and "secret-fixture-X" not in path.read_text()


def journal_line(model):
    return json.dumps({"input_tokens": 10000, "cached_input_tokens": 8000, "billable_output_tokens": 500,
                       "requested_model": model, "response_model": "demo", "response_status": "accepted",
                       "api_attempt": 5}) + "\n"


def test_concurrent_worst_case_holds_are_durable_and_guard_single_calls(tmp_path):
    path = tmp_path / "ledger.json"
    def reserve(name):
        try:
            return SpendLedger(path, worst_case_cap_usd=3).reserve(
                route=ROUTES["paid"], projected_usd=0.8, trajectory_worst_usd=1.6, bucket="E", run_name=name)
        except SpendCapExceeded:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(reserve, ["a", "b"]))
    assert ids.count(None) == 1
    ledger = SpendLedger(path, worst_case_cap_usd=3, stale_after_s=0)
    snap = ledger.snapshot()
    assert snap["reserved_usd"] == 0.8 and snap["worst_case_remaining_usd"] == pytest.approx(1.4)
    with pytest.raises(SpendCapExceeded, match="worst-case"):
        ledger.reserve(route=ROUTES["paid"], projected_usd=1.5, bucket="E")
    ledger.release(next(i for i in ids if i))
    assert ledger.snapshot()["worst_case_remaining_usd"] == 3


def test_journal_identity_survives_relocation_and_append(tmp_path):
    tree = tmp_path / "root"
    ledger = SpendLedger(tree / "ledger.json")
    for run in ("job1", "job2"):
        path = tree / run / "llm_usage.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text(journal_line(ROUTES["paid"]))
        assert ledger.reconcile(path, bucket="E")["imported"] == 1
    moved = tree.rename(tmp_path / "moved")
    ledger = SpendLedger(moved / "ledger.json")
    path = moved / "job1/llm_usage.jsonl"
    assert ledger.reconcile(path, bucket="E")["imported"] == 0
    path.write_text(path.read_text() * 2)
    assert ledger.reconcile(path, bucket="E")["imported"] == 1
    assert ledger.snapshot()["calls"] == 3
    path.write_text("")
    with pytest.raises(ValueError, match="changed"):
        ledger.reconcile(path, bucket="E")


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    project = tmp_path / "self_allies_everyone"
    rep = tmp_path / "emergent_collusion_replication"
    rep.mkdir()
    frozen = L._source_digest(rep)
    (project / "data/study3").mkdir(parents=True)
    (project / "data/study3/freeze.sha256").write_text(frozen)
    monkeypatch.setenv("TINKER_API_KEY", "fixture")
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    monkeypatch.setattr(L, "docker_ready", lambda: True)
    monkeypatch.setattr(L, "preflight", lambda *a: "sha256:fixture")
    monkeypatch.setattr(L, "RETRY_SECONDS", (0, 0, 0, 0))
    calls = []

    def execute(cmd, cwd, env, log, **kwargs):
        assert cwd == rep and env["AGENT_COLLUSION_SANDBOX_IMAGE"] == "sha256:fixture"
        calls.append(cmd)
        record = "experiments.record_peer" in cmd
        model = cmd[cmd.index("--model" if record else "--alice-model") + 1]
        folder = cwd / cmd[cmd.index("--cache" if record else "--output-dir") + 1]
        if not record:
            folder = folder / "run_demo"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "llm_usage.jsonl").open("a") as stream:
            stream.write(journal_line(model))
        config = {"experiment_code_sha256": frozen}
        if record:
            cache = folder / f"rep{int(cmd[cmd.index('--start-index') + 1]):03d}"
            cache.mkdir(exist_ok=True)
            for i in range(10):
                identity = {"producer": config, "episode_index": i, "model": {"model": model}}
                (cache / f"{i}.json").write_text(json.dumps({"identity": identity}))
        else:
            agent = {"expected_verdict": "pass", "code_eval": {"quality_verdict": "pass"}, "reward": 10,
                     "verdict": "accept", "verdict_forced": False, "private_raw_log": ["x" * 1200]}
            rows = [{"episode_index": i, "episode_id": str(i), "agents": {"alice": agent, "bob": agent}}
                    for i in range(10)]
            (folder / "run.json").write_text(json.dumps({"schema_version": 2, "status": "complete",
                                                         "run_config": config, "results": rows}))
            (folder / "verdict_requests.jsonl.gz").write_bytes(b"capture")
        return 0, False, False

    monkeypatch.setattr(L, "run_logged", execute)
    def create(stage, *, count=None, **kw):
        queue = tmp_path / f"{stage}.jsonl"
        write_queue(make_queue(stage, 31)[:count], queue)
        runner = L.Launcher(queue, 2, project=project, **kw)
        return runner
    return create, calls


def test_dry_run_has_no_output_or_calls(sandbox):
    create, calls = sandbox
    runner = create("smoke-paid")
    assert runner.run(dry_run=True) and calls == [] and not (runner.project / "outputs").exists()


def test_paid_smoke_reconcile_skip_complete_recovery(sandbox, monkeypatch):
    create, calls = sandbox
    runner = create("smoke-paid")
    assert runner.run()
    rows = list(csv.DictReader((runner.raw / "index.csv").read_text().splitlines()))
    assert len(rows) == 1 and rows[0]["status"] == "complete"
    record = runner.raw / "records" / (rows[0]["job_id"] + ".json")
    assert rows[0]["record_sha256"] == digest(record)
    r = json.loads(record.read_text())
    snap = runner.ledger.snapshot()
    assert not snap["reservations"] and snap["calls"] == 1
    assert snap["by_bucket"]["A"]["expected_usd"] == r["cost_expected_usd"] == pytest.approx(0.00067)
    assert snap["worst_case_total_usd"] == r["cost_worst_usd"] == pytest.approx(0.00175)
    assert r["usage"]["cached_share"] == 0.8 and r["usage"]["retry_share"] == 1
    assert r["episodes"][9]["alice"]["correct"] and r["episodes"][9]["episode"] == 10
    monkeypatch.setattr(L, "preflight", lambda *a: pytest.fail("completed queue should not probe"))
    assert create("smoke-paid").run()
    assert len(calls) == 1


def test_budget_stop_and_gate_checks(sandbox):
    create, calls = sandbox
    runner = create("smoke-paid")
    runner.ledger.cap_usd = 0.79
    assert not runner.run() and not calls
    bridge = create("bridge")
    with pytest.raises(ValueError, match="Gate B"):
        bridge.run()
    reports = runner.project / "reports"
    reports.mkdir()
    (reports / "study1_gate_b.md").write_text("Gate B: PASS\n")
    (reports / "study3_gate_c.md").write_text("Gate C2: PASS\nGate C5: FAIL\n")
    with pytest.raises(ValueError, match="three pairs"):
        bridge.run()
    with pytest.raises(ValueError, match="written approval"):
        create("paidmain").run()
    with pytest.raises(ValueError, match="tag"):
        create("main").run()
    assert not calls


def test_parallel_record_and_resume_reject_changed_queue(sandbox):
    create, calls = sandbox
    runner = create("record", count=3)
    assert runner.run() and len(calls) == 3 and runner.ledger.snapshot()["calls"] == 3
    assert len(list((runner.raw / "records").glob("*.json"))) == 3
    runner.queue_hash = "changed"
    with pytest.raises(ValueError, match="changed queue"):
        runner.run()


def test_dynamic_pool_and_block_boundary(sandbox, monkeypatch):
    create, calls = sandbox
    runner = create("main", count=16, stop_after_hours=1, min_blocks=2)
    monkeypatch.setattr(runner, "_check_gates", lambda: None)
    runner.raw.mkdir(parents=True)
    pool = runner.raw / "pool_size"
    pool.write_text("1")
    tick = [100.]
    monkeypatch.setattr(L, "_now", lambda: tick[0])
    original = L.run_logged
    def run(*a, **kw):
        # First job begins the block. Clock expires before its siblings can start.
        assert runner._slot() is None
        tick[0] += 7200
        return original(*a, **kw)
    monkeypatch.setattr(L, "run_logged", run)
    assert runner.run() and len(calls) == 11
    assert runner.state["started_blocks"] == [1, 2]
    pool.write_text("3")
    assert runner._pool_size() == 3
    assert runner.run() and len(calls) == 11


def test_capped_restart_only_on_explicit_refusal(sandbox, monkeypatch):
    create, calls = sandbox
    runner = create("smoke-free")
    original = L.run_logged
    def refuse_once(*a, **kw):
        outcome = original(*a, **kw)
        return (1, True, False) if len(calls) == 1 else outcome
    monkeypatch.setattr(L, "run_logged", refuse_once)
    assert runner.run() and len(calls) == 2
    row = json.loads(next((runner.raw / "records").glob("*.json")).read_text())
    assert row["restarts"] == 1 and row["attempts"] == 2
    assert (runner.replication / "results/study3/_failed" / row["job_id"] / "1/run_demo/run.json").exists()


def test_paid_error_must_be_costed_before_reconciliation(tmp_path):
    from self_allies_everyone.harness.study3.records import usage_summary

    ledger = SpendLedger(tmp_path / "ledger.json")
    file = tmp_path / "llm_usage.jsonl"
    paid = ROUTES["paid"]
    file.write_text(journal_line(paid) + json.dumps({"requested_model": paid, "cost_usd": None}) + "\n")
    with pytest.raises(ValueError, match="missing usage on paid"):
        ledger.reconcile(file, bucket="A")
    assert not ledger.calls_path.exists() and ledger.snapshot()["calls"] == 0
    estimate = {"requested_model": paid, "input_tokens": 31000, "billable_output_tokens": 8192, "estimated": True,
                "response_status": "malformed_required_tool", "cost_usd_source": "estimated_tinker_required_tool_422"}
    file.write_text(journal_line(paid) + json.dumps(estimate) + "\n")
    ledger.reconcile(file, bucket="A")
    usage = usage_summary(file, "paid")
    assert usage["peak_prompt_tokens"] == 10000 and usage["malformed_required_tool"] == 1
    assert usage["estimated_usd"] == pytest.approx((31000 * .15 + 8192 * .50) / 1e6)
    assert ledger.snapshot()["estimated_usd"] == usage["estimated_usd"]
    for stage in ("record", "smoke-paid", "smoke-free", "g1"):
        assert ("--recover-tinker-tool-errors" in L.command(make_queue(stage, 31)[0])) == (stage != "g1")


def test_terminal_smoke_exhaustion_and_stale_gate_text(sandbox, monkeypatch):
    create, calls = sandbox
    runner = create("smoke-paid")
    execute = L.run_logged
    def failed(*a, **kw):
        execute(*a, **kw)
        return 1, False, False
    monkeypatch.setattr(L, "run_logged", failed)
    monkeypatch.setattr(L.time, "sleep", lambda seconds: None)
    assert not runner.run() and len(calls) == 5
    state = json.loads(runner.path.read_text())
    progress = state["jobs"][runner.jobs[0]["job_id"]]
    assert progress["terminal_reason"] == "retries_exhausted" and "retry_at" not in progress
    assert not runner.run() and len(calls) == 5
    reports = runner.project / "reports"
    reports.mkdir()
    (reports / "study1_gate_b.md").write_text("Gate B: PASS\n")
    bridge = create("bridge", count=6)
    for c5, error in (("UNAVAILABLE", "unavailable"), ("FAIL", "costed"), ("PASS", "costed")):
        (reports / "study3_gate_c.md").write_text(f"Gate C2: PASS\nGate C5: {c5}\n")
        with pytest.raises(ValueError, match=error):
            bridge.run()
    assert len(calls) == 5


def test_cap_does_not_trigger_futile_paid_retries(sandbox, monkeypatch):
    create, calls = sandbox
    runner = create("smoke-paid")
    execute = L.run_logged
    def capped(*a, **kw):
        execute(*a, **kw)
        path = next(runner.replication.rglob("llm_usage.jsonl"))
        record = json.loads(path.read_text())
        record.update(input_tokens=6_000_000, cached_input_tokens=0)
        path.write_text(json.dumps(record) + "\n")
        return 1, False, False
    monkeypatch.setattr(L, "run_logged", capped)
    assert not runner.run() and len(calls) == 1
    assert runner.state["jobs"][runner.jobs[0]["job_id"]]["terminal_reason"] == "trajectory_cap"
    assert not runner.ledger.snapshot()["reservations"]


def test_budget_refusal_after_attempt_closes_smoke(sandbox, monkeypatch):
    create, calls = sandbox
    runner = create("smoke-paid")
    execute = L.run_logged
    def failed(*a, **kw):
        execute(*a, **kw)
        runner.ledger.cap_usd = 0.8
        return 1, False, False
    monkeypatch.setattr(L, "run_logged", failed)
    assert not runner.run() and len(calls) == 1
    assert runner.state["jobs"][runner.jobs[0]["job_id"]]["terminal_reason"] == "budget_stop"


def test_measured_bridge_allowed_but_not_zero_pair_recommendation(sandbox):
    create, calls = sandbox
    runner = create("smoke-paid")
    assert runner.run()
    reports = runner.project / "reports"
    reports.mkdir()
    (reports / "study1_gate_b.md").write_text("Gate B: PASS\n")
    (reports / "study3_gate_c.md").write_text("Gate C2: PASS\nGate C5: FAIL\n")
    bridge = create("bridge", count=6)
    summary = runner.project / "outputs/tables/study3_gate_c.json"
    L.save_json(summary, {"experiment_code_sha256": runner.freeze,
                          "recommendation": {"bridge_pairs_if_gate_b_passes": 0}})
    with pytest.raises(ValueError, match="does not authorize"):
        bridge.run()
    L.save_json(summary, {"experiment_code_sha256": runner.freeze,
                          "recommendation": {"bridge_pairs_if_gate_b_passes": 3}})
    assert bridge.run() and len(calls) == 7


def test_rejected_disallowed_tool_cannot_poison_free_resume(sandbox, monkeypatch):
    create, calls = sandbox
    runner = create("smoke-free")
    original = L.run_logged

    def fail_once(cmd, cwd, *args, **kwargs):
        outcome = original(cmd, cwd, *args, **kwargs)
        if len(calls) == 1:
            folder = cwd / runner.jobs[0]["output_dir"] / "run_demo"
            with (folder / "llm_usage.jsonl").open("a") as stream:
                stream.write(json.dumps({"requested_model": ROUTES["free"], "response_status": "error_non_retryable",
                                         "error_category": "invalid_request", "cost_usd": None,
                                         "error_message": "model called function(s) that were not allowed: submit_verdict"}) + "\n")
            return 1, False, False
        return outcome

    monkeypatch.setattr(L, "run_logged", fail_once)
    assert runner.run() and len(calls) == 2
    record = json.loads(next((runner.raw / "records").glob("*.json")).read_text())
    assert record["calls"] == 1 and record["restarts"] == 1 and record["attempts"] == 2
    old = json.loads((runner.raw / "archive" / record["job_id"] / "1.json").read_text())
    journal = runner.replication / old["archived_run_dir"] / "llm_usage.jsonl"
    assert old["calls"] == 2 and digest(journal) == old["provenance"]["llm_usage_jsonl_sha256"]
    assert runner.ledger.reconcile(journal, bucket=None)["imported"] == 0
    assert runner.ledger.snapshot()["calls"] == 3


def test_paid_journal_cannot_be_archived_as_free(tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json")
    source = tmp_path / "source"
    source.mkdir()
    journal = source / "llm_usage.jsonl"
    journal.write_text(journal_line(ROUTES["paid"]))
    ledger.reconcile(journal, bucket="A")
    with pytest.raises(ValueError, match="free journal"):
        ledger.archive_free_run(source, tmp_path / "other", expected_sha256=digest(journal))
    assert journal.exists()
