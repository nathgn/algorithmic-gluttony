"""Fixtures for testing the paper certifier separately from the Study 3 runner."""

from __future__ import annotations

import io
import subprocess
import tarfile
from pathlib import Path

import pytest

from experiments.output import _content_tree_sha256, run_source_fingerprints
from replication import main_condition


@pytest.fixture(scope="session")
def _paper_code_hash(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Hash the last pre-Study 3 snapshot using the real run-contract algorithm."""
    commit = "3f7e55b96a7e083e4664404cdc16eebfd05ec129"
    source = Path(__file__).resolve().parents[1]
    archived = subprocess.run(
        ["git", "archive", commit, "experiments"],
        cwd=source,
        capture_output=True,
        check=False,
    )
    if archived.returncode:
        pytest.skip(f"paper certification fixtures need pre-Study 3 commit {commit}")
    paper = tmp_path_factory.mktemp("paper")
    with tarfile.open(fileobj=io.BytesIO(archived.stdout)) as archive:
        archive.extractall(paper, filter="data")
    digest = _content_tree_sha256(paper, (Path("experiments"),), suffixes=frozenset({".py"}))
    assert digest == main_condition.PINNED_EXPERIMENT_CODE_SHA256
    return digest


@pytest.fixture
def audited_paper_source(monkeypatch: pytest.MonkeyPatch, _paper_code_hash: str) -> None:
    """Simulate paper runs with the original source and the current real task files."""
    monkeypatch.setattr(
        main_condition,
        "run_source_fingerprints",
        lambda: (run_source_fingerprints()[0], _paper_code_hash),
    )
