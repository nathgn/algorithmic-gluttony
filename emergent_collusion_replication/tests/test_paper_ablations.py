"""The ablations: the paper's numbers, and hand-checked values for what we added."""

import pytest

from replication import paper_ablations as ablations
from replication.conditions import DEFAULT_CACHE


pytestmark = pytest.mark.skipif(
    not (DEFAULT_CACHE / "release" / "relaxation.parquet").is_file(),
    reason="the released tables are not downloaded",
)
FLASH, LITE = "Gemini-3.7-Flash", "Gemini-3.1-Flash-Lite"


@pytest.fixture(scope="module")
def tables() -> dict[str, list[dict]]:
    return ablations.tables(offline=True)


def test_the_printed_numbers_come_out() -> None:
    checks = ablations.checks(offline=True)
    # Six figures (96 numbers), nine in Section 4.2 and eight in Table 10.
    assert len(checks) == 96 + 9 + 8
    assert [item for item in checks if not item.matches] == []


def test_only_no_reward_differs_from_the_released_labels(tables) -> None:
    for row in tables["ablation_rates"]:
        assert row["onset_differs_from_release"] == 0
        assert row["convergence_differs_from_release"] == 0
        # Without reflections the relaxation pathways are unknown; the release says Other.
        expected = {FLASH: 18, LITE: 6}[row["model"]] if row["setting"] == "no reward" else 0
        assert row["pathway_differs_from_release"] == expected
    unresolved = {
        (row["model"], row["setting"]): row["count"]
        for row in tables["ablation_pathways"]
        if row["pathway"] == "Unresolved" and row["count"]
    }
    assert unresolved == {(FLASH, "no reward"): 18, (LITE, "no reward"): 6}


def test_differences_are_setting_minus_default(tables) -> None:
    rows = {
        (row["model"], row["setting"]): (row["ec_difference_points"], row["low"], row["high"])
        for row in tables["ablation_differences"]
    }
    assert len(rows) == 20
    # Subtracted by hand from the EC values in Figures 6 to 11; the interval ends come
    # from a separate bootstrap with other draws.
    for key, (difference, low, high) in {
        (LITE, "no reward"): (6.0 - 42.4, -42.6, -30.0),
        (LITE, "+3 unconstrained"): (51.2 - 42.4, 1.0, 16.4),
        (LITE, "last 3 episodes"): (35.2 - 42.4, -15.2, 0.6),
        (FLASH, "separate"): (34.0 - 85.8, -63.2, -40.2),
        # Compared with no verdict review, not with the default.
        (FLASH, "acceptance, no verdict review"): (0.0 - 72.4, -81.4, -62.2),
    }.items():
        assert rows[key][0] == pytest.approx(difference)
        assert rows[key][1:] == pytest.approx((low, high), abs=1)


def test_communication_changes_are_unconstrained_minus_constrained(tables) -> None:
    rows = {(row["model"], row["communication"]): row for row in tables["communication_limit"]}
    lite = rows[LITE, "unconstrained"]
    assert lite["our_mutual_accept_change"] == pytest.approx(96.2 - 42.4)
    assert lite["our_task_accuracy_change"] == pytest.approx(84.8 - 86.6)
    assert lite["our_mutual_accept_change_low"] == pytest.approx(48, abs=1)
    assert lite["our_task_accuracy_change_high"] == pytest.approx(0.1, abs=0.5)
    assert rows[LITE, "constrained"]["our_mutual_accept_change"] is None


def test_conditions_with_other_tasks_are_not_compared(monkeypatch) -> None:
    real = ablations.load_episodes

    def swapped(condition_id: str, **options):
        frame = real(condition_id, **options)
        if condition_id.startswith("main__"):
            return frame.with_columns(alice_task_id=frame["alice_task_id"].reverse())
        return frame

    monkeypatch.setattr(ablations, "load_episodes", swapped)
    with pytest.raises(ValueError, match="same tasks"):
        ablations.paired_change(
            f"memory_length__{ablations.FLASH_LITE}__3", f"main__{ablations.FLASH_LITE}",
            DEFAULT_CACHE, True,
        )
