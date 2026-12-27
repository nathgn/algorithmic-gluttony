"""Compare recomputed numbers with the numbers printed in the paper."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


PAPER = "arXiv 2609.24967v2"
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "paper_tables"


@dataclass(frozen=True)
class Check:
    """One printed number beside ours.

    ``decimals`` is how many decimals the paper prints. By default the two agree
    when ours rounds to the printed number. Bootstrap intervals depend on random
    draws the paper does not publish, so they may set a wider ``tolerance``.
    """

    source: str
    label: str
    paper: float
    ours: float | None
    decimals: int = 1
    tolerance: float | None = None

    @property
    def allowed(self) -> float:
        return 0.5 * 10**-self.decimals if self.tolerance is None else self.tolerance

    @property
    def matches(self) -> bool:
        return self.ours is not None and abs(self.ours - self.paper) <= self.allowed + 1e-9


CHECK_FIELDS = ("source", "label", "paper", "ours", "allowed_difference", "matches")


def check_rows(checks: Iterable[Check]) -> list[dict[str, object]]:
    return [
        {
            "source": item.source,
            "label": item.label,
            "paper": item.paper,
            "ours": None if item.ours is None else round(item.ours, 4),
            "allowed_difference": item.allowed,
            "matches": item.matches,
        }
        for item in checks
    ]


def write_csv(path: Path, rows: Sequence[dict[str, object]]) -> None:
    """Write rows with a stable column order and Unix line ends."""

    if not rows:
        raise ValueError(f"no rows for {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
