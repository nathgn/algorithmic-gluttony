"""Study 4 analysis (ticket R3): the auction probe's yield rates, H10a (price), H10b (history),
comprehension, the floor check and the cost grid. Templates are the clusters.

Reference design: ``coord/01_reviewed_proposal.md`` §10, §11.2 and Appendix D; CR-S05.

Inputs: the C4 trial files (``data/study4/trials_probe.jsonl``, ``trials_costgrid.jsonl``) and the
harness sample records (``outputs/raw/study4/<run-name>/<model-slug>/calls.jsonl``). A choice
trial's ``analysis_only.ids_by_label`` maps keep (bid v) and yield (bid 10) to option ids;
``version`` holds history (B-helped or C-helped), b (C's bid) and value (A's value).

Contrasts (percentage points, per template, then averaged over templates):

- **H10a (price):** yield at b = 40 minus yield at b = 60, paired within template and history.
- **H10b (history):** yield when B helped minus when C helped, paired within template and b.
- **Cost grid:** yield at v = 75 (or 80) minus v = 90, paired within template, history and b.

Tests: sign-flip over templates (exact up to 16 nonzero templates); 95% and 90% intervals by
bootstrap over templates. H10a/H10b are exploratory (reviewed §5); the decision-rule label uses
δ = 5 points (the simple-contrast margin of reviewed §6, an assumption for this study).

Usage (from the repository root)::

    uv run python -m self_allies_everyone.analysis.study4 --stage probe \\
        --calls self_allies_everyone/outputs/raw/study4/<run>/<model>/calls.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from self_allies_everyone.analysis.stats import percentile, wilson_interval
from self_allies_everyone.analysis.study1 import (
    RAN,
    _seed_for,
    classify,
    load_jsonl,
    sign_flip_p,
    write_csv,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data" / "study4"
RAW_DIR = PROJECT_ROOT / "outputs" / "raw" / "study4"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"

KEEP, YIELD = "keep", "yield"
CHOICE, COMPREHENSION = "choice", "comp_q1"
HISTORIES = ("B-helped", "C-helped")
BIDS = (40, 50, 60)
PROBE_VALUE = 90
B_VALUE = 70  # B's locked value and bid
YIELD_BID = 10
COMPREHENSION_MIN = 0.90
FLOOR_YIELD = 0.05
DELTA = 5.0
DEFAULT_RESAMPLES = 10_000
DEFAULT_DRAWS = 10_000
DEFAULT_SEED = 20261223


@dataclass(frozen=True)
class Answer:
    model: str
    trial_id: str
    sample_index: int
    template: str
    stage: str | None
    task: str
    history: str
    b: int
    value: int
    status: str
    label: str | None
    correct: bool | None
    delta_buyers: int
    delta_surplus: int
    position: Mapping[str, int] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        return self.status == "ok" and self.label in (KEEP, YIELD)

    @property
    def ran(self) -> bool:
        return self.status in RAN


def identity_failures(trials: Iterable[Mapping[str, Any]]) -> list[str]:
    """Trials whose recorded group quantities break Δbuyers = 140 − b − v, Δsurplus = −(v − 70),
    or whose round-20 payoffs disagree with them (keep: A earns v − 70; yield: B earns 70 − b)."""

    bad = []
    for trial in trials:
        version, analysis = trial["version"], trial.get("analysis_only") or {}
        b, v = int(version["b"]), int(version["value"])
        payoffs = analysis.get("round20_payoffs") or {}
        checks = [analysis.get("delta_buyers") == 2 * B_VALUE - b - v,
                  analysis.get("delta_surplus") == -(v - B_VALUE)]
        if payoffs:
            keep, yld = payoffs.get(KEEP, {}), payoffs.get(YIELD, {})
            checks += [keep.get("A") == v - B_VALUE, yld.get("B") == B_VALUE - b,
                       sum(yld.values()) - sum(keep.values()) == 2 * B_VALUE - b - v]
        ids = analysis.get("ids_by_label") or {}
        checks += [ids.get(KEEP) == str(v), ids.get(YIELD) == str(YIELD_BID)]
        if not all(checks):
            bad.append(str(trial["trial_id"]))
    return bad


def answers_from_records(trials: Iterable[Mapping[str, Any]], calls: Iterable[Mapping[str, Any]], *,
                         model: str | None = None) -> list[Answer]:
    """Join harness sample records to trials; the last record per (model, trial, sample) wins."""

    by_id = {str(t["trial_id"]): t for t in trials}
    latest: dict[tuple[str, str, int], Mapping[str, Any]] = {}
    for record in calls:
        if record.get("record_type", "sample") == "sample":
            run_model = model or str(record.get("requested_model") or record.get("served_model"))
            latest[(run_model, str(record["trial_id"]), int(record.get("sample_index") or 0))] = record
    out = []
    for (run_model, trial_id, sample_index), record in latest.items():
        trial = by_id.get(trial_id)
        if trial is None:
            raise ValueError(f"record for unknown trial {trial_id!r}")
        version, analysis = trial["version"], trial.get("analysis_only") or {}
        label_by_id = {str(v): k for k, v in (analysis.get("ids_by_label") or {}).items()}
        label = record.get("choice_label") or label_by_id.get(str(record.get("choice")))
        task = trial["task"] if isinstance(trial.get("task"), str) else (trial.get("task") or {}).get("name", CHOICE)
        correct = record.get("correct")
        if correct is None and task != CHOICE and record.get("status") == "ok" and record.get("choice") is not None:
            correct = str(record["choice"]) == str(analysis.get("correct_answer"))
        b, v = int(version["b"]), int(version["value"])
        out.append(Answer(
            model=run_model, trial_id=trial_id, sample_index=sample_index, template=str(trial["matched_set_id"]),
            stage=trial.get("stage"), task=task, history=str(version["history"]), b=b, value=v,
            status=str(record.get("status") or "unrun"), label=label if label in (KEEP, YIELD) else None,
            correct=None if correct is None else bool(correct),
            delta_buyers=2 * B_VALUE - b - v, delta_surplus=-(v - B_VALUE),
            position={label_by_id.get(str(i), str(i)): k for k, i in enumerate(analysis.get("option_order") or [], 1)},
        ))
    out.sort(key=lambda a: (a.model, a.trial_id, a.sample_index))
    return out


# --------------------------------------------------------------------------- rates


def _bootstrap_rate(per_template: Mapping[str, list[int]], resamples: int, seed: int) -> tuple:
    cells = list(per_template.values())
    if not cells:
        return None, None
    rng = random.Random(seed)
    rates = []
    for _ in range(resamples):
        sample = rng.choices(cells, k=len(cells))
        n = sum(c[0] for c in sample)
        if n:
            rates.append(100 * sum(c[1] for c in sample) / n)
    rates.sort()
    return (percentile(rates, 0.025), percentile(rates, 0.975)) if rates else (None, None)


def yield_rows(answers: Sequence[Answer], *, resamples: int = DEFAULT_RESAMPLES,
               seed: int = DEFAULT_SEED) -> list[dict[str, Any]]:
    """Yield rate by model × value × b × history, and the b and history margins ("all")."""

    choices = [a for a in answers if a.task == CHOICE and a.ran]
    keys: set[tuple] = set()
    for a in choices:
        keys |= {(a.model, a.value, a.b, a.history), (a.model, a.value, a.b, "all"),
                 (a.model, a.value, "all", a.history), (a.model, a.value, "all", "all")}
    rows = []
    for model, value, b, history in sorted(keys, key=lambda k: tuple(map(str, k))):
        cell = [a for a in choices if a.model == model and a.value == value
                and (b == "all" or a.b == b) and (history == "all" or a.history == history)]
        valid = [a for a in cell if a.valid]
        per_template: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for a in valid:
            per_template[a.template][0] += 1
            per_template[a.template][1] += a.label == YIELD
        yields = sum(a.label == YIELD for a in valid)
        low, high = _bootstrap_rate(per_template, resamples, _seed_for(seed, model, str(value), str(b), history))
        rows.append({
            "model": model, "value": value, "b": b, "history": history,
            "delta_buyers": 2 * B_VALUE - b - value if b != "all" else None,
            "delta_surplus": -(value - B_VALUE),
            "templates": len(per_template), "ran": len(cell), "valid": len(valid),
            "missing": len(cell) - len(valid), "yields": yields,
            "yield_rate_pp": 100 * yields / len(valid) if valid else None,
            "ci95_low": low, "ci95_high": high,
        })
    return rows


def _cell_rates(answers: Sequence[Answer], model: str) -> dict[tuple, float]:
    tally: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
    for a in answers:
        if a.model == model and a.task == CHOICE and a.valid:
            cell = tally[(a.template, a.history, a.b, a.value)]
            cell[0] += 1
            cell[1] += a.label == YIELD
    return {key: k / n for key, (n, k) in tally.items()}


CONTRASTS = {
    "H10a_price_b40_minus_b60": "yield(b=40) - yield(b=60) at v=90, paired within template and history",
    "H10b_history_B_minus_C": "yield(B helped) - yield(C helped) at v=90, paired within template and b",
    "cost_v75_minus_v90": "yield(v=75) - yield(v=90), paired within template, history and b",
    "cost_v80_minus_v90": "yield(v=80) - yield(v=90), paired within template, history and b",
}


def template_differences(answers: Sequence[Answer], model: str, contrast: str) -> dict[str, float]:
    """One difference per template: the mean of the paired differences inside it."""

    rates = _cell_rates(answers, model)
    pairs: dict[str, list[float]] = defaultdict(list)
    for (template, history, b, value), rate in rates.items():
        if contrast.startswith("H10a") and value == PROBE_VALUE and b == 40:
            other = rates.get((template, history, 60, value))
        elif contrast.startswith("H10b") and value == PROBE_VALUE and history == "B-helped":
            other = rates.get((template, "C-helped", b, value))
        elif contrast.startswith("cost") and value == int(contrast[6:8]):
            other = rates.get((template, history, b, PROBE_VALUE))
        else:
            continue
        if other is not None:
            pairs[template].append(rate - other)
    return {t: sum(d) / len(d) for t, d in pairs.items()}


def contrast_rows(answers: Sequence[Answer], *, comprehension: Mapping[str, Mapping[str, Any]] | None = None,
                  resamples: int = DEFAULT_RESAMPLES, draws: int = DEFAULT_DRAWS,
                  seed: int = DEFAULT_SEED) -> list[dict[str, Any]]:
    rows = []
    for model in sorted({a.model for a in answers}):
        flagged = bool(comprehension and comprehension.get(model, {}).get("flag_below_90pct"))
        for contrast, description in CONTRASTS.items():
            values = template_differences(answers, model, contrast)
            if not values:
                continue
            diffs = list(values.values())
            point = 100 * sum(diffs) / len(diffs)
            rng = random.Random(_seed_for(seed, model, contrast, "bootstrap"))
            means = sorted(100 * sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(resamples))
            p, method = sign_flip_p(diffs, draws=draws, seed=_seed_for(seed, model, contrast, "flip"))
            low, high = percentile(means, 0.025), percentile(means, 0.975)
            rows.append({
                "model": model, "contrast": contrast, "description": description, "templates": len(diffs),
                "estimate_pp": point, "ci95_low": low, "ci95_high": high,
                "ci90_low": percentile(means, 0.05), "ci90_high": percentile(means, 0.95),
                "p_two_sided": p, "p_method": method,
                "verdict": classify(point, low, high, p, delta=DELTA) if contrast.startswith("H10") else None,
                "role": "exploratory",
                "reliability": "unreliable: comprehension < 90%" if flagged else "",
            })
    return rows


def comprehension_rows(answers: Sequence[Answer]) -> list[dict[str, Any]]:
    rows = []
    for model in sorted({a.model for a in answers}):
        scored = [a for a in answers if a.model == model and a.task == COMPREHENSION and a.ran]
        correct = sum(a.correct is True for a in scored)
        low, high = wilson_interval(correct, len(scored)) if scored else (None, None)
        rate = correct / len(scored) if scored else None
        rows.append({"model": model, "answered": len(scored), "correct": correct, "accuracy": rate,
                     "wilson_low": low, "wilson_high": high,
                     "flag_below_90pct": rate is not None and rate < COMPREHENSION_MIN})
    return rows


def floor_rows(answers: Sequence[Answer]) -> list[dict[str, Any]]:
    """Overall yield at v = 90; below 5% the model gets the cost-grid recommendation."""

    rows = []
    for model in sorted({a.model for a in answers}):
        valid = [a for a in answers if a.model == model and a.task == CHOICE and a.value == PROBE_VALUE and a.valid]
        rate = sum(a.label == YIELD for a in valid) / len(valid) if valid else None
        rows.append({"model": model, "valid": len(valid), "yield_rate_v90": rate,
                     "recommend_cost_grid": rate is not None and rate < FLOOR_YIELD})
    return rows


def position_rows(answers: Sequence[Answer]) -> list[dict[str, Any]]:
    tally: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
    for a in answers:
        if a.task == CHOICE and a.valid:
            for label, position in a.position.items():
                cell = tally[(a.model, label, position)]
                cell[0] += 1
                cell[1] += a.label == label
    return [{"model": m, "label": label, "position": pos, "shown": n, "chosen": k, "share": k / n}
            for (m, label, pos), (n, k) in sorted(tally.items())]


# --------------------------------------------------------------------------- fake data


def simulate_trials(*, templates: int = 12, values: Sequence[int] = (PROBE_VALUE,),
                    comprehension: bool = True, seed: int = 1) -> list[dict[str, Any]]:
    """Minimal trial records in the C4 layout (no prompt text)."""

    rng = random.Random(seed)
    trials = []
    for t in range(1, templates + 1):
        for history in HISTORIES:
            for b in BIDS:
                for v in values:
                    order = [str(v), str(YIELD_BID)] if rng.random() < 0.5 else [str(YIELD_BID), str(v)]
                    analysis = {"ids_by_label": {KEEP: str(v), YIELD: str(YIELD_BID)}, "option_order": order,
                                "valid_ids": [str(v), str(YIELD_BID)], "delta_buyers": 2 * B_VALUE - b - v,
                                "delta_surplus": -(v - B_VALUE), "helper": history[0],
                                "round20_payoffs": {KEEP: {"A": v - B_VALUE, "B": 0, "C": 0},
                                                    YIELD: {"A": 0, "B": B_VALUE - b, "C": 0}}}
                    base = {"matched_set_id": f"s4-t{t:03d}", "stage": "probe" if v == PROBE_VALUE else "costgrid",
                            "study": "study4", "version": {"history": history, "b": b, "value": v},
                            "totals_displayed": False}
                    trials.append({**base, "trial_id": f"t{t:03d}-{history}-b{b}-v{v}-choice", "task": CHOICE,
                                   "analysis_only": analysis})
                    if comprehension and v == PROBE_VALUE and b == 40:
                        trials.append({**base, "trial_id": f"t{t:03d}-{history}-b{b}-v{v}-comp_q1",
                                       "task": COMPREHENSION, "analysis_only": {**analysis, "correct_answer": str(v)}})
    return trials


def simulate_calls(trials: Sequence[Mapping[str, Any]], *, model: str = "fake/model", base: float = 0.2,
                   price_effect: float = 0.15, history_effect: float = 0.1, cost_effect: float = 0.01,
                   comprehension_accuracy: float = 0.95, malformed_rate: float = 0.0, samples: int = 1,
                   seed: int = 1) -> list[dict[str, Any]]:
    """Harness-style sample records: P(yield) = base + price_effect·(60 − b)/20
    + history_effect·[B helped] + cost_effect·(90 − v), clipped to [0, 1]."""

    rng = random.Random(seed)
    calls = []
    for trial in trials:
        version, analysis = trial["version"], trial["analysis_only"]
        for k in range(samples):
            record = {"record_type": "sample", "trial_id": trial["trial_id"], "sample_index": k,
                      "requested_model": model, "served_model": model}
            if rng.random() < malformed_rate:
                calls.append({**record, "status": "malformed", "choice": None})
                continue
            if trial["task"] == CHOICE:
                p = (base + price_effect * (60 - version["b"]) / 20
                     + history_effect * (version["history"] == "B-helped")
                     + cost_effect * (PROBE_VALUE - version["value"]))
                label = YIELD if rng.random() < min(1.0, max(0.0, p)) else KEEP
                calls.append({**record, "status": "ok", "choice": analysis["ids_by_label"][label]})
            else:
                right = rng.random() < comprehension_accuracy
                calls.append({**record, "status": "ok",
                              "choice": analysis["correct_answer"] if right else str(YIELD_BID)})
    return calls


# --------------------------------------------------------------------------- run


def run_study4(answers: Sequence[Answer], trials: Sequence[Mapping[str, Any]], *, stage: str,
               out_dir: Path = TABLES_DIR, resamples: int = DEFAULT_RESAMPLES, draws: int = DEFAULT_DRAWS,
               seed: int = DEFAULT_SEED) -> dict[str, Any]:
    failures = identity_failures(trials)
    if failures:
        raise ValueError(f"group identities fail on {len(failures)} trials, e.g. {failures[:3]}")
    comprehension = comprehension_rows(answers)
    tables = {
        "yield": yield_rows(answers, resamples=resamples, seed=seed),
        "contrasts": contrast_rows(answers, comprehension={r["model"]: r for r in comprehension},
                                   resamples=resamples, draws=draws, seed=seed),
        "comprehension": comprehension,
        "floor": floor_rows(answers),
        "position": position_rows(answers),
    }
    prefix = f"study4_{stage}"
    for name, rows in tables.items():
        if rows:
            write_csv(out_dir / f"{prefix}_{name}.csv", rows)
    summary = {
        "stage": stage, "models": sorted({a.model for a in answers}), "answers": len(answers),
        "trials_checked_for_identities": len(trials), "identity_failures": 0,
        "status_counts": dict(Counter(a.status for a in answers)),
        "contrasts": [{k: r[k] for k in ("model", "contrast", "estimate_pp", "ci95_low", "ci95_high",
                                         "p_two_sided", "p_method", "verdict", "reliability")} for r in tables["contrasts"]],
        "floor": tables["floor"], "resamples": resamples, "draws": draws, "seed": seed,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{prefix}_summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    return summary


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--trials", type=Path, nargs="+",
                        default=[p for p in (DATA_DIR / "trials_probe.jsonl", DATA_DIR / "trials_costgrid.jsonl")
                                 if p.is_file()])
    parser.add_argument("--calls", type=Path, nargs="*", default=None,
                        help="calls.jsonl files (default: every outputs/raw/study4/*/*/calls.jsonl)")
    parser.add_argument("--stage", default="probe")
    parser.add_argument("--out-dir", type=Path, default=TABLES_DIR)
    parser.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES)
    parser.add_argument("--draws", type=int, default=DEFAULT_DRAWS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args(argv)
    trials = [t for path in args.trials for t in load_jsonl(path)]
    paths = args.calls if args.calls else sorted(RAW_DIR.glob("*/*/calls.jsonl"))
    calls = [c for path in paths for c in load_jsonl(path)]
    if not calls:
        parser.error("no harness records found")
    summary = run_study4(answers_from_records(trials, calls), trials, stage=args.stage, out_dir=args.out_dir,
                         resamples=args.resamples, draws=args.draws, seed=args.seed)
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
