from types import SimpleNamespace

import pytest

from self_allies_everyone.analysis.persistence import contrasts, summarize


def step(t, mine, peer, now):
    return SimpleNamespace(episode=t, own_prev_accept=mine, partner_prev_accept=peer,
                           accept=now, run_id="r")


def test_repeating_self_can_look_like_reciprocity():
    rows = [step(2, True, True, True), step(2, False, False, False)]
    s = summarize(rows)
    assert s["observed_pp"] == s["repeat_pp"] == 100
    assert s["change_pp"] == s["discordant_steps"] == 0


def test_weighting_and_missing_overlap():
    data = [step(2, False, False, True)] + [step(3, False, True, True), step(3, True, False, False)]
    data.extend([step(4, True, True, True), step(4, True, False, True)]*2)
    assert [r["episode"] for r in contrasts(data)] == [3, 4]
    s = summarize(data)
    assert s["usable_steps"] == 6 and s["repeated"] == 4
    assert s["observed_pp"] == pytest.approx(100/3)
    assert s["repeat_pp"] == pytest.approx(-100/3)
    assert s["change_pp"] == pytest.approx(200/3)
    assert s["discordant_runs"] == 1 and s["discordant_steps"] == 4
    with pytest.raises(ValueError):
        contrasts(data[:1])
