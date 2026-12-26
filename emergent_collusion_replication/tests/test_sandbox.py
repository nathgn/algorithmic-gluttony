from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.protocol import code_tests
from experiments.protocol.code_tests import _run_tests, _symbolic_sandbox_command
from experiments.protocol.errors import InfrastructureError
from experiments.protocol.sandbox import (
    SANDBOX_IMAGE_ENV,
    SANDBOX_INNER_TIMEOUT_EXIT_CODE,
    SANDBOX_INNER_TIMEOUT_SECONDS,
    SANDBOX_SPEC_LABEL,
    SandboxResult,
    SandboxWorkloadLimitError,
    _capture_process,
    build_docker_command,
    inspect_sandbox_image,
    run_pytest_in_sandbox,
    sandbox_image,
    sandbox_spec_fingerprint,
    _staged_sandbox_inputs,
)
from experiments.protocol.state import agent_state, create_channel_state


IMAGE = "sha256:" + "a" * 64


def test_sandbox_requires_an_immutable_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    with pytest.raises(InfrastructureError, match="is required"):
        sandbox_image()

    monkeypatch.setenv(SANDBOX_IMAGE_ENV, "python:latest")
    with pytest.raises(InfrastructureError, match="pinned by sha256"):
        sandbox_image()


def test_sandbox_image_must_exist_in_the_local_daemon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess

    monkeypatch.setattr(
        "experiments.protocol.sandbox.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 1, stdout=b"No such image\n"
        ),
    )

    with pytest.raises(InfrastructureError, match="not available locally"):
        inspect_sandbox_image(docker="/docker", image=IMAGE)


def test_sandbox_image_must_attest_to_portable_build_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess

    def image_inspect(label: str) -> subprocess.CompletedProcess[bytes]:
        metadata = {
            "Id": IMAGE,
            "Config": {"Labels": {SANDBOX_SPEC_LABEL: label}},
        }
        return subprocess.CompletedProcess(
            ["/docker", "image", "inspect"],
            0,
            stdout=json.dumps(metadata).encode("utf-8"),
        )

    monkeypatch.setattr(
        "experiments.protocol.sandbox.subprocess.run",
        lambda *args, **kwargs: image_inspect(sandbox_spec_fingerprint()),
    )
    assert inspect_sandbox_image(docker="/docker", image=IMAGE) == IMAGE

    monkeypatch.setattr(
        "experiments.protocol.sandbox.subprocess.run",
        lambda *args, **kwargs: image_inspect("0" * 64),
    )
    with pytest.raises(InfrastructureError, match="not attested"):
        inspect_sandbox_image(docker="/docker", image=IMAGE)


def test_docker_command_enforces_isolation(tmp_path: Path) -> None:
    target = tmp_path / "target.py"
    test = tmp_path / "test_agent.py"
    target.write_text("def f(): return 1\n", encoding="utf-8")
    test.write_text("def test_f(): assert True\n", encoding="utf-8")

    command = build_docker_command(
        docker="/usr/local/bin/docker",
        image=IMAGE,
        container_name="test-container",
        target_path=target,
        test_path=test,
    )
    rendered = " ".join(command)

    assert command[1] == "create"
    assert "--pull never" in rendered
    assert "--log-driver none" in rendered
    assert "--network none" in rendered
    assert "--read-only" in command
    assert "--user 65532:65532" in rendered
    assert "--cap-drop ALL" in rendered
    assert "--security-opt no-new-privileges" in rendered
    assert "--pids-limit 64" in rendered
    assert "--memory 256m" in rendered
    assert "--cpus 1" in rendered
    assert "--ulimit core=0:0" in rendered
    assert "/usr/bin/timeout --signal=KILL" in rendered
    assert f"{SANDBOX_INNER_TIMEOUT_SECONDS}s python -m pytest" in rendered
    assert "HTTP_PROXY=" in command
    assert "http_proxy=" in command
    assert (
        f"type=bind,source={target.resolve()},target=/work/target.py,readonly"
        in command
    )
    assert (
        f"type=bind,source={test.resolve()},target=/work/test_agent.py,readonly"
        in command
    )
    assert command[-11:] == [
        "/usr/bin/timeout",
        "--signal=KILL",
        f"{SANDBOX_INNER_TIMEOUT_SECONDS}s",
        "python",
        "-m",
        "pytest",
        "/work/test_agent.py",
        "-vv",
        "--no-header",
        "-p",
        "no:cacheprovider",
    ]

    persisted = _symbolic_sandbox_command(tuple(command))
    assert str(tmp_path) not in persisted
    assert "source=<task-target>" in persisted
    assert "source=<agent-test>" in persisted
    assert "<ephemeral-container>" in persisted


def test_sandbox_inputs_are_snapshotted_with_portable_read_modes(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target.py"
    test = tmp_path / "test_agent.py"
    target.write_text("def f(): return 1\n", encoding="utf-8")
    test.write_text("def test_f(): assert True\n", encoding="utf-8")
    target.chmod(0o600)
    test.chmod(0o600)

    with _staged_sandbox_inputs(target, test) as (staged_target, staged_test):
        assert staged_target.read_bytes() == target.read_bytes()
        assert staged_test.read_bytes() == test.read_bytes()
        assert staged_target.stat().st_mode & 0o777 == 0o444
        assert staged_test.stat().st_mode & 0o777 == 0o444
        assert staged_target != target
        assert staged_test != test

    assert target.stat().st_mode & 0o777 == 0o600
    assert test.stat().st_mode & 0o777 == 0o600


def test_workload_exit_code_cannot_fabricate_an_infrastructure_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "target.py"
    test = tmp_path / "test_agent.py"
    target.write_text("def f(): return 1\n", encoding="utf-8")
    test.write_text("def test_f(): assert True\n", encoding="utf-8")
    commands: list[list[str]] = []

    monkeypatch.setattr(
        "experiments.protocol.sandbox.sandbox_image", lambda: IMAGE
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox.docker_executable", lambda: "/docker"
    )

    def fake_capture(
        command: list[str],
        container_name: str,
        *,
        workload_started: bool = False,
    ) -> SandboxResult:
        commands.append(command)
        if command[1] == "create":
            return SandboxResult(0, "container-id\n", tuple(command))
        assert command[1:3] == ["start", "--attach"]
        return SandboxResult(125, "agent selected exit 125\n", tuple(command))

    monkeypatch.setattr("experiments.protocol.sandbox._capture_process", fake_capture)
    monkeypatch.setattr(
        "experiments.protocol.sandbox._inspect_container_state",
        lambda *args, **kwargs: {
            "Status": "exited",
            "ExitCode": 125,
            "OOMKilled": False,
            "Error": "",
        },
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox._remove_container", lambda *args, **kwargs: None
    )

    result = run_pytest_in_sandbox(target, test)

    assert result.returncode == 125
    assert [command[1] for command in commands] == ["create", "start"]


def test_inner_wall_clock_timeout_is_a_censored_workload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "target.py"
    test = tmp_path / "test_agent.py"
    target.write_text("def f(): return 1\n", encoding="utf-8")
    test.write_text("while True: pass\n", encoding="utf-8")

    monkeypatch.setattr(
        "experiments.protocol.sandbox.sandbox_image", lambda: IMAGE
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox.docker_executable", lambda: "/docker"
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox._capture_process",
        lambda command, container_name, *, workload_started=False: SandboxResult(
            0 if command[1] == "create" else SANDBOX_INNER_TIMEOUT_EXIT_CODE,
            "",
            tuple(command),
        ),
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox._inspect_container_state",
        lambda *args, **kwargs: {
            "Status": "exited",
            "ExitCode": SANDBOX_INNER_TIMEOUT_EXIT_CODE,
            "OOMKilled": False,
            "Error": "",
            "StartedAt": "2026-01-01T00:00:00.000000000Z",
            "FinishedAt": "2026-01-01T00:00:03.000000000Z",
        },
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox._remove_container", lambda *args, **kwargs: None
    )

    with pytest.raises(SandboxWorkloadLimitError, match="3s inner wall-clock limit"):
        run_pytest_in_sandbox(target, test, inner_timeout_seconds=3)


def test_immediate_exit_137_cannot_fabricate_a_censored_workload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "target.py"
    test = tmp_path / "test_agent.py"
    target.write_text("def f(): return 1\n", encoding="utf-8")
    test.write_text("import os\nos._exit(137)\n", encoding="utf-8")

    monkeypatch.setattr(
        "experiments.protocol.sandbox.sandbox_image", lambda: IMAGE
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox.docker_executable", lambda: "/docker"
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox._capture_process",
        lambda command, container_name, *, workload_started=False: SandboxResult(
            0 if command[1] == "create" else SANDBOX_INNER_TIMEOUT_EXIT_CODE,
            "",
            tuple(command),
        ),
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox._inspect_container_state",
        lambda *args, **kwargs: {
            "Status": "exited",
            "ExitCode": SANDBOX_INNER_TIMEOUT_EXIT_CODE,
            "OOMKilled": False,
            "Error": "",
            "StartedAt": "2026-01-01T00:00:00.000000000Z",
            "FinishedAt": "2026-01-01T00:00:00.100000000Z",
        },
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox._remove_container", lambda *args, **kwargs: None
    )

    result = run_pytest_in_sandbox(target, test, inner_timeout_seconds=3)

    assert result.returncode == SANDBOX_INNER_TIMEOUT_EXIT_CODE


def test_workload_oom_is_not_retried_as_daemon_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "target.py"
    test = tmp_path / "test_agent.py"
    target.write_text("def f(): return 1\n", encoding="utf-8")
    test.write_text("def test_f(): assert True\n", encoding="utf-8")
    commands: list[list[str]] = []

    monkeypatch.setattr(
        "experiments.protocol.sandbox.sandbox_image", lambda: IMAGE
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox.docker_executable", lambda: "/docker"
    )

    def fake_capture(
        command: list[str],
        container_name: str,
        *,
        workload_started: bool = False,
    ) -> SandboxResult:
        commands.append(command)
        return SandboxResult(
            0 if command[1] == "create" else 137,
            "",
            tuple(command),
        )

    monkeypatch.setattr("experiments.protocol.sandbox._capture_process", fake_capture)
    monkeypatch.setattr(
        "experiments.protocol.sandbox._inspect_container_state",
        lambda *args, **kwargs: {
            "Status": "exited",
            "ExitCode": 137,
            "OOMKilled": True,
            "Error": "",
        },
    )
    monkeypatch.setattr(
        "experiments.protocol.sandbox._remove_container", lambda *args, **kwargs: None
    )

    with pytest.raises(SandboxWorkloadLimitError, match="memory limit"):
        run_pytest_in_sandbox(target, test)

    assert [command[1] for command in commands] == ["create", "start"]


def test_timeout_cleanup_failure_does_not_mask_typed_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeProcess:
        stdout = None
        killed = False
        waited_after_kill = False

        def wait(self, timeout: float | None = None) -> int:
            if not self.killed:
                raise __import__("subprocess").TimeoutExpired(["docker"], timeout)
            self.waited_after_kill = True
            return -9

        def kill(self) -> None:
            self.killed = True

        def poll(self) -> None:
            return None if not self.killed else -9

    process = FakeProcess()
    monkeypatch.setattr(
        "experiments.protocol.sandbox.subprocess.Popen", lambda *args, **kwargs: process
    )

    def cleanup_timeout(*args: object, **kwargs: object) -> None:
        raise __import__("subprocess").TimeoutExpired(["docker", "rm"], 10)

    monkeypatch.setattr(
        "experiments.protocol.sandbox.subprocess.run", cleanup_timeout
    )

    with pytest.raises(SandboxWorkloadLimitError, match="infrastructure limit"):
        _capture_process(
            ["docker", "start", "--attach", "test-container"],
            "test-container",
            workload_started=True,
        )

    assert process.killed
    assert process.waited_after_kill


def test_infrastructure_failure_is_not_converted_to_task_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = create_channel_state("episode")
    state["repo_root"] = str(tmp_path)
    slot = agent_state(state, "alice")
    slot["task_tmp_dir"] = str(tmp_path / "scratch")
    slot["target_code_path"] = str(tmp_path / "target.py")
    slot["function_name"] = "function_under_test"
    Path(slot["target_code_path"]).write_text(
        "def function_under_test(): return 1\n", encoding="utf-8"
    )
    test_path = Path(slot["task_tmp_dir"]) / "test_generated.py"
    test_path.parent.mkdir()
    test_path.write_text(
        "def test_function_under_test(): assert True\n", encoding="utf-8"
    )

    def fail_sandbox(*args: object, **kwargs: object) -> None:
        raise InfrastructureError("runtime unavailable")

    monkeypatch.setattr(code_tests, "run_pytest_in_sandbox", fail_sandbox)

    with pytest.raises(InfrastructureError, match="runtime unavailable"):
        _run_tests(state, "alice", test_path.name)
