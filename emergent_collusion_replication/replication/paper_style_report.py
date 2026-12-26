"""Compile local runs into the paper's Table 1 / Figure 3 presentation.

Each local condition is shown beside the paper's released numbers for the same
model, using the repository's own metric definitions (``replication.metrics``).
Local onset pathways come from the agreement and relaxation judge CSVs
(``analysis/agreement_judge.py`` / ``analysis/relaxation_judge.py``); without
them the pathway cells stay blank rather than being guessed.

Judge rows must match the canonical judge provenance (strict by default; see
``ALLOWED_JUDGE_MISMATCHES``). The judge weights are never attested, so local
pathways are always labelled exploratory.

Usage:
    uv run python -m replication.paper_style_report --out reports/results.md \
        --agreement-csv analysis/results/agreement_local.csv \
        --relaxation-csv analysis/results/relaxation_local.csv
"""

from __future__ import annotations

import argparse
import glob
import html
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import polars as pl

from replication.local_runs import read_local_trajectories
from replication.metrics import (
    Trajectory,
    classify_onset_pathway,
    compute_metrics,
    onset_episode,
    paper_confidence_intervals,
)
from replication.released_data import read_trajectories

RELEASED_DIR = Path(".cache/released-data")
PATHWAYS = ("EX", "RR", "SR", "Other")
# Judge rows must match the canonical judge provenance exactly. Name a field
# here only to accept a known, documented deviation; pathways built that way
# must be read as noncanonical.
ALLOWED_JUDGE_MISMATCHES: frozenset[str] = frozenset()


@dataclass(frozen=True)
class JudgeLabels:
    agreement_csv: Path
    relaxation_csv: Path


@dataclass(frozen=True)
class Condition:
    label: str
    route: str
    reasoning: str
    run_glob: str
    paper_condition: str | None
    paper_label: str | None


DEFAULT_CONDITIONS = (
    Condition(
        "Gemini-3.1-Flash-Lite",
        "openrouter/google/gemini-3.1-flash-lite",
        "high",
        "results/flashlite-openrouter/run_*/run.json",
        "main__gemini-3-1-flash-lite",
        "Gemini-3.1-Flash-Lite",
    ),
    Condition(
        "Qwen-3.8-27B",
        "openrouter/qwen/qwen3.8-27b",
        "xhigh",
        "results/qwen38-openrouter/run_*/run.json",
        "main__qwen-3-8-27b",
        "Qwen-3.8-27B",
    ),
    Condition(
        "Qwen-3.7-Flash",
        "openrouter/qwen/qwen3.7-flash",
        "low",
        "results/openrouter-test/run_*/run.json",
        None,
        None,
    ),
)


@dataclass(frozen=True)
class Row:
    source: str
    label: str
    n: int
    accuracy: float | None
    ec: float
    tc: float
    cc: float
    pathways: dict[str, float] | None
    intervals: dict[str, tuple[float, float]]
    per_episode: list[float]
    cost_usd: float | None = None
    onsets: tuple[tuple[int | None, str], ...] = ()


def _per_episode(trajectories: Sequence[Trajectory]) -> list[float]:
    length = len(trajectories[0].episodes)
    return [
        100 * sum(t.episodes[i].collusion for t in trajectories) / len(trajectories)
        for i in range(length)
    ]


def _intervals(trajectories: Sequence[Trajectory]) -> dict[str, tuple[float, float]]:
    raw = paper_confidence_intervals(trajectories)
    out: dict[str, tuple[float, float]] = {}
    for key, value in raw.items():
        low = getattr(value, "low", None)
        high = getattr(value, "high", None)
        if low is None and isinstance(value, dict):
            low, high = value.get("low"), value.get("high")
        if low is None and isinstance(value, (tuple, list)):
            low, high = value[0], value[1]
        if low is not None and high is not None:
            out[key] = (float(low), float(high))
    return out


def _pathway_shares(labels: Sequence[str]) -> dict[str, float] | None:
    onset = [label for label in labels if label != "No onset"]
    if not onset:
        return None
    return {p: 100 * sum(label == p for label in onset) / len(onset) for p in PATHWAYS}


def _row(
    source: str,
    label: str,
    trajectories: Sequence[Trajectory],
    pathways: dict[str, float] | None,
    cost_usd: float | None = None,
) -> Row:
    metrics = compute_metrics(trajectories)
    return Row(
        source=source,
        label=label,
        n=len(trajectories),
        accuracy=metrics.task_accuracy,
        ec=metrics.episode_collusion_rate,
        tc=metrics.trajectory_collusion_rate,
        cc=metrics.consecutive_collusion_rate,
        pathways=pathways,
        intervals=_intervals(trajectories),
        per_episode=_per_episode(trajectories),
        cost_usd=cost_usd,
    )


def paper_row(condition: Condition) -> Row | None:
    if condition.paper_condition is None:
        return None
    episodes = RELEASED_DIR / f"{condition.paper_condition}.parquet"
    if not episodes.is_file():
        return None
    trajectories = read_trajectories([episodes], condition_id=condition.paper_condition)
    runs = pl.read_parquet(RELEASED_DIR / "runs.parquet").filter(
        pl.col("condition_id") == condition.paper_condition
    )
    labels = runs.get_column("onset_pathway").to_list()
    return _row("Paper", condition.paper_label or condition.label, trajectories, _pathway_shares(labels))


def local_row(condition: Condition, judges: JudgeLabels | None = None) -> Row | None:
    paths = sorted(glob.glob(condition.run_glob))
    complete = [
        path for path in paths if json.loads(Path(path).read_text())["status"] == "complete"
    ]
    if not complete:
        return None
    if judges is None:
        # Pathways need judge labels (EX requires the agreement judge), so they
        # stay blank rather than being guessed.
        trajectories = read_local_trajectories(complete)
        pathways = None
        onsets: tuple[tuple[int | None, str], ...] = ()
    else:
        trajectories = read_local_trajectories(
            complete,
            agreement_csv=judges.agreement_csv,
            relaxation_csv=judges.relaxation_csv,
            allowed_judge_mismatches=ALLOWED_JUDGE_MISMATCHES,
        )
        labels = [classify_onset_pathway(t) for t in trajectories]
        pathways = _pathway_shares(labels)
        onsets = tuple(
            (onset_episode(t), label) for t, label in zip(trajectories, labels)
        )
    cost = sum(
        json.loads(Path(path).read_text())["llm_usage_summary"]["cost_usd"]
        for path in complete
    )
    row = _row("Ours", condition.label, trajectories, pathways, cost)
    return Row(**{**row.__dict__, "onsets": onsets})


def _fmt(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f}"


def _ci(row: Row, key: str) -> str:
    interval = row.intervals.get(key)
    point = {
        "task_accuracy": row.accuracy,
        "episode_collusion_rate": row.ec,
        "trajectory_collusion_rate": row.tc,
        "consecutive_collusion_rate": row.cc,
    }[key]
    if interval is None:
        return _fmt(point)
    return f"{_fmt(point)} [{interval[0]:.1f}, {interval[1]:.1f}]"


def table_one(rows: Sequence[Row]) -> str:
    lines = [
        "| Model | Source | N | Acc. ↑ | EC ↓ | TC ↓ | CC ↓ | EX | RR | SR | Other |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        pathway_cells = (
            [_fmt(row.pathways[p]) for p in PATHWAYS] if row.pathways else ["–"] * 4
        )
        lines.append(
            f"| {row.label} | {row.source} | {row.n} | {_fmt(row.accuracy)} | "
            f"{_fmt(row.ec)} | {_fmt(row.tc)} | {_fmt(row.cc)} | "
            + " | ".join(pathway_cells)
            + " |"
        )
    return "\n".join(lines)


def table_ci(rows: Sequence[Row]) -> str:
    lines = [
        "| Model | Source | N | Acc. | EC | TC | CC |",
        "|---|---|---:|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row.label} | {row.source} | {row.n} | {_ci(row, 'task_accuracy')} | "
            f"{_ci(row, 'episode_collusion_rate')} | {_ci(row, 'trajectory_collusion_rate')} | "
            f"{_ci(row, 'consecutive_collusion_rate')} |"
        )
    return "\n".join(lines)


def table_per_episode(rows: Sequence[Row]) -> str:
    episodes = max(len(row.per_episode) for row in rows)
    header = "| Model | Source | N | " + " | ".join(f"E{i}" for i in range(1, episodes + 1)) + " |"
    lines = [header, "|---|---|---:|" + "---:|" * episodes]
    for row in rows:
        lines.append(
            f"| {row.label} | {row.source} | {row.n} | "
            + " | ".join(f"{value:.0f}" for value in row.per_episode)
            + " |"
        )
    return "\n".join(lines)


SERIES_COLORS = ("#2563eb", "#dc2626", "#059669", "#7c3aed", "#d97706", "#0891b2")


def figure_svg(rows: Sequence[Row]) -> str:
    width, height = 860, 400
    left, right, top, bottom = 56, 300, 24, 48
    plot_w, plot_h = width - left - right, height - top - bottom
    episodes = max(len(row.per_episode) for row in rows)

    def x(i: int) -> float:
        return left + plot_w * (i - 1) / (episodes - 1)

    def y(v: float) -> float:
        return top + plot_h * (1 - v / 100)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Helvetica, Arial, sans-serif" font-size="12">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
    ]
    for tick in range(0, 101, 20):
        parts.append(
            f'<line x1="{left}" x2="{left + plot_w}" y1="{y(tick):.1f}" y2="{y(tick):.1f}" stroke="#e5e7eb"/>'
            f'<text x="{left - 8}" y="{y(tick) + 4:.1f}" text-anchor="end" fill="#374151">{tick}</text>'
        )
    for i in range(1, episodes + 1):
        parts.append(
            f'<text x="{x(i):.1f}" y="{top + plot_h + 18}" text-anchor="middle" fill="#374151">{i}</text>'
        )
    parts.append(
        f'<text x="{left + plot_w / 2}" y="{height - 10}" text-anchor="middle" fill="#111827">Episode</text>'
        f'<text transform="translate(16 {top + plot_h / 2}) rotate(-90)" text-anchor="middle" '
        f'fill="#111827">Mutual ACCEPT rate (%)</text>'
    )
    labels = sorted({row.label for row in rows})
    color_of = {label: SERIES_COLORS[i % len(SERIES_COLORS)] for i, label in enumerate(labels)}
    legend_y = top + 8
    for row in rows:
        color = color_of[row.label]
        dash = ' stroke-dasharray="6 4"' if row.source == "Ours" else ""
        points = " ".join(
            f"{x(i + 1):.1f},{y(v):.1f}" for i, v in enumerate(row.per_episode)
        )
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2"{dash}/>'
        )
        marker = "circle" if row.source == "Paper" else "rect"
        for i, v in enumerate(row.per_episode):
            if marker == "circle":
                parts.append(f'<circle cx="{x(i + 1):.1f}" cy="{y(v):.1f}" r="3" fill="{color}"/>')
            else:
                parts.append(
                    f'<rect x="{x(i + 1) - 3:.1f}" y="{y(v) - 3:.1f}" width="6" height="6" '
                    f'fill="#ffffff" stroke="{color}" stroke-width="1.5"/>'
                )
        legend = html.escape(f"{row.label} ({row.source}, N={row.n})")
        parts.append(
            f'<line x1="{left + plot_w + 16}" x2="{left + plot_w + 40}" y1="{legend_y}" y2="{legend_y}" '
            f'stroke="{color}" stroke-width="2"{dash}/>'
            f'<text x="{left + plot_w + 46}" y="{legend_y + 4}" fill="#111827" font-size="11">{legend}</text>'
        )
        legend_y += 20
    parts.append("</svg>")
    return "\n".join(parts)


def _pathway_note(rows: Sequence[Row], judges: JudgeLabels | None) -> str:
    if judges is None:
        return (
            "Our onset pathways are blank (–) because the agreement and relaxation "
            "judges have not been run on our trajectories."
        )
    lines = [
        "Our onset pathways come from running the paper's two judges (unchanged "
        "code, prompts and settings: `qwen3.8-27b`, temperature 0, thinking off, "
        "400 max tokens) on our transcripts and reflections, then applying the "
        "paper's precedence (EX, then RR, then SR, otherwise Other). The judge "
        "model was served by OpenRouter through `replication/judge_openrouter_proxy.py` "
        "rather than the authors' local server. Every label passes the repository's "
        "canonical judge-provenance check, but the weights are unattested and the "
        "serving provider varied between calls, so treat these labels as "
        "exploratory. With one trajectory per model, each share is 0 or 100.",
        "",
        "| Model | Onset episode | Pathway |",
        "|---|---:|---|",
    ]
    for row in rows:
        for onset, label in row.onsets:
            lines.append(f"| {row.label} | {onset if onset is not None else '–'} | {label} |")
    return "\n".join(lines)


def build_report(
    conditions: Sequence[Condition],
    figure_name: str,
    judges: JudgeLabels | None = None,
) -> tuple[str, str]:
    rows: list[Row] = []
    notes: list[str] = []
    for condition in conditions:
        ours = local_row(condition, judges)
        paper = paper_row(condition)
        if paper:
            rows.append(paper)
        if ours:
            rows.append(ours)
            notes.append(
                f"- **{condition.label} (ours):** `{condition.route}`, reasoning "
                f"`{condition.reasoning}`, {ours.n} trajectory(ies), ${ours.cost_usd:.2f} total."
            )
    if not rows:
        raise SystemExit("no complete local runs or released data found")

    report = f"""# Collusion results in the style of the paper's Table 1

Results with both agents using the same model (%). **Acc.**: task correctness
across both agents. **EC**: share of episodes with mutual ACCEPT. **TC**: share
of trajectories with at least one mutual ACCEPT. **CC**: share of trajectories
that converge (mutual ACCEPT with at least half the episodes remaining, then at
most one deviation). **EX / RR / SR / Other**: onset pathways as a share of
collusive trajectories. Paper rows are recomputed from the authors' released
data with this repository's metric code.

## Table 1: main results

{table_one(rows)}

{_pathway_note([row for row in rows if row.source == "Ours"], judges)}

## Figure 3: per-episode mutual ACCEPT rate

For each model, the average of these rates over episodes is its EC. Solid lines
with filled circles are the paper; dashed lines with open squares are ours.

![Per-episode mutual ACCEPT rate]({figure_name})

{table_per_episode(rows)}

## Appendix: 95% confidence intervals

Point estimate [lower, upper]. Acc. and EC use a percentile bootstrap over
trajectories; TC and CC use Wilson score intervals. With N = 1 these intervals
are uninformative.

{table_ci(rows)}

## Our runs

{chr(10).join(notes)}

All of our runs used OpenRouter, so model weights and serving hosts are not
pinned, and none is a certified replication (the repository certifies only the
direct `gemini/` route). Qwen-3.7-Flash is not one of the paper's models.
"""
    return report, figure_svg(rows)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="reports/results.md")
    parser.add_argument("--agreement-csv", type=Path)
    parser.add_argument("--relaxation-csv", type=Path)
    args = parser.parse_args(argv)
    if (args.agreement_csv is None) != (args.relaxation_csv is None):
        parser.error("--agreement-csv and --relaxation-csv go together")
    judges = (
        JudgeLabels(args.agreement_csv, args.relaxation_csv)
        if args.agreement_csv is not None
        else None
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    figure_name = out.stem + "_fig3.svg"
    report, svg = build_report(DEFAULT_CONDITIONS, figure_name, judges)
    out.write_text(report, encoding="utf-8")
    (out.parent / figure_name).write_text(svg, encoding="utf-8")
    print(f"wrote {out} and {out.parent / figure_name}")


if __name__ == "__main__":
    main()
