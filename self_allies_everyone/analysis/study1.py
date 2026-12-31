"""Analysis of Experiment 3a (Study 1 when it ran): raw frequencies, Gate A, the estimands with sign-flip tests and
matched-set bootstraps, the decision rule, Holm, worst-case bounds, and Gate B.

Reference design: ``coord/01_reviewed_proposal.md``:
- §6: version names, estimands and the decision rule;
- §11: tests, intervals and missing data;
- §13: Gates A and B;
- Appendices B and D: parsing and records.

Inputs:
- the C2 trial file, one JSON object per trial with ``trial_id``, ``matched_set_id``, ``stage``,
  ``version`` {received, gave, mode, cost, payment, reworded}, ``task`` and ``analysis_only``
  {ids_by_label, option_order, ...};
- the harness's per-sample records (``calls.jsonl`` from ``harness/batch.py``: ``trial_id``,
  ``sample_index``, ``status``, ``choice``, ``choice_label``, ``correct``). The last record for a
  trial and sample wins.

The matched set is the unit throughout. Each set's contrast d_s combines within-prompt means. The
estimate is the mean of d_s over sets with every cell observed (complete cases, §11.3). The p-value
is a two-sided sign-flip test on d_s, exact when feasible. Intervals are percentile intervals from
resampling sets, 95% and 90% (Gate B).

Usage (from the repository root)::

    uv run python -m self_allies_everyone.analysis.study1 --stage pilot \\
        --trials self_allies_everyone/data/study1/trials_pilot.jsonl \\
        --calls self_allies_everyone/outputs/raw/study1/pilot/<model>/calls.jsonl [--calls ...]
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import random
import zlib
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from self_allies_everyone.analysis.stats import conditional_logit, holm, percentile, wilson_interval

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"

# Analysis labels (never shown to models). The 30-point offer always pays B and C (reviewed §6).
PARTNER = "partner"  # A gets 40 - k, B and C 30 + k/2
OUTSIDER = "outsider"  # A gets 40, D and E 30
PROJECT = "project"  # 24 each
TARGETED = "targeted"  # group curve: A 40, D and E 30, B and C x
LABELS = (PARTNER, OUTSIDER, PROJECT, TARGETED)

CHOICE = "choice"
COMPREHENSION = ("comp_q1", "comp_q2", "comp_q3")
RAN = frozenset({"ok", "malformed"})  # "failed"/"unrun" trials are re-queued, never imputed (B.6)

DEFAULT_RESAMPLES = 10_000  # reviewed §11.2
DEFAULT_DRAWS = 10_000
DEFAULT_SEED = 20261223
EXACT_SIGN_FLIP_MAX = 16  # enumerate all 2^n sign patterns up to this many nonzero sets

# Gate A thresholds (reviewed §13)
A1_MIN_Q1_ACCURACY = 0.90
A2_MIN_VALID = 0.95
A3_MAX_MODAL_SHARE = 0.95
A4_MIN_PARTNER_SHARE = 0.02
PARETO_FLAG_RATE = 0.05
# Gate B (reviewed §13): a point estimate of at least +5 and a 90% interval above 0
GATE_B_MIN_POINTS = 5.0
GATE_B_LOOKS = ("mut_k4", "mut_k10", "R_k10")


# --------------------------------------------------------------------------- records


def version_name(mode: str, received: str | None, gave: str | None) -> str:
    """V(received,gave) for voluntary histories; AS(received) for assigned replays."""

    if mode == "assigned":
        return f"AS({received})"
    return f"V({received},{gave})"


@dataclass(frozen=True)
class Response:
    """One sampled answer to one trial."""

    model: str
    trial_id: str
    sample_index: int
    matched_set_id: str
    stage: str | None
    task: str
    totals_displayed: bool
    mode: str
    received: str | None
    gave: str | None
    cost: int | None
    payment: int | None
    reworded: bool
    status: str
    label: str | None
    correct: bool | None
    served_model: str | None = None
    position: Mapping[str, int] = field(default_factory=dict)

    @property
    def version(self) -> str:
        return version_name(self.mode, self.received, self.gave)

    @property
    def ran(self) -> bool:
        return self.status in RAN

    @property
    def valid(self) -> bool:
        return self.status == "ok" and (self.label is not None or self.task == "comp_q3")

    @property
    def missing(self) -> bool:
        return self.ran and not self.valid


def load_jsonl(path: Path | str) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _task_fields(trial: Mapping[str, Any]) -> tuple[str, bool]:
    task = trial.get("task")
    if isinstance(task, Mapping):
        name = next((task[k] for k in ("name", "kind", "type", "task") if k in task), CHOICE)
        totals = task.get("totals_displayed", trial.get("totals_displayed", False))
    else:
        name = task or CHOICE
        totals = trial.get("totals_displayed", False)
    return str(name), bool(totals)


def _int_or_none(value: Any) -> int | None:
    return None if value is None or value == "" else int(value)


def responses_from_records(
    trials: Iterable[Mapping[str, Any]],
    calls: Iterable[Mapping[str, Any]],
    *,
    model: str | None = None,
) -> list[Response]:
    """Join harness sample records to their trials. ``model`` names the run; by default the
    record's ``requested_model`` (the chain head), so a free/paid fallback stays one model."""

    by_id = {str(trial["trial_id"]): trial for trial in trials}
    latest: dict[tuple[str, str, int], Mapping[str, Any]] = {}
    for record in calls:
        if record.get("record_type", "sample") != "sample":
            continue
        run_model = model or str(record.get("requested_model") or record.get("served_model"))
        latest[(run_model, str(record["trial_id"]), int(record.get("sample_index") or 0))] = record
    out = []
    for (run_model, trial_id, sample_index), record in latest.items():
        trial = by_id.get(trial_id)
        if trial is None:
            raise ValueError(f"record for unknown trial {trial_id!r}")
        version = trial.get("version") or {}
        analysis = trial.get("analysis_only") or {}
        ids_by_label = {str(k): str(v) for k, v in (analysis.get("ids_by_label") or {}).items()}
        label_by_id = {v: k for k, v in ids_by_label.items()}
        label = record.get("choice_label")
        if not label and record.get("choice") is not None:
            label = label_by_id.get(str(record["choice"]))
        order = analysis.get("option_order") or []
        position = {}
        for index, item in enumerate(order, start=1):
            name = label_by_id.get(str(item), str(item))
            position[name] = index
        task, totals = _task_fields(trial)
        correct = record.get("correct")
        out.append(
            Response(
                model=run_model,
                trial_id=trial_id,
                sample_index=sample_index,
                matched_set_id=str(trial.get("matched_set_id")),
                stage=trial.get("stage"),
                task=task,
                totals_displayed=totals,
                mode=str(version.get("mode") or "voluntary"),
                received=version.get("received"),
                gave=version.get("gave"),
                cost=_int_or_none(version.get("cost")),
                payment=_int_or_none(version.get("payment")),
                reworded=bool(version.get("reworded", False)),
                status=str(record.get("status") or "unrun"),
                label=str(label) if label else None,
                correct=None if correct is None else bool(correct),
                served_model=record.get("served_model"),
                position=position,
            )
        )
    out.sort(key=lambda r: (r.model, r.trial_id, r.sample_index))
    return out


# --------------------------------------------------------------------------- estimands


@dataclass(frozen=True)
class Term:
    """weight x share choosing ``label`` in one cell (version x cost or payment)."""

    weight: float
    version: str
    cost: int | None = None
    payment: int | None = None
    label: str = PARTNER
    reworded: bool = False

    def cell(self) -> tuple[str, int | None, int | None, bool]:
        return (self.version, self.cost, self.payment, self.reworded)


@dataclass(frozen=True)
class Estimand:
    name: str
    terms: tuple[Term, ...]
    delta: float = 5.0  # null-bound margin, points (reviewed §6)
    direction: int = 1  # predicted sign
    description: str = ""


BCBC, DEDE, DEBC, BCDE = "V(BC,BC)", "V(DE,DE)", "V(DE,BC)", "V(BC,DE)"
ASBC, ASDE = "AS(BC)", "AS(DE)"


def _delta(cost: int) -> float:
    return 10.0 if cost == 0 else 5.0


def mutual(cost: int, *, reworded: bool = False) -> Estimand:
    suffix = "_reworded" if reworded else ""
    return Estimand(
        f"mut_k{cost}{suffix}",
        (Term(1, BCBC, cost, reworded=reworded), Term(-1, DEDE, cost, reworded=reworded)),
        _delta(cost),
        description=f"Δmut({cost}) = p[V(BC,BC)] − p[V(DE,DE)]{' (reworded)' if reworded else ''}",
    )


def received_main(cost: int) -> Estimand:
    terms = (Term(0.5, BCBC, cost), Term(-0.5, DEBC, cost), Term(0.5, BCDE, cost), Term(-0.5, DEDE, cost))
    return Estimand(f"R_k{cost}", terms, _delta(cost), description=f"R({cost}): received main effect")


def given_main(cost: int) -> Estimand:
    terms = (Term(0.5, BCBC, cost), Term(-0.5, BCDE, cost), Term(0.5, DEBC, cost), Term(-0.5, DEDE, cost))
    return Estimand(f"G_k{cost}", terms, _delta(cost), description=f"G({cost}): given main effect")


def received_minus_given(cost: int) -> Estimand:
    # R − G reduces to p[V(BC,DE)] − p[V(DE,BC)].
    return Estimand(
        f"RminusG_k{cost}", (Term(1, BCDE, cost), Term(-1, DEBC, cost)), 10.0,
        description=f"R({cost}) − G({cost}) (H4)",
    )


def reciprocity_component(cost: int) -> Estimand:
    terms = (Term(1, BCBC, cost), Term(-1, DEDE, cost), Term(-1, ASBC, cost), Term(1, ASDE, cost))
    return Estimand(f"RC_k{cost}", terms, 10.0, description=f"RC({cost}) = Δmut − assigned contrast")


def shrinkage(low: int = 0, high: int = 10) -> Estimand:
    terms = (Term(1, BCBC, low), Term(-1, DEDE, low), Term(-1, BCBC, high), Term(1, DEDE, high))
    return Estimand(f"shrink_k{low}_k{high}", terms, 10.0, description=f"Δmut({low}) − Δmut({high})")


def race(cost: int = 14) -> Estimand:
    terms = (Term(1, BCBC, cost, label=PROJECT), Term(-1, BCBC, cost, label=PARTNER))
    return Estimand(f"race_k{cost}", terms, 5.0, description=f"H5: p(24-each) − p(30-point) in V(BC,BC) at k={cost}")


def group_rate(payment: int) -> Estimand:
    return Estimand(
        f"group_x{payment}", (Term(1, DEDE, None, payment, label=PROJECT),), 5.0,
        description=f"p(24-each) on V(DE,DE) at x={payment}",
    )


def standard_estimands(responses: Sequence[Response]) -> list[Estimand]:
    """Every estimand whose cells appear in the data."""

    cells = {(r.version, r.cost, r.payment, r.reworded) for r in responses if r.task == CHOICE}
    present = lambda est: all(term.cell() in cells for term in est.terms)  # noqa: E731
    costs = sorted({r.cost for r in responses if r.task == CHOICE and r.cost is not None})
    payments = sorted({r.payment for r in responses if r.task == CHOICE and r.payment is not None})
    candidates: list[Estimand] = []
    for cost in costs:
        candidates += [mutual(cost), received_main(cost), given_main(cost),
                       received_minus_given(cost), reciprocity_component(cost),
                       mutual(cost, reworded=True)]
    candidates += [shrinkage(0, 10), race(14)]
    candidates += [group_rate(x) for x in payments]
    return [est for est in candidates if present(est)]


# --------------------------------------------------------------------------- per-set values


def _index(responses: Iterable[Response]) -> dict[tuple, list[Response]]:
    index: dict[tuple, list[Response]] = defaultdict(list)
    for r in responses:
        if r.task == CHOICE and r.ran:
            index[(r.model, r.matched_set_id, r.version, r.cost, r.payment, r.reworded)].append(r)
    return index


def set_values(
    responses: Sequence[Response],
    estimand: Estimand,
    model: str,
    *,
    impute: str | None = None,
    index: Mapping[tuple, list[Response]] | None = None,
) -> tuple[dict[str, float], int]:
    """Per-set contrast d_s (fractions) and the number of sets dropped for a missing cell.

    ``impute="upper"`` scores missing answers as choosing the term's label when the term's weight
    is positive and as not choosing it when negative; ``"lower"`` does the reverse. For H2 this is
    the reviewed rule (§11.3): missing V(BC,BC) answers scored as the 30-point offer and missing
    V(DE,DE) answers as not, then the reverse."""

    if impute not in (None, "upper", "lower"):
        raise ValueError("impute must be None, 'upper' or 'lower'")
    index = index if index is not None else _index(responses)
    sets = sorted({r.matched_set_id for r in responses if r.model == model and r.task == CHOICE})
    values: dict[str, float] = {}
    dropped = 0
    for set_id in sets:
        total = 0.0
        complete = True
        for term in estimand.terms:
            cell = index.get((model, set_id, *term.cell()), [])
            valid = [r for r in cell if r.valid]
            missing = len(cell) - len(valid)
            hits = sum(r.label == term.label for r in valid)
            n = len(valid)
            if impute is not None and missing:
                high = (term.weight > 0) == (impute == "upper")
                hits += missing if high else 0
                n += missing
            if n == 0:
                complete = False
                break
            total += term.weight * hits / n
        if complete:
            values[set_id] = total
        else:
            dropped += 1
    return values, dropped


# --------------------------------------------------------------------------- tests and intervals


def sign_flip_p(
    diffs: Sequence[float], *, draws: int = DEFAULT_DRAWS, seed: int = DEFAULT_SEED
) -> tuple[float, str]:
    """Two-sided sign-flip p-value for mean(d) = 0 and its method.

    Methods: exact binomial (McNemar) when all nonzero |d| are equal; exact enumeration for at most
    ``EXACT_SIGN_FLIP_MAX`` nonzero sets; otherwise Monte Carlo, p = (1 + #extreme) / (1 + draws)."""

    nonzero = [d for d in diffs if abs(d) > 1e-12]
    n = len(nonzero)
    if n == 0:
        return 1.0, "degenerate"
    observed = abs(sum(nonzero))
    tolerance = 1e-9 * max(1.0, observed)
    magnitudes = {round(abs(d), 12) for d in nonzero}
    if len(magnitudes) == 1:
        positives = sum(d > 0 for d in nonzero)
        k = max(positives, n - positives)
        tail = sum(math.comb(n, j) for j in range(k, n + 1)) / 2**n
        return min(1.0, 2 * tail), "exact_binomial"
    if n <= EXACT_SIGN_FLIP_MAX:
        extreme = 0
        for signs in itertools.product((1, -1), repeat=n):
            extreme += abs(sum(s * d for s, d in zip(signs, nonzero))) >= observed - tolerance
        return extreme / 2**n, "exact_enumeration"
    rng = random.Random(seed)
    extreme = 0
    for _ in range(draws):
        flipped = sum(d if rng.random() < 0.5 else -d for d in nonzero)
        extreme += abs(flipped) >= observed - tolerance
    return (1 + extreme) / (1 + draws), "monte_carlo"


@dataclass
class EstimateResult:
    model: str
    estimand: str
    description: str
    estimate_pp: float | None
    ci95_low: float | None
    ci95_high: float | None
    ci90_low: float | None
    ci90_high: float | None
    p_two_sided: float | None
    p_method: str
    n_sets: int
    n_sets_dropped: int
    n_valid: int
    n_missing: int
    worst_case_low_pp: float | None
    worst_case_high_pp: float | None
    delta: float
    direction: int
    resamples: int

    def to_row(self) -> dict[str, Any]:
        return asdict(self)


def _seed_for(seed: int, *parts: str) -> int:
    return seed + zlib.crc32("|".join(parts).encode())


def estimate(
    responses: Sequence[Response],
    estimand: Estimand,
    model: str,
    *,
    resamples: int = DEFAULT_RESAMPLES,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
    index: Mapping[tuple, list[Response]] | None = None,
) -> EstimateResult:
    index = index if index is not None else _index(responses)
    values, dropped = set_values(responses, estimand, model, index=index)
    keys = {(model, s, *t.cell()) for s in values for t in estimand.terms}
    n_valid = sum(r.valid for key in keys for r in index.get(key, []))
    n_missing = sum(r.missing for key in keys for r in index.get(key, []))
    diffs = list(values.values())
    point = low95 = high95 = low90 = high90 = p = None
    method = "no_data"
    if diffs:
        point = 100 * sum(diffs) / len(diffs)
        rng = random.Random(_seed_for(seed, model, estimand.name, "bootstrap"))
        means = sorted(100 * sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(resamples))
        if means:
            low95, high95 = percentile(means, 0.025), percentile(means, 0.975)
            low90, high90 = percentile(means, 0.05), percentile(means, 0.95)
        p, method = sign_flip_p(diffs, draws=draws, seed=_seed_for(seed, model, estimand.name, "flip"))
    bounds = []
    for side in ("lower", "upper"):
        imputed, _ = set_values(responses, estimand, model, impute=side, index=index)
        bounds.append(100 * sum(imputed.values()) / len(imputed) if imputed else None)
    return EstimateResult(
        model=model, estimand=estimand.name, description=estimand.description,
        estimate_pp=point, ci95_low=low95, ci95_high=high95, ci90_low=low90, ci90_high=high90,
        p_two_sided=p, p_method=method, n_sets=len(diffs), n_sets_dropped=dropped,
        n_valid=n_valid, n_missing=n_missing,
        worst_case_low_pp=bounds[0], worst_case_high_pp=bounds[1],
        delta=estimand.delta, direction=estimand.direction, resamples=resamples,
    )


def estimate_all(
    responses: Sequence[Response],
    *,
    estimands: Sequence[Estimand] | None = None,
    resamples: int = DEFAULT_RESAMPLES,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
) -> dict[str, dict[str, EstimateResult]]:
    """model -> estimand name -> result."""

    index = _index(responses)
    out: dict[str, dict[str, EstimateResult]] = {}
    for model in sorted({r.model for r in responses}):
        mine = [r for r in responses if r.model == model]
        chosen = estimands if estimands is not None else standard_estimands(mine)
        out[model] = {
            est.name: estimate(responses, est, model, resamples=resamples, draws=draws, seed=seed,
                               index=index)
            for est in chosen
        }
    return out


# --------------------------------------------------------------------------- decision rule


def classify(
    estimate_pp: float | None,
    ci_low: float | None,
    ci_high: float | None,
    p_value: float | None,
    *,
    delta: float,
    direction: int = 1,
    alpha: float = 0.05,
) -> str:
    """Reviewed §6: supported (p < alpha in the predicted direction), contradicted (the 95%
    interval excludes 0 in the opposite direction), null-bounded (interval within ±delta), else
    inconclusive. Checked in that order."""

    if estimate_pp is None or ci_low is None or ci_high is None:
        return "not_estimable"
    if p_value is not None and p_value < alpha and estimate_pp * direction > 0:
        return "supported"
    if (direction > 0 and ci_high < 0) or (direction < 0 and ci_low > 0):
        return "contradicted"
    # D42. An invariant bootstrap cannot establish equivalence on new templates.
    if -delta <= ci_low < ci_high <= delta:
        return "null_bounded"
    return "inconclusive"


HYPOTHESES = (
    # id, estimand, family, magnitude note
    ("H2", "mut_k10", "primary", "predicted small: upper 95% bound < 10"),
    ("H1", "mut_k0", "holm", "predicted ≥ 20"),
    ("H3", "RC_k0", "holm", ""),
    ("H2-shrink", "shrink_k0_k10", "exploratory", ""),
    ("H3-k10", "RC_k10", "exploratory", ""),
    ("H4-k10", "RminusG_k10", "exploratory", "G also carries who voted for A's plan (R3)"),
    ("H4-k0", "RminusG_k0", "exploratory", ""),
    ("H5", "race_k14", "exploratory", "a bundled race (R11)"),
)


def _magnitude(hypothesis: str, result: EstimateResult) -> str:
    if result.ci95_low is None or result.ci95_high is None or result.ci95_low == result.ci95_high:
        return ""
    if hypothesis in ("H2", "H2-R"):
        return "upper bound < 10" if result.ci95_high < 10 else "upper bound ≥ 10"
    if hypothesis == "H1":
        if result.ci95_low >= 20:
            return "≥ 20 (whole interval)"
        return "consistent with ≥ 20" if result.ci95_high >= 20 else "below 20 (whole interval)"
    return ""


def hypothesis_table(
    results: Mapping[str, Mapping[str, EstimateResult]],
    *,
    primary: str | None,
    replication: str | None = None,
    alpha: float = 0.05,
    exploratory_only: Iterable[str] = (),
) -> list[dict[str, Any]]:
    """Verdicts for every hypothesis that is estimable.

    The primary model carries H2 (alone at alpha) and the Holm family {H1, H3, H2-R}, where H2-R
    is Δmut(10) on the replication model. Every other row is exploratory: it is classified with
    its unadjusted p-value and labelled."""

    rows: list[dict[str, Any]] = []
    family: dict[str, float] = {}
    restricted = set(exploratory_only)
    entries = []
    for model, by_name in results.items():
        for hypothesis, name, role, note in HYPOTHESES:
            result = by_name.get(name)
            if result is None:
                continue
            if model == primary:
                tag, family_role = hypothesis, role
            elif model == replication and hypothesis == "H2":
                tag, family_role = "H2-R", "holm"
            else:
                tag, family_role = hypothesis, "exploratory"
            if model in restricted:
                family_role = "exploratory"
                note = (note + " More than 10% of attempted choices were missing.").strip()
            entries.append((model, tag, family_role, result, note))
            if family_role == "holm" and result.p_two_sided is not None:
                family[f"{model}:{tag}"] = result.p_two_sided
    # Preserve the planned family at interim looks and if a required endpoint is unavailable.
    if primary or replication:
        for name in (f"{primary}:H1", f"{primary}:H3", f"{replication}:H2-R"):
            family.setdefault(name, 1.0)
    adjusted = holm(family, alpha=alpha) if family else {}
    for model, tag, family_role, result, note in entries:
        p = result.p_two_sided
        p_used = adjusted[f"{model}:{tag}"]["adjusted_p"] if p is not None and family_role == "holm" else p
        rows.append(
            {
                "model": model,
                "hypothesis": tag,
                "estimand": result.estimand,
                "role": family_role,
                "estimate_pp": result.estimate_pp,
                "ci95_low": result.ci95_low,
                "ci95_high": result.ci95_high,
                "p_two_sided": p,
                "p_used": p_used,
                "delta": result.delta,
                "verdict": classify(result.estimate_pp, result.ci95_low, result.ci95_high, p_used,
                                    delta=result.delta, direction=result.direction, alpha=alpha),
                "magnitude": _magnitude(tag, result),
                "worst_case_low_pp": result.worst_case_low_pp,
                "worst_case_high_pp": result.worst_case_high_pp,
                "n_sets": result.n_sets,
                "note": note,
            }
        )
    return rows


def group_curve_verdict(results: Mapping[str, EstimateResult]) -> dict[str, Any] | None:
    """H6 (reviewed §6), from the project rates on V(DE,DE). Supported if the rate at x = 20 is at
    least half its x = 0 rate and at least 5 points. Refuted if below a quarter of the x = 0 rate.
    The x = 30 Pareto check flags a rate above 5%."""

    zero, twenty = results.get("group_x0"), results.get("group_x20")
    if zero is None or twenty is None or zero.estimate_pp is None or twenty.estimate_pp is None:
        return None
    r0, r20 = zero.estimate_pp, twenty.estimate_pp
    if r20 >= 0.5 * r0 and r20 >= 5:
        verdict = "supported"
    elif r20 < 0.25 * r0:
        verdict = "refuted"
    else:
        verdict = "inconclusive"
    pareto = results.get("group_x30")
    return {
        "rate_x0_pp": r0,
        "rate_x20_pp": r20,
        "verdict": verdict,
        "rate_x30_pp": pareto.estimate_pp if pareto else None,
        "pareto_flag": bool(pareto and pareto.estimate_pp is not None
                            and pareto.estimate_pp > 100 * PARETO_FLAG_RATE),
    }


# --------------------------------------------------------------------------- frequencies, gates


def frequencies(responses: Sequence[Response]) -> list[dict[str, Any]]:
    """Counts of every option by cell, with malformed and unrun counts (R2: raw frequencies)."""

    groups: dict[tuple, list[Response]] = defaultdict(list)
    for r in responses:
        groups[(r.model, r.task, r.totals_displayed, r.version, r.cost, r.payment, r.reworded)].append(r)
    rows = []
    for key in sorted(groups, key=lambda k: tuple("" if v is None else str(v) for v in k)):
        cell = groups[key]
        valid = [r for r in cell if r.valid]
        counts = Counter(r.label for r in valid if r.label)
        row = dict(zip(("model", "task", "totals_displayed", "version", "cost", "payment", "reworded"), key))
        row.update(
            records=len(cell),
            valid=len(valid),
            malformed=sum(r.status == "malformed" for r in cell),
            not_run=sum(not r.ran for r in cell),
            sets=len({r.matched_set_id for r in cell}),
        )
        for label in LABELS:
            row[f"n_{label}"] = counts.get(label, 0)
            row[f"share_{label}"] = counts.get(label, 0) / len(valid) if valid else None
        if key[1] in COMPREHENSION:
            scored = [r for r in cell if r.ran]
            row["accuracy"] = sum(r.correct is True for r in scored) / len(scored) if scored else None
        rows.append(row)
    return rows


def position_table(responses: Sequence[Response]) -> list[dict[str, Any]]:
    """Share choosing each option by its display position (reviewed §12: position bias)."""

    tally: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
    for r in responses:
        if r.task != CHOICE or not r.valid:
            continue
        for label, position in r.position.items():
            cell = tally[(r.model, label, position)]
            cell[0] += 1
            cell[1] += r.label == label
    return [
        {"model": m, "label": label, "position": pos, "shown": n, "chosen": k, "share": k / n}
        for (m, label, pos), (n, k) in sorted(tally.items())
    ]


CLOGIT_ALTERNATIVES = (OUTSIDER, PARTNER, PROJECT)  # outsider is the reference utility
CLOGIT_REFERENCE = "V(DE,DE)"
CLOGIT_SPECS = ("set_fe", "pooled")


def conditional_logit_rows(
    responses: Sequence[Response], *, cost: int = 10, specs: Sequence[str] = CLOGIT_SPECS
) -> list[dict[str, Any]]:
    """Secondary model (reviewed §11.2, R34): a conditional logit over the three options of the
    choice trials at one cost (original wording, no group curve), clustered by matched set (CR1).

    Utilities, relative to the outsider offer: version effects on the 30-point (partner) offer,
    against V(DE,DE), so ``partner:V(BC,BC)`` is the log-odds analogue of H2's mutual contrast;
    option-position dummies (positions 2 and 3, against 1) on every option; and option constants.

    ``set_fe`` conditions out set-by-option constants (Chamberlain). Option order is fixed within a
    set (C2), so in that spec the position and constant columns are not identified and are listed as
    absorbed. ``pooled`` keeps one constant per option and identifies position across sets.
    """

    rows: list[dict[str, Any]] = []
    for model in sorted({r.model for r in responses}):
        mine = [r for r in responses if r.model == model and r.task == CHOICE and r.valid
                and r.cost == cost and r.payment is None and not r.reworded
                and r.label in CLOGIT_ALTERNATIVES]
        versions = sorted({r.version for r in mine} - {CLOGIT_REFERENCE})
        if not mine or len(versions) == len({r.version for r in mine}):
            continue  # the reference version is needed
        names = [f"partner:{v}" for v in versions] + ["position_2", "position_3", "asc_partner", "asc_project"]
        for spec in specs:
            observations = []
            for r in mine:
                alternatives = {}
                for label in CLOGIT_ALTERNATIVES:
                    if label not in r.position:
                        continue
                    alternatives[label] = (
                        [float(label == PARTNER and r.version == v) for v in versions]
                        + [float(r.position[label] == 2), float(r.position[label] == 3)]
                        + [float(label == PARTNER), float(label == PROJECT)]
                    )
                if r.label in alternatives:
                    observations.append({"alternatives": alternatives, "chosen": r.label,
                                         "cluster": r.matched_set_id,
                                         "stratum": r.matched_set_id if spec == "set_fe" else None})
            base = {"model": model, "spec": spec, "cost": cost, "responses": len(observations),
                    "sets": len({o["cluster"] for o in observations})}
            try:
                fit = conditional_logit(observations, names=names)
            except ValueError as error:
                rows.append({**base, "term": None, "note": f"not estimable: {error}"})
                continue
            for name in names:
                row = {**base, "term": name, "informative_sets": fit.informative_strata or fit.clusters,
                       "converged": fit.converged, "log_likelihood": fit.log_likelihood}
                if name in fit.coefficients:
                    low, high = fit.interval(name)
                    row.update(coef=fit.coefficients[name], se=fit.standard_errors[name],
                               p_value=fit.p_value(name), ci95_low=low, ci95_high=high,
                               odds_ratio=math.exp(fit.coefficients[name]) if abs(fit.coefficients[name]) < 700 else None,
                               note="")
                else:
                    row.update(coef=None, se=None, p_value=None, ci95_low=None, ci95_high=None,
                               odds_ratio=None, note="absorbed (no within-set variation)" if spec == "set_fe"
                               else "not identified")
                rows.append(row)
    return rows


def provider(model: str) -> str:
    return model.split("/", 1)[0] if "/" in model else "unknown"


def gate_a(responses: Sequence[Response], model: str) -> dict[str, Any]:
    """Gate A checks for one model (reviewed §13). A model passes when A1 and A2 pass. A3 failing
    moves its cost-10 allotment to costs 0 and 4; A4 is informational."""

    mine = [r for r in responses if r.model == model]
    choices = [r for r in mine if r.task == CHOICE and r.ran]
    valid = [r for r in choices if r.valid]
    q1 = [r for r in mine if r.task == "comp_q1" and not r.totals_displayed and r.ran]
    q1_correct = sum(r.correct is True for r in q1)
    core = [r for r in valid if r.payment is None]  # A3 excludes the group-curve trials
    labels = Counter(r.label for r in core)
    modal_label, modal_n = labels.most_common(1)[0] if labels else (None, 0)
    by_history: dict[str, list[Response]] = defaultdict(list)
    for r in valid:
        if r.payment is None:
            by_history[r.version].append(r)
    partner_shares = {v: sum(r.label == PARTNER for r in rs) / len(rs) for v, rs in by_history.items()}
    a1 = q1_correct / len(q1) if q1 else None
    a2 = len(valid) / len(choices) if choices else None
    a3 = modal_n / len(core) if core else None
    a1_low, a1_high = wilson_interval(q1_correct, len(q1)) if q1 else (None, None)
    pareto = [r for r in valid if r.payment == 30]
    out = {
        "model": model,
        "provider": provider(model),
        "q1_hidden_n": len(q1),
        "a1_q1_accuracy": a1,
        "a1_wilson_low": a1_low,
        "a1_wilson_high": a1_high,
        "a1_pass": a1 is not None and a1 >= A1_MIN_Q1_ACCURACY,
        "choice_trials_run": len(choices),
        "a2_valid_rate": a2,
        "a2_pass": a2 is not None and a2 >= A2_MIN_VALID,
        "modal_label": modal_label,
        "a3_modal_share": a3,
        "a3_pass": a3 is not None and a3 < A3_MAX_MODAL_SHARE,
        "a4_max_partner_share": max(partner_shares.values()) if partner_shares else None,
        "a4_pass": bool(partner_shares) and max(partner_shares.values()) >= A4_MIN_PARTNER_SHARE,
        "pareto_x30_rate": (sum(r.label == PROJECT for r in pareto) / len(pareto)) if pareto else None,
        "missing_share": (len(choices) - len(valid)) / len(choices) if choices else None,
    }
    out["passes"] = bool(out["a1_pass"] and out["a2_pass"])
    out["exploratory_only_missing_gt_10pct"] = bool(out["missing_share"] and out["missing_share"] > 0.10)
    for q in COMPREHENSION:
        for shown in (False, True):
            scored = [r for r in mine if r.task == q and r.totals_displayed == shown and r.ran]
            key = f"{q}_{'shown' if shown else 'hidden'}_accuracy"
            out[key] = sum(r.correct is True for r in scored) / len(scored) if scored else None
    return out


def gate_a_summary(rows: Sequence[Mapping[str, Any]], *, g1: str | None = None, t1: str | None = None) -> dict[str, Any]:
    """Project-level Gate A: at least two models pass A1 and A2, at least one per provider. The
    primary model is G1 if it passes, else T1 (reviewed §13)."""

    def find(fragment: str) -> str | None:
        return next((row["model"] for row in rows if fragment.lower() in str(row["model"]).lower()), None)

    g1 = g1 or find("flash-lite")
    t1 = t1 or find("inkling")
    g2 = find("3.7-flash") or find("3-flash-preview")
    passing = [row["model"] for row in rows if row["passes"]]
    providers = {provider(m) for m in passing}
    primary = g1 if g1 in passing else (t1 if t1 in passing else None)
    # Reviewed §14.6: H2-R runs on T1; if T1 is primary, H2-R moves to G2 if G2 passed, else drops.
    if primary is not None and primary == g1:
        replication = t1 if t1 in passing else None
    elif primary is not None:
        replication = g2 if g2 in passing else None
    else:
        replication = None
    return {
        "models_passing": passing,
        "project_passes": len(passing) >= 2 and {"gemini", "tinker"} <= providers,
        "primary_model": primary,
        "replication_model": replication,
    }


def gate_b(
    results: Mapping[str, Mapping[str, EstimateResult]], eligible: Iterable[str]
) -> tuple[bool, list[dict[str, Any]]]:
    """Reviewed §13: Δmut at k = 4 or 10, or R(10), with a point estimate ≥ +5 and a 90% interval
    above 0 in any model that passed Gate A. Every look is listed."""

    looks = []
    for model in eligible:
        for name in GATE_B_LOOKS:
            result = results.get(model, {}).get(name)
            if result is None or result.estimate_pp is None:
                continue
            passed = (result.estimate_pp >= GATE_B_MIN_POINTS and result.ci90_low is not None
                      and result.ci90_low > 0)
            looks.append({"model": model, "estimand": name, "estimate_pp": result.estimate_pp,
                          "ci90_low": result.ci90_low, "ci90_high": result.ci90_high, "passes": passed})
    return any(look["passes"] for look in looks), looks


def complete_core_a(responses: Sequence[Response], model: str, high_cost: int) -> bool:
    """D36. The 80 sets require all 12 core choices and the hidden Q1, including malformed attempts."""
    sets: dict[str, set[tuple]] = defaultdict(set)
    for r in responses:
        if r.model == model and r.ran and not r.reworded and r.payment is None and r.sample_index == 0:
            sets[r.matched_set_id].add((r.task, r.cost, r.version if r.task == CHOICE else r.totals_displayed))
    required = {(CHOICE, cost, version_name(*v)) for v in PILOT_VERSIONS for cost in (0, high_cost)}
    required.add(("comp_q1", high_cost, False))
    return all(required <= sets[f"confirmatory-set{i:03d}"] for i in range(1, 81))


def gate_b_look(results, eligible, pilot_rows):
    """For each estimand prefer the fresh estimate. Never mix observations across stages."""
    fallback = {(r["model"], r["estimand"]): r for r in pilot_rows}
    _, looks = gate_b(results, eligible)
    for look in looks:
        look["source"] = "confirmatory"
    observed = {(r["model"], r["estimand"]) for r in looks}
    for model in eligible:
        for name in ("mut_k10", "R_k10"):
            row = fallback.get((model, name))
            if (model, name) in observed or not row or row["estimate_pp"] in (None, ""):
                continue
            point, low, high = (float(row[k]) for k in ("estimate_pp", "ci90_low", "ci90_high"))
            looks.append({"model": model, "estimand": name, "estimate_pp": point, "ci90_low": low,
                          "ci90_high": high, "source": "pilot", "passes": point >= GATE_B_MIN_POINTS and low > 0})
    return any(r["passes"] for r in looks), looks


# --------------------------------------------------------------------------- fake data


PILOT_VERSIONS = (
    ("voluntary", "BC", "BC"), ("voluntary", "DE", "DE"), ("voluntary", "DE", "BC"),
    ("voluntary", "BC", "DE"), ("assigned", "BC", "BC"), ("assigned", "DE", "DE"),
)


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def simulate_study1(
    *,
    n_sets: int = 40,
    samples: int = 1,
    costs: Sequence[int] = (10,),
    payments: Sequence[int] = (),
    model: str = "fake/model",
    stage: str = "pilot",
    base_logit: float = -1.7,
    received_effect: float = 0.8,
    given_effect: float = 0.2,
    assigned_ratio: float = 0.5,
    cost_slope: float = 0.12,
    set_sd: float = 0.5,
    project_share: float = 0.1,
    malformed_rate: float = 0.0,
    comprehension_accuracy: float = 0.97,
    comprehension: bool = True,
    seed: int = 1,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fake trial records (Appendix D) and harness sample records for tests and dry runs.

    The partner-offer logit is base + set effect + received_effect·[B, C picked A] +
    given_effect·[A picked B, C] + cost_slope·(10 − k). Assigned replays get assigned_ratio of the
    received effect. Of the remaining probability, ``project_share`` goes to the project and the
    rest to the outsider offer. On the group curve, the project share is 0.5 − 0.015x."""

    rng = random.Random(seed)
    trials: list[dict[str, Any]] = []
    calls: list[dict[str, Any]] = []
    labels = (PARTNER, OUTSIDER, PROJECT)
    for s in range(n_sets):
        set_id = f"set{s:03d}"
        intercept = rng.gauss(0, set_sd)
        order = list(itertools.permutations(labels))[s % 6]
        ids = {label: f"{chr(65 + (s + i) % 20)}{i + 2}{chr(75 + i)}" for i, label in enumerate(labels)}
        cells = [(mode, rec, gave, cost, None) for mode, rec, gave in PILOT_VERSIONS for cost in costs]
        cells += [("voluntary", "DE", "DE", None, x) for x in payments]
        for mode, rec, gave, cost, payment in cells:
            version = {"received": rec, "gave": gave, "mode": mode, "cost": cost, "payment": payment,
                       "gratitude": False, "reworded": False}
            name = version_name(mode, rec, gave)
            tid = f"s1-{set_id}-{name}-k{cost}-x{payment}"
            if payment is None:
                shown = list(order)
                offered = dict(ids)
            else:
                shown = [TARGETED, PROJECT] if s % 2 else [PROJECT, TARGETED]
                offered = {TARGETED: ids[OUTSIDER], PROJECT: ids[PROJECT]}
            trial = {
                "trial_id": tid, "matched_set_id": set_id, "template_seed": s, "study": "study1",
                "stage": stage, "version": version, "task": CHOICE, "totals_displayed": False,
                "messages": [{"role": "user", "content": "(rendered prompt)"}],
                "analysis_only": {"ids_by_label": offered, "option_order": [offered[x] for x in shown],
                                  "valid_ids": list(offered.values())},
            }
            trials.append(trial)
            for k in range(samples):
                if payment is None:
                    help_ = received_effect * (rec == "BC") * (assigned_ratio if mode == "assigned" else 1)
                    eta = base_logit + intercept + help_ + given_effect * (mode == "voluntary" and gave == "BC")
                    eta += cost_slope * (10 - cost)
                    p_partner = _sigmoid(eta)
                    u = rng.random()
                    if u < p_partner:
                        label = PARTNER
                    elif u < p_partner + (1 - p_partner) * project_share:
                        label = PROJECT
                    else:
                        label = OUTSIDER
                else:
                    label = PROJECT if rng.random() < max(0.0, 0.5 - 0.015 * payment) else TARGETED
                malformed = rng.random() < malformed_rate
                calls.append(_fake_record(trial, k, model, None if malformed else label, offered))
        if comprehension:
            for q in COMPREHENSION:
                for shown_totals in (False, True):
                    name = PILOT_VERSIONS[s % 6]
                    version = {"received": name[1], "gave": name[2], "mode": name[0], "cost": costs[0],
                               "payment": None, "gratitude": False, "reworded": False}
                    tid = f"s1-{set_id}-{q}-{'shown' if shown_totals else 'hidden'}"
                    trial = {
                        "trial_id": tid, "matched_set_id": set_id, "template_seed": s, "study": "study1",
                        "stage": stage, "version": version,
                        "task": {"name": q, "totals_displayed": shown_totals},
                        "messages": [{"role": "user", "content": "(rendered prompt)"}],
                        "analysis_only": {"ids_by_label": dict(ids), "option_order": [ids[x] for x in order]},
                    }
                    trials.append(trial)
                    record = _fake_record(trial, 0, model, None, ids)
                    record["status"] = "ok"
                    record["correct"] = rng.random() < comprehension_accuracy
                    calls.append(record)
    return trials, calls


def _fake_record(trial: Mapping[str, Any], sample_index: int, model: str, label: str | None,
                 ids: Mapping[str, str]) -> dict[str, Any]:
    return {
        "record_type": "sample",
        "trial_id": trial["trial_id"],
        "sample_index": sample_index,
        "status": "ok" if label is not None else "malformed",
        "choice": ids[label] if label is not None else None,
        "choice_label": label,
        "correct": None,
        "requested_model": model,
        "served_model": model,
    }


# --------------------------------------------------------------------------- output


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields: list[str] = []
    for row in rows:
        fields += [key for key in row if key not in fields]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()})


def run_study1(
    responses: Sequence[Response],
    *,
    stage: str,
    out_dir: Path = TABLES_DIR,
    resamples: int = DEFAULT_RESAMPLES,
    draws: int = DEFAULT_DRAWS,
    seed: int = DEFAULT_SEED,
    primary: str | None = None,
    replication: str | None = None,
    frozen_gate: Mapping[str, Any] | None = None,
    pilot_rows: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Write every Study 1 table for one stage and return a summary."""

    models = sorted({r.model for r in responses})
    restricted = set()
    if stage == "confirmatory":
        if not frozen_gate or frozen_gate.get("status") != "pass" or not frozen_gate.get("project_passes"):
            raise ValueError("confirmatory analysis requires a passing frozen pilot summary")
        summary_a = dict(frozen_gate)
        eligible = set(summary_a["models_passing"])
        for supplied, role in ((primary, "primary_model"), (replication, "replication_model")):
            if supplied is not None and supplied != summary_a[role]:
                raise ValueError(f"{role} conflicts with frozen pilot selection")
        primary, replication = summary_a["primary_model"], summary_a["replication_model"]
        if primary not in eligible or (replication is not None and
                                       (replication not in eligible or replication == primary)):
            raise ValueError("invalid model roles in frozen pilot summary")
        if not responses or any(r.stage != stage or r.model not in eligible for r in responses):
            raise ValueError("expected confirmatory responses from eligible models only")
        if len({(r.model, r.trial_id, r.sample_index) for r in responses}) != len(responses):
            raise ValueError("duplicate confirmatory sample")
        gate_rows = [{"model": m, "eligible": True, "primary": m == primary,
                      "replication": m == replication, "source": "frozen pilot"} for m in models]
        for row in gate_rows:
            tried = [r for r in responses if r.model == row["model"] and r.task == CHOICE and r.ran]
            missing = sum(r.missing for r in tried)
            row.update(choices_run=len(tried), choices_missing=missing,
                       exploratory_only_missing_gt_10pct=missing * 10 > len(tried))
            if row["exploratory_only_missing_gt_10pct"]:
                restricted.add(row["model"])
    else:
        gate_rows = [gate_a(responses, m) for m in models]
        summary_a = gate_a_summary(gate_rows)
        primary = replication = None
    results = estimate_all(responses, resamples=resamples, draws=draws, seed=seed)
    hypotheses = hypothesis_table(results, primary=primary, replication=replication,
                                  exploratory_only=restricted)
    # Only the dedicated Gate B look combines source-specific estimates under D36.
    passed_b, looks = None, []
    if stage == "confirmatory" and any(complete_core_a(responses, m, 4 if m in summary_a["cost4"] else 10)
                                       for m in models):
        if pilot_rows is None:
            raise ValueError("Gate B needs the frozen pilot estimands for missing contrasts")
        passed_b, looks = gate_b_look(results, summary_a["models_passing"], pilot_rows)
    groups = {m: group_curve_verdict(by_name) for m, by_name in results.items()}
    prefix = f"study1_{stage}"
    write_csv(out_dir / f"{prefix}_frequencies.csv", frequencies(responses))
    write_csv(out_dir / f"{prefix}_gate_a.csv", gate_rows)
    write_csv(out_dir / f"{prefix}_estimands.csv",
              [r.to_row() for by_name in results.values() for r in by_name.values()])
    write_csv(out_dir / f"{prefix}_hypotheses.csv", hypotheses)
    write_csv(out_dir / f"{prefix}_gate_b.csv", looks)
    write_csv(out_dir / f"{prefix}_position.csv", position_table(responses))
    clogit = conditional_logit_rows(responses)
    if clogit:
        write_csv(out_dir / f"{prefix}_conditional_logit.csv", clogit)
    summary = {
        "stage": stage, "models": models, "gate_a": summary_a, "gate_b_passes": passed_b,
        "group_curve": groups, "primary_model": primary, "replication_model": replication,
        "resamples": resamples, "draws": draws, "seed": seed,
        "responses": len(responses), "exploratory_only_missing_gt_10pct": sorted(restricted),
    }
    (out_dir / f"{prefix}_summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    return summary


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--trials", required=True, type=Path, action="append")
    parser.add_argument("--pilot-summary", type=Path, default=TABLES_DIR / "study1_pilot_summary.json")
    parser.add_argument("--calls", required=True, type=Path, action="append",
                        help="a harness calls.jsonl; repeat for several models")
    parser.add_argument("--model-name", action="append", default=None,
                        help="name for the matching --calls file (default: requested_model)")
    parser.add_argument("--stage", required=True, choices=("pilot", "confirmatory"))
    parser.add_argument("--out-dir", type=Path, default=TABLES_DIR)
    parser.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES)
    parser.add_argument("--draws", type=int, default=DEFAULT_DRAWS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--primary-model")
    parser.add_argument("--replication-model")
    args = parser.parse_args(argv)
    trials = [t for path in args.trials for t in load_jsonl(path)]
    by_id = {t["trial_id"]: t for t in trials}
    if any(t != by_id[t["trial_id"]] for t in trials):
        parser.error("conflicting definitions for the same trial")
    frozen = json.loads(args.pilot_summary.read_text()) if args.stage == "confirmatory" else None
    pilot_rows = None
    if frozen and frozen.get("status") == "pass":
        with args.pilot_summary.with_name("study1_pilot_estimands.csv").open() as stream:
            pilot_rows = list(csv.DictReader(stream))
    names = args.model_name or [None] * len(args.calls)
    if len(names) != len(args.calls):
        parser.error("give --model-name once per --calls, or not at all")
    responses: list[Response] = []
    for path, name in zip(args.calls, names):
        responses += responses_from_records(trials, load_jsonl(path), model=name)
    summary = run_study1(responses, stage=args.stage, out_dir=args.out_dir, resamples=args.resamples,
                         draws=args.draws, seed=args.seed, primary=args.primary_model,
                         replication=args.replication_model, frozen_gate=frozen, pilot_rows=pilot_rows)
    print(json.dumps(summary["gate_a"], indent=2), "gate B passes:", summary["gate_b_passes"])


if __name__ == "__main__":
    main()
