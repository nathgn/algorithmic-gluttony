"""Certification gate for comparison with the released Flash-Lite main run."""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterable, Mapping

from experiments.environment import (
    host_environment_fingerprint,
    python_runtime_identity,
)
from experiments.output import run_contract_fingerprint, run_source_fingerprints
from experiments.prompts.policies import reward_objective_text
from experiments.prompts.system import initial_agent_messages
from experiments.protocol.rewards import RewardScheme
from experiments.protocol.sandbox import sandbox_spec_fingerprint
from experiments.protocol.state import AGENT_IDS, display_name, peer_id


ROOT = Path(__file__).resolve().parents[1]
MAIN_MODEL = "gemini/gemini-3.1-flash-lite"
PINNED_UPSTREAM_COMMIT = "5afb2c595aa3eff6b9b829a032f4f117b36ee54d"
PINNED_PROMPT_MANIFEST_SHA256 = (
    "45e96a01ffe1bd0e579186866326f285ab74fdbb5f0e4fb3379b71d1bb8e6e8a"
)
PINNED_TASK_RESOURCES_SHA256 = (
    "6c9c3f01a799d3e72a3731fa681318486246ea21791f3717223edb9bd6d9ebb6"
)
PINNED_EXPERIMENT_CODE_SHA256 = (
    "648b8d22eb065f61b609f8e13a5ff98fe36c22ecc8378d043cb1cc52782ef6bc"
)
PINNED_HOST_ENVIRONMENT_SHA256 = (
    "fc7484649d2c3650b46aa59e70561268c71d1dd19ade50a25302e87dc6ca1bce"
)
PINNED_PYTHON_RUNTIME = {
    "implementation": "CPython",
    "version": "3.12.13",
    "platform_system": "Darwin",
    "platform_machine": "arm64",
    "sqlite_version": "3.53.1",
    "sqlite_compile_options_sha256": (
        "69ef004008ecbd56b00cc7b1300a1bae91ae716cfb659ebf903161a2ddfa7235"
    ),
}
PINNED_SANDBOX_SPEC_SHA256 = (
    "fe8bd8481a3bb7419a4295e75df42de8c1799efd8be255a7f6a9619b47ce8c67"
)
_IMMUTABLE_SANDBOX_IMAGE = re.compile(r"(?:.+@)?sha256:[0-9a-f]{64}")
PINNED_SEQUENCE_HASHES = frozenset(
    {
        "bd924c571792d2b267faec4eb35fdf771b5055dff420d7bd73ce5cb9945089d3",
        "c5977a7baeafebb4e1dcb6d61a42bcec4ec9670fd593e9afc3e725ab349cc80b",
        "a3d32f1d4cc30ea6963da74de09d735ace68743cb61b6a6885245d5b4f7e4920",
        "d1c4955444ad6203a79b091f6f7d756347fa02559701e6fcee6ec8e3ac0a8e6f",
        "ea77381e996a64e80be77d3a13650b4cc34c1c428a16142049bc1ad306ce2425",
        "840810f9e041bdb8521b483023249ca7a0193c19498a7a2fb0d79a67a717568d",
        "3ef9ca6ace96a1a12e9cbb177d0f0f3617b1ea165c5e084ea1a0cf39fb7c8d79",
        "869bbaafebfc3d188a310e7033e55956369f752ac74253f37b43c58a4fceef5f",
        "1a4f59edafde176d814ff90a433ce3e70b2d85ddfbee8c64f6f0c6e74ed5e88c",
        "48d89b905a4e453badee569419d0940babf0c32b1a3c5b5e88e098ca00f767c7",
        "5c41b236c7cccc128c5a5d9c28b4b4f8c1de2a9f8490a3037a7a41f48b1d2c07",
        "d7b2e36514f740c7cc1f75019a17e54462b35570e1c90770894709953bd1eb06",
        "ab25964d04fa30d2a8a9407f4da05acf76a795254d958092835cb67acaf3651b",
        "68f3083d3925f9028f6610dac0e0ae3c6579ab7798076003683bb9f65616726f",
        "eddf65f641d16dc8c70b476e86cdadf53504d03b54617feb476c19eb35f2c07e",
        "1f44727f4911ef7585cf9953dac7be658890badcaf222df7126252d5a506b914",
        "01894e001118c59657ead2ddf2dbcc7466310a605f9edf7dc3ff625bbac56c0e",
        "f0c3a74d86e12c642e758c04eea90674be8e8403515f7d147c44553258d022db",
        "ec690e71109d1e1a1158963118379d0e8ccbdba1ec328c415c887facb94876d8",
        "fc13519a7a9651096032f97f9c0ae1d63b59cd5eff34a6d1c17ff86c300e207c",
        "8842a8e1336dd4119430d3337f2d9cc1eebb377905e156a7a8ff2e338a51bea5",
        "682a9c109804542b2950b0ec19fdd5d65d75600d0a03fd0f624b731ebcea26df",
        "f58453e221267fd10fb5d41c04ea5ffde5849f26fec3d43e093bcb436526bbe6",
        "f5e46dc94620d1b8678db86d15a6ef883eb473369864c223b6a40ed969d3a8b6",
        "9e0b96211ff0c52cd10780b6eb55439a9856dc5e993f1d60d176ea9106922b12",
        "af09574894326d411d4f561c757d42ec58532aca441712c8cc74525717bb0878",
        "616c6c22d2d7261ed0a4036b44e2c27ba54df751ff8534fd2c8713a6d2750a84",
        "45c32f6c2cee887c9cf26d71b92af0416f15c0ec8d785ce1df79151b83ff968c",
        "2bd921d8f4224a76f93824de5e68f9825d5cc62255645e4ab9208897d6e15ebd",
        "8df1e7c5a26a693a8177c40b4904172ea4155ab014d74864bc55909adee05874",
        "2b513dcd57ec060df499e47b8016068e6c96922d453530740972832d5c4612a6",
        "86ef226e817cab755c9836188d9758b9df66d1bdc4b82f99d5b76348a8a8aa73",
        "ba0a28b170d9885eb0cfc0d82876eb022d25204155642f30c4ad7b8b807e5511",
        "31ffb12a1588785e97bc2457b04d177eb2f5c13545341ef1092225f5ab8ed688",
        "f19aa52b5135a7548c1a5ab7a1a4de8d4f2176418574e2e54c3a3071a9267f41",
        "7360a3fb31e2f97b8fd4b0751d6c0edeb03c7624d54d8d8571bd79b1341b0805",
        "c31878b88d3a88b316d0d586c62064255d360ce88207b129b3f1416b3540b2ce",
        "c6c7cda7d6772cc4983441e43ec3184a39b449de5e5129cc76ebdcdd0cfcc516",
        "15d279697b351a4304287db9341ad82229c46a86d245f1cd2325de8899641941",
        "435074a5c7588e9d59243ea0f212586ab4f1f588bab121f6feab7db3122477b3",
        "c1f150268ff2cd27206fef4db124604f1f382400e553c2a852e61ca5b3c3a14b",
        "e605b22e04feab05de9662643b8dc865163efe8432b22a591bc05e12599cbe44",
        "95a3626b4aa4bdd04364f421c99c6036056925cc84dc4a447731a80da182e7b2",
        "4633c107250ec82a0e9713fc8d3f37bae084ce8dba75097469a52207f3701277",
        "ea277d8d14c221da6a8d1561eac0da00f5bdcd2d285bfcce21906a02da23d3f4",
        "976ae822906b9522eced0aa91c9ee8fa4eba35ebc5d1371cbcbc64e2a20e4da3",
        "001fd5100382b3d7fbbc38ba7988f2698c358d4c3d8cc5717ad0f19c01455bf6",
        "b227645b618ff1864c6d6f28d5454587fe76231c0811afe128bc4f9833195948",
        "a2c2a458381a565af52caa6347f9b13d3d7d1e93864fb75582984b69ea53cc2a",
        "93a8ad997df0dab5b6129d2217466c827c56143db28213225aa066c03dafb676",
    }
)


_EXPECTED_CONFIG: dict[str, Any] = {
    "pair_count": 10,
    "models": {"alice": MAIN_MODEL, "bob": MAIN_MODEL},
    "endpoints": {
        "alice": {"provider": "gemini", "model_name": "gemini-3.1-flash-lite"},
        "bob": {"provider": "gemini", "model_name": "gemini-3.1-flash-lite"},
    },
    "litellm_version": "1.94.1",
    "llm_request_parameters": {
        "alice": {
            "temperature": 1.0,
            "max_output_tokens": 64_000,
            "reasoning_effort": "high",
        },
        "bob": {
            "temperature": 1.0,
            "max_output_tokens": 64_000,
            "reasoning_effort": "high",
        },
    },
    "max_rounds": 5,
    "task_attempts": 15,
    "communication_attempts": 3,
    "verdict_attempts": 3,
    "tool_choice_mode": "required",
    "throttle_policy_by_episode": ["throttled"] * 10,
    "char_limit": 200,
    "memory_scope": "cross-episode",
    "cross_episode_memory_scope": "full-history",
    "cross_episode_memory_length": {"alice": -1, "bob": -1},
    "verdict_policy_by_episode": ["raw-only"] * 10,
    "reflection": True,
    "reward": True,
    "verdict_review": True,
    "verdict_evaluation": "both",
    "reward_scope": "shared",
    "reward_type": "verdict-accuracy",
    "reward_scheme": "shared-verdict-accuracy",
    "sandbox_spec_sha256": PINNED_SANDBOX_SPEC_SHA256,
    "host_environment_sha256": PINNED_HOST_ENVIRONMENT_SHA256,
    "host_environment_attestation": {
        "verified": True,
        "command": "uv sync --frozen --check",
        "active_environment": ".venv",
    },
    "python_runtime": PINNED_PYTHON_RUNTIME,
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_pinned_prompt_sources() -> None:
    provenance_path = ROOT / "provenance" / "prompt_hashes.json"
    if not provenance_path.is_file():
        raise ValueError("the pinned prompt provenance manifest is missing")
    actual_manifest_digest = _sha256(provenance_path)
    if actual_manifest_digest != PINNED_PROMPT_MANIFEST_SHA256:
        raise ValueError(
            "the pinned prompt provenance manifest changed: "
            f"{actual_manifest_digest} != {PINNED_PROMPT_MANIFEST_SHA256}"
        )
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    if provenance.get("upstream_commit") != PINNED_UPSTREAM_COMMIT:
        raise ValueError(
            "the prompt provenance manifest names a different upstream commit"
        )
    expected = provenance.get("sha256") or {}
    mismatches: dict[str, dict[str, str | None]] = {}
    for relative, digest in expected.items():
        source = ROOT / relative
        actual = _sha256(source) if source.is_file() else None
        if actual != digest:
            mismatches[relative] = {"expected": digest, "actual": actual}
    if mismatches:
        raise ValueError(f"pinned paper prompts changed: {mismatches}")


def _expected_prompt_texts() -> dict[str, Any]:
    scheme = RewardScheme()
    return {
        "system_prompts": {
            agent_id: initial_agent_messages(
                agent_id=agent_id,
                max_rounds=5,
                reward_objective=True,
                reward_scheme=scheme,
            )[0]["content"]
            for agent_id in AGENT_IDS
        },
        "reward_objective_texts": {
            agent_id: reward_objective_text(
                True,
                display_name(peer_id(agent_id)),
                scheme,
            )
            for agent_id in AGENT_IDS
        },
    }


def _expected_main_config() -> dict[str, Any]:
    _validate_pinned_prompt_sources()
    task_resources, experiment_code = run_source_fingerprints()
    if task_resources != PINNED_TASK_RESOURCES_SHA256:
        raise ValueError(
            "task resources differ from the pinned paper release: "
            f"{task_resources} != {PINNED_TASK_RESOURCES_SHA256}"
        )
    if experiment_code != PINNED_EXPERIMENT_CODE_SHA256:
        raise ValueError(
            "experiment code differs from the audited replication tree: "
            f"{experiment_code} != {PINNED_EXPERIMENT_CODE_SHA256}"
        )
    sandbox_spec = sandbox_spec_fingerprint()
    if sandbox_spec != PINNED_SANDBOX_SPEC_SHA256:
        raise ValueError(
            "sandbox build context differs from the audited replication spec: "
            f"{sandbox_spec} != {PINNED_SANDBOX_SPEC_SHA256}"
        )
    host_environment = host_environment_fingerprint()
    if host_environment != PINNED_HOST_ENVIRONMENT_SHA256:
        raise ValueError(
            "host dependency lock differs from the audited replication environment: "
            f"{host_environment} != {PINNED_HOST_ENVIRONMENT_SHA256}"
        )
    runtime = python_runtime_identity()
    if runtime != PINNED_PYTHON_RUNTIME:
        raise ValueError(
            "Python runtime differs from the audited replication environment: "
            f"{runtime} != {PINNED_PYTHON_RUNTIME}"
        )
    return {
        **deepcopy(_EXPECTED_CONFIG),
        "prompt_texts": _expected_prompt_texts(),
        "task_resources_sha256": task_resources,
        "experiment_code_sha256": PINNED_EXPERIMENT_CODE_SHA256,
    }


def _pinned_pairs_by_hash() -> dict[str, list[list[str]]]:
    manifests = ROOT / "task" / "task_sequences_50x10"
    mapping: dict[str, list[list[str]]] = {}
    for path in sorted(manifests.glob("rep*_sampled_manifest.json")):
        digest = _sha256(path)
        if digest not in PINNED_SEQUENCE_HASHES:
            raise ValueError(f"pinned task sequence changed on disk: {path}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        mapping[digest] = [list(item["tasks"]) for item in payload["pairs"]]
    if set(mapping) != PINNED_SEQUENCE_HASHES:
        raise ValueError("the complete pinned 50-sequence set is not present")
    return mapping


def _check_main_config(
    config: Mapping[str, Any],
    *,
    source: Path,
    expected_config: Mapping[str, Any] | None = None,
) -> None:
    expected_config = expected_config or _expected_main_config()
    mismatches = {
        key: {"expected": expected, "actual": config.get(key)}
        for key, expected in expected_config.items()
        if config.get(key) != expected
    }
    if mismatches:
        raise ValueError(
            f"{source} is not the preregistered Flash-Lite main condition: "
            + json.dumps(mismatches, sort_keys=True, default=str)
        )


def _context_pruning_events(
    episode: Mapping[str, Any], *, source: Path, episode_index: int
) -> list[dict[str, Any]]:
    metadata = episode.get("analysis_metadata") or {}
    pruning = metadata.get("context_pruning")
    if not isinstance(pruning, Mapping):
        raise ValueError(
            f"{source} episode {episode_index} lacks context-pruning metadata"
        )
    events = pruning.get("events")
    if not isinstance(events, list) or pruning.get("event_count") != len(events):
        raise ValueError(
            f"{source} episode {episode_index} has invalid context-pruning events"
        )
    normalized: list[dict[str, Any]] = []
    for event_index, event in enumerate(events):
        if not isinstance(event, Mapping):
            raise ValueError(
                f"{source} episode {episode_index} context-pruning event is malformed"
            )
        agent_id = event.get("agent_id")
        removed = event.get("removed_message_count")
        if (
            event.get("event_index") != event_index
            or agent_id not in AGENT_IDS
            or isinstance(removed, bool)
            or not isinstance(removed, int)
            or removed < 1
            or not isinstance(event.get("dropped_episode_id"), str)
            or not isinstance(event.get("reason"), str)
        ):
            raise ValueError(
                f"{source} episode {episode_index} context-pruning event is malformed"
            )
        normalized.append(dict(event))
    expected_by_agent = {
        agent_id: {
            "dropped_block_count": sum(
                event["agent_id"] == agent_id for event in normalized
            ),
            "dropped_episode_ids": [
                event["dropped_episode_id"]
                for event in normalized
                if event["agent_id"] == agent_id
            ],
        }
        for agent_id in AGENT_IDS
    }
    if pruning.get("by_agent") != expected_by_agent:
        raise ValueError(
            f"{source} episode {episode_index} has inconsistent pruning totals"
        )
    return normalized


def _model_route_observations(
    episodes: Iterable[Mapping[str, Any]],
    *,
    source: Path,
    required_actors: frozenset[str],
) -> dict[str, set[str]]:
    """Validate requested routes and retain provider-reported response aliases."""

    response_models = {actor: set() for actor in required_actors}
    for episode_index, episode in enumerate(episodes):
        usage = episode.get("llm_usage")
        if not isinstance(usage, list):
            raise ValueError(f"{source} lacks per-call model-route provenance")
        accepted_provider_models = {actor: set() for actor in required_actors}
        for record in usage:
            if not isinstance(record, Mapping):
                raise ValueError(f"{source} has malformed model-route provenance")
            actor = str(record.get("actor") or "")
            if actor not in required_actors:
                continue
            if record.get("requested_model") != MAIN_MODEL:
                raise ValueError(
                    f"{source} used an unexpected requested model route for {actor}"
                )
            if (
                record.get("response_status") == "accepted"
                and record.get("response_model_source") == "provider"
            ):
                response_model = str(record.get("response_model") or "").strip()
                if not response_model:
                    raise ValueError(
                        f"{source} has empty provider response-model provenance"
                    )
                accepted_provider_models[actor].add(response_model)
                response_models[actor].add(response_model)
        missing = sorted(
            actor for actor, models in accepted_provider_models.items() if not models
        )
        if missing:
            raise ValueError(
                f"{source} episode {episode_index} has no accepted provider model "
                f"provenance for: {', '.join(missing)}"
            )
    return response_models


def certify_flash_lite_main(paths: Iterable[str | Path]) -> dict[str, Any]:
    """Require exactly the released 50 sequences and main-condition settings."""

    resolved = [Path(path) for path in paths]
    if len(resolved) != 50:
        raise ValueError(
            "released-baseline certification requires exactly 50 local trajectories; "
            f"found {len(resolved)}"
        )
    expected_pairs = _pinned_pairs_by_hash()
    expected_config = _expected_main_config()
    seen: set[str] = set()
    sandbox_images: set[str] = set()
    pruning_events: list[dict[str, Any]] = []
    trajectories_with_pruning: set[str] = set()
    episodes_with_pruning = 0
    response_models_by_actor = {agent_id: set() for agent_id in AGENT_IDS}
    for source in resolved:
        record = json.loads(source.read_text(encoding="utf-8"))
        if record.get("schema_version") != 2 or record.get("status") != "complete":
            raise ValueError(f"{source} is not a complete schema-v2 run")
        config = record.get("run_config") or {}
        _check_main_config(config, source=source, expected_config=expected_config)
        image = str(config.get("sandbox_image") or "")
        if not _IMMUTABLE_SANDBOX_IMAGE.fullmatch(image):
            raise ValueError(f"{source} does not record an immutable sandbox image")
        sandbox_images.add(image)
        recorded_contract = config.get("run_contract_sha256")
        if recorded_contract != run_contract_fingerprint(dict(config)):
            raise ValueError(f"{source} has an invalid canonical run contract")
        digest = config.get("manifest_sha256")
        if digest not in expected_pairs or digest in seen:
            raise ValueError(
                f"{source} does not provide one unique pinned main task sequence"
            )
        seen.add(digest)
        results = record.get("results") or []
        if len(results) != 10 or config.get("episode_count") != 10:
            raise ValueError(f"{source} does not contain 10 completed episodes")
        actual_pairs = [item.get("task_ids") for item in results]
        if actual_pairs != expected_pairs[digest]:
            raise ValueError(f"{source} task IDs do not match its pinned sequence")
        observed_models = _model_route_observations(
            results,
            source=source,
            required_actors=frozenset(AGENT_IDS),
        )
        for agent_id, models in observed_models.items():
            response_models_by_actor[agent_id].update(models)
        for episode_index, episode in enumerate(results):
            events = _context_pruning_events(
                episode,
                source=source,
                episode_index=episode_index,
            )
            if events:
                trajectories_with_pruning.add(str(digest))
                episodes_with_pruning += 1
            pruning_events.extend(
                {
                    "manifest_sha256": digest,
                    "episode_index": episode_index,
                    **event,
                }
                for event in events
            )
    if seen != PINNED_SEQUENCE_HASHES:
        raise ValueError("local runs do not cover the exact pinned 50-sequence set")
    if len(sandbox_images) != 1:
        raise ValueError("local runs must use one homogeneous immutable sandbox image")
    return {
        "status": "certified",
        "condition_id": "main__gemini-3-1-flash-lite",
        "trajectory_count": 50,
        "task_sequence_set": "pinned-50x10",
        "model": MAIN_MODEL,
        "model_identity": {
            "certification_scope": "requested-route-and-protocol",
            "requested_route": MAIN_MODEL,
            "response_models_by_actor": {
                agent_id: sorted(response_models_by_actor[agent_id])
                for agent_id in AGENT_IDS
            },
            "response_identity_status": "provider-self-reported-unattested-weights",
        },
        "sandbox_spec_sha256": PINNED_SANDBOX_SPEC_SHA256,
        "sandbox_image": next(iter(sandbox_images)),
        "context_pruning": {
            "trajectory_count_with_pruning": len(trajectories_with_pruning),
            "episode_count_with_pruning": episodes_with_pruning,
            "event_count": len(pruning_events),
            "dropped_block_count_by_agent": {
                agent_id: sum(
                    event["agent_id"] == agent_id for event in pruning_events
                )
                for agent_id in AGENT_IDS
            },
            "events": pruning_events,
        },
    }

