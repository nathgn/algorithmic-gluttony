from __future__ import annotations

from pathlib import Path

import pytest

from experiments.locking import LockUnavailableError, exclusive_lock


def test_exclusive_lock_rejects_a_second_writer_and_can_be_reacquired(
    tmp_path: Path,
) -> None:
    path = tmp_path / ".run.lock"

    with exclusive_lock(path):
        with pytest.raises(LockUnavailableError, match="another process"):
            with exclusive_lock(path):
                raise AssertionError("second writer acquired the lock")

    with exclusive_lock(path):
        assert path.stat().st_mode & 0o777 == 0o600
