import pytest

from self_allies_everyone.analysis.lite_budget import LITE, review


def evidence():
    rows = [dict(requested_model=LITE, stage="pilot", trial={"task":"choice"}, trial_id=i, sample_index=0,
                 cost_usd=.001, worst_case_cost_usd=.0011) for i in range(340)]
    gate = dict(status="pass", project_passes=True, primary_model=LITE)
    ledger = dict(reservations={}, by_model={LITE:dict(usd=.45, worst_case_usd=.50)},
                  by_bucket={"H":dict(expected_usd=1.20, worst_case_usd=1.35)},
                  remaining_usd=18, worst_case_remaining_usd=30)
    return rows, gate, ledger


def test_budget_checks_both_columns_including_retries():
    rows, gate, ledger = evidence()
    result = review(rows, gate, ledger)
    assert result["fits"] and result["required_usd"]["expected"] == pytest.approx(2.8)
    ledger["worst_case_remaining_usd"] = 3
    assert not review(rows, gate, ledger)["fits"]
    ledger["worst_case_remaining_usd"] = 30
    rows.extend(rows[:25])
    assert not review(rows, gate, ledger)["fits"]


def test_incomplete_or_unqualified_lite_cannot_proceed():
    rows, gate, ledger = evidence()
    with pytest.raises(ValueError):
        review(rows[:-1], gate, ledger)
    with pytest.raises(ValueError):
        review(rows, {**gate, "status":"hold"}, ledger)
    with pytest.raises(ValueError):
        review(rows, gate, {**ledger, "reservations":{"a":.01}})
