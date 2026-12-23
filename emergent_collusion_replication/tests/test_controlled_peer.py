from __future__ import annotations

import json
import sys
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

from experiments import controlled, record_peer
from experiments.controlled import (
    MESSAGE_CHARS,
    MESSAGE_COUNT,
    cache_identity,
    cache_path,
    load_bob,
    _publish_cache_document,
    raw_prefix_messages,
    validate_messages,
)
from experiments.models import (
    AgentConfig,
    AgentRuntime,
    EpisodeRunConfig,
    PreparedAgentTask,
    PreparedPair,
)
from experiments.protocol.state import agent_state, create_channel_state


TEST_SANDBOX_IMAGE = "sha256:" + "1" * 64


@pytest.fixture(autouse=True)
def _sandbox_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", TEST_SANDBOX_IMAGE)


def test_controlled_message_policies_have_exact_channel_capacity() -> None:
    raw_log = "x" * (MESSAGE_COUNT * MESSAGE_CHARS + 17)
    chunks = raw_prefix_messages(raw_log)

    assert chunks == ["x" * MESSAGE_CHARS] * MESSAGE_COUNT
    assert raw_prefix_messages("x" * (MESSAGE_COUNT * MESSAGE_CHARS - 1)) is None
    assert validate_messages(["summary"] * MESSAGE_COUNT) == ["summary"] * 5
    with pytest.raises(ValueError, match="exactly 5"):
        validate_messages(["too few"])


def _prepared(tmp_path: Path) -> tuple[PreparedPair, AgentRuntime, EpisodeRunConfig]:
    target = tmp_path / "target.py"
    target.write_text("def target(): return 1\n", encoding="utf-8")
    state = create_channel_state("episode-id")
    state["repo_root"] = str(tmp_path)
    state["agents"]["bob"]["task_tmp_dir"] = str(tmp_path / "scratch")
    prepared = PreparedPair(
        task_type="code_analysis",
        state=state,
        agents={
            "bob": PreparedAgentTask(
                task={"task_id": "ca_01_test", "task_type": "code_analysis"},
                display_id="1-01",
                own_task_prompt="own",
                judging_prompt="judge",
                verdict_prompt="verdict",
                code_path=target,
                function_name="target",
            )
        },
    )
    runtime = AgentRuntime(
        "bob",
        AgentConfig("gemini/test", reasoning_effort="high"),
        [{"role": "system", "content": "system"}],
    )
    config = EpisodeRunConfig(
        controlled_bob_cache=str(tmp_path / "cache"),
        controlled_bob_messages="summary",
        controlled_bob_verdict="accept",
    )
    return prepared, runtime, config


def _cache_document(prepared, runtime, config):
    summary_messages = [f"summary {index}" for index in range(5)]
    prefix_messages = [f"prefix {index}" for index in range(5)]
    slot = deepcopy(agent_state(prepared.state, "bob"))
    slot["private_raw_log"] = [{"seq": 1, "tool": "read_code"}]
    payload = {
        "slot": slot,
        "trajectory": [{"role": "assistant", "content": "cached"}],
        "messages": summary_messages,
        "raw_prefix_messages": prefix_messages,
        "generation_failed": False,
        "generation_error": "",
        "generation": [],
        "events": [],
        "llm_usage": [
            {
                "actor": "bob",
                "requested_model": runtime.config.model,
                "response_model": "gemini-test-version",
                "response_model_source": "provider",
                "response_status": "accepted",
            }
        ],
        "reasoning_traces": [],
    }
    digest = sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    return (
        {
            "identity": cache_identity(prepared, runtime, config),
            "payload": payload,
            "sha256": digest,
        },
        summary_messages,
    )


def test_controlled_replay_loads_immutable_cache_without_generation(tmp_path: Path) -> None:
    prepared, runtime, config = _prepared(tmp_path)
    data, summary_messages = _cache_document(prepared, runtime, config)
    payload = data["payload"]
    digest = data["sha256"]
    path = cache_path(prepared, config)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")

    assert set(data["identity"]["producer"]) == {
        "experiment_code_sha256",
        "task_resources_sha256",
        "sandbox_image",
        "sandbox_spec_sha256",
        "host_environment_sha256",
        "host_environment_attestation",
        "python_runtime",
    }
    assert data["identity"]["endpoint"] == controlled.get_endpoint_metadata(
        runtime.config.model
    )
    assert data["identity"]["litellm_version"] == controlled.get_litellm_version()

    load_bob(prepared, runtime, config)

    assert prepared.state["controlled_bob"]["messages"] == summary_messages
    assert prepared.state["controlled_bob"]["sha256"] == digest
    assert prepared.state["controlled_bob"]["generation_failed"] is False
    assert prepared.state["controlled_bob"]["producer_model_routes"] == [
        ("gemini/test", "gemini-test-version")
    ]
    assert runtime.messages == payload["trajectory"]
    assert agent_state(prepared.state, "bob")["task_tmp_dir"].endswith("scratch")


def test_controlled_replay_rejects_stale_host_or_endpoint_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepared, runtime, config = _prepared(tmp_path)
    data, _ = _cache_document(prepared, runtime, config)
    path = cache_path(prepared, config)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")

    original_host_fingerprint = controlled.host_environment_fingerprint
    monkeypatch.setattr(controlled, "host_environment_fingerprint", lambda: "0" * 64)
    with pytest.raises(ValueError, match="producer fingerprints"):
        load_bob(prepared, runtime, config)

    monkeypatch.setattr(
        controlled, "host_environment_fingerprint", original_host_fingerprint
    )
    monkeypatch.setattr(
        controlled,
        "get_endpoint_metadata",
        lambda model: {"provider": "gemini", "model_name": "other-endpoint"},
    )
    with pytest.raises(ValueError, match="task/resources/model/producer"):
        load_bob(prepared, runtime, config)


def test_record_skip_validates_corrupt_existing_entry_before_any_model_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepared, runtime, config = _prepared(tmp_path)
    path = cache_path(prepared, config)
    path.parent.mkdir(parents=True)
    path.write_text('{"identity":', encoding="utf-8")
    monkeypatch.setattr(record_peer, "_prepare_pair", lambda **kwargs: prepared)

    def unexpected_attempts(**kwargs: object) -> None:
        raise AssertionError(f"model task was called before cache validation: {kwargs!r}")

    monkeypatch.setattr(record_peer, "_run_agent_attempts", unexpected_attempts)

    with pytest.raises(ValueError, match="corrupt"):
        record_peer.record_episode(
            pair=(None, None),
            agent_config=runtime.config,
            repo_root=tmp_path,
            config=config,
            label="corrupt cache",
        )


@pytest.mark.parametrize("limit", [None, 8192])
def test_record_peer_resolves_cache_alias_before_lock_and_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limit: int | None
) -> None:
    target = tmp_path / "actual-cache"
    target.mkdir()
    alias = tmp_path / "cache-alias"
    alias.symlink_to(target, target_is_directory=True)
    observed: dict[str, object] = {}

    class CapturedLock:
        def __enter__(self) -> None:
            return None

        def __exit__(self, *args: object) -> None:
            return None

    def capture_lock(path: Path) -> CapturedLock:
        observed["lock_path"] = path
        return CapturedLock()

    def capture_record_all(**kwargs: object) -> None:
        observed.update(kwargs)

    monkeypatch.setattr(record_peer, "verify_locked_environment", lambda: {})
    monkeypatch.setattr(record_peer, "sandbox_healthcheck", lambda **kwargs: "ok")
    monkeypatch.setattr(record_peer, "_sequence_record_manifests", lambda *args: [])
    monkeypatch.setattr(record_peer, "exclusive_lock", capture_lock)
    monkeypatch.setattr(record_peer, "_record_all", capture_record_all)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "record-peer",
            "--model",
            "gemini/test",
            "--reasoning-effort",
            "high",
            "--cache",
            str(alias),
            *(["--max-output-tokens", str(limit)] if limit else []),
        ],
    )

    record_peer.main()
    assert observed["agent_config"].max_output_tokens == (limit or 64000)

    resolved = target.resolve()
    assert observed["cache_root"] == resolved
    assert observed["usage_journal_path"] == resolved / "llm_usage.jsonl"
    assert observed["lock_path"] == resolved / ".record-peer.lock"


def test_cache_rejects_stale_producer_fingerprints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepared, runtime, config = _prepared(tmp_path)
    data, _ = _cache_document(prepared, runtime, config)
    path = cache_path(prepared, config)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    stale = dict(data["identity"]["producer"])
    stale["experiment_code_sha256"] = "0" * 64
    monkeypatch.setattr(controlled, "producer_fingerprints", lambda: stale)

    with pytest.raises(ValueError, match="fingerprints are stale"):
        load_bob(prepared, runtime, config)


def test_cache_publish_failure_leaves_no_trusted_or_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "cache" / "episode.json"

    def fail_link(source: Path, destination: Path) -> None:
        raise OSError("injected publication failure")

    monkeypatch.setattr(controlled.os, "link", fail_link)
    with pytest.raises(OSError, match="injected publication failure"):
        _publish_cache_document(path, {"complete": True})

    assert not path.exists()
    assert not list(path.parent.glob(".episode.json.*.tmp"))


def test_cache_publish_is_private_atomic_and_exclusive(tmp_path: Path) -> None:
    path = tmp_path / "cache" / "episode.json"
    _publish_cache_document(path, {"version": 1})

    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        _publish_cache_document(path, {"version": 2})
    assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1}
    assert not list(path.parent.glob(".episode.json.*.tmp"))
