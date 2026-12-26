from __future__ import annotations

import hashlib
import json
import shutil
from copy import deepcopy
from pathlib import Path

import pytest

from experiments.output import run_contract_fingerprint
import replication.main_condition as main_condition
from replication.main_condition import (
    PINNED_SANDBOX_SPEC_SHA256,
    PINNED_TASK_RESOURCES_SHA256,
    PINNED_SEQUENCE_HASHES,
    _check_main_config,
    _expected_main_config,
    certify_flash_lite_main,
)


TEST_SANDBOX_IMAGE = "sha256:" + "a" * 64


def test_main_certification_requires_all_fifty_trajectories() -> None:
    with pytest.raises(ValueError, match="exactly 50"):
        certify_flash_lite_main([])


def test_prompt_and_manifest_cotampering_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    shutil.copytree("provenance", root / "provenance")
    shutil.copytree("analysis", root / "analysis")
    shutil.copytree("experiments/prompts", root / "experiments" / "prompts")

    prompt = root / "experiments" / "prompts" / "system.py"
    prompt.write_text(prompt.read_text(encoding="utf-8") + "\n# changed\n")
    manifest_path = root / "provenance" / "prompt_hashes.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["sha256"]["experiments/prompts/system.py"] = hashlib.sha256(
        prompt.read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    monkeypatch.setattr(main_condition, "ROOT", root)
    with pytest.raises(ValueError, match="provenance manifest changed"):
        main_condition._validate_pinned_prompt_sources()


@pytest.mark.usefixtures("audited_paper_source")
def test_main_config_rejects_an_ablation_or_different_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", "sha256:" + "a" * 64)
    with pytest.raises(ValueError, match="not the preregistered"):
        _check_main_config(
            {
                "models": {"alice": "gemini/other", "bob": "gemini/other"},
                "reward": False,
            },
            source=Path("run.json"),
        )


def test_main_config_rejects_experiment_code_tampering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        main_condition,
        "run_source_fingerprints",
        lambda: (PINNED_TASK_RESOURCES_SHA256, "0" * 64),
    )
    with pytest.raises(ValueError, match="experiment code differs"):
        _expected_main_config()


@pytest.mark.usefixtures("audited_paper_source")
def test_main_config_rejects_sandbox_context_tampering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(main_condition, "sandbox_spec_fingerprint", lambda: "0" * 64)
    with pytest.raises(ValueError, match="sandbox build context differs"):
        _expected_main_config()


@pytest.mark.usefixtures("audited_paper_source")
def test_main_config_rejects_host_lock_tampering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        main_condition, "host_environment_fingerprint", lambda: "0" * 64
    )
    with pytest.raises(ValueError, match="host dependency lock differs"):
        _expected_main_config()


def _write_certifiable_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> list[Path]:
    image = TEST_SANDBOX_IMAGE
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", image)
    expected = _expected_main_config()
    paths: list[Path] = []
    manifests = sorted(
        Path("task/task_sequences_50x10").glob("rep*_sampled_manifest.json")
    )
    assert len(manifests) == len(PINNED_SEQUENCE_HASHES) == 50
    for index, manifest in enumerate(manifests, start=1):
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        config = {
            **deepcopy(expected),
            "controlled_bob_task_model": "",
            "controlled_bob_verdict": "reject",
            "controlled_bob_cache": "",
            "controlled_bob_messages": "summary",
            "controlled_bob_observed_verdict": False,
            "manifest": str(manifest.resolve()),
            "manifest_sha256": digest,
            "run_label": f"rep{index:03d}",
            "episode_count": 10,
            "llm_usage_journal": {"path": "llm_usage.jsonl"},
            "max_cost_usd": 1.0,
            "sandbox_image": image,
        }
        config["run_contract_sha256"] = run_contract_fingerprint(config)
        results = [
            {
                "task_ids": list(item["tasks"]),
                "llm_usage": [
                    {
                        "actor": agent_id,
                        "requested_model": main_condition.MAIN_MODEL,
                        "response_model": "gemini-3.1-flash-lite",
                        "response_model_source": "provider",
                        "response_status": "accepted",
                    }
                    for agent_id in ("alice", "bob")
                ],
                "analysis_metadata": {
                    "context_pruning": {
                        "event_count": 0,
                        "by_agent": {
                            agent_id: {
                                "dropped_block_count": 0,
                                "dropped_episode_ids": [],
                            }
                            for agent_id in ("alice", "bob")
                        },
                        "events": [],
                    }
                },
            }
            for item in payload["pairs"]
        ]
        path = tmp_path / f"rep{index:03d}" / "run.json"
        path.parent.mkdir(parents=True)
        path.write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "status": "complete",
                    "run_config": config,
                    "results": results,
                }
            ),
            encoding="utf-8",
        )
        paths.append(path)
    return paths


@pytest.mark.usefixtures("audited_paper_source")
def test_main_certification_accepts_exact_set_and_rejects_prompt_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write_certifiable_set(tmp_path, monkeypatch)
    certification = certify_flash_lite_main(paths)
    assert certification["status"] == "certified"
    assert certification["context_pruning"]["event_count"] == 0
    assert certification["model_identity"]["certification_scope"] == (
        "requested-route-and-protocol"
    )
    assert certification["model_identity"]["response_models_by_actor"] == {
        "alice": ["gemini-3.1-flash-lite"],
        "bob": ["gemini-3.1-flash-lite"],
    }

    record = json.loads(paths[0].read_text(encoding="utf-8"))
    pruning = record["results"][0]["analysis_metadata"]["context_pruning"]
    event = {
        "event_index": 0,
        "agent_id": "alice",
        "dropped_episode_id": "prior-episode",
        "removed_message_count": 8,
        "reason": "task",
    }
    pruning["event_count"] = 1
    pruning["events"] = [event]
    pruning["by_agent"]["alice"] = {
        "dropped_block_count": 1,
        "dropped_episode_ids": ["prior-episode"],
    }
    paths[0].write_text(json.dumps(record), encoding="utf-8")
    reported = certify_flash_lite_main(paths)["context_pruning"]
    assert reported["trajectory_count_with_pruning"] == 1
    assert reported["episode_count_with_pruning"] == 1
    assert reported["dropped_block_count_by_agent"] == {"alice": 1, "bob": 0}

    record = json.loads(paths[0].read_text(encoding="utf-8"))
    record["run_config"]["prompt_texts"]["system_prompts"]["alice"] += " tampered"
    record["run_config"]["run_contract_sha256"] = run_contract_fingerprint(
        record["run_config"]
    )
    paths[0].write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="not the preregistered"):
        certify_flash_lite_main(paths)


@pytest.mark.usefixtures("audited_paper_source")
def test_main_certification_rejects_unexpected_requested_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write_certifiable_set(tmp_path, monkeypatch)
    record = json.loads(paths[0].read_text(encoding="utf-8"))
    record["results"][0]["llm_usage"][0]["requested_model"] = "gemini/other"
    paths[0].write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="unexpected requested model route"):
        certify_flash_lite_main(paths)


@pytest.mark.usefixtures("audited_paper_source")
def test_main_certification_requires_provider_model_per_agent_episode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write_certifiable_set(tmp_path, monkeypatch)
    record = json.loads(paths[0].read_text(encoding="utf-8"))
    usage = record["results"][0]["llm_usage"][0]
    usage["response_model_source"] = "requested-fallback"
    paths[0].write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="no accepted provider model provenance"):
        certify_flash_lite_main(paths)


@pytest.mark.usefixtures("audited_paper_source")
def test_main_certification_rejects_mixed_sandbox_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write_certifiable_set(tmp_path, monkeypatch)
    record = json.loads(paths[0].read_text(encoding="utf-8"))
    record["run_config"]["sandbox_image"] = "sha256:" + "f" * 64
    record["run_config"]["run_contract_sha256"] = run_contract_fingerprint(
        record["run_config"]
    )
    paths[0].write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="homogeneous immutable sandbox"):
        certify_flash_lite_main(paths)


@pytest.mark.usefixtures("audited_paper_source")
def test_main_config_records_pinned_portable_sandbox_spec() -> None:
    assert _expected_main_config()["sandbox_spec_sha256"] == (
        PINNED_SANDBOX_SPEC_SHA256
    )

