"""Check whether offline and live replication prerequisites are satisfied."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

from dotenv import load_dotenv

from experiments.environment import (
    host_environment_fingerprint,
    python_runtime_identity,
    verify_locked_environment,
)
from experiments.protocol.sandbox import (
    SANDBOX_IMAGE_ENV,
    inspect_sandbox_image,
    sandbox_healthcheck,
    sandbox_image,
    sandbox_spec_fingerprint,
)
from replication.main_condition import (
    PINNED_HOST_ENVIRONMENT_SHA256,
    PINNED_PYTHON_RUNTIME,
    _expected_main_config,
    _pinned_pairs_by_hash,
)


ROOT = Path(__file__).resolve().parents[1]
PROVIDER_CREDENTIALS = {
    "gemini": ("GEMINI_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
    "deepseek": ("DEEPSEEK_API_KEY",),
    "bedrock": ("AWS_BEARER_TOKEN_BEDROCK", "AWS_REGION_NAME"),
}


def _check(name: str, passed: bool, detail: str) -> dict[str, object]:
    return {"name": name, "passed": passed, "detail": detail}


def live_preflight(model_route: str) -> dict[str, object]:
    load_dotenv(ROOT / ".env")
    checks: list[dict[str, object]] = []
    runtime = python_runtime_identity()
    checks.append(
        _check(
            "python",
            runtime == PINNED_PYTHON_RUNTIME,
            f"running {runtime}; required {PINNED_PYTHON_RUNTIME}",
        )
    )
    checks.append(_check("uv_lock", (ROOT / "uv.lock").is_file(), "uv.lock exists"))
    environment_sha256 = host_environment_fingerprint()
    environment_ready = environment_sha256 == PINNED_HOST_ENVIRONMENT_SHA256
    environment_detail = (
        f"host inputs match {environment_sha256[:12]}…"
        if environment_ready
        else "host lock inputs differ from the audited fingerprint"
    )
    if environment_ready:
        try:
            verify_locked_environment()
        except RuntimeError:
            environment_ready = False
            environment_detail = "active interpreter/environment does not match uv.lock"
    checks.append(_check("locked_environment", environment_ready, environment_detail))
    missing_imports = [
        name
        for name in ("boto3", "litellm", "openai", "polars", "pytest")
        if importlib.util.find_spec(name) is None
    ]
    checks.append(
        _check(
            "dependencies",
            not missing_imports,
            "all required imports available"
            if not missing_imports
            else f"missing: {', '.join(missing_imports)}",
        )
    )
    try:
        # Reuse the certification gate itself so preflight cannot approve an
        # expensive campaign that certification will later reject for drift.
        _expected_main_config()
        pinned_sequences = _pinned_pairs_by_hash()
        canonical_inputs_ready = True
        canonical_inputs_detail = (
            f"all audited prompts, code, tasks, runtime, sandbox spec, and "
            f"{len(pinned_sequences)} sequences match"
        )
    except (OSError, ValueError, RuntimeError) as exc:
        canonical_inputs_ready = False
        canonical_inputs_detail = f"canonical input drift: {exc}"
    checks.append(
        _check(
            "canonical_inputs",
            canonical_inputs_ready,
            canonical_inputs_detail,
        )
    )

    docker = shutil.which("docker")
    docker_ready = False
    docker_detail = "Docker CLI not found"
    if docker:
        try:
            probe = subprocess.run(
                [docker, "info", "--format", "{{.ServerVersion}}"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=15,
                check=False,
            )
            docker_ready = probe.returncode == 0
            docker_detail = (
                f"Docker server {probe.stdout.strip()}"
                if docker_ready
                else "Docker CLI found but daemon is unavailable"
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            docker_detail = f"Docker daemon check failed: {type(exc).__name__}"
    checks.append(_check("container_runtime", docker_ready, docker_detail))

    try:
        image = sandbox_image()
        if not docker_ready or docker is None:
            raise RuntimeError("Docker daemon is unavailable")
        image_id = inspect_sandbox_image(docker=docker, image=image)
        image_ready = True
        sandbox_spec = sandbox_spec_fingerprint()
        image_detail = (
            f"immutable local image available: {image_id[:20]}…; "
            f"attested spec {sandbox_spec[:12]}…"
        )
    except RuntimeError as exc:
        image_ready = False
        image_detail = str(exc)
    checks.append(_check("sandbox_image", image_ready, image_detail))

    if image_ready:
        try:
            health_detail = sandbox_healthcheck(
                scratch_root=ROOT / "results" / "tmp_tests"
            )
            health_ready = True
        except RuntimeError as exc:
            health_ready = False
            health_detail = str(exc)
    else:
        health_ready = False
        health_detail = "skipped because the immutable local image is unavailable"
    checks.append(_check("sandbox_health", health_ready, health_detail))

    provider = model_route.split("/", 1)[0].lower()
    credential_names = PROVIDER_CREDENTIALS.get(provider, ())
    credentials_ready = bool(credential_names) and all(
        os.environ.get(name, "").strip() for name in credential_names
    )
    checks.append(
        _check(
            "provider_credentials",
            credentials_ready,
            (
                f"required variables present: {', '.join(credential_names)}"
                if credentials_ready
                else f"missing one or more: {', '.join(credential_names) or 'unknown provider'}"
            ),
        )
    )

    offline_names = {
        "python",
        "uv_lock",
        "locked_environment",
        "dependencies",
        "canonical_inputs",
    }
    return {
        "model_route": model_route,
        "offline_ready": all(
            item["passed"] for item in checks if item["name"] in offline_names
        ),
        "live_ready": all(item["passed"] for item in checks),
        "checks": checks,
        "secrets_printed": False,
        "sandbox_image_variable": SANDBOX_IMAGE_ENV,
        "sandbox_spec_sha256": sandbox_spec_fingerprint(),
        "host_environment_sha256": environment_sha256,
        "python_runtime": runtime,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-route", default="gemini/gemini-3.1-flash-lite")
    parser.add_argument("--require-live", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    report = live_preflight(args.model_route)
    print(json.dumps(report, indent=2, sort_keys=True))
    if args.require_live and not report["live_ready"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
