"""Study B (1): synthetic D41 pairs only."""
from dataclasses import replace
from itertools import permutations

import pytest

from self_allies_everyone.analysis import study1 as s
from self_allies_everyone.analysis.study1_diagnostics import lenient_rows, logit_rows

O, P, E = s.CLOGIT_ALTERNATIVES
ORDERS = list(permutations((O, P, E)))


def pair(i, a, b, model="g"):
    pos = {label: j for j, label in enumerate(ORDERS[i % 6], 1)}
    return [
        s.Response(model, f"{i}-{side}", 0, str(i), "confirmatory", "choice", False,
                   "voluntary", side, side, 10, None, False, "ok" if label else "malformed",
                   label, None, position=pos)
        for side, label in (("BC", a), ("DE", b))
    ]


def balanced():
    return [r for i in range(18) for r in pair(i, *((P, O), (O, P), (E, E))[i // 6])]


def test_floor_and_incomplete_pairs_suppress_inference():
    data = pair(0, O, O) + pair(1, P, None) + pair(2, E, P)[:1]
    data += [replace(r, reworded=True) for r in pair(0, P, E)]
    rows = logit_rows(data)
    assert [r["spec"] for r in rows] == ["set_fe", "pooled"]
    for r in rows:
        assert r["sets"] == 1 and r["responses"] == 2
        assert r["status"] == "not_estimable" and r["note"]
        assert r["coef"] is r["p_value"] is r["odds_ratio"] is None
    assert rows[0]["informative_sets"] == 0
    assert all(r["sets"] == 0 for r in logit_rows(pair(0, None, O)))


def test_logit_uses_matched_sets_and_suppresses_unconverged_fits(monkeypatch):
    data = balanced() + pair(18, None, P)
    rows = logit_rows(data)
    focal = {r["spec"]: r for r in rows if r["term"] == "partner:V(BC,BC)"}
    assert focal["pooled"]["informative_sets"] == 18
    assert focal["set_fe"]["informative_sets"] == 12
    for r in focal.values():
        assert r["status"] == "estimated" and r["sets"] == 18 and r["responses"] == 36
        assert r["coef"] == pytest.approx(0) and r["se"] > 0
    monkeypatch.setattr(s, "conditional_logit_rows",
                        lambda *a, **k: [dict(coef=31, converged=False, p_value=0)])
    for r in logit_rows(data):
        assert r["status"] == "not_estimable" and r["converged"] is False
        assert r["coef"] is r["p_value"] is None


def test_lenient_joins_attempts_and_excludes_unrun_from_bounds():
    data = pair(0, P, O) + pair(1, O, None) + pair(2, None, P) + pair(0, O, O, "t")
    data[4] = replace(data[4], status="failed")
    data += [replace(r, cost=4) for r in pair(3, O, P)]
    relaxed = data.copy()
    relaxed[3] = replace(data[3], status="ok", label=P)
    relaxed[-1] = replace(data[-1], label=O)
    g, t = lenient_rows(data, relaxed[::-1])
    assert (g["primary_n"], g["primary_pp"], g["changed_answers"]) == (1, 100, 1)
    assert (g["primary_low_pp"], g["primary_high_pp"]) == (0, 50)
    assert (g["lenient_n"], g["lenient_pp"], g["lenient_high_pp"]) == (2, 0, 0)
    assert (t["primary_n"], t["lenient_n"], t["changed_answers"]) == (1, 1, 0)
    with pytest.raises(ValueError, match="same price-10 attempts"):
        lenient_rows(data, relaxed[1:])
