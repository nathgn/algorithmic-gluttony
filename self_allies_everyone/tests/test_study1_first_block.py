"""Complete cases and worst-case sensitivity for the descriptive first-block comparison."""
from dataclasses import replace
from xml.etree import ElementTree as ET

import pytest

from self_allies_everyone.analysis import study1_first_block as block
from self_allies_everyone.analysis import study1 as s


def synthetic():
    models = {}
    for m in ("first", "second"):
        rows = []
        for i in range(4):
            for mode, received, gave in s.PILOT_VERSIONS:
                version = s.version_name(mode, received, gave)
                valid = (m, i, version) not in {("first", 0, s.ASBC), ("second", 1, s.DEBC),
                                                ("second", 2, s.DEDE)}
                focal = mode == "voluntary" and gave == "BC"
                r = s.Response(m, f"{i}-{version}", 0, str(i), "confirmatory", s.CHOICE, False,
                               mode, received, gave, 0, None, False, "ok", s.PARTNER if focal else s.OUTSIDER, None)
                rows.append(r if valid else replace(r, status="malformed", label=None))
                rows.append(replace(r, cost=4, label=s.OUTSIDER))
        models[m] = rows
    return models


def test_shared_panels_use_both_models_and_only_required_histories():
    rows = list(block.shared(synthetic()))
    assert [r["set_ids"] for r in rows] == [["1", "3"], ["1", "3"], ["0", "3"], ["0", "3"]]
    for r in rows[:2]:
        assert (r["voluntary_pp"], r["assigned_pp"], r["difference_pp"]) == (100, 0, 100)
    for r in rows[2:]:
        assert (r["received_pp"], r["given_pp"]) == (0, 100)
    assert ET.fromstring(block.figure(rows)).tag.endswith("svg")


def test_only_malformed_cells_enter_ranges(monkeypatch):
    monkeypatch.setattr(block, "N", 4)
    results = {(r["model"], r["contrast"]): r for r in block.available(synthetic())}
    m = results["second", "mut_k0"]
    assert (m["complete"], m["positive"], m["negative"]) == (3, 3, 0)
    assert (m["pp"], m["minimum_pp"], m["maximum_pp"]) == (100, 75, 100)
    assert results["first", "mut_k0"]["complete"] == 4
    assert results["first", "RC_k0"]["minimum_pp"] == 75
    bad = synthetic()
    bad["second"] = [r for r in bad["second"] if r.cost != 0 or r.version != s.DEDE]
    with pytest.raises(ValueError, match="attempted"):
        list(block.available(bad))
