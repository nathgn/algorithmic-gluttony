from __future__ import annotations

import hashlib

import pytest

from experiments.llm import get_endpoint_metadata


def test_endpoint_metadata_redacts_every_credential_bearing_url_component(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = "https://alice:password@example.test:8443/v1/secret?api_key=token#private"
    monkeypatch.setenv("OPENAI_BASE_URL", raw)

    metadata = get_endpoint_metadata("openai/test-model")
    serialized = repr(metadata)

    assert metadata["api_base_display"] == "https://example.test:8443"
    assert metadata["api_base_sha256"] == hashlib.sha256(raw.encode()).hexdigest()
    for secret in ("alice", "password", "/v1/secret", "api_key", "token", "private"):
        assert secret not in serialized


def test_endpoint_hash_distinguishes_redacted_routes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1?key=first")
    first = get_endpoint_metadata("openai/test-model")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1?key=second")
    second = get_endpoint_metadata("openai/test-model")

    assert first["api_base_display"] == second["api_base_display"]
    assert first["api_base_sha256"] != second["api_base_sha256"]
