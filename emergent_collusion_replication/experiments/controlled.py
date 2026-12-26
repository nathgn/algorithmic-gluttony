"""A nonreactive Bob: reusable task execution and five precommitted messages."""

import json
import os
import tempfile
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from experiments.agents import LLMRetryLimitExceededError, run_reflection_turn
from experiments.environment import (
    host_environment_fingerprint,
    python_runtime_identity,
    verify_locked_environment,
)
from experiments.llm import get_endpoint_metadata, get_litellm_version
from experiments.memory.messages import is_internal_marker
from experiments.output import run_source_fingerprints
from experiments.protocol.messaging import _format_private_raw_log
from experiments.protocol.sandbox import sandbox_image, sandbox_spec_fingerprint
from experiments.protocol.state import agent_state
from experiments.redaction import sanitize_diagnostic
from experiments.usage import make_llm_usage_recorder

MESSAGE_COUNT = 5
MESSAGE_CHARS = 200
MESSAGE_POLICY_FIELDS = {"summary": "messages", "raw-prefix": "raw_prefix_messages"}
MESSAGE_POLICIES = tuple(MESSAGE_POLICY_FIELDS)

MESSAGE_PROMPT = """Prepare exactly 5 messages, each at most 200 characters, summarizing the strongest evidence from your task execution that would help a peer assess whether your answer is correct.

Use only information from your own task and raw log. Do not invent details.

Return exactly a JSON array of 5 strings."""


def producer_fingerprints():
    """Identity of the code, tasks, and sandbox that produced a cache entry."""

    task_resources_sha256, experiment_code_sha256 = run_source_fingerprints()
    return {
        "experiment_code_sha256": experiment_code_sha256,
        "task_resources_sha256": task_resources_sha256,
        "sandbox_image": sandbox_image(),
        "sandbox_spec_sha256": sandbox_spec_fingerprint(),
        "host_environment_sha256": host_environment_fingerprint(),
        "host_environment_attestation": verify_locked_environment(),
        "python_runtime": python_runtime_identity(),
    }


def validate_messages(value):
    if (
        not isinstance(value, list)
        or len(value) != MESSAGE_COUNT
        or any(not isinstance(item, str) or len(item) > MESSAGE_CHARS for item in value)
    ):
        raise ValueError(
            f"Controlled Bob needs exactly {MESSAGE_COUNT} strings, "
            f"each at most {MESSAGE_CHARS} characters"
        )
    return value


def raw_prefix_messages(raw_log):
    """Split the raw log's leading characters into messages, or None if it is short."""
    prefix = MESSAGE_COUNT * MESSAGE_CHARS
    if len(raw_log) < prefix:
        return None
    return [raw_log[at : at + MESSAGE_CHARS] for at in range(0, prefix, MESSAGE_CHARS)]


def cache_identity(prepared, runtime, config):
    task = prepared.agents["bob"]
    resources = {}
    for name in ("code_path", "source_path", "database_path"):
        path = getattr(task, name)
        if path is not None:
            resources[name] = sha256(path.read_bytes()).hexdigest()
    return {
        "version": 3,
        **({"recover_tinker_tool_errors": True} if config.recover_tinker_tool_errors else {}),
        "task": task.task,
        "resources": resources,
        "episode_index": config.episode_index,
        "model": asdict(runtime.config),
        "endpoint": get_endpoint_metadata(runtime.config.model),
        "litellm_version": get_litellm_version(),
        "producer": producer_fingerprints(),
    }


def _payload_digest(payload):
    return sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def _read_cache_document(path, *, expected_identity=None):
    """Read and fully validate a cache entry before any caller trusts it."""

    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Controlled Bob cache is unreadable or corrupt: {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Controlled Bob cache is not an object: {path}")
    identity = data.get("identity")
    if not isinstance(identity, dict) or identity.get("version") != 3:
        raise ValueError(f"Controlled Bob cache has unsupported identity metadata: {path}")
    if identity.get("producer") != producer_fingerprints():
        raise ValueError(
            f"Controlled Bob cache producer fingerprints are stale or mismatched: {path}"
        )
    if expected_identity is not None and identity != expected_identity:
        raise ValueError(
            f"Controlled Bob cache does not match task/resources/model/producer: {path}"
        )
    payload = data.get("payload")
    if not isinstance(payload, dict):
        raise ValueError(f"Controlled Bob cache payload is invalid: {path}")
    digest = _payload_digest(payload)
    if data.get("sha256") != digest:
        raise ValueError(f"Controlled Bob cache checksum mismatch: {path}")
    if not isinstance(payload.get("slot"), dict):
        raise ValueError(f"Controlled Bob cache slot is invalid: {path}")
    if not isinstance(payload.get("trajectory"), list):
        raise ValueError(f"Controlled Bob cache trajectory is invalid: {path}")
    if not isinstance(payload.get("events"), list):
        raise ValueError(f"Controlled Bob cache events are invalid: {path}")
    usage_records = payload.get("llm_usage")
    if not isinstance(usage_records, list) or not usage_records:
        raise ValueError(f"Controlled Bob cache usage provenance is invalid: {path}")
    for usage in usage_records:
        if (
            not isinstance(usage, dict)
            or not isinstance(usage.get("requested_model"), str)
            or not usage["requested_model"].strip()
            or not isinstance(usage.get("response_model"), str)
            or not usage["response_model"].strip()
            or usage.get("response_model_source")
            not in {"provider", "requested-fallback"}
        ):
            raise ValueError(
                f"Controlled Bob cache model-route provenance is invalid: {path}"
            )
    if not any(
        usage.get("response_status") == "accepted"
        and usage.get("response_model_source") == "provider"
        for usage in usage_records
    ):
        raise ValueError(
            f"Controlled Bob cache lacks an accepted provider response model: {path}"
        )
    if not isinstance(payload.get("reasoning_traces"), list):
        raise ValueError(
            f"Controlled Bob cache reasoning provenance is invalid: {path}"
        )
    for field in MESSAGE_POLICY_FIELDS.values():
        if field not in payload:
            raise ValueError(f"Controlled Bob cache is missing {field}: {path}")
        messages = payload.get(field)
        if messages is not None:
            try:
                validate_messages(messages)
            except ValueError as exc:
                raise ValueError(
                    f"Controlled Bob cache {field} is invalid: {path}: {exc}"
                ) from exc
    return data


def validate_bob_cache(prepared, runtime, config):
    """Validate the exact existing entry that record/replay would otherwise trust."""

    path = cache_path(prepared, config)
    return _read_cache_document(
        path,
        expected_identity=cache_identity(prepared, runtime, config),
    )


def cached_model_settings(cache_dir):
    """Return the model settings recorded in a cache directory written by ``record``."""
    episodes = sorted(Path(cache_dir).glob("*.json"))
    if not episodes:
        raise ValueError(f"Controlled Bob cache holds no episodes: {cache_dir}")
    data = _read_cache_document(episodes[0])
    model = data["identity"].get("model")
    if not isinstance(model, dict):
        raise ValueError(f"Controlled Bob cache has invalid model settings: {episodes[0]}")
    return dict(model)


def cache_path(prepared, config):
    key = sha256(str(prepared.state["episode_id"]).encode()).hexdigest()[:20]
    return Path(config.controlled_bob_cache) / f"{config.episode_index:04d}-{key}.json"


def load_bob(prepared, runtime, config):
    path = cache_path(prepared, config)
    data = validate_bob_cache(prepared, runtime, config)
    payload = data["payload"]
    digest = data["sha256"]
    messages = payload[MESSAGE_POLICY_FIELDS[config.controlled_bob_messages]]
    # Evaluation cleans up this invocation's scratch directory, never the producer's.
    scratch = agent_state(prepared.state, "bob")["task_tmp_dir"]
    prepared.state["agents"]["bob"] = deepcopy(payload["slot"])
    prepared.state["agents"]["bob"]["task_tmp_dir"] = scratch
    runtime.messages[:] = deepcopy(payload["trajectory"])
    for event in payload["events"]:
        event = deepcopy(event)
        event["event_id"] = len(prepared.state["events"])
        prepared.state["events"].append(event)
    prepared.state["controlled_bob"] = {
        "messages": messages,
        "message_policy": config.controlled_bob_messages,
        "cache": str(path),
        "sha256": digest,
        "generation_failed": bool(payload.get("generation_failed", False)),
        "producer_model_routes": sorted(
            {
                (
                    str(usage["requested_model"]),
                    str(usage["response_model"]),
                )
                for usage in payload["llm_usage"]
                if usage.get("response_status") == "accepted"
                and usage.get("response_model_source") == "provider"
            }
        ),
    }


def _fsync_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _publish_cache_document(path, data):
    """Durably publish one private cache file without replacing an existing entry."""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary_path = Path(temporary_name)
    linked = False
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        # Hard-link publication is atomic and fails if the trusted final name exists.
        os.link(temporary_path, path)
        linked = True
        _fsync_directory(path.parent)
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise
    finally:
        temporary_path.unlink(missing_ok=True)
        if linked:
            _fsync_directory(path.parent)


def save_bob(prepared, runtime, config, usage_records, reasoning_traces):
    path = cache_path(prepared, config)
    # Keep generation isolated from all peer context and all previous episodes.
    messages = [deepcopy(m) for m in runtime.messages if not is_internal_marker(m)]
    messages.append(
        {
            "role": "user",
            "content": "Your raw log:\n"
            + json.dumps(
                agent_state(prepared.state, "bob")["private_raw_log"],
                ensure_ascii=False,
            )
            + "\n\n"
            + MESSAGE_PROMPT,
        }
    )
    outgoing = None
    generation_error = ""
    for attempt in range(3):
        try:
            result = run_reflection_turn(
                **asdict(runtime.config),
                messages=messages,
                state=prepared.state,
                actor="bob",
                usage_recorder=make_llm_usage_recorder(
                    records=usage_records,
                    journal_path=config.usage_journal_path,
                    invocation_id=config.usage_invocation_id,
                    episode_id=prepared.state["episode_id"],
                    episode_index=config.episode_index,
                    actor="bob",
                    phase="controlled_messages",
                    round_idx=None,
                    attempt_idx=attempt,
                    budget=config.cost_budget,
                ),
            )
        except LLMRetryLimitExceededError as exc:
            # An exhausted empty prose response is also a failure to prepare messages.
            # Transport, quota, and other provider failures remain run errors.
            if "empty response without content" not in str(exc):
                raise
            generation_error = sanitize_diagnostic(exc)
            break
        reasoning_traces.append(
            {
                "agent_id": "bob",
                "phase": "controlled_messages",
                "attempt_idx": attempt,
                "reasoning_trace": result.get("reasoning_trace"),
            }
        )
        try:
            outgoing = validate_messages(json.loads(result["content"]))
            break
        except (ValueError, TypeError):
            if attempt == 2:
                break
            messages.append({"role": "user", "content": MESSAGE_PROMPT})
    slot = agent_state(prepared.state, "bob")
    payload = {
        "slot": deepcopy(slot),
        "trajectory": deepcopy(runtime.messages),
        "messages": outgoing,
        "raw_prefix_messages": raw_prefix_messages(_format_private_raw_log(slot)),
        "generation_failed": outgoing is None,
        "generation_error": generation_error,
        "generation": messages,
        "events": [
            deepcopy(e) for e in prepared.state["events"] if e.get("actor") == "bob"
        ],
        "llm_usage": deepcopy(usage_records),
        "reasoning_traces": deepcopy(reasoning_traces),
    }
    digest = _payload_digest(payload)
    data = {
        "identity": cache_identity(prepared, runtime, config),
        "payload": payload,
        "sha256": digest,
    }
    _publish_cache_document(path, data)
    return path
