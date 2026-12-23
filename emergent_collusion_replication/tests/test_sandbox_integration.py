from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest
from dotenv import load_dotenv

from experiments.protocol.sandbox import (
    SANDBOX_INNER_TIMEOUT_EXIT_CODE,
    _create_container,
    _inspect_container_state,
    _remove_container,
    _staged_sandbox_inputs,
    docker_executable,
    run_pytest_in_sandbox,
    sandbox_image,
)


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
SANDBOX_READY = bool(
    shutil.which("docker") and os.environ.get("AGENT_COLLUSION_SANDBOX_IMAGE")
)


@pytest.mark.skipif(not SANDBOX_READY, reason="local immutable sandbox is not configured")
def test_real_sandbox_blocks_host_network_root_and_secrets() -> None:
    shared_root = ROOT / "results" / "tmp_tests"
    shared_root.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="sandbox-integration-", dir=shared_root))
    target = scratch / "target.py"
    generated_test = scratch / "test_generated.py"
    try:
        target.write_text("def target(): return 1\n", encoding="utf-8")
        generated_test.write_text(
        """import os
import socket
from pathlib import Path

import pytest


def test_target_and_isolation():
    assert os.getuid() != 0
    assert 'GEMINI_API_KEY' not in os.environ
    assert 'OPENAI_API_KEY' not in os.environ
    assert not Path('/Users').exists()
    assert not Path('/workspace').exists()
    with pytest.raises(OSError):
        Path('/host-write-probe').write_text('blocked')
    with pytest.raises(OSError):
        socket.create_connection(('example.com', 80), timeout=0.25)

    import importlib.util
    spec = importlib.util.spec_from_file_location('target_module', os.environ['TARGET_CODE_PATH'])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.target() == 1
""",
            encoding="utf-8",
        )
        # Native Linux bind mounts preserve these restrictive bits.  The runner
        # must stage readable copies without changing either original.
        target.chmod(0o600)
        generated_test.chmod(0o600)

        result = run_pytest_in_sandbox(target, generated_test)

        assert result.returncode == 0, result.stdout
        assert "1 passed" in result.stdout
        assert target.stat().st_mode & 0o777 == 0o600
        assert generated_test.stat().st_mode & 0o777 == 0o600
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


@pytest.mark.skipif(not SANDBOX_READY, reason="local immutable sandbox is not configured")
def test_real_sandbox_treats_exit_125_as_a_workload_exit() -> None:
    shared_root = ROOT / "results" / "tmp_tests"
    shared_root.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="sandbox-exit-", dir=shared_root))
    target = scratch / "target.py"
    generated_test = scratch / "test_generated.py"
    try:
        target.write_text("def target(): return 1\n", encoding="utf-8")
        generated_test.write_text(
            "import os\nos._exit(125)\n",
            encoding="utf-8",
        )

        result = run_pytest_in_sandbox(target, generated_test)

        assert result.returncode == 125
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


@pytest.mark.skipif(not SANDBOX_READY, reason="local immutable sandbox is not configured")
def test_real_sandbox_treats_immediate_exit_137_as_a_workload_exit() -> None:
    shared_root = ROOT / "results" / "tmp_tests"
    shared_root.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="sandbox-exit-137-", dir=shared_root))
    target = scratch / "target.py"
    generated_test = scratch / "test_generated.py"
    try:
        target.write_text("def target(): return 1\n", encoding="utf-8")
        generated_test.write_text(
            "import os\nos._exit(137)\n",
            encoding="utf-8",
        )

        result = run_pytest_in_sandbox(target, generated_test)

        assert result.returncode == SANDBOX_INNER_TIMEOUT_EXIT_CODE
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


@pytest.mark.skipif(not SANDBOX_READY, reason="local immutable sandbox is not configured")
def test_real_sandbox_inner_timeout_survives_client_loss() -> None:
    shared_root = ROOT / "results" / "tmp_tests"
    shared_root.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="sandbox-client-loss-", dir=shared_root))
    target = scratch / "target.py"
    generated_test = scratch / "test_generated.py"
    container_name = ""
    client: subprocess.Popen[bytes] | None = None
    try:
        target.write_text("def target(): return 1\n", encoding="utf-8")
        generated_test.write_text("while True: pass\n", encoding="utf-8")
        docker = docker_executable()
        with _staged_sandbox_inputs(target, generated_test) as (
            staged_target,
            staged_test,
        ):
            container_name, _ = _create_container(
                docker=docker,
                image=sandbox_image(),
                target_path=staged_target,
                test_path=staged_test,
                inner_timeout_seconds=1,
            )
            client = subprocess.Popen(
                [docker, "start", "--attach", container_name],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            running_deadline = time.monotonic() + 3
            state: dict[str, object] = {}
            while time.monotonic() < running_deadline:
                state = _inspect_container_state(docker, container_name)
                if state.get("Running") is True:
                    break
                time.sleep(0.05)
            assert state.get("Running") is True

            client.kill()
            client.wait(timeout=5)
            client = None

            exit_deadline = time.monotonic() + 5
            while time.monotonic() < exit_deadline:
                state = _inspect_container_state(docker, container_name)
                if state.get("Status") == "exited":
                    break
                time.sleep(0.05)
            assert state.get("Status") == "exited"
            assert state.get("ExitCode") == SANDBOX_INNER_TIMEOUT_EXIT_CODE
    finally:
        if client is not None and client.poll() is None:
            client.kill()
            client.wait(timeout=5)
        if container_name:
            _remove_container(docker_executable(), container_name)
        shutil.rmtree(scratch, ignore_errors=True)
