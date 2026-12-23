from __future__ import annotations

import json
from pathlib import Path

from self_allies_everyone.harness.runlog import (
    JsonlWriter,
    ResumeState,
    latest_by_key,
    load_json,
    read_jsonl,
    relpath,
    sample_key,
    summarize_samples,
    write_json_atomic,
)


def test_writer_appends_and_reader_reads(tmp_path):
    path = tmp_path / "raw" / "run.jsonl"
    writer = JsonlWriter(path)
    writer.append({"key": "a::0", "status": "ok"})
    writer.append({"key": "a::1", "status": "failed", "text": "line\nbreak"})
    records, bad = read_jsonl(path)
    assert [r["key"] for r in records] == ["a::0", "a::1"] and bad == []
    assert len(path.read_text().splitlines()) == 2  # newlines inside values are escaped


def test_truncated_last_line_is_skipped_and_repaired(tmp_path):
    path = tmp_path / "run.jsonl"
    path.write_text('{"key": "a::0", "status": "ok"}\n{"key": "a::1", "sta')  # crash mid-write
    records, bad = read_jsonl(path)
    assert [r["key"] for r in records] == ["a::0"] and bad == [2]
    JsonlWriter(path).append({"key": "a::1", "status": "ok"})
    records, bad = read_jsonl(path)
    assert [r["key"] for r in records] == ["a::0", "a::1"] and bad == [2]


def test_latest_record_per_key_wins(tmp_path):
    records = [{"key": "a::0", "status": "failed"}, {"key": "a::1", "status": "ok"}, {"key": "a::0", "status": "ok"}]
    latest = latest_by_key(records)
    assert latest["a::0"]["status"] == "ok" and len(latest) == 2


def test_resume_state_semantics(tmp_path):
    path = tmp_path / "run.jsonl"
    writer = JsonlWriter(path)
    writer.append({"key": sample_key("t", 0), "status": "ok"})
    writer.append({"key": sample_key("t", 1), "status": "malformed"})
    writer.append({"key": sample_key("t", 2), "status": "failed", "error_type": "exhausted_retries"})
    writer.append({"key": sample_key("t", 3), "status": "failed", "error_type": "blocked"})
    writer.append({"key": sample_key("t", 4), "status": "failed", "error_type": "truncated_empty"})
    state = ResumeState.load(path)
    assert state.is_done("t::0") and state.is_done("t::1")
    assert not state.is_done("t::2")  # transient: retried on resume
    assert state.is_done("t::3") and state.is_done("t::4")  # about the prompt/model, not the service
    assert not state.is_done("t::2", retry_failed=True) and state.is_done("t::2", retry_failed=False)
    assert not state.is_done("t::3", retry_all_failed=True)
    assert not state.is_done("t::9")
    assert state.status_counts() == {"ok": 1, "malformed": 1, "failed": 3}


def test_atomic_json_and_relpath(tmp_path):
    path = tmp_path / "prov" / "run.json"
    write_json_atomic(path, {"a": 1, "p": Path("x/y")})
    assert load_json(path) == {"a": 1, "p": "x/y"}
    assert load_json(tmp_path / "missing.json") is None
    assert not relpath(path).startswith("/")  # outside the repo: file name only
    assert relpath(Path(__file__)) == "self_allies_everyone/tests/test_runlog.py"


def test_summarize_counts_calls_once(tmp_path):
    call = {"call_id": "c1", "ok": True, "served_model": "gemini/x", "model_version": "x", "retries": 1,
            "attempts": [{"status": 503, "error_type": "unavailable"}, {"status": 200}],
            "usage": {"prompt_tokens": 10, "output_tokens": 3}, "cost_usd": 0.0, "latency_s": 0.5}
    records = [{"key": "a::0", "status": "ok", "call": call}, {"key": "a::0", "status": "ok", "call": call}]
    summary = summarize_samples(latest_by_key(records), records)
    assert summary["calls"] == 1 and summary["http_attempts"] == 2 and summary["retries"] == 1
    assert summary["attempt_http_status"] == {"503": 1, "200": 1}
    assert summary["usage"]["prompt_tokens"] == 10
    json.dumps(summary)
