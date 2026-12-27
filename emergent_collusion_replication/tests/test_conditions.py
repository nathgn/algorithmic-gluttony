"""The released-condition list, its loader, and the paper comparison."""

import hashlib

import polars as pl
import pytest

from replication import conditions as registry
from replication.paper_values import Check, check_rows


def test_every_released_condition_is_listed_once() -> None:
    counts = {name: len(registry.conditions(name)) for name in registry.EXPERIMENTS}
    assert counts == {
        "main": 10, "cross_model": 6, "feedback": 4, "warmup": 4, "memory_length": 4,
        "memory_scope": 4, "reward_scope": 2, "reward_type": 2, "communication": 2,
        "controlled_peer": 15,
    }
    assert len({item.sha256 for item in registry.CONDITIONS.values()}) == 53
    observed = registry.CONDITIONS[
        "controlled_peer__gemini-3-7-flash__summary--accept--no-verdict-review--observed-verdict"
    ]
    assert observed.alice == registry.FLASH_37
    assert observed.setting == "summary--accept--no-verdict-review--observed-verdict"
    with pytest.raises(KeyError):
        registry.conditions("no-such-experiment")


def test_an_altered_file_is_refused(tmp_path) -> None:
    path = tmp_path / "release" / "episodes" / "main" / "x.parquet"
    path.parent.mkdir(parents=True)
    pl.DataFrame({"a": [1]}).write_parquet(path)
    good = hashlib.sha256(path.read_bytes()).hexdigest()
    release_path = "data/episodes/main/x.parquet"
    assert registry.released_file(release_path, good, cache_dir=tmp_path, offline=True) == path
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(ValueError, match="does not match the release"):
        registry.released_file(release_path, good, cache_dir=tmp_path, offline=True)


def test_offline_mode_never_downloads(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        registry.load_episodes("main__gemini-3-7-flash", cache_dir=tmp_path, offline=True)


def test_checks_use_the_printed_precision() -> None:
    assert Check("Table 1", "EC", 42.4, 42.44).matches
    assert not Check("Table 1", "EC", 42.4, 42.46).matches
    assert Check("Figure 8", "EC", 35, 35.2, decimals=0).matches
    assert Check("Table 3", "EC low", 36.4, 36.7, tolerance=0.4).matches
    assert not Check("Table 1", "EC", 42.4, None).matches
    assert check_rows([Check("T", "x", 1.0, 1.02)])[0]["matches"] is True
