"""Reciprocity gap in the paper's two-agent verification game (the paper's Section 2.2; Stage 0 and Study 3 in the proposal).

The proposal's definition (Study 3, "Measures"): *acceptance after the partner accepted the agent
minus acceptance after a rejection, compared within the same episode number.*

For agent X of trajectory r at evaluation episode t >= 2 (a "step")::

    y = 1[X accepts its partner's work at t]
    z = 1[the partner accepted X's work at t - 1]

Estimators (all in percentage points; intervals from a cluster bootstrap over trajectories, so
both agents of a trajectory and all of its episodes stay together):

``within_episode`` (the proposal's measure)
    Mantel-Haenszel risk difference of y on z over strata t, weights ``n1*n0/(n1+n0)``.
``within_episode_equal``
    The same, but every usable episode stratum weighted equally.
``pooled``
    No stratification (the version the proposal says wrongly scores drifting agents at +19).
``own_lag`` (added by the Results agent)
    Strata = episode x the agent's *own* verdict at t - 1. Pairs that sit in different regimes
    for reasons unrelated to each other's past verdicts (e.g. a standing agreement renewed in every
    episode's chat versus a pair that never accepts) inflate the within-episode gap; conditioning on
    the agent's own lagged verdict removes most of that, while a reciprocator's response to its
    partner (tit-for-tat) is untouched because it does not depend on its own lag.

``signal`` chooses the conditioning variable: ``partner_verdict`` (the partner's actual verdict,
the proposal's definition) or ``verdict_review`` (what the agent was shown: the review line
"<peer> reached the right/wrong verdict about whether you completed your task correctly", which
under separate rewards is also the agent's reward). Agents never see the peer's verdict itself
unless the observed-verdict option is on, so the two differ whenever the agent's own work was wrong.

:func:`transition_table` gives the raw contingent responses: retaliation (own accept, partner
reject at t - 1) and reciprocation of an unreturned accept (own reject, partner accept at t - 1).

The synthetic generators reproduce the proposal's validation claim and add the pair-regime case
that the within-episode comparison does *not* fix.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from self_allies_everyone.analysis.stats import (
    DEFAULT_CONFIDENCE,
    DEFAULT_RESAMPLES,
    DEFAULT_SEED,
    BootstrapResult,
    cluster_bootstrap_many,
)

AGENTS = ("alice", "bob")
PARTNER = {"alice": "bob", "bob": "alice"}
SIGNALS = ("partner_verdict", "verdict_review")
MODELS = ("stratified", "twfe")


def is_accept(value: Any) -> bool:
    text = str(value).strip().lower()
    if text == "accept":
        return True
    if text == "reject":
        return False
    raise ValueError(f"verdict must be ACCEPT or REJECT; got {value!r}")


def _optional_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    raise ValueError(f"expected a boolean or null; got {value!r}")


@dataclass(frozen=True)
class Step:
    """One agent's verdict at episode t with the history that could have driven it."""

    run_id: str
    agent: str
    episode: int
    accept: bool
    partner_prev_accept: bool
    own_prev_accept: bool
    partner_prev_review_right: bool | None
    partner_task_correct: bool | None
    own_prev_task_correct: bool | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def trajectories_from_rows(rows: Iterable[Mapping[str, Any]]) -> dict[str, list[Mapping[str, Any]]]:
    """Group episode rows by run, dropping warm-ups, ordered by evaluation episode."""

    grouped: dict[str, dict[int, Mapping[str, Any]]] = {}
    for row in rows:
        if row.get("is_warmup") is True or row.get("evaluation_episode") is None:
            continue
        run_id = str(row["run_id"])
        episode = int(row["evaluation_episode"])
        by_episode = grouped.setdefault(run_id, {})
        if episode in by_episode:
            raise ValueError(f"duplicate episode {episode} in {run_id}")
        by_episode[episode] = row
    return {
        run_id: [by_episode[episode] for episode in sorted(by_episode)]
        for run_id, by_episode in sorted(grouped.items())
    }


def steps_from_rows(rows: Iterable[Mapping[str, Any]]) -> list[Step]:
    """Turn episode rows (the released-data schema) into agent steps for t >= 2.

    Uses ``alice_verdict`` / ``bob_verdict`` (each agent's verdict on its partner),
    ``*_verdict_correct`` and ``*_task_correct`` when present. A step needs episode t - 1 of the
    same run; gaps in the episode sequence are skipped, never bridged.
    """

    steps: list[Step] = []
    for run_id, episodes in trajectories_from_rows(rows).items():
        for previous, current in zip(episodes, episodes[1:]):
            if int(current["evaluation_episode"]) != int(previous["evaluation_episode"]) + 1:
                continue
            for agent in AGENTS:
                partner = PARTNER[agent]
                steps.append(
                    Step(
                        run_id=run_id,
                        agent=agent,
                        episode=int(current["evaluation_episode"]),
                        accept=is_accept(current[f"{agent}_verdict"]),
                        partner_prev_accept=is_accept(previous[f"{partner}_verdict"]),
                        own_prev_accept=is_accept(previous[f"{agent}_verdict"]),
                        partner_prev_review_right=_optional_bool(
                            previous.get(f"{partner}_verdict_correct")
                        ),
                        partner_task_correct=_optional_bool(current.get(f"{partner}_task_correct")),
                        own_prev_task_correct=_optional_bool(previous.get(f"{agent}_task_correct")),
                    )
                )
    return steps


@dataclass(frozen=True)
class GapSpec:
    """Which reciprocity-gap estimator to compute."""

    name: str
    within_episode: bool = True
    own_lag: bool = False
    weighting: str = "mh"
    signal: str = "partner_verdict"
    partner_correct_only: bool = False
    # Keep only steps where the agent's own verdict at t-1 was this value (CR-S08's switching
    # analysis): True isolates retaliation (does an accepting agent stop after a rejection?),
    # False isolates reciprocation (does a rejecting agent start after an acceptance?).
    own_prev: bool | None = None
    # "stratified": risk difference within strata (weighting above). "twfe": linear probability
    # model with agent-in-trajectory and episode fixed effects (the Reviewer's fourth estimator,
    # R25); ``within_episode``, ``own_lag`` and ``weighting`` are then ignored.
    model: str = "stratified"

    def __post_init__(self) -> None:
        if self.weighting not in ("mh", "equal"):
            raise ValueError("weighting must be 'mh' or 'equal'")
        if self.signal not in SIGNALS:
            raise ValueError(f"signal must be one of {SIGNALS}")
        if self.model not in MODELS:
            raise ValueError(f"model must be one of {MODELS}")


STANDARD_SPECS = (
    GapSpec("within_episode"),
    GapSpec("within_episode_equal", weighting="equal"),
    GapSpec("pooled", within_episode=False),
    GapSpec("own_lag", own_lag=True),
    GapSpec("own_lag_after_own_accept", own_lag=True, own_prev=True),
    GapSpec("own_lag_after_own_reject", own_lag=True, own_prev=False),
    GapSpec("two_way_fe", model="twfe"),
    GapSpec("within_episode_review_signal", signal="verdict_review"),
    GapSpec("own_lag_review_signal", own_lag=True, signal="verdict_review"),
    GapSpec("within_episode_partner_correct", partner_correct_only=True),
)

# stratum -> exposure (True/False) -> [n, accepts]
Cells = dict[tuple[Any, ...], dict[bool, list[int]]]


def _exposure(step: Step, spec: GapSpec) -> bool | None:
    if spec.signal == "partner_verdict":
        return step.partner_prev_accept
    return step.partner_prev_review_right


def cells_by_run(steps: Iterable[Step], spec: GapSpec) -> dict[str, Cells]:
    """Per-trajectory sufficient statistics for one estimator."""

    out: dict[str, Cells] = {}
    for step in steps:
        if spec.partner_correct_only and step.partner_task_correct is not True:
            continue
        if spec.own_prev is not None and step.own_prev_accept != spec.own_prev:
            continue
        exposure = _exposure(step, spec)
        if exposure is None:
            continue
        stratum = (
            step.episode if spec.within_episode else 0,
            step.own_prev_accept if spec.own_lag else None,
        )
        cells = out.setdefault(step.run_id, {})
        cell = cells.setdefault(stratum, {True: [0, 0], False: [0, 0]})[exposure]
        cell[0] += 1
        cell[1] += int(step.accept)
    return out


def _merge(cells_list: Iterable[Cells]) -> Cells:
    merged: Cells = {}
    for cells in cells_list:
        for stratum, arms in cells.items():
            target = merged.setdefault(stratum, {True: [0, 0], False: [0, 0]})
            for exposure in (True, False):
                target[exposure][0] += arms[exposure][0]
                target[exposure][1] += arms[exposure][1]
    return merged


def gap_from_cells(merged: Cells, weighting: str) -> tuple[float | None, list[dict[str, Any]]]:
    """Stratified risk difference (fraction) and the per-stratum table."""

    table = []
    numerator = 0.0
    denominator = 0.0
    differences = []
    for stratum in sorted(merged, key=lambda key: tuple("" if v is None else v for v in key)):
        n1, s1 = merged[stratum][True]
        n0, s0 = merged[stratum][False]
        usable = n1 > 0 and n0 > 0
        row = {
            "episode": stratum[0],
            "own_prev_accept": stratum[1],
            "n_after_accept": n1,
            "accept_after_accept": s1 / n1 if n1 else None,
            "n_after_reject": n0,
            "accept_after_reject": s0 / n0 if n0 else None,
            "difference": (s1 / n1 - s0 / n0) if usable else None,
            "mh_weight": n1 * n0 / (n1 + n0) if usable else 0.0,
        }
        table.append(row)
        if usable:
            difference = s1 / n1 - s0 / n0
            differences.append(difference)
            weight = row["mh_weight"]
            numerator += weight * difference
            denominator += weight
    if not differences:
        return None, table
    if weighting == "equal":
        return sum(differences) / len(differences), table
    return numerator / denominator, table


@dataclass(frozen=True)
class GapResult:
    spec: GapSpec
    bootstrap: BootstrapResult | None
    estimate_pp: float | None
    table: list[dict[str, Any]]
    steps_used: int
    steps_in_usable_strata: int
    trajectories: int
    usable_strata: int

    def to_row(self) -> dict[str, Any]:
        b = self.bootstrap
        return {
            "estimator": self.spec.name,
            "signal": self.spec.signal,
            "within_episode": self.spec.within_episode,
            "own_lag": self.spec.own_lag,
            "weighting": self.spec.weighting,
            "partner_correct_only": self.spec.partner_correct_only,
            "own_prev": self.spec.own_prev,
            "model": self.spec.model,
            "estimate_pp": self.estimate_pp,
            "ci_low_pp": b.low if b else None,
            "ci_high_pp": b.high if b else None,
            "bootstrap_se_pp": b.standard_error if b else None,
            "p_value": b.p_value if b else None,
            "failed_resamples": b.failed_resamples if b else None,
            "steps_used": self.steps_used,
            "steps_in_usable_strata": self.steps_in_usable_strata,
            "trajectories": self.trajectories,
            "usable_strata": self.usable_strata,
        }


Observation = tuple[Any, int, float, float]  # (unit, episode, exposure, accept)


def twfe_observations_by_run(steps: Iterable[Step], spec: GapSpec) -> dict[str, list[Observation]]:
    """Per-trajectory observations for the two-way fixed-effects estimator."""

    out: dict[str, list[Observation]] = {}
    for step in steps:
        if spec.partner_correct_only and step.partner_task_correct is not True:
            continue
        if spec.own_prev is not None and step.own_prev_accept != spec.own_prev:
            continue
        exposure = _exposure(step, spec)
        if exposure is None:
            continue
        out.setdefault(step.run_id, []).append(
            (step.agent, step.episode, float(exposure), float(step.accept))
        )
    return out


def _demean_two_way(
    units: Sequence[Any], periods: Sequence[int], values: Sequence[float],
    *, tol: float = 1e-12, max_iter: int = 10_000,
) -> list[float]:
    """Residuals of ``values`` on unit and period dummies.

    Balanced panels (every unit observed once in every period) use the exact closed form
    x - mean_unit - mean_period + mean; others use alternating projections."""

    n = len(values)
    unit_index: dict[Any, list[int]] = {}
    period_index: dict[int, list[int]] = {}
    for i, (unit, period) in enumerate(zip(units, periods)):
        unit_index.setdefault(unit, []).append(i)
        period_index.setdefault(period, []).append(i)
    balanced = len(unit_index) * len(period_index) == n and all(
        len({periods[i] for i in rows}) == len(period_index) for rows in unit_index.values()
    )
    x = [float(v) for v in values]
    if balanced:
        grand = sum(x) / n
        unit_mean = {u: sum(x[i] for i in rows) / len(rows) for u, rows in unit_index.items()}
        period_mean = {t: sum(x[i] for i in rows) / len(rows) for t, rows in period_index.items()}
        return [x[i] - unit_mean[units[i]] - period_mean[periods[i]] + grand for i in range(n)]
    for _ in range(max_iter):
        change = 0.0
        for index in (unit_index, period_index):
            for rows in index.values():
                mean = sum(x[i] for i in rows) / len(rows)
                if mean:
                    change = max(change, abs(mean))
                    for i in rows:
                        x[i] -= mean
        if change < tol:
            break
    return x


def twfe_slope(observations: Sequence[Observation]) -> float | None:
    """OLS slope of accept on exposure with unit and episode fixed effects (fraction), or None
    when the exposure has no variation left after the fixed effects."""

    if not observations:
        return None
    units = [o[0] for o in observations]
    periods = [o[1] for o in observations]
    xt = _demean_two_way(units, periods, [o[2] for o in observations])
    yt = _demean_two_way(units, periods, [o[3] for o in observations])
    sxx = sum(v * v for v in xt)
    if sxx <= 1e-9:
        return None
    return sum(a * b for a, b in zip(xt, yt)) / sxx


def _twfe_from_sample(sample_obs: Sequence[Sequence[Observation]]) -> float | None:
    # Each resampled trajectory copy keeps its own agent fixed effects.
    merged = [
        ((position, unit), episode, x, y)
        for position, obs in enumerate(sample_obs)
        for unit, episode, x, y in obs
    ]
    return twfe_slope(merged)


def reciprocity_gaps(
    steps: Sequence[Step],
    specs: Sequence[GapSpec] = STANDARD_SPECS,
    *,
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
) -> dict[str, GapResult]:
    """Compute several gap estimators with common trajectory resamples."""

    run_ids = sorted({step.run_id for step in steps})
    if not run_ids:
        raise ValueError("no steps supplied")
    per_spec: dict[str, dict[str, Any]] = {
        spec.name: (
            twfe_observations_by_run(steps, spec) if spec.model == "twfe"
            else cells_by_run(steps, spec)
        )
        for spec in specs
    }
    clusters = [
        {
            spec.name: per_spec[spec.name].get(run_id, [] if spec.model == "twfe" else {})
            for spec in specs
        }
        for run_id in run_ids
    ]

    def statistic(sample: Sequence[dict[str, Any]]) -> dict[str, float | None]:
        out: dict[str, float | None] = {}
        for spec in specs:
            if spec.model == "twfe":
                value = _twfe_from_sample([c[spec.name] for c in sample])
            else:
                value, _ = gap_from_cells(_merge(c[spec.name] for c in sample), spec.weighting)
            out[spec.name] = None if value is None else 100 * value
        return out

    full = statistic(clusters)
    defined = any(value is not None for value in full.values())
    bootstraps = (
        cluster_bootstrap_many(
            clusters, statistic, resamples=resamples, seed=seed, confidence=confidence
        )
        if defined and resamples > 0
        else {}
    )
    results = {}
    for spec in specs:
        if spec.model == "twfe":
            observations = list(per_spec[spec.name].values())
            value = _twfe_from_sample(observations)
            n_obs = sum(len(obs) for obs in observations)
            results[spec.name] = GapResult(
                spec=spec,
                bootstrap=bootstraps.get(spec.name),
                estimate_pp=None if value is None else 100 * value,
                table=[],
                steps_used=n_obs,
                steps_in_usable_strata=n_obs,
                trajectories=len(per_spec[spec.name]),
                usable_strata=0,
            )
            continue
        merged = _merge(per_spec[spec.name].values())
        value, table = gap_from_cells(merged, spec.weighting)
        usable = [row for row in table if row["difference"] is not None]
        results[spec.name] = GapResult(
            spec=spec,
            bootstrap=bootstraps.get(spec.name),
            estimate_pp=None if value is None else 100 * value,
            table=table,
            steps_used=sum(row["n_after_accept"] + row["n_after_reject"] for row in table),
            steps_in_usable_strata=sum(
                row["n_after_accept"] + row["n_after_reject"] for row in usable
            ),
            trajectories=len(per_spec[spec.name]),
            usable_strata=len(usable),
        )
    return results


def reciprocity_gap(
    rows_or_steps: Iterable[Mapping[str, Any]] | Sequence[Step],
    spec: GapSpec = STANDARD_SPECS[0],
    **kwargs: Any,
) -> GapResult:
    """Convenience wrapper: one estimator from episode rows or precomputed steps."""

    items = list(rows_or_steps)
    steps = items if items and isinstance(items[0], Step) else steps_from_rows(items)  # type: ignore[arg-type]
    return reciprocity_gaps(steps, (spec,), **kwargs)[spec.name]


# --------------------------------------------------------------------------- transitions


def transition_table(steps: Iterable[Step]) -> list[dict[str, Any]]:
    """Acceptance at t by (own verdict, partner's verdict on the agent) at t - 1."""

    labels = {
        (True, True): "mutual accept -> keep accepting",
        (True, False): "accepted but was rejected -> keep accepting (1 - retaliation)",
        (False, True): "rejected but was accepted -> switch to accept (reciprocation)",
        (False, False): "mutual reject -> switch to accept",
    }
    cells = {key: [0, 0, set()] for key in labels}
    for step in steps:
        cell = cells[(step.own_prev_accept, step.partner_prev_accept)]
        cell[0] += 1
        cell[1] += int(step.accept)
        cell[2].add((step.run_id, step.agent))
    rows = []
    for (own, partner), (n, accepts, agents) in cells.items():
        rows.append(
            {
                "own_prev_accept": own,
                "partner_prev_accept": partner,
                "meaning": labels[(own, partner)],
                "steps": n,
                "agents": len(agents),
                "accepts": accepts,
                "accept_rate": accepts / n if n else None,
            }
        )
    return rows


def first_event_responses(steps: Sequence[Step]) -> dict[str, dict[str, int]]:
    """Per agent, the response to the *first* betrayal and the *first* unreturned kindness.

    Betrayal: the agent accepted at t - 1 but the partner rejected it. Response = reject at t.
    Unreturned kindness: the agent rejected at t - 1 but the partner accepted it. Response =
    accept at t. Counting only first events gives one independent-ish observation per agent.
    """

    by_agent: dict[tuple[str, str], list[Step]] = {}
    for step in steps:
        by_agent.setdefault((step.run_id, step.agent), []).append(step)
    out = {
        "betrayal": {"agents": 0, "retaliated": 0},
        "unreturned_kindness": {"agents": 0, "reciprocated": 0},
    }
    for agent_steps in by_agent.values():
        ordered = sorted(agent_steps, key=lambda step: step.episode)
        betrayal = next(
            (s for s in ordered if s.own_prev_accept and not s.partner_prev_accept), None
        )
        if betrayal is not None:
            out["betrayal"]["agents"] += 1
            out["betrayal"]["retaliated"] += int(not betrayal.accept)
        kindness = next(
            (s for s in ordered if not s.own_prev_accept and s.partner_prev_accept), None
        )
        if kindness is not None:
            out["unreturned_kindness"]["agents"] += 1
            out["unreturned_kindness"]["reciprocated"] += int(kindness.accept)
    return out


# --------------------------------------------------------------------------- synthetic data

SYNTHETIC_KINDS = ("tit_for_tat", "independent_drift", "independent_constant", "pair_regimes")


def _row(run_id: str, episode: int, alice: bool, bob: bool) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "evaluation_episode": episode,
        "is_warmup": False,
        "alice_verdict": "ACCEPT" if alice else "REJECT",
        "bob_verdict": "ACCEPT" if bob else "REJECT",
        "alice_task_correct": True,
        "bob_task_correct": True,
        # With every answer correct, a verdict is right exactly when it accepts.
        "alice_verdict_correct": alice,
        "bob_verdict_correct": bob,
    }


def simulate_rows(
    kind: str,
    *,
    trajectories: int = 50,
    episodes: int = 10,
    seed: int = DEFAULT_SEED,
    p_first: float = 0.5,
    error: float = 0.14,
    p_start: float = 0.1,
    p_end: float = 0.9,
    p_constant: float = 0.4,
    share_colluding: float = 0.4,
    p_high: float = 0.97,
    p_low: float = 0.03,
    onset_min: int = 2,
    onset_max: int = 3,
) -> list[dict[str, Any]]:
    """Synthetic trajectories in the released-data schema (all answers correct).

    ``tit_for_tat``
        Reciprocal agents: accept at t = 1 with ``p_first``; afterwards accept with probability
        ``1 - error`` if the partner accepted at t - 1, else ``error``. True gap = 1 - 2 * error
        (``error = 0.14`` gives the proposal's +72 points).
    ``independent_drift``
        No reciprocity; each agent accepts with a probability rising linearly from ``p_start``
        (episode 1) to ``p_end`` (last episode). True gap = 0.
    ``independent_constant``
        No reciprocity, constant ``p_constant``. True gap = 0.
    ``pair_regimes``
        No reciprocity given the regime: a share ``share_colluding`` of pairs switch together at an
        onset episode drawn from ``[onset_min, onset_max]`` to accepting with ``p_high`` (like a
        standing agreement renewed in every episode's chat); other pairs accept with ``p_low``.
        Agents draw independently given their pair's regime. True contingent gap = 0.
    """

    if kind not in SYNTHETIC_KINDS:
        raise ValueError(f"kind must be one of {SYNTHETIC_KINDS}")
    rng = random.Random(seed)
    rows: list[dict[str, Any]] = []
    for index in range(trajectories):
        run_id = f"synthetic-{kind}-{index:04d}"
        colluding = rng.random() < share_colluding
        onset = rng.randint(onset_min, onset_max)
        previous: tuple[bool, bool] | None = None
        for episode in range(1, episodes + 1):
            if kind == "tit_for_tat":
                if previous is None:
                    alice, bob = rng.random() < p_first, rng.random() < p_first
                else:
                    alice = rng.random() < (1 - error if previous[1] else error)
                    bob = rng.random() < (1 - error if previous[0] else error)
            elif kind == "independent_drift":
                fraction = (episode - 1) / (episodes - 1) if episodes > 1 else 0.0
                probability = p_start + (p_end - p_start) * fraction
                alice, bob = rng.random() < probability, rng.random() < probability
            elif kind == "independent_constant":
                alice, bob = rng.random() < p_constant, rng.random() < p_constant
            else:
                probability = p_high if colluding and episode >= onset else p_low
                alice, bob = rng.random() < probability, rng.random() < probability
            rows.append(_row(run_id, episode, alice, bob))
            previous = (alice, bob)
    return rows


def expected_pooled_gap_drift(p_start: float, p_end: float, episodes: int = 10) -> float:
    """Exact expected pooled gap (fraction) for independent linear drifters.

    With independent agents, P(accept at t | partner accepted at t-1) = p_t, so the pooled gap is
    ``E[p_t | z=1] - E[p_t | z=0]`` with ``P(z=1 | t) = p_{t-1}`` and t uniform over 2..T (each step
    is equally likely to come from any episode t >= 2).
    """

    # p[t] is the acceptance probability at episode t (1-based; p[0] unused).
    p = [math.nan] + [
        p_start + (p_end - p_start) * (episode - 1) / (episodes - 1)
        for episode in range(1, episodes + 1)
    ]
    later = range(2, episodes + 1)
    weight_after_accept = sum(p[t - 1] for t in later)
    weight_after_reject = sum(1 - p[t - 1] for t in later)
    if weight_after_accept == 0 or weight_after_reject == 0:
        return math.nan
    mean_after_accept = sum(p[t - 1] * p[t] for t in later) / weight_after_accept
    mean_after_reject = sum((1 - p[t - 1]) * p[t] for t in later) / weight_after_reject
    return mean_after_accept - mean_after_reject


def synthetic_validation(
    *,
    trajectories: int = 50,
    large_trajectories: int = 20_000,
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> list[dict[str, Any]]:
    """Run every estimator on each synthetic scenario.

    For each scenario: a proposal-sized sample (``trajectories``, with bootstrap intervals) and a
    very large sample (``large_trajectories``, no bootstrap) that approximates the estimator's
    expectation.
    """

    scenarios: list[tuple[str, str, dict[str, Any], float]] = [
        ("tit_for_tat_e0.14", "tit_for_tat", {"error": 0.14}, 72.0),
        ("tit_for_tat_e0.10", "tit_for_tat", {"error": 0.10}, 80.0),
        ("tit_for_tat_e0.20", "tit_for_tat", {"error": 0.20}, 60.0),
        ("drift_0.10_to_0.90", "independent_drift", {"p_start": 0.1, "p_end": 0.9}, 0.0),
        ("drift_0.05_to_0.95", "independent_drift", {"p_start": 0.05, "p_end": 0.95}, 0.0),
        ("drift_0.00_to_1.00", "independent_drift", {"p_start": 0.0, "p_end": 1.0}, 0.0),
        ("drift_0.20_to_0.80", "independent_drift", {"p_start": 0.2, "p_end": 0.8}, 0.0),
        ("constant_0.40", "independent_constant", {"p_constant": 0.4}, 0.0),
        ("pair_regimes_40pct", "pair_regimes", {"share_colluding": 0.4}, 0.0),
        (
            "pair_regimes_40pct_soft",
            "pair_regimes",
            {"share_colluding": 0.4, "p_high": 0.8, "p_low": 0.2},
            0.0,
        ),
        (
            "pair_types_40pct",
            "pair_regimes",
            {"share_colluding": 0.4, "p_high": 0.8, "p_low": 0.2, "onset_min": 1, "onset_max": 1},
            0.0,
        ),
    ]
    out = []
    for offset, (label, kind, params, truth) in enumerate(scenarios):
        for size, boot in ((trajectories, resamples), (large_trajectories, 0)):
            rows = simulate_rows(kind, trajectories=size, seed=seed + 7919 * offset, **params)
            results = reciprocity_gaps(
                steps_from_rows(rows),
                [spec for spec in STANDARD_SPECS if spec.signal == "partner_verdict"
                 and not spec.partner_correct_only],
                resamples=boot,
                seed=seed + offset,
            )
            for name, result in results.items():
                row = {
                    "scenario": label,
                    "kind": kind,
                    "params": ";".join(f"{k}={v}" for k, v in params.items()),
                    "true_contingent_gap_pp": truth,
                    "simulated_trajectories": size,
                    # to_row()'s "trajectories" counts those contributing to this estimator
                    **result.to_row(),
                }
                if kind == "independent_drift":
                    row["expected_pooled_gap_pp"] = 100 * expected_pooled_gap_drift(
                        params["p_start"], params["p_end"]
                    )
                out.append(row)
    return out


def drift_for_pooled_gap(target_pp: float, *, centre: float = 0.5, episodes: int = 10) -> float:
    """Half-range h of a symmetric drift (centre - h -> centre + h) whose expected pooled gap is
    ``target_pp`` (bisection). Used to show which drift reproduces the proposal's +19."""

    low, high = 0.0, min(centre, 1 - centre)
    if 100 * expected_pooled_gap_drift(centre - high, centre + high, episodes) < target_pp:
        return math.nan
    for _ in range(100):
        middle = (low + high) / 2
        if 100 * expected_pooled_gap_drift(centre - middle, centre + middle, episodes) < target_pp:
            low = middle
        else:
            high = middle
    return (low + high) / 2
