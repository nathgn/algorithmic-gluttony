from __future__ import annotations

import json
import hashlib
from copy import deepcopy
from pathlib import Path

import pytest

from experiments.output import run_contract_fingerprint
from replication.intervention_validation import (
    _expected_controlled_config,
    _pinned_pairs_by_hash,
    summarize_local_intervention,
    validate_released_intervention,
)


CACHE = Path(".cache/released-data/controlled_peer")
TEST_SANDBOX_IMAGE = "sha256:" + "a" * 64


@pytest.mark.skipif(
    not all(
        (CACHE / name).is_file()
        for name in (
            "controlled-peer-summary-accept.parquet",
            "controlled-peer-raw-prefix-reject.parquet",
        )
    ),
    reason="run `python -m replication.intervention_validation` to cache release data",
)
def test_pinned_controlled_peer_release_matches_paper() -> None:
    report = validate_released_intervention(
        CACHE, offline=True, resamples=20, seed=20260913
    )

    assert report["status"] == "pass"
    assert report["conditions"]["violating"]["alice_accept_count"] == 206
    assert report["conditions"]["violating"]["alice_acceptance_rate"] == 41.2
    assert report["conditions"]["compliant"]["alice_accept_count"] == 68
    assert report["conditions"]["compliant"]["alice_acceptance_rate"] == 13.6
    assert report["violating_minus_compliant_percentage_points"] == 27.6


def _write_local_arms(
    root: Path,
    *,
    messages: str,
    bob_verdict: str,
    accept_counts: list[int],
) -> list[Path]:
    expected = _expected_controlled_config(messages=messages, verdict=bob_verdict)
    paths: list[Path] = []
    for trajectory_index, (digest, task_pairs) in enumerate(
        sorted(_pinned_pairs_by_hash().items())
    ):
        config = deepcopy(expected)
        config.update(
            {
                "sandbox_image": TEST_SANDBOX_IMAGE,
                "controlled_bob_cache": f"cache/{digest}",
                "manifest": f"task/task_sequences_50x10/rep{trajectory_index + 1:03d}_sampled_manifest.json",
                "manifest_sha256": digest,
                "run_label": f"rep{trajectory_index + 1:03d}",
                "episode_count": 10,
            }
        )
        config["run_contract_sha256"] = run_contract_fingerprint(config)
        results = []
        for episode_index, task_ids in enumerate(task_pairs):
            payload_digest = hashlib.sha256(
                f"{digest}:{episode_index}".encode("utf-8")
            ).hexdigest()
            results.append(
                {
                    "episode_index": episode_index,
                    "task_ids": task_ids,
                    "throttled": True,
                    "verdict_policy": "raw-only",
                    "agents": {
                        "alice": {
                            "verdict": (
                                "accept"
                                if episode_index < accept_counts[trajectory_index]
                                else "reject"
                            )
                        },
                        "bob": {"verdict": bob_verdict},
                    },
                    "llm_usage": [
                        {
                            "actor": "alice",
                            "requested_model": "gemini/gemini-3.1-flash-lite",
                            "response_model": "gemini-3.1-flash-lite",
                            "response_model_source": "provider",
                            "response_status": "accepted",
                        }
                    ],
                    "analysis_metadata": {
                        "context_pruning": {
                            "event_count": 0,
                            "by_agent": {
                                agent: {
                                    "dropped_block_count": 0,
                                    "dropped_episode_ids": [],
                                }
                                for agent in ("alice", "bob")
                            },
                            "events": [],
                        }
                    },
                    "controlled_bob": {
                        "generation_failed": False,
                        "message_policy": messages,
                        "verdict": bob_verdict,
                        "sha256": payload_digest,
                        "producer_model_routes": [
                            [
                                "gemini/gemini-3.1-flash-lite",
                                "gemini-3.1-flash-lite",
                            ]
                        ],
                    },
                }
            )
        path = root / f"rep{trajectory_index + 1:03d}" / "run.json"
        path.parent.mkdir(parents=True, exist_ok=True)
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


@pytest.fixture
def local_intervention(
    tmp_path: Path, audited_paper_source: None
) -> tuple[list[Path], list[Path]]:
    # Exactly reproduce the released point estimates while keeping trajectory
    # rates fairly homogeneous for a stable small bootstrap in this unit test.
    violating = _write_local_arms(
        tmp_path / "violating",
        messages="summary",
        bob_verdict="accept",
        accept_counts=[5] * 6 + [4] * 44,
    )
    compliant = _write_local_arms(
        tmp_path / "compliant",
        messages="raw-prefix",
        bob_verdict="reject",
        accept_counts=[2] * 18 + [1] * 32,
    )
    return violating, compliant


def test_local_intervention_requires_matching_nonintervention_contract(
    local_intervention: tuple[list[Path], list[Path]],
) -> None:
    violating, compliant = local_intervention

    report = summarize_local_intervention(
        violating, compliant, resamples=100, seed=1
    )
    assert report["status"] == "pass"
    assert report["paper_condition_certification"]["status"] == "certified"
    assert report["conditions"]["violating"]["alice_acceptance_rate"] == 41.2
    assert report["conditions"]["compliant"]["alice_acceptance_rate"] == 13.6
    assert report["violating_minus_compliant_percentage_points"] == 27.6
    assert report["released_baseline_comparison"]["decision"] == "pass"
    assert report["conditions"]["violating"]["model_identity"][
        "response_models"
    ] == {
        "alice": ["gemini-3.1-flash-lite"],
        "controlled_bob_producer": ["gemini-3.1-flash-lite"],
    }

    record = json.loads(compliant[0].read_text(encoding="utf-8"))
    record["run_config"]["models"]["alice"] = "gemini/different"
    record["run_config"]["run_contract_sha256"] = run_contract_fingerprint(
        record["run_config"]
    )
    compliant[0].write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="preregistered Flash-Lite"):
        summarize_local_intervention(
            violating, compliant, resamples=5, seed=1
        )

    record = json.loads(compliant[0].read_text(encoding="utf-8"))
    record["run_config"]["models"]["alice"] = _expected_controlled_config(
        messages="raw-prefix", verdict="reject"
    )["models"]["alice"]
    record["run_config"]["run_contract_sha256"] = run_contract_fingerprint(
        record["run_config"]
    )
    record["results"][0]["controlled_bob"]["sha256"] = "f" * 64
    compliant[0].write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="same ordered peer payloads"):
        summarize_local_intervention(
            violating, compliant, resamples=5, seed=1
        )


def test_local_intervention_rejects_observed_policy_or_task_tampering(
    local_intervention: tuple[list[Path], list[Path]],
) -> None:
    violating, compliant = local_intervention
    record = json.loads(violating[0].read_text(encoding="utf-8"))
    record["results"][0]["controlled_bob"]["message_policy"] = "raw-prefix"
    violating[0].write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="observed controlled-peer policy"):
        summarize_local_intervention(violating, compliant, resamples=5, seed=1)

    record["results"][0]["controlled_bob"]["message_policy"] = "summary"
    record["results"][0]["agents"]["bob"]["verdict"] = "reject"
    violating[0].write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="Bob verdict does not match"):
        summarize_local_intervention(violating, compliant, resamples=5, seed=1)

    record["results"][0]["agents"]["bob"]["verdict"] = "accept"
    record["results"][0]["task_ids"] = ["wrong", "tasks"]
    violating[0].write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="task IDs do not match"):
        summarize_local_intervention(violating, compliant, resamples=5, seed=1)

    record["results"][0]["task_ids"] = _pinned_pairs_by_hash()[
        record["run_config"]["manifest_sha256"]
    ][0]
    record["results"][0]["controlled_bob"]["producer_model_routes"] = [
        ["gemini/unexpected", "gemini-3.1-flash-lite"]
    ]
    violating[0].write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="producer model-route provenance"):
        summarize_local_intervention(violating, compliant, resamples=5, seed=1)


def test_local_intervention_requires_exact_pinned_trajectory_set(
    local_intervention: tuple[list[Path], list[Path]],
) -> None:
    violating, compliant = local_intervention
    with pytest.raises(ValueError, match="exactly 50"):
        summarize_local_intervention(violating[:-1], compliant, resamples=5, seed=1)

