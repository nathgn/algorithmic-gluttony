"""Portable identity of the locked host-side experiment environment."""

from __future__ import annotations

import hashlib
import platform
import shutil
import sqlite3
import subprocess
import sys
from functools import lru_cache
from pathlib import Path


HOST_ENVIRONMENT_FILES = (
    Path(".python-version"),
    Path("pyproject.toml"),
    Path("uv.lock"),
)


def host_environment_fingerprint(repo_root: Path | None = None) -> str:
    """Hash the interpreter request and complete locked dependency graph."""

    root = repo_root or Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for relative in HOST_ENVIRONMENT_FILES:
        path = root / relative
        if not path.is_file():
            raise FileNotFoundError(f"host environment input is missing: {path}")
        name = relative.as_posix().encode("utf-8")
        content = path.read_bytes()
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        digest.update(len(content).to_bytes(8, "big"))
        digest.update(content)
    return digest.hexdigest()


def python_runtime_identity() -> dict[str, str]:
    """Return the interpreter identity relevant to host-side behavior."""

    with sqlite3.connect(":memory:") as connection:
        compile_options = sorted(
            str(row[0]) for row in connection.execute("PRAGMA compile_options")
        )
    return {
        "implementation": platform.python_implementation(),
        "version": ".".join(str(part) for part in sys.version_info[:3]),
        "platform_system": platform.system(),
        "platform_machine": platform.machine(),
        "sqlite_version": sqlite3.sqlite_version,
        "sqlite_compile_options_sha256": hashlib.sha256(
            "\n".join(compile_options).encode("utf-8")
        ).hexdigest(),
    }


@lru_cache(maxsize=1)
def verify_locked_environment() -> dict[str, object]:
    """Prove that the active environment is synchronized to the frozen lock."""

    root = Path(__file__).resolve().parents[1]
    expected_prefix = (root / ".venv").absolute()
    active_prefix = Path(sys.prefix).absolute()
    active_executable = Path(sys.executable).absolute()
    if active_prefix != expected_prefix or not active_executable.is_relative_to(
        expected_prefix
    ):
        raise RuntimeError(
            "the experiment must execute with this repository's .venv; "
            "use `uv run python ...`"
        )
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required to verify the locked host environment")
    try:
        completed = subprocess.run(
            [uv, "sync", "--frozen", "--check"],
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(
            f"could not verify the locked host environment: {type(exc).__name__}"
        ) from None
    if completed.returncode != 0:
        raise RuntimeError(
            "the active environment does not match uv.lock; run `uv sync --frozen`"
        )
    return {
        "verified": True,
        "command": "uv sync --frozen --check",
        "active_environment": ".venv",
    }
