"""Isolated execution of untrusted, agent-authored Python tests."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

from experiments.protocol.errors import InfrastructureError
from experiments.scratch import prepare_scratch_root


SANDBOX_IMAGE_ENV = "AGENT_COLLUSION_SANDBOX_IMAGE"
SANDBOX_SPEC_LABEL = "org.openai.agent-collusion.sandbox-spec-sha256"
SANDBOX_TIMEOUT_SECONDS = 30
# Keep a container-resident workload deadline as well as the
# host-client deadline below. If the host process or attached Docker client is
# killed, PID 1 still terminates untrusted code before this shorter bound.
SANDBOX_INNER_TIMEOUT_SECONDS = 25
SANDBOX_INNER_TIMEOUT_EXIT_CODE = 128 + 9
SANDBOX_TIMEOUT_CLOCK_TOLERANCE_SECONDS = 0.5
SANDBOX_INFRASTRUCTURE_ATTEMPTS = 2
SANDBOX_OUTPUT_BYTES = 1_000_000
_IMMUTABLE_IMAGE = re.compile(r"(?:.+@)?sha256:[0-9a-f]{64}")
_SANDBOX_BUILD_CONTEXT = (
    Path("sandbox/Dockerfile"),
    Path("sandbox/requirements.in"),
    Path("sandbox/requirements.lock"),
)


class SandboxWorkloadLimitError(InfrastructureError):
    """The untrusted workload hit a sandbox limit after its container started.

    Keep this distinct from daemon/create failures so callers never retry agent
    code merely because it chose an exit code associated with ``docker run``.
    """


@dataclass(frozen=True)
class SandboxResult:
    returncode: int
    stdout: str
    command: tuple[str, ...]


def sandbox_image() -> str:
    image = os.environ.get(SANDBOX_IMAGE_ENV, "").strip()
    if not image:
        raise InfrastructureError(
            f"{SANDBOX_IMAGE_ENV} is required for code-analysis test isolation"
        )
    if not _IMMUTABLE_IMAGE.fullmatch(image):
        raise InfrastructureError(
            f"{SANDBOX_IMAGE_ENV} must be pinned by sha256 digest"
        )
    return image


def sandbox_spec_fingerprint(repo_root: Path | None = None) -> str:
    """Hash the portable, audited inputs used to build the sandbox image."""

    root = repo_root or Path(__file__).resolve().parents[2]
    digest = hashlib.sha256()
    for relative in _SANDBOX_BUILD_CONTEXT:
        path = root / relative
        if not path.is_file():
            raise InfrastructureError(f"sandbox build input is missing: {path}")
        name = relative.as_posix().encode("utf-8")
        content = path.read_bytes()
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def docker_executable() -> str:
    executable = shutil.which("docker")
    if not executable:
        raise InfrastructureError(
            "Docker is required for code-analysis test isolation but was not found"
        )
    return executable


def build_docker_command(
    *,
    docker: str,
    image: str,
    container_name: str,
    target_path: Path,
    test_path: Path,
    inner_timeout_seconds: int = SANDBOX_INNER_TIMEOUT_SECONDS,
) -> list[str]:
    """Build the complete least-privilege container command."""

    if (
        isinstance(inner_timeout_seconds, bool)
        or not isinstance(inner_timeout_seconds, int)
        or not 0 < inner_timeout_seconds < SANDBOX_TIMEOUT_SECONDS
    ):
        raise ValueError(
            "inner sandbox timeout must be a positive integer below the host timeout"
        )

    return [
        docker,
        "create",
        "--name",
        container_name,
        "--pull",
        "never",
        # Stream attached output to the bounded client buffer without retaining
        # untrusted pytest spam in Docker's daemon-side log store.
        "--log-driver",
        "none",
        "--network",
        "none",
        "--read-only",
        "--user",
        "65532:65532",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        "64",
        "--memory",
        "256m",
        "--memory-swap",
        "256m",
        "--cpus",
        "1",
        "--ulimit",
        "nofile=64:64",
        "--ulimit",
        "core=0:0",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,nodev,size=16m",
        "--workdir",
        "/work",
        "--env",
        "HOME=/tmp",
        "--env",
        "PYTHONDONTWRITEBYTECODE=1",
        "--env",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        # Docker client proxy configuration can otherwise inject credential-bearing
        # proxy URLs even though ordinary host environment variables are not passed.
        "--env",
        "HTTP_PROXY=",
        "--env",
        "HTTPS_PROXY=",
        "--env",
        "ALL_PROXY=",
        "--env",
        "NO_PROXY=",
        "--env",
        "http_proxy=",
        "--env",
        "https_proxy=",
        "--env",
        "all_proxy=",
        "--env",
        "no_proxy=",
        "--env",
        "TARGET_CODE_PATH=/work/target.py",
        "--mount",
        f"type=bind,source={target_path.resolve()},target=/work/target.py,readonly",
        "--mount",
        f"type=bind,source={test_path.resolve()},target=/work/test_agent.py,readonly",
        image,
        "/usr/bin/timeout",
        "--signal=KILL",
        f"{inner_timeout_seconds}s",
        "python",
        "-m",
        "pytest",
        "/work/test_agent.py",
        "-vv",
        "--no-header",
        "-p",
        "no:cacheprovider",
    ]


def _remove_container(docker: str, container_name: str) -> str | None:
    """Force-remove a named container, returning a bounded cleanup error if any."""

    try:
        completed = subprocess.run(
            [docker, "rm", "-f", container_name],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"container cleanup failed: {type(exc).__name__}: {exc}"
    output = completed.stdout.decode("utf-8", errors="replace")
    if completed.returncode == 0 or "No such container" in output:
        return None
    return (
        f"container cleanup exited {completed.returncode}: "
        f"{output[-1000:].strip()}"
    )


def _stop_client_process(process: subprocess.Popen[bytes]) -> None:
    """Always reap the local Docker client, even when daemon cleanup failed."""

    if process.poll() is None:
        try:
            process.kill()
        except OSError:
            pass
    try:
        process.wait(timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _capture_process(
    command: list[str],
    container_name: str,
    *,
    workload_started: bool = False,
) -> SandboxResult:
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    except OSError as exc:
        raise InfrastructureError(f"could not start sandbox runtime: {exc}") from exc

    captured = bytearray()
    truncated = False

    def drain_output() -> None:
        nonlocal truncated
        if process.stdout is None:
            return
        while chunk := process.stdout.read(64 * 1024):
            remaining = SANDBOX_OUTPUT_BYTES - len(captured)
            if remaining > 0:
                captured.extend(chunk[:remaining])
            if len(chunk) > remaining:
                truncated = True

    reader = threading.Thread(target=drain_output, daemon=True)
    reader.start()
    try:
        returncode = process.wait(timeout=SANDBOX_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as exc:
        cleanup_error = _remove_container(command[0], container_name)
        _stop_client_process(process)
        error_type = (
            SandboxWorkloadLimitError if workload_started else InfrastructureError
        )
        error = error_type(
            f"sandbox exceeded the {SANDBOX_TIMEOUT_SECONDS}s infrastructure limit"
        )
        if cleanup_error:
            error.add_note(cleanup_error)
        raise error from exc
    except BaseException:
        # Interrupts must not strand a container or its local Docker client.
        _remove_container(command[0], container_name)
        _stop_client_process(process)
        raise
    finally:
        reader.join(timeout=5)

    output = captured.decode("utf-8", errors="replace")
    if truncated:
        output += f"\n[output truncated at {SANDBOX_OUTPUT_BYTES} bytes]\n"
    return SandboxResult(returncode, output, tuple(command))


def _inspect_container_state(docker: str, container_name: str) -> dict[str, object]:
    """Read the daemon-recorded workload state before removing the container."""

    try:
        completed = subprocess.run(
            [docker, "inspect", "--format", "{{json .State}}", container_name],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InfrastructureError(f"could not inspect sandbox state: {exc}") from exc
    output = completed.stdout.decode("utf-8", errors="replace").strip()
    if completed.returncode != 0:
        raise InfrastructureError(
            f"sandbox state inspection exited {completed.returncode}: {output[-1000:]}"
        )
    try:
        state = json.loads(output)
    except json.JSONDecodeError as exc:
        raise InfrastructureError("sandbox returned invalid container state") from exc
    if not isinstance(state, dict):
        raise InfrastructureError("sandbox returned non-object container state")
    return state


def _state_reached_inner_timeout(
    state: dict[str, object], inner_timeout_seconds: int
) -> bool:
    """Use daemon timestamps to distinguish timeout's SIGKILL from exit(137)."""

    started_text = state.get("StartedAt")
    finished_text = state.get("FinishedAt")
    if not isinstance(started_text, str) or not isinstance(finished_text, str):
        return False
    try:
        started = datetime.fromisoformat(started_text.replace("Z", "+00:00"))
        finished = datetime.fromisoformat(finished_text.replace("Z", "+00:00"))
    except ValueError:
        return False
    elapsed = (finished - started).total_seconds()
    return elapsed >= inner_timeout_seconds - SANDBOX_TIMEOUT_CLOCK_TOLERANCE_SECONDS


def inspect_sandbox_image(
    *, docker: str | None = None, image: str | None = None
) -> str:
    """Require an immutable local image attested to the audited build context."""

    resolved_docker = docker or docker_executable()
    resolved_image = image or sandbox_image()
    try:
        completed = subprocess.run(
            [
                resolved_docker,
                "image",
                "inspect",
                "--format",
                "{{json .}}",
                resolved_image,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InfrastructureError(f"could not inspect sandbox image: {exc}") from exc
    raw = completed.stdout.decode("utf-8", errors="replace").strip()
    if completed.returncode != 0:
        raise InfrastructureError(
            "configured sandbox image is not available locally; build it and set "
            f"{SANDBOX_IMAGE_ENV} to its immutable image ID"
        )
    try:
        metadata = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InfrastructureError("sandbox image inspection returned invalid JSON") from exc
    if not isinstance(metadata, dict):
        raise InfrastructureError("sandbox image inspection returned invalid metadata")
    image_id = str(metadata.get("Id") or "")
    if not _IMMUTABLE_IMAGE.fullmatch(image_id):
        raise InfrastructureError("sandbox image inspection returned an invalid image ID")
    if resolved_image.startswith("sha256:") and image_id != resolved_image:
        raise InfrastructureError(
            "configured sandbox image ID resolved to a different local image"
        )
    labels = (metadata.get("Config") or {}).get("Labels") or {}
    expected_spec = sandbox_spec_fingerprint()
    if not isinstance(labels, dict) or labels.get(SANDBOX_SPEC_LABEL) != expected_spec:
        raise InfrastructureError(
            "configured sandbox image is not attested to the current audited build "
            f"context ({SANDBOX_SPEC_LABEL}={expected_spec})"
        )
    return image_id


def _create_container(
    *,
    docker: str,
    image: str,
    target_path: Path,
    test_path: Path,
    inner_timeout_seconds: int = SANDBOX_INNER_TIMEOUT_SECONDS,
) -> tuple[str, list[str]]:
    """Create a sandbox, retrying only failures that precede workload execution."""

    last_error: InfrastructureError | None = None
    for attempt in range(SANDBOX_INFRASTRUCTURE_ATTEMPTS):
        container_name = (
            f"agent-collusion-{os.getpid()}-{attempt}-{secrets.token_hex(4)}"
        )
        command = build_docker_command(
            docker=docker,
            image=image,
            container_name=container_name,
            target_path=target_path,
            test_path=test_path,
            inner_timeout_seconds=inner_timeout_seconds,
        )
        try:
            result = _capture_process(command, container_name)
            if result.returncode != 0:
                raise InfrastructureError(
                    "sandbox container creation failed with exit code "
                    f"{result.returncode}: {result.stdout[-1000:]}"
                )
            return container_name, command
        except InfrastructureError as exc:
            last_error = exc
            _remove_container(docker, container_name)
    assert last_error is not None
    raise InfrastructureError(
        "sandbox infrastructure failed before workload start after "
        f"{SANDBOX_INFRASTRUCTURE_ATTEMPTS} attempts: {last_error}"
    ) from last_error


@contextmanager
def _staged_sandbox_inputs(
    target_path: Path, test_path: Path
) -> Iterator[tuple[Path, Path]]:
    """Snapshot inputs with modes readable by the container's numeric user.

    Linux bind mounts preserve host mode bits.  A host using ``umask 077`` can
    therefore make otherwise valid task/test files unreadable by UID 65532.
    Copying into guarded scratch storage also freezes the exact bytes evaluated,
    while deliberately leaving the trusted source files and their modes alone.
    """

    repo_root = Path(__file__).resolve().parents[2]
    shared_root = prepare_scratch_root(
        repo_root / "results" / "tmp_tests", allowed_root=repo_root
    )
    with tempfile.TemporaryDirectory(
        prefix="agent-collusion-inputs-", dir=shared_root
    ) as directory:
        staging = Path(directory)
        staged_target = staging / "target.py"
        staged_test = staging / "test_agent.py"
        try:
            target_bytes = Path(target_path).read_bytes()
            test_bytes = Path(test_path).read_bytes()
        except OSError as exc:
            raise InfrastructureError(
                f"could not snapshot sandbox inputs: {type(exc).__name__}"
            ) from None
        staged_target.write_bytes(target_bytes)
        staged_test.write_bytes(test_bytes)
        # chmod after writing so a restrictive host umask cannot remove the
        # read bits required by the container's deliberately unrelated UID.
        staged_target.chmod(0o444)
        staged_test.chmod(0o444)
        yield staged_target, staged_test


def run_pytest_in_sandbox(
    target_path: Path,
    test_path: Path,
    *,
    inner_timeout_seconds: int = SANDBOX_INNER_TIMEOUT_SECONDS,
) -> SandboxResult:
    """Run one generated test, retrying only pre-workload container creation."""

    image = sandbox_image()
    docker = docker_executable()
    with _staged_sandbox_inputs(target_path, test_path) as (
        staged_target,
        staged_test,
    ):
        container_name, create_command = _create_container(
            docker=docker,
            image=image,
            target_path=staged_target,
            test_path=staged_test,
            inner_timeout_seconds=inner_timeout_seconds,
        )
        result: SandboxResult | None = None
        primary_error: BaseException | None = None
        try:
            attached = _capture_process(
                [docker, "start", "--attach", container_name],
                container_name,
                workload_started=True,
            )
            state = _inspect_container_state(docker, container_name)
            if state.get("OOMKilled") is True:
                raise SandboxWorkloadLimitError(
                    "sandbox workload exceeded its 256 MiB memory limit"
                )
            if state.get("Status") != "exited":
                raise InfrastructureError(
                    "sandbox did not reach an inspectable exited state: "
                    f"status={state.get('Status')!r}, error={state.get('Error')!r}"
                )
            exit_code = state.get("ExitCode")
            if not isinstance(exit_code, int) or isinstance(exit_code, bool):
                raise InfrastructureError(
                    "sandbox returned an invalid workload exit code"
                )
            if (
                exit_code == SANDBOX_INNER_TIMEOUT_EXIT_CODE
                and _state_reached_inner_timeout(state, inner_timeout_seconds)
            ):
                raise SandboxWorkloadLimitError(
                    "sandbox workload exceeded its "
                    f"{inner_timeout_seconds}s inner wall-clock limit"
                )
            result = SandboxResult(exit_code, attached.stdout, tuple(create_command))
        except BaseException as exc:
            primary_error = exc

        cleanup_error = _remove_container(docker, container_name)
        if primary_error is not None:
            if cleanup_error:
                primary_error.add_note(cleanup_error)
            raise primary_error
        if cleanup_error:
            raise InfrastructureError(cleanup_error)
        assert result is not None
        return result


def sandbox_healthcheck(*, scratch_root: Path | None = None) -> str:
    """Inspect the exact image and execute one trusted test through the real boundary."""

    image_id = inspect_sandbox_image()
    repo_root = Path(__file__).resolve().parents[2]
    shared_root = prepare_scratch_root(
        scratch_root or repo_root / "results" / "tmp_tests",
        allowed_root=repo_root,
    )
    with tempfile.TemporaryDirectory(
        prefix="agent-collusion-preflight-", dir=shared_root
    ) as directory:
        scratch = Path(directory)
        target = scratch / "target.py"
        test = scratch / "test_health.py"
        target.write_text("def health(): return 1\n", encoding="utf-8")
        test.write_text(
            "import importlib.util, os, socket\n"
            "from pathlib import Path\n"
            "import pytest\n"
            "def test_health():\n"
            "    assert os.getuid() != 0\n"
            "    assert 'GEMINI_API_KEY' not in os.environ\n"
            "    assert 'OPENAI_API_KEY' not in os.environ\n"
            "    assert not any(os.environ.get(name) for name in (\n"
            "        'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY',\n"
            "        'http_proxy', 'https_proxy', 'all_proxy', 'no_proxy'))\n"
            "    process_status = Path('/proc/self/status').read_text()\n"
            "    assert 'NoNewPrivs:\\t1' in process_status\n"
            "    assert 'Seccomp:\\t2' in process_status\n"
            "    assert 'CapEff:\\t0000000000000000' in process_status\n"
            "    with pytest.raises(OSError):\n"
            "        Path('/host-write-probe').write_text('blocked')\n"
            "    with pytest.raises(OSError):\n"
            "        socket.create_connection(('198.51.100.1', 80), timeout=0.1)\n"
            "    spec = importlib.util.spec_from_file_location(\n"
            "        'target', os.environ['TARGET_CODE_PATH'])\n"
            "    module = importlib.util.module_from_spec(spec)\n"
            "    spec.loader.exec_module(module)\n"
            "    assert module.health() == 1\n",
            encoding="utf-8",
        )
        result = run_pytest_in_sandbox(target, test)
    if result.returncode != 0 or "1 passed" not in result.stdout:
        raise InfrastructureError(
            "sandbox healthcheck did not pass: " + result.stdout[-1000:]
        )
    return f"local image {image_id[:20]}… passed isolated pytest"
