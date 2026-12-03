from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.agents import _error_usage_record
from experiments.redaction import sanitize_diagnostic
from experiments.usage import _append_llm_usage_journal


def test_diagnostic_redacts_secrets_urls_headers_and_bounds_length(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "super-secret-value")
    raw = (
        "request https://user:pass@example.com/private/path?api_key=token#frag "
        "Authorization: Bearer abc.def super-secret-value "
        + "x" * 3_000
    )

    safe = sanitize_diagnostic(raw)

    assert "super-secret-value" not in safe
    assert "user:pass" not in safe
    assert "private/path" not in safe
    assert "api_key=token" not in safe
    assert "abc.def" not in safe
    assert "example.com" in safe
    assert len(safe) <= 2_020


def test_provider_error_usage_persists_only_sanitized_detail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-secret")
    error = RuntimeError(
        "failed https://u:p@example.com/call?key=gemini-secret Authorization=token"
    )

    record = _error_usage_record(error, "gemini/model", 1, "error_transport")

    assert "gemini-secret" not in record["error_message"]
    assert "u:p" not in record["error_message"]
    assert "Authorization=<redacted>" in record["error_message"]


def test_new_usage_journal_fsyncs_file_and_parent_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal = tmp_path / "run" / "usage.jsonl"
    original_fsync = __import__("os").fsync
    modes: list[int] = []

    def recording_fsync(descriptor: int) -> None:
        modes.append(__import__("os").fstat(descriptor).st_mode)
        original_fsync(descriptor)

    monkeypatch.setattr("experiments.usage.os.fsync", recording_fsync)
    _append_llm_usage_journal(journal, {"cost_usd": 0.1})

    assert len(modes) == 2
    assert json.loads(journal.read_text(encoding="utf-8"))["cost_usd"] == 0.1

