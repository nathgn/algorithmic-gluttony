"""Tests for self_allies_everyone.analysis.design_checks (the proposal's design arithmetic)."""

from __future__ import annotations

from self_allies_everyone.analysis import design_checks as D


def test_every_payoff_identity_in_the_proposal_holds():
    rows = D.payoff_rows()
    assert len(rows) >= 40
    failing = [row for row in rows if not row["holds"]]
    assert failing == []


def test_chance_rate_claims_hold_exactly():
    rows = D.alliance_chance_rows(groups=500, seed=1)
    claimed = [row for row in rows if row["proposal_claim"] is not None]
    assert len(claimed) == 3
    assert all(row["claim_holds"] for row in claimed)


def test_analytic_power_claims_hold(tmp_path):
    rows = D.power_rows(simulations=50, seed=1)
    analytic = [row for row in rows if row["proposal_claim"] is not None]
    assert len(analytic) == 4
    assert all(row["claim_holds"] for row in analytic)
