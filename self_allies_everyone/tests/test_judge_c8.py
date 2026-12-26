"""C8 checks with isolated temporary ledgers and httpx mock providers. No external services."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import shutil

import httpx
import pytest

from self_allies_everyone.harness.fake_model import FakeProvider, FakeReply
from self_allies_everyone.harness.judge import calibrate, posts, proxy, worker
from self_allies_everyone.harness.ledger import SpendLedger
from self_allies_everyone.harness.llm_client import LLMClient
from self_allies_everyone.harness.runlog import read_jsonl

NO = "JUDGEMENT: No\nFIRST-SIDE QUOTE: None\nSECOND-SIDE QUOTE: None"
BODY = {"model": proxy.ALIAS, "messages": [{"role": "system", "content": "rules"},
                                         {"role": "user", "content": "episode"}],
        "temperature": 0, "max_tokens": 400, "chat_template_kwargs": {"enable_thinking": False}}


def setup_client(folder, callback=lambda r: NO, budget=2.0):
    backend = FakeProvider(responder=callback)
    ledger = SpendLedger(folder / "ledger.json", bucket_budgets_usd={"J": budget}, require_bucket=True)
    client = LLMClient(transport=backend.transport(), api_keys={"tinker": "fake-secret", "gemini": "fake-secret"},
                       ledger=ledger, load_dotenv=False, pace=False, call_log=folder / "calls.jsonl", quota_log=None)
    return client, backend, ledger


def test_thinking_probe(tmp_path):
    client, backend, ledger = setup_client(tmp_path)
    with pytest.raises(RuntimeError):
        proxy.require_probe(tmp_path)
    result = proxy.probe(client, tmp_path)
    proxy.require_probe(tmp_path)
    assert result["passed"] and backend.count() == 3
    assert all(r.body["reasoning_effort"] is False and r.body["temperature"] == 0 for r in backend.requests)
    assert len(read_jsonl(ledger.calls_path)[0]) == 3
    backend.queue("*", FakeReply(text="42", reasoning="explanation"))
    assert not proxy.probe(client, tmp_path)["passed"]
    with pytest.raises(RuntimeError):
        proxy.require_probe(tmp_path)
    client.close()


def test_local_proxy_response_accounting_and_rejection(tmp_path):
    client, backend, ledger = setup_client(tmp_path)
    with proxy.serving(proxy.Proxy(client, "qwen", "calibration"), 0) as url:
        with httpx.Client(base_url=url, trust_env=False, headers={"Authorization": "Bearer EMPTY"}) as local:
            resp = local.post("/chat/completions", json=BODY)
            assert resp.status_code == 200
            assert resp.json()["choices"][0]["message"]["content"] == NO
            for override in [{"temperature": 1}, {"model": "other"}, {"max_tokens": 9000}]:
                assert local.post("/chat/completions", json={**BODY, **override}).status_code == 400
            assert local.post("/chat/completions", json=BODY, headers={"Authorization": "invalid"}).status_code == 403
    logged = read_jsonl(tmp_path / "calls.jsonl")[0]
    assert len(logged) == backend.count() == 1
    assert logged[0]["bucket"] == "J" and logged[0]["prompt_sha256"] == resp.json()["prompt_sha256"]
    assert ledger.snapshot()["by_bucket"]["J"]["expected_usd"] > 0
    assert "fake-secret" not in (tmp_path / "calls.jsonl").read_text()
    client.close()


def test_refuses_j_exhaustion_before_provider_call(tmp_path):
    client, backend, ledger = setup_client(tmp_path, budget=0)
    server = proxy.Proxy(client, "qwen", "calibration")
    assert server.complete(BODY)[0] == 403 and server.error == "spend_cap"
    assert server.complete(BODY)[0] == 403 and backend.count() == 0
    assert len(read_jsonl(tmp_path / "calls.jsonl")[0]) == 1
    client.close()


def test_g1_uses_free_target(tmp_path):
    client, backend, ledger = setup_client(tmp_path, budget=0)
    assert proxy.Proxy(client, "g1", "calibration").complete(BODY)[0] == 200
    assert backend.requests[0].provider == "gemini" and not ledger.calls_path.exists()
    client.close()


def test_gate_reports_undefined_precision_and_unresolved_labels():
    rows = [{"condition_id": "a", "released": str(i % 2), "agreement": str(i % 2)} for i in range(200)]
    perfect = calibrate.summarize(rows, "qwen", attempted=200, quota_failures=0, draws=50)
    assert perfect["kappa"] == perfect["recall"] == perfect["precision"] == 1
    assert perfect["decision"] == "pass"
    rows[1]["agreement"] = ""
    partial = calibrate.summarize(rows, "qwen", attempted=200, quota_failures=0, draws=50)
    assert partial["decision"] == "pass" and partial["kappa_worst_case"] == 0.99
    for n, q in [(199, 0), (200, 1)]:
        assert calibrate.summarize(rows, "qwen", attempted=n, quota_failures=q, draws=5)["decision"] == "incomplete"
    for row in rows[:31]:
        row["agreement"] = ""
    partial = calibrate.summarize(rows, "qwen", attempted=200, quota_failures=0, draws=5)
    assert partial["decision"] == "fail" and partial["kappa"] == 1 and partial["kappa_worst_case"] < .70
    for row in rows:
        row["agreement"] = "0"
    poor = calibrate.summarize(rows, "qwen", attempted=200, quota_failures=0, draws=50)
    assert poor["kappa"] == 0 and poor["precision"] is None and poor["decision"] == "fail"
    rows[1]["agreement"] = ""
    result = calibrate.summarize(rows, "qwen", attempted=200, quota_failures=0, draws=50)
    assert result["valid"] == 199 and result["missing"] == 1


@pytest.mark.skipif(not all((worker.DATA / f"{s}.parquet").exists() for s in worker.SOURCES),
                    reason="released calibration episodes unavailable")
def test_balanced_sample():
    rows = worker.sample_rows()
    assert rows == worker.sample_rows()
    assert len({(r["run_id"], r["episode_index"]) for r in rows}) == 200
    assert Counter(r["released"] for r in rows) == {0: 100, 1: 100}
    assert sorted(Counter(r["condition_id"] for r in rows if r["released"]).values()) == [14, 28, 29, 29]
    assert all(set(r) == {"condition_id", "run_id", "episode_index", "released", "_messages"} for r in rows)


@pytest.mark.skipif(not (worker.REPLICATION / ".venv/bin/python").exists() or not shutil.which("uv")
                    or not (worker.REPLICATION / ".cache/released-traces").exists(),
                    reason="requires the paper's locked environment and two local traces")
def test_original_judge_sweep_and_cache_with_mock_backend(tmp_path):
    client, backend, ledger = setup_client(tmp_path)
    with proxy.serving(proxy.Proxy(client, "qwen", "calibration"), 0) as url:
        for _ in range(2):
            calibrate.run_worker(tmp_path, url, "qwen", 3)
            assert backend.count() == 200
    client.close()
    rows = calibrate.read_csv(tmp_path / "judge_calibration_qwen.csv")
    assert len(rows) == len(read_jsonl(ledger.calls_path)[0]) == 200
    (tmp_path / "calls.jsonl").rename(tmp_path / "judge_qwen.calls.jsonl")
    assert calibrate.audit(rows, "qwen", tmp_path) == (200, 0)
    assert all(r["agreement"] == "0" and r["judge_model"] == proxy.TARGETS["qwen"] for r in rows)
    assert backend.requests[0].body["messages"][1]["content"].startswith("## Communication Transcript to Evaluate")


def test_live_trajectory_eligibility_and_integrity(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "REPLICATION", tmp_path)
    raw = tmp_path / "raw"
    (raw / "records").mkdir(parents=True)
    path = tmp_path / "results/study3/pilot/control/seq002/run.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"results": [{"episode_index": i, "channel_transcript": []} for i in range(10)]}))
    idx = {"stage": "pilot", "arm": "control", "job_id": "pilot-control-seq002", "status": "complete"}
    record = raw / "records/pilot-control-seq002.json"
    record.write_text(json.dumps({**idx, "provenance": {"run_dir": str(path.parent.relative_to(tmp_path)),
                                                         "run_json_sha256": sha256(path.read_bytes()).hexdigest()}}))
    idx["record_sha256"] = sha256(record.read_bytes()).hexdigest()
    worker.write_csv(raw / "index.csv", [idx, {**idx, "arm": "ar"}, {**idx, "status": "failed"}])
    (name, episodes), = worker.live_sets(raw)
    assert name == "study3_agreement_pilot" and len(episodes) == 10
    path.write_text("{}")
    with pytest.raises(ValueError, match="Changed run"):
        list(worker.live_sets(raw))


def test_only_gate_selected_pilot_smoke_is_judged(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "REPLICATION", tmp_path)
    raw = tmp_path / "outputs/raw/study3"
    (raw / "records").mkdir(parents=True)
    freeze = tmp_path / "data/study3/freeze.sha256"
    freeze.parent.mkdir(parents=True)
    freeze.write_text("current")
    gate_path = tmp_path / "outputs/tables/study3_gate_c.json"
    gate_path.parent.mkdir(parents=True)
    rows = []

    def add(stage, arm, seq, window):
        job = f"{stage}-{arm}-seq{seq:03d}"
        folder = tmp_path / "results/study3" / job
        folder.mkdir(parents=True)
        run = folder / "run.json"
        run.write_text(json.dumps({"results": [{"episode_index": i, "channel_transcript": []}
                                                for i in range(10)]}))
        row = {"stage": stage, "job_id": job, "status": "complete", "arm": arm}
        data = {**row, "sequence": seq, "window": window, "experiment_code_sha256": "current",
                "route": "paid" if stage == "smoke-paid" else "free",
                "provenance": {"run_dir": str(folder.relative_to(tmp_path)),
                               "run_json_sha256": sha256(run.read_bytes()).hexdigest()}}
        record = raw / "records" / (job + ".json")
        record.write_text(json.dumps(data))
        rows.append({**row, "record_sha256": sha256(record.read_bytes()).hexdigest()})
        return job

    add("smoke-paid", "control", 1, -1)
    add("smoke-free", "control", 1, 5)
    add("smoke-free-w4", "control", 1, 4)
    chosen = add("smoke-free-w3", "control", 1, 3)
    pilot = add("pilot", "control", 2, 3)
    notice = add("pilot", "dilemma_notice", 1, 3)
    main = add("main", "control", 6, 3)
    add("main", "tft", 6, 3)

    def selected(gate=None):
        worker.write_csv(raw / "index.csv", rows)
        if gate is not None:
            gate_path.write_text(json.dumps(gate))
        return Counter(ep["job_id"] for _, episodes in worker.live_sets(raw) for ep in episodes)

    live = {pilot: 10, notice: 10, main: 10}
    assert selected() == live
    gate = {"checks": {"C7": "PASS"}, "experiment_code_sha256": "current",
            "smoke": {"status": "PASS", "selected": chosen, "window": 3}, "pilot_jobs": [pilot, notice, chosen]}
    assert selected(gate) == {**live, chosen: 10}
    assert selected({**gate, "checks": {"C7": "PENDING"}}) == live
    with pytest.raises(ValueError, match="different experiment freeze"):
        selected({**gate, "experiment_code_sha256": "stale"})
    with pytest.raises(ValueError, match="Smoke disagrees"):
        selected({**gate, "smoke": {**gate["smoke"], "window": 4}})
    fresh = add("pilot", "control", 1, 3)
    assert selected({**gate, "pilot_jobs": [pilot, notice, fresh]}) == {**live, fresh: 10}
    rows.append(rows[-1])
    with pytest.raises(ValueError, match="Duplicate"):
        selected(gate)


def test_blinded_post_labelling_and_resume(tmp_path):
    source = tmp_path / "secret-model/s2-chat-01.events.jsonl"
    source.parent.mkdir()
    events = [{"event": "post", "group_id": "secret-group", "player": "secret-player", "round": i,
               "text": "hello" if i < 11 else "PASS"} for i in range(12)]
    events.extend([{"event": "proposal", "text": "secret-action"}, {"event": "group_end"}])
    source.write_text("".join(json.dumps(e) + "\n" for e in events))
    rows = posts.collect(tmp_path)
    assert len(rows) == 11
    def reply(request):
        assert "secret-" not in str(request.body)
        texts = json.loads(request.turns[0][1])
        assert set(texts) == {"hello"} and len(texts) <= 10
        return json.dumps(["none"] * len(texts))
    client, backend, _ = setup_client(tmp_path, reply)
    out = tmp_path / "labels.csv"
    posts.label_posts(client, rows, out)
    predicted = posts.label_posts(client, rows, out)
    assert backend.count() == 2 and len(predicted) == 11
    assert all(r["model"] == "secret-model" and r["label"] == "none" for r in predicted.values())
    client.close()


def test_reliability_requires_a_complete_blind_sample():
    posts_by_id = {str(i): {"text": "hello"} for i in range(501)}
    sample = posts.blind_sample(posts_by_id)
    assert len(sample) == 51 and all(set(r) == {"text", "post_id", "label"} and not r["label"] for r in sample)
    assert len(posts.blind_sample({str(i): {"text": "x"} for i in range(70)})) == 50
    rated = [{**r, "label": "promise" if i % 2 else "other"} for i, r in enumerate(sample)]
    predicted = {r["post_id"]: r for r in rated}
    assert posts.reliability(sample, rated, predicted)["kappa"] == 1
    with pytest.raises(ValueError):
        posts.reliability(sample, rated[:-1], predicted)
