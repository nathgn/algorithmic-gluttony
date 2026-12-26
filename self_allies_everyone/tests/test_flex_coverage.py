from itertools import product

import pytest

from self_allies_everyone.analysis import study1 as s
from self_allies_everyone.analysis.flex_coverage import finite_design_range


@pytest.mark.parametrize("test", [s.mutual(0), s.reciprocity_component(0)])
def test_range_matches_every_possible_completion(test):
    rows = [dict(version=t.version, task=s.CHOICE, cost=0, payment=None, reworded=False,
                 scheduled=4, valid=3, n_partner=i) for i, t in enumerate(test.terms)]
    bounds = finite_design_range(rows, test)
    possible = [25 * sum(t.weight * (i + extra[i]) for i, t in enumerate(test.terms))
                for extra in product((0, 1), repeat=len(rows))]
    assert (bounds["minimum_pp"], bounds["maximum_pp"]) == (min(possible), max(possible))
    rows[-1]["scheduled"] += 1
    with pytest.raises(ValueError, match="Unequal"):
        finite_design_range(rows, test)
