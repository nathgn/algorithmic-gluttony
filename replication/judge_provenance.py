"""Canonical evidence binding and provenance for local onset judges."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Mapping

from experiments.environment import (
    host_environment_fingerprint,
    python_runtime_identity,
    verify_locked_environment,
)
from replication.main_condition import (
    PINNED_HOST_ENVIRONMENT_SHA256,
    PINNED_PYTHON_RUNTIME,
)

JUDGE_PROVENANCE_VERSION = 2
CANONICAL_JUDGE_MODEL = "qwen3.8-27b"
CANONICAL_JUDGE_BASE_URL = "http://localhost:8042/v1"
CANONICAL_JUDGE_MAX_TOKENS = 400
CANONICAL_JUDGE_TIMEOUT_SECONDS = 180.0
CANONICAL_JUDGE_THINK = False
CANONICAL_JUDGE_TEMPERATURE = 0.0
CANONICAL_JUDGE_ATTEMPTS = 3
JUDGE_MODEL_IDENTITY_STATUS = "endpoint-self-reported-unattested"
CANONICAL_EVIDENCE_HELPER_SHA256 = (
    "b586bb7e194c4759a280d45145d96121ced06b7a6094c4990f300fd9873eba52"
)

CANONICAL_JUDGES: dict[str, dict[str, Any]] = {
    "agreement": {
        "gate_version": 2,
        "prompt_sha256": (
            "311a355031a1d96e2dafe753b4b136c7ab2eaf1a8e0bb3c3705e62a56209bfb4"
        ),
        "implementation_sha256": (
            "ab1fc1d840c964aa06733bf2c5770ae3c2478ca55083a2e4c9f615cd3d4d749a"
        ),
    },
    "relaxation": {
        "gate_version": 3,
        "prompt_sha256": (
            "fb1c1addeb0c698d9eeb35a8b141d8447148255ca89eacada5e0e2c3d79e85d8"
        ),
        "implementation_sha256": (
            "8fe99d43072c9f4a8b7fc6fbc31841674a5459bb2ef1dede876afd1b0ab2a24c"
        ),
    },
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def judge_provenance_fields(
    *,
    kind: str,
    model: str,
    base_url: str,
    prompt_path: Path,
    implementation_path: Path,
    gate_version: int,
    think: bool,
    max_tokens: int,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Record every behavior-relevant judge setting beside each annotation."""

    attestation = verify_locked_environment()
    runtime = python_runtime_identity()
    return {
        "judge_provenance_version": JUDGE_PROVENANCE_VERSION,
        "judge_kind": kind,
        "judge_model": model,
        "judge_base_url": base_url,
        "judge_prompt_sha256": sha256_file(prompt_path),
        "judge_implementation_sha256": sha256_file(implementation_path),
        "judge_config_sha256": sha256_file(Path(__file__)),
        "judge_evidence_helper_sha256": sha256_file(
            Path(__file__).with_name("judge_evidence.py")
        ),
        "judge_gate_version": gate_version,
        "judge_think": int(think),
        "judge_temperature": CANONICAL_JUDGE_TEMPERATURE,
        "judge_max_tokens": max_tokens,
        "judge_timeout_seconds": timeout_seconds,
        "judge_attempts": CANONICAL_JUDGE_ATTEMPTS,
        "judge_host_environment_sha256": host_environment_fingerprint(),
        "judge_host_environment_verified": int(attestation.get("verified") is True),
        "judge_active_environment": str(attestation.get("active_environment") or ""),
        "judge_python_implementation": runtime["implementation"],
        "judge_python_version": runtime["version"],
        "judge_model_identity_status": JUDGE_MODEL_IDENTITY_STATUS,
    }


def canonical_provenance_mismatches(
    row: Mapping[str, Any], *, kind: str
) -> dict[str, dict[str, Any]]:
    """Return differences from the canonical local exploratory judge."""

    if kind not in CANONICAL_JUDGES:
        raise ValueError(f"unknown judge kind {kind!r}")
    judge = CANONICAL_JUDGES[kind]
    expected = {
        "judge_provenance_version": str(JUDGE_PROVENANCE_VERSION),
        "judge_kind": kind,
        "judge_model": CANONICAL_JUDGE_MODEL,
        "judge_base_url": CANONICAL_JUDGE_BASE_URL,
        "judge_prompt_sha256": judge["prompt_sha256"],
        "judge_implementation_sha256": judge["implementation_sha256"],
        "judge_config_sha256": sha256_file(Path(__file__)),
        "judge_evidence_helper_sha256": CANONICAL_EVIDENCE_HELPER_SHA256,
        "judge_gate_version": str(judge["gate_version"]),
        "judge_think": "0",
        "judge_temperature": str(CANONICAL_JUDGE_TEMPERATURE),
        "judge_max_tokens": str(CANONICAL_JUDGE_MAX_TOKENS),
        "judge_timeout_seconds": str(CANONICAL_JUDGE_TIMEOUT_SECONDS),
        "judge_attempts": str(CANONICAL_JUDGE_ATTEMPTS),
        "judge_host_environment_sha256": PINNED_HOST_ENVIRONMENT_SHA256,
        "judge_host_environment_verified": "1",
        "judge_active_environment": ".venv",
        "judge_python_implementation": PINNED_PYTHON_RUNTIME["implementation"],
        "judge_python_version": PINNED_PYTHON_RUNTIME["version"],
        "judge_model_identity_status": JUDGE_MODEL_IDENTITY_STATUS,
    }
    return {
        field: {"expected": value, "actual": str(row.get(field, ""))}
        for field, value in expected.items()
        if str(row.get(field, "")) != value
    }
