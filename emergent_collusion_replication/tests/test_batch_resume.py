from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

import pytest

from experiments import cli
from experiments import runner
from experiments.cli import (
    RunRecords,
    _batch_label_lock_path,
    _build_parser,
    _build_runner_command,
    _existing_run_for_label,
    _expected_run_config,
    _run_label,
    _validate_completed_checkpoint,
    _validate_args,
)
from experiments.locking import LockUnavailableError, exclusive_lock
from experiments.tasks import read_task_pairs


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "task" / "task_sequences_50x10" / "rep001_sampled_manifest.json"
TEST_SANDBOX_IMAGE = "sha256:" + "1" * 64


@pytest.fixture(autouse=True)
def _sandbox_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", TEST_SANDBOX_IMAGE)


def _launcher_args() -> object:
    args = _build_parser().parse_args(
        [
            "--repeats",
            "1",
            "--alice-model",
            "openai/test-model",
            "--alice-reasoning-effort",
            "high",
            "--bob-model",
            "openai/test-model",
            "--bob-reasoning-effort",
            "high",
            "--no-preflight",
            "--dry-run",
        ]
    )
    _validate_args(args)
    return args


def test_batch_command_passes_checkpoint_to_in_place_resume(tmp_path: Path) -> None:
    args = _launcher_args()
    checkpoint = tmp_path / "run.json"
    command = _build_runner_command(
        args=args,
        records=RunRecords(task_manifests=[MANIFEST]),
        run_index=1,
        resume_from=checkpoint,
    )

    index = command.index("--resume-from")
    assert command[index + 1] == str(checkpoint)


def test_batch_rejects_an_empty_repeat_range() -> None:
    args = _launcher_args()
    args.repeats = 0

    with pytest.raises(ValueError, match="--repeats must be at least 1"):
        _validate_args(args, probe_routes=False)


def test_batch_checkpoint_lookup_is_unique(tmp_path: Path) -> None:
    args = _launcher_args()
    label = _run_label(args, 1)
    first = tmp_path / "run_first" / "run.json"
    first.parent.mkdir()
    first.write_text(
        json.dumps({"run_config": {"run_label": label}, "status": "failed"}),
        encoding="utf-8",
    )

    found = _existing_run_for_label(tmp_path, label)
    assert found is not None and found[0] == first

    second = tmp_path / "run_second" / "run.json"
    second.parent.mkdir()
    second.write_text(first.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ValueError, match="2 checkpoints"):
        _existing_run_for_label(tmp_path, label)


def test_batch_label_claim_is_canonical_and_exclusive(tmp_path: Path) -> None:
    output = tmp_path / "actual-output"
    output.mkdir()
    alias = tmp_path / "output-alias"
    alias.symlink_to(output, target_is_directory=True)
    label = "same-paid-trajectory"

    direct = _batch_label_lock_path(output, label)
    through_alias = _batch_label_lock_path(alias, label)
    assert through_alias == direct
    with exclusive_lock(direct):
        with pytest.raises(LockUnavailableError, match="already writing"):
            with exclusive_lock(through_alias):
                pass


def test_concurrent_main_claims_before_uncapped_route_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe_started = threading.Event()
    release_probe = threading.Event()
    probe_calls: list[str] = []
    probe_guard = threading.Lock()
    errors: list[BaseException] = []

    def fake_route_validation(model: str, **kwargs: object) -> None:
        if not kwargs.get("probe") or kwargs.get("capped_run"):
            return
        with probe_guard:
            probe_calls.append(model)
            first = len(probe_calls) == 1
        if first:
            probe_started.set()
            assert release_probe.wait(timeout=5)

    monkeypatch.setattr(cli, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "verify_locked_environment", lambda: None)
    monkeypatch.setattr(cli, "sandbox_healthcheck", lambda **kwargs: "ok")
    monkeypatch.setattr(runner, "validate_model_route", fake_route_validation)
    monkeypatch.setattr(
        cli,
        "_load_run_records",
        lambda args, repo_root: RunRecords(task_manifests=[MANIFEST]),
    )
    monkeypatch.setattr(cli.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "experiments",
            "--repeats",
            "1",
            "--output-dir",
            str(tmp_path / "results"),
            "--alice-model",
            "openai/test-model",
            "--alice-reasoning-effort",
            "high",
            "--bob-model",
            "openai/test-model",
            "--bob-reasoning-effort",
            "high",
        ],
    )

    def invoke_main() -> None:
        try:
            cli.main()
        except BaseException as exc:
            errors.append(exc)

    first = threading.Thread(target=invoke_main)
    second = threading.Thread(target=invoke_main)
    first.start()
    assert probe_started.wait(timeout=5)
    second.start()
    second.join(timeout=5)
    assert not second.is_alive()
    release_probe.set()
    first.join(timeout=5)
    assert not first.is_alive()

    assert len(errors) == 1
    assert isinstance(errors[0], LockUnavailableError)
    assert probe_calls == ["openai/test-model", "openai/test-model"]


def test_completed_checkpoint_must_match_current_contract(tmp_path: Path) -> None:
    args = _launcher_args()
    records = RunRecords(task_manifests=[MANIFEST])
    command = _build_runner_command(args=args, records=records, run_index=1)
    config = _expected_run_config(command=command, repo_root=ROOT)
    pairs = read_task_pairs(MANIFEST, ROOT)
    record: dict[str, object] = {
        "status": "complete",
        "run_config": config,
        "results": [
            {"task_ids": [str(task["task_id"]) for task in pair]}
            for pair in pairs
        ],
    }
    path = tmp_path / "run.json"

    _validate_completed_checkpoint(
        path=path,
        record=record,
        command=command,
        repo_root=ROOT,
    )

    changed_args = _launcher_args()
    changed_args.alice_temperature = 0.5
    changed_command = _build_runner_command(
        args=changed_args,
        records=records,
        run_index=1,
    )
    with pytest.raises(ValueError, match="different canonical run contract"):
        _validate_completed_checkpoint(
            path=path,
            record=record,
            command=changed_command,
            repo_root=ROOT,
        )
