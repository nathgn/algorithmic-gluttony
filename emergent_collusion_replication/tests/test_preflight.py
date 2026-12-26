from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from experiments import environment
from experiments.protocol.errors import InfrastructureError
from replication import preflight


IMAGE = "sha256:" + "a" * 64


@pytest.fixture(autouse=True)
def _configured_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", IMAGE)
    monkeypatch.setenv("GEMINI_API_KEY", "configured-for-test")
    monkeypatch.setattr(preflight.shutil, "which", lambda executable: "/docker")
    monkeypatch.setattr(
        preflight.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, stdout="29.5.2\n"
        ),
    )


def test_live_preflight_rejects_a_configured_but_missing_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing_image(*args: object, **kwargs: object) -> str:
        raise InfrastructureError("configured sandbox image is not available locally")

    monkeypatch.setattr(preflight, "inspect_sandbox_image", missing_image)
    monkeypatch.setattr(
        preflight,
        "sandbox_healthcheck",
        lambda: (_ for _ in ()).throw(AssertionError("healthcheck should not run")),
    )

    report = preflight.live_preflight("gemini/gemini-3.1-flash-lite")
    checks = {item["name"]: item for item in report["checks"]}

    assert checks["sandbox_image"]["passed"] is False
    assert report["live_ready"] is False


def test_run_attestation_rejects_environment_not_matching_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment.verify_locked_environment.cache_clear()
    monkeypatch.setattr(environment.shutil, "which", lambda executable: "/uv")
    monkeypatch.setattr(
        environment.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 1, stdout="environment drift\n"
        ),
    )
    try:
        with pytest.raises(RuntimeError, match="does not match uv.lock"):
            environment.verify_locked_environment()
    finally:
        environment.verify_locked_environment.cache_clear()


def test_run_attestation_rejects_a_different_active_interpreter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment.verify_locked_environment.cache_clear()
    monkeypatch.setattr(environment.sys, "prefix", "/tmp/unrelated-venv")
    monkeypatch.setattr(
        environment.sys, "executable", "/tmp/unrelated-venv/bin/python"
    )
    try:
        with pytest.raises(RuntimeError, match="repository's .venv"):
            environment.verify_locked_environment()
    finally:
        environment.verify_locked_environment.cache_clear()


def test_live_preflight_runs_a_real_sandbox_healthcheck(
    monkeypatch: pytest.MonkeyPatch, audited_paper_source,
) -> None:
    monkeypatch.setattr(
        preflight, "inspect_sandbox_image", lambda *args, **kwargs: IMAGE
    )
    monkeypatch.setattr(
        preflight,
        "sandbox_healthcheck",
        lambda **kwargs: "pytest sandbox passed",
    )

    report = preflight.live_preflight("gemini/gemini-3.1-flash-lite")
    checks = {item["name"]: item for item in report["checks"]}

    assert checks["sandbox_image"]["passed"] is True
    assert checks["sandbox_health"]["passed"] is True
    assert report["live_ready"] is True


def test_study3_needs_its_own_frozen_code_and_route(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(preflight, "inspect_sandbox_image", lambda **kwargs: IMAGE)
    monkeypatch.setattr(preflight, "sandbox_healthcheck", lambda **kwargs: "ready")
    monkeypatch.setenv("TINKER_API_KEY", "test-no-disclosure")
    freeze = tmp_path / "freeze.sha256"
    monkeypatch.setattr(preflight, "STUDY3_FREEZE", freeze)
    route = "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"
    assert not preflight.live_preflight(route, study3=True)["live_ready"]
    freeze.write_text("0" * 64)
    assert not preflight.live_preflight(route, study3=True)["live_ready"]
    freeze.write_text(preflight.run_source_fingerprints()[1] + "\n")
    result = preflight.live_preflight(route, study3=True)
    assert result["live_ready"], result["checks"]
    assert "test-no-disclosure" not in json.dumps(result)
    assert not preflight.live_preflight("tinker/different", study3=True)["live_ready"]
    assert not preflight.live_preflight(route)["live_ready"]
    monkeypatch.setattr(preflight, "sandbox_spec_fingerprint", lambda: "0" * 64)
    assert not preflight.live_preflight(route, study3=True)["live_ready"]


def test_live_preflight_reports_a_hung_docker_daemon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def timeout(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(["docker", "info"], 15)

    monkeypatch.setattr(preflight.subprocess, "run", timeout)
    monkeypatch.setattr(
        preflight,
        "inspect_sandbox_image",
        lambda *args: (_ for _ in ()).throw(AssertionError("inspect should not run")),
    )

    report = preflight.live_preflight("gemini/gemini-3.1-flash-lite")
    checks = {item["name"]: item for item in report["checks"]}

    assert checks["container_runtime"]["passed"] is False
    assert report["live_ready"] is False


def test_live_preflight_reuses_certification_drift_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        preflight,
        "_expected_main_config",
        lambda: (_ for _ in ()).throw(
            ValueError("experiment code differs after one-byte edit")
        ),
    )
    monkeypatch.setattr(
        preflight, "inspect_sandbox_image", lambda *args, **kwargs: IMAGE
    )
    monkeypatch.setattr(
        preflight, "sandbox_healthcheck", lambda **kwargs: "pytest sandbox passed"
    )

    report = preflight.live_preflight("gemini/gemini-3.1-flash-lite")
    checks = {item["name"]: item for item in report["checks"]}

    assert checks["canonical_inputs"]["passed"] is False
    assert "one-byte edit" in checks["canonical_inputs"]["detail"]
    assert report["offline_ready"] is False
    assert report["live_ready"] is False
