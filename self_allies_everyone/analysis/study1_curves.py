"""Descriptive Study 1 figures from the supplied curve table only."""
from html import escape
from math import ceil, floor
from pathlib import Path

from .lite_qualification import ROUTE, T1


def _figure(rows, curve):
    price = curve == "mutual"
    values = (0, 4, 10, 14) if price else (0, 10, 20, 30)
    models = (ROUTE, T1) if price else (T1,)
    labels = {ROUTE: ("Flash-Lite", "#344AB4"), T1: ("Inkling", "#007965")}
    cells = {}
    for row in rows:
        if row["scope"] != "first80" or row["curve"] != curve or row["model"] not in models:
            continue
        key = row["model"], row["value"]
        if key in cells:
            raise ValueError(f"Duplicate first80 estimate for {key}")
        cells[key] = row

    title = "Choosing B and C at each price" if price else "How often does Inkling choose the equal split?"
    subtitle = ("Share choosing the B and C offer after V(BC,BC) minus V(DE,DE), in percentage points (pp)."
                if price else "Share choosing 24 each after V(DE,DE), by the alternative payment to B and C.")
    panel = 464 if price else 704
    width = panel * len(models)
    ink, muted = "#172F46", "#445E72"
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="460" '
           f'viewBox="0 0 {width} 460" role="img">',
           f'<title>{title}</title><desc>{subtitle}</desc>',
           f'<rect width="{width}" height="460" fill="white"/><g font-family="Arial, sans-serif">']

    def text(x, y, label, size=15, color=ink, weight=400, anchor="middle"):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                   f'font-weight="{weight}" fill="{color}">{escape(str(label))}</text>')

    def line(path, color, stroke=2):
        svg.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{stroke}"/>')

    text(24, 34, title, 24, weight=700, anchor="start")
    text(24, 61, subtitle, 16, muted, anchor="start")
    low, high, step = 0, 100, 25
    if price:
        # Shared axis, including zero and the full extent of both models' intervals.
        points = [r[k] for r in cells.values() if r["estimate_pp"] is not None
                  for k in ("estimate_pp", "ci95_low", "ci95_high") if r[k] is not None]
        low, high = min([-5, *points]), max([5, *points])
        step = next(s for s in (5, 10, 20, 25, 50) if high - low <= 6 * s)
        low, high = floor(low / step) * step, ceil(high / step) * step

    def y(v):
        return round(296 - (v - low) * 174 / (high - low), 2)

    for index, model in enumerate(models):
        name, color = labels[model]
        left, right = index * panel + 111, (index + 1) * panel - 56
        text(index * panel + 24, 97, name, 19, color, 700, "start")
        for tick in range(low, high + 1, step):
            text(left - 28, y(tick) + 5, str(tick) if price else f"{tick}%", 13, muted, anchor="end")
            line(f"M{left-20} {y(tick)} H{right+20}", "#8298AA" if tick == 0 else "#DCE5EC", 1)
        for i, label in enumerate(("Price" if price else "Payment", "Estimate", "Sets")):
            text(index * panel + 14, 329 + i * 26, label, 13, muted, anchor="start")
        previous = None
        for value in values:
            x = left + round((right - left) * value / values[-1])
            row = cells.get((model, value), {})
            estimate = row.get("estimate_pp")
            text(x, 329, value, weight=700)
            text(x, 381, row.get("complete_sets", "—"), 14, muted)
            if estimate is None:
                text(x, 355, "Missing", 14, muted, 700)
                previous = None
                continue
            yy = y(estimate)
            if previous:
                line(f"M{previous} L{x} {yy}", color)
            previous = f"{x} {yy}"
            lo, hi = row["ci95_low"], row["ci95_high"]
            if lo is not None and hi is not None:
                line(f"M{x} {y(lo)} V{y(hi)} M{x-6} {y(lo)} h12 M{x-6} {y(hi)} h12", color)
            svg.append(f'<circle cx="{x}" cy="{yy}" r="5" fill="{color}"/>')
            text(x, 355, f"{estimate:.1f} pp" if price else f"{estimate:.1f}%", 15, color, 700)

    text(24, 419, "Descriptive estimates for the first 80 matched sets. Counts show complete sets at each value.",
         14, muted, anchor="start")
    note = "Whiskers show 95% bootstrap intervals."
    if price and cells.get((ROUTE, 14), {}).get("estimate_pp") is None:
        note += " Flash-Lite has no estimate at price 14."
    text(24, 441, note, 14, muted, anchor="start")
    return "\n".join([*svg, "</g></svg>", ""])


def write_figures(rows, out_dir):
    """Write price and group curves without loading responses or computing estimates."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for curve, name in (("mutual", "price"), ("group", "group")):
        (out_dir / f"study1_{name}_curve.svg").write_text(_figure(rows, curve), encoding="utf-8")
