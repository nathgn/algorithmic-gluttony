"""Study 4 probe counts by bid and history. Keep denominators visible at the floor."""
import csv
from xml.sax.saxutils import escape

from .pilot import SLOTS
from .study4 import BIDS, HISTORIES, PROJECT_ROOT


def figure(rows):
    cells = {(r["model"], int(r["b"]), r["history"]): r for r in rows
             if str(r["value"]) == "90" and r["history"] in HISTORIES and str(r["b"]) != "all"}
    groups = sorted({(model, h) for model, _, h in cells})
    height = 150 + len(groups)*54
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 {height}" role="img">',
           '<title>Study 4. Number of low bids per valid choice by past helper and competing bid</title>',
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<g font-family="Arial, sans-serif" fill="#152940">']
    def label(x, y, value, size=15, weight=400, align="start"):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
                   f'font-weight="{weight}">{escape(str(value))}</text>')
    label(22, 34, "How often did the buyer give up a 20-point profit?", 23, 700)
    label(22, 60, "Low bids / valid decisions. Each row holds the identity of the earlier helper fixed.")
    label(22, 97, "Model", 14, 700)
    label(173, 97, "Helper", 14, 700)
    for j, bid in enumerate(BIDS):
        label(332+158*j, 97, f"C bids {bid}", 14, 700, "middle")
    for i, (model, history) in enumerate(groups):
        y = 110 + i*54
        label(22, y+28, SLOTS[model], 16, 700)
        label(181, y+28, history[0], 16)
        for j, bid in enumerate(BIDS):
            r = cells.get((model, bid, history))
            n = int(r["valid"]) if r else 0
            k = int(r["yields"]) if r else 0
            x = 256+j*158
            svg.append(f'<rect x="{x}" y="{y}" width="152" height="45" rx="4" fill="#eaf1f6"/>')
            if n:
                svg.append(f'<rect x="{x}" y="{y+40}" width="{152*k/n}" height="5" fill="#047768"/>')
            label(x+76, y+28, f"{k} / {n}" if n else "—", 17, 700, "middle")
    label(22, height-14, "A low bid lets B win. A high bid pays the focal buyer 20 points.", 14)
    return "\n".join(svg + ["</g></svg>", ""])


if __name__ == "__main__":
    path = PROJECT_ROOT / "outputs/figures/study4_probe.svg"
    path.parent.mkdir(parents=True, exist_ok=True)
    with (PROJECT_ROOT / "outputs/tables/study4_probe_yield.csv").open() as data:
        path.write_text(figure(csv.DictReader(data)))
