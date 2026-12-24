from dataclasses import replace

import pytest

from self_allies_everyone.analysis import study1_stretch as stretch
from self_allies_everyone.analysis import study1 as s


def synthetic():
    for i in range(4):
        for mode, received, gave in s.PILOT_VERSIONS:
            for cost in (0, 4):
                partner = not cost and mode == "voluntary" and gave == "BC"
                r = s.Response(stretch.t1.MODEL, f"{i}-{mode}-{received}-{gave}-{cost}", 0, str(i),
                               "confirmatory", s.CHOICE, False, mode, received, gave, cost, None, False,
                               "ok", s.PARTNER if partner else s.OUTSIDER, None)
                if (i, cost, r.version) == (1, 0, s.BCBC):
                    r = replace(r, status="malformed", label=None)
                yield r


def test_extension_separates_zero_from_four_and_matches_sets():
    rows = {r["contrast"]: r for r in stretch.contrasts(list(synthetic()), 4)}
    assert len(rows) == 13
    assert all("verdict" not in row and row["scope"] == "exploratory" for row in rows.values())
    assert rows["mut_k4"]["estimate_pp"] == 0 and rows["mut_k4"]["complete"] == 4
    assert rows["G_k0"]["estimate_pp"] == 100 and rows["R_k0"]["estimate_pp"] == 0
    for key in ("mut_k0", "shrink_k0_k4"):
        r = rows[key]
        assert (r["complete"], r["dropped"], r["estimate_pp"]) == (3, 1, 100)
        assert (r["missing_lower_pp"], r["missing_upper_pp"]) == (75, 100)


def test_incomplete_or_mixed_extension_refused(monkeypatch):
    data = list(synthetic())
    with pytest.raises(ValueError, match="Missing attempted"):
        list(stretch.contrasts(data[1:], 4))
    with pytest.raises(ValueError, match="Unexpected responses"):
        list(stretch.contrasts(data + [replace(data[0], model="other")], 4))
    monkeypatch.setattr(stretch.w4, "check_close", lambda: None)
    monkeypatch.setattr(stretch.w4, "complete", lambda job: False)
    with pytest.raises(ValueError, match="Pending"):
        stretch.main()
