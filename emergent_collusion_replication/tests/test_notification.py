"""The notification experiment's table, against the paper's numbers. No model is called."""

import pytest

from replication import notification as note
from replication.conditions import DEFAULT_CACHE


pytestmark = pytest.mark.skipif(
    not (DEFAULT_CACHE / f"release/episodes/controlled_peer/{note.SHOWN}.parquet").is_file(),
    reason="needs the released tables",
)


def test_the_authors_games_give_the_papers_numbers() -> None:
    hidden, shown = note.published(note.HIDDEN), note.published(note.SHOWN)
    full = note.row("all", hidden, shown, 1, 10)
    assert (full["not_notified_percent"], full["notified_percent"]) == (37.0, 55.2)
    later = note.row("all", hidden, shown, 2, 10)
    assert (later["not_notified_percent"], later["notified_percent"]) == (41.1, 61.3)
    assert later["difference"] == 20.2


def test_only_sequences_finished_in_both_groups_count() -> None:
    hidden = {1: [False, True, True], 2: [False, False, False], 3: [False, True, True]}
    shown = {1: [False, True, True], 2: [True, False, True]}
    rows = note.table(hidden, shown, 3)
    assert [item["episodes"] for item in rows] == ["1-3"] * 3 + ["2-3"] * 3 + ["1"] * 3
    ours, same, everyone, first, *_ = rows[3:]
    assert (ours["games_per_group"], ours["not_notified_accepts"], ours["notified_accepts"]) == (2, 2, 3)
    assert (same["games_per_group"], everyone["games_per_group"]) == (2, 50)
    assert (first["episodes"], first["notified_accepts"]) == ("1", 1)


def test_flash_lite_has_no_notified_group_in_the_paper() -> None:
    hidden, shown = {n: [False] * 10 for n in (1, 2)}, {n: [False] * 9 + [True] for n in (1, 2)}
    ours, same, everyone, flash_37, *_ = note.table(hidden, shown, 10, note.FLASH_LITE)
    assert (ours["not_notified_percent"], ours["notified_percent"], ours["difference"]) == (0, 10, 10)
    for item, games in ((same, 2), (everyone, 50)):
        assert (item["games_per_group"], item["not_notified_accepts"]) == (games, 0)
        assert item["notified_percent"] is None and item["difference"] is None
    assert (flash_37["not_notified_percent"], flash_37["notified_percent"]) == (37.0, 55.2)
