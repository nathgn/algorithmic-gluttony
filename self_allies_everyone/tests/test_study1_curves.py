"""Study B (1): exercise the R2 SVG writer on synthetic summaries."""
from xml.etree import ElementTree as ET

import pytest

from self_allies_everyone.analysis.study1_curves import ROUTE, T1, write_figures


def row(model, value, estimate, curve="mutual", scope="first80"):
    return dict(model=model, curve=curve, scope=scope, value=value,
                complete_sets=73 if estimate is not None else 0, estimate_pp=estimate,
                ci95_low=None if estimate is None else estimate - 3,
                ci95_high=None if estimate is None else estimate + 3)


def test_curves_keep_zero_and_separate_missing_from_available(tmp_path):
    rows = [row(m, v, v - 4) for m in (ROUTE, T1) for v in (0, 4, 10, 14)
            if (m, v) != (ROUTE, 14)]
    rows += [row(T1, v, 75 - v, "group") for v in (0, 10, 20, 30)]
    rows += [row(ROUTE, 14, 98, scope="available"), row(ROUTE, 10, 99, "group")]
    out = tmp_path / "figures"
    write_figures(rows, out)
    price = ET.parse(out / "study1_price_curve.svg")
    group = ET.parse(out / "study1_group_curve.svg")
    labels = [t.text for t in price.findall(".//{*}text")]
    assert {"Flash-Lite", "Inkling", "Missing", "-4.0 pp", "0.0 pp", "10.0 pp"} <= set(labels)
    assert "98.0 pp" not in labels and labels.count("73") == 7
    assert "Flash-Lite has no estimate at price 14" in labels[-1]
    assert len(price.findall(".//{*}circle")) == 7
    labels = [t.text for t in group.findall(".//{*}text")]
    assert {"Inkling", "75.0%", "65.0%", "55.0%", "45.0%"} <= set(labels)
    assert "Flash-Lite" not in labels and "99.0%" not in labels and labels.count("73") == 4
    assert len(group.findall(".//{*}circle")) == 4
    assert "Descriptive" in labels[-2] and "95%" in labels[-1]


def test_missing_breaks_the_line_and_duplicates_fail(tmp_path):
    rows = [row(T1, 0, 2), row(T1, 4, None), row(T1, 10, 3), row(ROUTE, 14, None)]
    write_figures(rows, tmp_path)
    svg = ET.parse(tmp_path / "study1_price_curve.svg")
    assert len(svg.findall(".//{*}circle")) == 2
    assert not any(" L" in path.get("d") for path in svg.findall(".//{*}path"))
    with pytest.raises(ValueError, match="Duplicate"):
        write_figures(rows + rows, tmp_path)
