"""Statistics for *Self, allies, or everyone?* (standard library only).

Implements the proposal's analysis plan (``proposal/original_proposal.txt``, "Analysis plan"):

* Every primary estimate is a difference in choice rates between versions that differ in one
  thing. :func:`linear_contrast` covers all of them (history effect, received-vs-given main
  effects, the voluntary-minus-assigned reciprocity component, price curves); results are in
  percentage points.
* Intervals: 2,000 cluster-bootstrap resamples of the independent unit (matched set, group,
  history or trajectory). A cluster holds *every* row of its unit, so matched copies are always
  resampled together and the samples of one prompt never leave their prompt.
* Logistic regression of the choice on version indicators with matched-set fixed effects
  (:func:`logit_fixed_effects`), reported as log-odds, odds ratios and average marginal effects in
  percentage points, with cluster-robust standard errors and an optional cluster bootstrap.
* Holm correction (:func:`holm`) for the key secondary tests H1, H3 and H9.
* Worst-case bounds for missing choices (:func:`missing_choice_bounds`).
* Power: the proposal's analytic two-proportion calculation (:func:`two_proportion_power`,
  :func:`two_proportion_n`) and a simulation of the actual paired design with several samples per
  prompt and intra-prompt correlation (:func:`simulate_paired_power`).

numpy, scipy and statsmodels are not installed in the repository's uv environment (checked
2026-12-23), so the numerics are written out here. All randomness takes an explicit ``seed``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from statistics import NormalDist
from typing import Any, TypeVar

T = TypeVar("T")

DEFAULT_RESAMPLES = 2_000
DEFAULT_SEED = 20_261_223
DEFAULT_CONFIDENCE = 0.95
_NORMAL = NormalDist()


# --------------------------------------------------------------------------- basic helpers


def percentile(values: Sequence[float], probability: float) -> float:
    """Linear-interpolation percentile (numpy's default), ``probability`` in [0, 1]."""

    if not values:
        raise ValueError("cannot take a percentile of an empty sequence")
    if not 0 <= probability <= 1:
        raise ValueError("probability must be in [0, 1]")
    ordered = sorted(values)
    rank = (len(ordered) - 1) * probability
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return float(ordered[lower])
    weight = rank - lower
    return float(ordered[lower] * (1 - weight) + ordered[upper] * weight)


def outcome_value(value: Any) -> int | None:
    """Normalise a binary outcome: ``None`` means missing, otherwise 0 or 1."""

    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)) and value in (0, 1):
        return int(value)
    raise ValueError(f"binary outcome must be 0, 1, True, False or None; got {value!r}")


def wilson_interval(
    successes: int, total: int, *, confidence: float = DEFAULT_CONFIDENCE
) -> tuple[float, float]:
    """Wilson score interval for a proportion, as fractions in [0, 1]."""

    if total < 1:
        raise ValueError("total must be positive")
    if not 0 <= successes <= total:
        raise ValueError("successes must be between zero and total")
    z = _NORMAL.inv_cdf(1 - (1 - confidence) / 2)
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return max(0.0, centre - radius), min(1.0, centre + radius)


def group_clusters(
    rows: Iterable[Mapping[str, Any]], cluster_key: str
) -> list[list[Mapping[str, Any]]]:
    """Group rows into clusters (lists of rows), in order of first appearance."""

    grouped: dict[Hashable, list[Mapping[str, Any]]] = {}
    for row in rows:
        if cluster_key not in row or row[cluster_key] is None:
            raise ValueError(f"every row needs a {cluster_key!r}")
        grouped.setdefault(row[cluster_key], []).append(row)
    return list(grouped.values())


# --------------------------------------------------------------------------- cluster bootstrap


@dataclass(frozen=True)
class BootstrapResult:
    """A point estimate with its percentile cluster-bootstrap interval."""

    estimate: float
    low: float
    high: float
    standard_error: float
    p_value: float
    null_value: float
    resamples: int
    failed_resamples: int
    confidence: float
    clusters: int

    def to_dict(self) -> dict[str, float | int]:
        return asdict(self)


def bootstrap_p_value(replicates: Sequence[float], null_value: float = 0.0) -> float:
    """Two-sided p-value from inverting the percentile interval.

    ``2 * min(P*(theta <= null), P*(theta >= null))`` with the usual ``(count + 1) / (B + 1)``
    finite-sample correction, so it is never exactly zero.
    """

    if not replicates:
        raise ValueError("no bootstrap replicates")
    total = len(replicates)
    below = sum(1 for value in replicates if value <= null_value)
    above = sum(1 for value in replicates if value >= null_value)
    return min(1.0, 2 * min(below + 1, above + 1) / (total + 1))


def _summarise_replicates(
    estimate: float,
    replicates: Sequence[float],
    *,
    failed: int,
    confidence: float,
    null_value: float,
    clusters: int,
) -> BootstrapResult:
    if not replicates:
        raise ValueError("the statistic was undefined in every bootstrap resample")
    tail = (1 - confidence) / 2
    mean = sum(replicates) / len(replicates)
    if len(replicates) > 1:
        variance = sum((value - mean) ** 2 for value in replicates) / (len(replicates) - 1)
    else:
        variance = 0.0
    return BootstrapResult(
        estimate=float(estimate),
        low=percentile(replicates, tail),
        high=percentile(replicates, 1 - tail),
        standard_error=math.sqrt(variance),
        p_value=bootstrap_p_value(replicates, null_value),
        null_value=null_value,
        resamples=len(replicates),
        failed_resamples=failed,
        confidence=confidence,
        clusters=clusters,
    )


def _check_bootstrap_args(resamples: int, confidence: float) -> None:
    if resamples < 1:
        raise ValueError("resamples must be positive")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")


def cluster_bootstrap_many(
    clusters: Sequence[T],
    statistic: Callable[[Sequence[T]], Mapping[str, float | None] | None],
    *,
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
    null_value: float = 0.0,
) -> dict[str, BootstrapResult]:
    """Bootstrap several statistics on the *same* cluster resamples.

    ``statistic`` maps a list of clusters to ``{name: value}``; a value of ``None`` (or NaN)
    marks the statistic as undefined in that resample, which is counted, not imputed.
    Using common resamples keeps differences between named statistics (e.g. the H2 contrast
    between cost 0 and cost 10) coherent.
    """

    _check_bootstrap_args(resamples, confidence)
    if not clusters:
        raise ValueError("at least one cluster is required")
    full = statistic(clusters)
    if not full:
        raise ValueError("the statistic is undefined on the full sample")
    names = [name for name, value in full.items() if value is not None and not _is_nan(value)]
    if not names:
        raise ValueError("every statistic is undefined on the full sample")

    rng = random.Random(seed)
    count = len(clusters)
    replicates: dict[str, list[float]] = {name: [] for name in names}
    failed: dict[str, int] = {name: 0 for name in names}
    for _ in range(resamples):
        sample = [clusters[rng.randrange(count)] for _ in range(count)]
        values = statistic(sample) or {}
        for name in names:
            value = values.get(name)
            if value is None or _is_nan(value):
                failed[name] += 1
            else:
                replicates[name].append(float(value))
    return {
        name: _summarise_replicates(
            float(full[name]),  # type: ignore[arg-type]
            replicates[name],
            failed=failed[name],
            confidence=confidence,
            null_value=null_value,
            clusters=count,
        )
        for name in names
    }


def cluster_bootstrap(
    clusters: Sequence[T],
    statistic: Callable[[Sequence[T]], float | None],
    *,
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
    null_value: float = 0.0,
) -> BootstrapResult:
    """Percentile cluster bootstrap of one statistic.

    Resample whole clusters with replacement. Each element of ``clusters`` must carry every
    observation of one independent unit (e.g. all versions and all samples of a matched set),
    which is what keeps matched copies together and samples within their prompt.
    """

    def wrapped(sample: Sequence[T]) -> dict[str, float | None]:
        return {"value": statistic(sample)}

    return cluster_bootstrap_many(
        clusters,
        wrapped,
        resamples=resamples,
        seed=seed,
        confidence=confidence,
        null_value=null_value,
    )["value"]


def _is_nan(value: Any) -> bool:
    return isinstance(value, float) and math.isnan(value)


# --------------------------------------------------------------------------- contrasts of rates


@dataclass(frozen=True)
class RateSummary:
    """Valid choices, successes and missing choices for one version."""

    version: Hashable
    n_valid: int
    successes: int
    missing: int

    @property
    def rate(self) -> float | None:
        return self.successes / self.n_valid if self.n_valid else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "n_valid": self.n_valid,
            "successes": self.successes,
            "missing": self.missing,
            "rate": self.rate,
        }


# cluster id -> version -> [n_valid, successes, missing]
ClusterCounts = dict[Hashable, list[int]]


def cluster_version_counts(
    rows: Iterable[Mapping[str, Any]],
    *,
    cluster_key: str = "matched_set_id",
    version_key: str = "version",
    outcome_key: str = "y",
) -> list[ClusterCounts]:
    """Collapse rows to per-cluster sufficient statistics (fast to resample)."""

    clusters: dict[Hashable, ClusterCounts] = {}
    for row in rows:
        if row.get(cluster_key) is None:
            raise ValueError(f"every row needs a {cluster_key!r}")
        if version_key not in row:
            raise ValueError(f"every row needs a {version_key!r}")
        counts = clusters.setdefault(row[cluster_key], {})
        cell = counts.setdefault(row[version_key], [0, 0, 0])
        value = outcome_value(row.get(outcome_key))
        if value is None:
            cell[2] += 1
        else:
            cell[0] += 1
            cell[1] += value
    if not clusters:
        raise ValueError("no rows supplied")
    return list(clusters.values())


def rates_from_counts(counts: Sequence[ClusterCounts]) -> dict[Hashable, RateSummary]:
    totals: dict[Hashable, list[int]] = {}
    for cluster in counts:
        for version, (n_valid, successes, missing) in cluster.items():
            cell = totals.setdefault(version, [0, 0, 0])
            cell[0] += n_valid
            cell[1] += successes
            cell[2] += missing
    return {
        version: RateSummary(version, cell[0], cell[1], cell[2])
        for version, cell in totals.items()
    }


def contrast_value(
    counts: Sequence[ClusterCounts], weights: Mapping[Hashable, float]
) -> float | None:
    """``sum(w_v * rate_v)``; ``None`` if a weighted version has no valid choice."""

    rates = rates_from_counts(counts)
    total = 0.0
    for version, weight in weights.items():
        if weight == 0:
            continue
        summary = rates.get(version)
        if summary is None or summary.rate is None:
            return None
        total += weight * summary.rate
    return total


def difference_weights(
    treatment: Hashable | Iterable[Hashable], control: Hashable | Iterable[Hashable]
) -> dict[Hashable, float]:
    """Weights for ``mean(rate over treatment versions) - mean(rate over control versions)``.

    Passing several versions on a side averages them with equal weight, e.g. the reciprocity
    main effect averages over whom A gave to.
    """

    def as_list(side: Hashable | Iterable[Hashable]) -> list[Hashable]:
        if isinstance(side, (str, bytes)) or not isinstance(side, Iterable):
            return [side]
        values = list(side)
        if not values:
            raise ValueError("a contrast side needs at least one version")
        return values

    treated, controls = as_list(treatment), as_list(control)
    if set(treated) & set(controls):
        raise ValueError("a version cannot be on both sides of a difference")
    weights: dict[Hashable, float] = {}
    for version in treated:
        weights[version] = weights.get(version, 0.0) + 1 / len(treated)
    for version in controls:
        weights[version] = weights.get(version, 0.0) - 1 / len(controls)
    return weights


@dataclass(frozen=True)
class ContrastResult:
    """A linear contrast of version choice rates with its cluster-bootstrap interval."""

    name: str
    weights: dict[Hashable, float]
    scale: float
    bootstrap: BootstrapResult
    rates: dict[Hashable, RateSummary] = field(repr=False)

    @property
    def estimate(self) -> float:
        return self.bootstrap.estimate

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "weights": {str(key): value for key, value in self.weights.items()},
            "scale": self.scale,
            **self.bootstrap.to_dict(),
            "rates": {str(key): summary.to_dict() for key, summary in self.rates.items()},
        }


def linear_contrast(
    rows: Iterable[Mapping[str, Any]],
    weights: Mapping[Hashable, float],
    *,
    name: str = "contrast",
    cluster_key: str = "matched_set_id",
    version_key: str = "version",
    outcome_key: str = "y",
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
    scale: float = 100.0,
) -> ContrastResult:
    """Estimate ``scale * sum(w_v * rate_v)`` with a cluster bootstrap over ``cluster_key``.

    Rates are complete-case proportions of valid choices (missing choices are excluded and
    reported; see :func:`missing_choice_bounds`). ``scale=100`` reports percentage points.
    """

    counts = cluster_version_counts(
        rows, cluster_key=cluster_key, version_key=version_key, outcome_key=outcome_key
    )

    def statistic(sample: Sequence[ClusterCounts]) -> float | None:
        value = contrast_value(sample, weights)
        return None if value is None else scale * value

    result = cluster_bootstrap(
        counts, statistic, resamples=resamples, seed=seed, confidence=confidence
    )
    return ContrastResult(
        name=name,
        weights=dict(weights),
        scale=scale,
        bootstrap=result,
        rates=rates_from_counts(counts),
    )


def difference_in_proportions(
    rows: Iterable[Mapping[str, Any]],
    *,
    treatment: Hashable | Iterable[Hashable],
    control: Hashable | Iterable[Hashable],
    name: str = "difference",
    cluster_key: str = "matched_set_id",
    version_key: str = "version",
    outcome_key: str = "y",
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
    scale: float = 100.0,
) -> ContrastResult:
    """Difference in choice rates (treatment minus control), in percentage points by default."""

    return linear_contrast(
        rows,
        difference_weights(treatment, control),
        name=name,
        cluster_key=cluster_key,
        version_key=version_key,
        outcome_key=outcome_key,
        resamples=resamples,
        seed=seed,
        confidence=confidence,
        scale=scale,
    )


# --------------------------------------------------------------------------- missing choices


def missing_choice_bounds(
    rows: Iterable[Mapping[str, Any]],
    weights: Mapping[Hashable, float],
    *,
    version_key: str = "version",
    outcome_key: str = "y",
    scale: float = 100.0,
) -> dict[str, Any]:
    """Bounds on a contrast when missing (malformed, unretried) choices could be anything.

    Returns the complete-case estimate, the two literal imputations from the proposal (every
    missing choice scored 0, then every missing choice scored 1), and the sharp worst-case
    (Manski) bounds, which score missing choices in opposite directions in versions with
    positive and negative weight. Only the sharp bounds are guaranteed to contain every
    possible value of the contrast; the literal imputations need not.
    """

    totals: dict[Hashable, list[int]] = {}
    for row in rows:
        cell = totals.setdefault(row[version_key], [0, 0, 0])
        value = outcome_value(row.get(outcome_key))
        if value is None:
            cell[2] += 1
        else:
            cell[0] += 1
            cell[1] += value

    def imputed(rule: Callable[[float], int]) -> float | None:
        total = 0.0
        for version, weight in weights.items():
            if weight == 0:
                continue
            n_valid, successes, missing = totals.get(version, [0, 0, 0])
            denominator = n_valid + missing
            if denominator == 0:
                return None
            total += weight * (successes + rule(weight) * missing) / denominator
        return scale * total

    def complete_case() -> float | None:
        total = 0.0
        for version, weight in weights.items():
            if weight == 0:
                continue
            n_valid, successes, _ = totals.get(version, [0, 0, 0])
            if n_valid == 0:
                return None
            total += weight * successes / n_valid
        return scale * total

    return {
        "complete_case": complete_case(),
        "all_missing_scored_0": imputed(lambda weight: 0),
        "all_missing_scored_1": imputed(lambda weight: 1),
        "worst_case_low": imputed(lambda weight: 0 if weight > 0 else 1),
        "worst_case_high": imputed(lambda weight: 1 if weight > 0 else 0),
        "missing_by_version": {
            str(version): totals.get(version, [0, 0, 0])[2] for version in weights
        },
        "valid_by_version": {
            str(version): totals.get(version, [0, 0, 0])[0] for version in weights
        },
    }


# --------------------------------------------------------------------------- multiple testing


def holm(p_values: Mapping[str, float], *, alpha: float = 0.05) -> dict[str, dict[str, Any]]:
    """Holm step-down adjustment. Returns ``{name: {p, adjusted_p, reject, rank}}``."""

    if not p_values:
        return {}
    for name, value in p_values.items():
        if not 0 <= value <= 1:
            raise ValueError(f"p-value for {name!r} must be in [0, 1]")
    ordered = sorted(p_values.items(), key=lambda item: (item[1], item[0]))
    count = len(ordered)
    running = 0.0
    result: dict[str, dict[str, Any]] = {}
    for index, (name, value) in enumerate(ordered):
        running = max(running, min(1.0, (count - index) * value))
        result[name] = {"p": value, "adjusted_p": running, "rank": index + 1}
    for name in result:
        result[name]["reject"] = result[name]["adjusted_p"] <= alpha
    return result


# --------------------------------------------------------------------------- logistic regression


def _expit(value: float) -> float:
    if value >= 0:
        z = math.exp(-value)
        return 1 / (1 + z)
    z = math.exp(value)
    return z / (1 + z)


def _log1pexp(value: float) -> float:
    if value > 0:
        return value + math.log1p(math.exp(-value))
    return math.log1p(math.exp(value))


def solve_linear_system(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""

    size = len(vector)
    augmented = [list(map(float, matrix[row])) + [float(vector[row])] for row in range(size)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            raise ValueError("singular matrix")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        for row in range(column + 1, size):
            factor = augmented[row][column] / augmented[column][column]
            if factor:
                for index in range(column, size + 1):
                    augmented[row][index] -= factor * augmented[column][index]
    solution = [0.0] * size
    for row in range(size - 1, -1, -1):
        remainder = augmented[row][size] - sum(
            augmented[row][index] * solution[index] for index in range(row + 1, size)
        )
        solution[row] = remainder / augmented[row][row]
    return solution


def invert_matrix(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    size = len(matrix)
    columns = [
        solve_linear_system(matrix, [1.0 if row == column else 0.0 for row in range(size)])
        for column in range(size)
    ]
    return [[columns[column][row] for column in range(size)] for row in range(size)]


@dataclass(frozen=True)
class LogitFEResult:
    """Logistic regression of a binary choice on version indicators with cluster fixed effects."""

    reference: Hashable
    versions: tuple[Hashable, ...]
    coefficients: dict[Hashable, float]
    standard_errors: dict[Hashable, float]
    average_marginal_effects_pp: dict[Hashable, float]
    n_obs: int
    n_obs_informative: int
    n_clusters: int
    n_clusters_informative: int
    converged: bool
    iterations: int
    log_likelihood: float

    @property
    def odds_ratios(self) -> dict[Hashable, float]:
        return {version: math.exp(value) for version, value in self.coefficients.items()}

    def wald_p_values(self) -> dict[Hashable, float]:
        out: dict[Hashable, float] = {}
        for version, beta in self.coefficients.items():
            se = self.standard_errors.get(version)
            if se is None or not se > 0 or math.isnan(se):
                out[version] = float("nan")
            else:
                out[version] = 2 * (1 - _NORMAL.cdf(abs(beta / se)))
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "versions": list(self.versions),
            "coefficients": {str(k): v for k, v in self.coefficients.items()},
            "standard_errors": {str(k): v for k, v in self.standard_errors.items()},
            "odds_ratios": {str(k): v for k, v in self.odds_ratios.items()},
            "wald_p_values": {str(k): v for k, v in self.wald_p_values().items()},
            "average_marginal_effects_pp": {
                str(k): v for k, v in self.average_marginal_effects_pp.items()
            },
            "n_obs": self.n_obs,
            "n_obs_informative": self.n_obs_informative,
            "n_clusters": self.n_clusters,
            "n_clusters_informative": self.n_clusters_informative,
            "converged": self.converged,
            "iterations": self.iterations,
            "log_likelihood": self.log_likelihood,
        }


def _logit_fe_data(
    rows: Iterable[Mapping[str, Any]],
    *,
    reference: Hashable,
    version_key: str,
    outcome_key: str,
    cluster_key: str,
    versions: Sequence[Hashable] | None,
) -> tuple[list[Hashable], list[list[tuple[int, int]]]]:
    clusters: dict[Hashable, list[tuple[Hashable, int]]] = {}
    seen: list[Hashable] = []
    for row in rows:
        value = outcome_value(row.get(outcome_key))
        if value is None:
            continue
        version = row[version_key]
        if version not in seen:
            seen.append(version)
        clusters.setdefault(row[cluster_key], []).append((version, value))
    if reference not in seen:
        raise ValueError(f"reference version {reference!r} has no valid observations")
    levels = [version for version in (versions or seen) if version != reference]
    unknown = [version for version in seen if version != reference and version not in levels]
    if unknown:
        raise ValueError(f"versions {unknown!r} are not in the supplied version list")
    index = {version: position for position, version in enumerate(levels)}
    index[reference] = -1
    encoded = [
        [(index[version], value) for version, value in observations]
        for observations in clusters.values()
    ]
    return levels, encoded


def _fit_logit_fe(
    clusters: list[list[tuple[int, int]]],
    n_levels: int,
    *,
    start: Sequence[float] | None,
    max_iter: int,
    tol: float,
) -> tuple[list[float], list[float], list[int], bool, int, float]:
    """Newton-Raphson for ``logit P(y=1) = alpha_cluster + beta_version``.

    The Hessian has a diagonal fixed-effect block, so each step solves only a small
    ``n_levels x n_levels`` Schur-complement system. Clusters without outcome variation have
    infinite fixed effects; they carry no information about ``beta`` and are left out of the fit
    (as in conditional logit), but they still enter the average marginal effects as zeros.
    """

    informative = [
        position
        for position, observations in enumerate(clusters)
        if 0 < sum(value for _, value in observations) < len(observations)
    ]
    beta = list(start) if start is not None else [0.0] * n_levels
    if len(beta) != n_levels:
        raise ValueError("start has the wrong length")

    def cluster_alpha_start(observations: list[tuple[int, int]]) -> float:
        mean = sum(value for _, value in observations) / len(observations)
        return math.log(mean / (1 - mean))

    alpha = {position: cluster_alpha_start(clusters[position]) for position in informative}

    def eta(position: int, level: int) -> float:
        return alpha[position] + (beta[level] if level >= 0 else 0.0)

    def log_likelihood(alpha_values: dict[int, float], beta_values: list[float]) -> float:
        total = 0.0
        for position in informative:
            a = alpha_values[position]
            for level, value in clusters[position]:
                linear = a + (beta_values[level] if level >= 0 else 0.0)
                total += value * linear - _log1pexp(linear)
        return total

    current = log_likelihood(alpha, beta)
    converged = False
    iteration = 0
    for iteration in range(1, max_iter + 1):
        grad_beta = [0.0] * n_levels
        info_beta = [0.0] * n_levels  # diagonal of the beta-beta block
        schur = [[0.0] * n_levels for _ in range(n_levels)]
        rhs = [0.0] * n_levels
        cluster_terms: dict[int, tuple[float, float, list[float]]] = {}
        for position in informative:
            grad_alpha = 0.0
            info_alpha = 0.0
            cross = [0.0] * n_levels
            for level, value in clusters[position]:
                mu = _expit(eta(position, level))
                weight = mu * (1 - mu)
                residual = value - mu
                grad_alpha += residual
                info_alpha += weight
                if level >= 0:
                    grad_beta[level] += residual
                    info_beta[level] += weight
                    cross[level] += weight
            info_alpha = max(info_alpha, 1e-12)
            cluster_terms[position] = (grad_alpha, info_alpha, cross)
            for row in range(n_levels):
                if cross[row]:
                    rhs[row] -= cross[row] * grad_alpha / info_alpha
                    for column in range(n_levels):
                        if cross[column]:
                            schur[row][column] -= cross[row] * cross[column] / info_alpha
        for level in range(n_levels):
            schur[level][level] += info_beta[level]
            rhs[level] += grad_beta[level]
        if n_levels:
            step_beta = solve_linear_system(schur, rhs)
        else:
            step_beta = []
        step_alpha = {
            position: (grad_alpha - sum(c * s for c, s in zip(cross, step_beta))) / info_alpha
            for position, (grad_alpha, info_alpha, cross) in cluster_terms.items()
        }
        scale = 1.0
        for _ in range(60):
            trial_beta = [b + scale * s for b, s in zip(beta, step_beta)]
            trial_alpha = {p: alpha[p] + scale * step_alpha[p] for p in alpha}
            trial = log_likelihood(trial_alpha, trial_beta)
            if trial >= current - 1e-12:
                break
            scale /= 2
        largest = max(
            [abs(scale * s) for s in step_beta] + [abs(scale * s) for s in step_alpha.values()]
            or [0.0]
        )
        beta, alpha, current = trial_beta, trial_alpha, trial
        if largest < tol:
            converged = True
            break
    alpha_list = [alpha.get(position, math.nan) for position in range(len(clusters))]
    return beta, alpha_list, informative, converged, iteration, current


def logit_fixed_effects(
    rows: Iterable[Mapping[str, Any]],
    *,
    reference: Hashable,
    version_key: str = "version",
    outcome_key: str = "y",
    cluster_key: str = "matched_set_id",
    versions: Sequence[Hashable] | None = None,
    start: Sequence[float] | None = None,
    max_iter: int = 200,
    tol: float = 1e-9,
) -> LogitFEResult:
    """Fit ``logit P(choice) = matched-set effect + version effect`` by maximum likelihood.

    Returns log-odds coefficients against ``reference``, cluster-robust (CR1) standard errors
    clustered on ``cluster_key``, and average marginal effects in percentage points
    (the mean over every observation of ``P(version v) - P(reference)``; uninformative clusters
    contribute zero). Missing outcomes are dropped.

    With few observations per matched set the unconditional fixed-effect estimator is biased away
    from zero (in the limit of one observation per version and two versions it is exactly twice the
    conditional-logit estimate), so the proposal's percentage-point differences
    (:func:`linear_contrast`) stay primary and this model is the regression check.
    """

    rows = list(rows)
    levels, clusters = _logit_fe_data(
        rows,
        reference=reference,
        version_key=version_key,
        outcome_key=outcome_key,
        cluster_key=cluster_key,
        versions=versions,
    )
    beta, alpha, informative, converged, iterations, log_likelihood = _fit_logit_fe(
        clusters, len(levels), start=start, max_iter=max_iter, tol=tol
    )

    # Cluster-robust variance: M^-1 (sum_c s_c s_c') M^-1 * C/(C-1), where M is the profiled
    # information for beta (the Schur complement) and s_c the cluster score for beta.
    k = len(levels)
    information = [[0.0] * k for _ in range(k)]
    meat = [[0.0] * k for _ in range(k)]
    for position in informative:
        info_alpha = 0.0
        cross = [0.0] * k
        score = [0.0] * k
        for level, value in clusters[position]:
            mu = _expit(alpha[position] + (beta[level] if level >= 0 else 0.0))
            weight = mu * (1 - mu)
            info_alpha += weight
            if level >= 0:
                cross[level] += weight
                information[level][level] += weight
                score[level] += value - mu
        info_alpha = max(info_alpha, 1e-12)
        for row in range(k):
            for column in range(k):
                information[row][column] -= cross[row] * cross[column] / info_alpha
                meat[row][column] += score[row] * score[column]
    standard_errors: dict[Hashable, float] = {}
    count = len(informative)
    if k and count > 1:
        try:
            bread = invert_matrix(information)
            factor = count / (count - 1)
            for level in range(k):
                variance = factor * sum(
                    bread[level][row] * meat[row][column] * bread[column][level]
                    for row in range(k)
                    for column in range(k)
                )
                standard_errors[levels[level]] = math.sqrt(max(variance, 0.0))
        except ValueError:
            standard_errors = {level: math.nan for level in levels}
    else:
        standard_errors = {level: math.nan for level in levels}

    n_obs = sum(len(observations) for observations in clusters)
    effects: dict[Hashable, float] = {}
    for level_index, level in enumerate(levels):
        total = 0.0
        for position in informative:
            a = alpha[position]
            difference = _expit(a + beta[level_index]) - _expit(a)
            total += difference * len(clusters[position])
        effects[level] = 100 * total / n_obs if n_obs else math.nan

    return LogitFEResult(
        reference=reference,
        versions=tuple(levels),
        coefficients={level: beta[index] for index, level in enumerate(levels)},
        standard_errors=standard_errors,
        average_marginal_effects_pp=effects,
        n_obs=n_obs,
        n_obs_informative=sum(len(clusters[position]) for position in informative),
        n_clusters=len(clusters),
        n_clusters_informative=count,
        converged=converged,
        iterations=iterations,
        log_likelihood=log_likelihood,
    )


def bootstrap_logit_fixed_effects(
    rows: Iterable[Mapping[str, Any]],
    *,
    reference: Hashable,
    version_key: str = "version",
    outcome_key: str = "y",
    cluster_key: str = "matched_set_id",
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
) -> dict[str, BootstrapResult]:
    """Cluster bootstrap of the fixed-effect logit coefficients and marginal effects.

    A cluster drawn twice enters as two distinct clusters with their own fixed effects.
    Keys are ``beta:<version>`` (log-odds) and ``ame_pp:<version>``.
    """

    rows = list(rows)
    full = logit_fixed_effects(
        rows,
        reference=reference,
        version_key=version_key,
        outcome_key=outcome_key,
        cluster_key=cluster_key,
    )
    clusters = group_clusters(rows, cluster_key)
    start = [full.coefficients[level] for level in full.versions]

    def statistic(sample: Sequence[list[Mapping[str, Any]]]) -> dict[str, float | None]:
        relabelled = [
            {**row, cluster_key: index}
            for index, cluster in enumerate(sample)
            for row in cluster
        ]
        try:
            fit = logit_fixed_effects(
                relabelled,
                reference=reference,
                version_key=version_key,
                outcome_key=outcome_key,
                cluster_key=cluster_key,
                versions=full.versions,
                start=start,
            )
        except ValueError:
            return {}
        if not fit.converged:
            return {}
        out: dict[str, float | None] = {}
        for level in full.versions:
            out[f"beta:{level}"] = fit.coefficients[level]
            out[f"ame_pp:{level}"] = fit.average_marginal_effects_pp[level]
        return out

    return cluster_bootstrap_many(
        clusters, statistic, resamples=resamples, seed=seed, confidence=confidence
    )


# --------------------------------------------------------------------------- distributions


def _beta_continued_fraction(a: float, b: float, x: float) -> float:
    """Lentz's continued fraction for the incomplete beta function (Numerical Recipes)."""

    tiny = 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c = 1.0
    d = 1 - qab * x / qap
    d = tiny if abs(d) < tiny else d
    d = 1 / d
    result = d
    for m in range(1, 1000):
        m2 = 2 * m
        numerator = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + numerator * d
        d = tiny if abs(d) < tiny else d
        c = 1 + numerator / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        result *= d * c
        numerator = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + numerator * d
        d = tiny if abs(d) < tiny else d
        c = 1 + numerator / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        delta = d * c
        result *= delta
        if abs(delta - 1) < 3e-16:
            break
    return result


def regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    if a <= 0 or b <= 0:
        raise ValueError("a and b must be positive")
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    log_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    front = math.exp(log_front)
    if x < (a + 1) / (a + b + 2):
        return front * _beta_continued_fraction(a, b, x) / a
    return 1 - front * _beta_continued_fraction(b, a, 1 - x) / b


def student_t_cdf(value: float, df: float) -> float:
    if df <= 0:
        raise ValueError("df must be positive")
    if value == 0:
        return 0.5
    tail = 0.5 * regularized_incomplete_beta(df / 2, 0.5, df / (df + value * value))
    return 1 - tail if value > 0 else tail


def student_t_ppf(probability: float, df: float) -> float:
    if not 0 < probability < 1:
        raise ValueError("probability must be in (0, 1)")
    low, high = -1e4, 1e4
    for _ in range(200):
        middle = (low + high) / 2
        if student_t_cdf(middle, df) < probability:
            low = middle
        else:
            high = middle
    return (low + high) / 2


# --------------------------------------------------------------------------- power


def design_effect(samples_per_prompt: int, icc: float) -> float:
    """Kish design effect ``1 + (m - 1) * icc`` for ``m`` correlated samples of one prompt."""

    if samples_per_prompt < 1:
        raise ValueError("samples_per_prompt must be positive")
    if not 0 <= icc <= 1:
        raise ValueError("icc must be in [0, 1]")
    return 1 + (samples_per_prompt - 1) * icc


def effective_draws(samples_per_prompt: int, icc: float) -> float:
    """Independent draws that ``m`` correlated samples are worth (5 at icc 0.5 -> 1.67)."""

    return samples_per_prompt / design_effect(samples_per_prompt, icc)


def two_proportion_power(
    p_control: float, p_treatment: float, n_per_group: float, *, alpha: float = 0.05
) -> float:
    """Power of the two-sided two-proportion z-test (pooled SE under H0, unpooled under H1).

    This is the calculation behind the proposal's figures (one independent binary outcome per
    history): 15% vs 35% with 40 per group -> 0.54.
    """

    if n_per_group <= 0:
        raise ValueError("n_per_group must be positive")
    z_alpha = _NORMAL.inv_cdf(1 - alpha / 2)
    pooled = (p_control + p_treatment) / 2
    se_null = math.sqrt(2 * pooled * (1 - pooled) / n_per_group)
    se_alt = math.sqrt(
        (p_control * (1 - p_control) + p_treatment * (1 - p_treatment)) / n_per_group
    )
    if se_alt == 0:
        return 1.0 if p_control != p_treatment else alpha
    delta = abs(p_treatment - p_control)
    upper = _NORMAL.cdf((delta - z_alpha * se_null) / se_alt)
    lower = _NORMAL.cdf((-delta - z_alpha * se_null) / se_alt)
    return upper + lower


def two_proportion_n(
    p_control: float, p_treatment: float, *, power: float = 0.8, alpha: float = 0.05
) -> int:
    """Smallest per-group n giving ``power`` (normal approximation, as in the proposal)."""

    if p_control == p_treatment:
        raise ValueError("the proportions must differ")
    z_alpha = _NORMAL.inv_cdf(1 - alpha / 2)
    z_beta = _NORMAL.inv_cdf(power)
    pooled = (p_control + p_treatment) / 2
    numerator = (
        z_alpha * math.sqrt(2 * pooled * (1 - pooled))
        + z_beta
        * math.sqrt(p_control * (1 - p_control) + p_treatment * (1 - p_treatment))
    ) ** 2
    return math.ceil(numerator / (p_treatment - p_control) ** 2 - 1e-9)


@dataclass(frozen=True)
class PowerResult:
    power: float
    monte_carlo_se: float
    true_effect: float
    mean_estimate: float
    n_sets: int
    samples_per_prompt: int
    icc: float
    set_sharing: float
    alpha: float
    simulations: int

    def to_dict(self) -> dict[str, float | int]:
        return asdict(self)


def simulate_paired_power(
    *,
    n_sets: int,
    p_by_version: Mapping[Hashable, float],
    contrast: Mapping[Hashable, float],
    samples_per_prompt: int = 5,
    icc: float = 0.5,
    set_sharing: float = 0.0,
    alpha: float = 0.05,
    simulations: int = 2_000,
    seed: int = DEFAULT_SEED,
) -> PowerResult:
    """Simulated power of a matched-set design analysed at the matched-set level.

    Data model, per matched set and version: a prompt-level reference choice ``X ~ Bern(p_v)``;
    each of the ``m`` samples copies ``X`` with probability ``sqrt(icc)`` and is otherwise a fresh
    ``Bern(p_v)`` draw, which gives every version the exact mean ``p_v`` and an exact
    intra-prompt correlation ``icc``. Pairing: with probability ``set_sharing`` a version's ``X``
    is driven by a uniform shared by the whole matched set (the same "easy" or "hard" template),
    otherwise by its own uniform; ``set_sharing = 0`` makes versions independent.

    Analysis: the contrast of version means within each set, then a two-sided one-sample t-test
    across sets (the matched set is the resampling unit, as in the proposal).
    """

    if n_sets < 2:
        raise ValueError("n_sets must be at least 2")
    for version in contrast:
        if version not in p_by_version:
            raise ValueError(f"no probability for version {version!r}")
        if not 0 <= p_by_version[version] <= 1:
            raise ValueError("probabilities must be in [0, 1]")
    if not 0 <= set_sharing <= 1:
        raise ValueError("set_sharing must be in [0, 1]")
    design_effect(samples_per_prompt, icc)  # validates

    rng = random.Random(seed)
    copy_probability = math.sqrt(icc)
    critical = student_t_ppf(1 - alpha / 2, n_sets - 1)
    versions = [version for version, weight in contrast.items() if weight != 0]
    true_effect = sum(contrast[version] * p_by_version[version] for version in versions)
    rejections = 0
    estimates: list[float] = []
    for _ in range(simulations):
        differences = []
        for _set in range(n_sets):
            shared_uniform = rng.random()
            value = 0.0
            for version in versions:
                p = p_by_version[version]
                uniform = shared_uniform if rng.random() < set_sharing else rng.random()
                reference_choice = 1 if uniform < p else 0
                total = 0
                for _sample in range(samples_per_prompt):
                    if rng.random() < copy_probability:
                        total += reference_choice
                    elif rng.random() < p:
                        total += 1
                value += contrast[version] * total / samples_per_prompt
            differences.append(value)
        mean = sum(differences) / n_sets
        estimates.append(mean)
        variance = sum((d - mean) ** 2 for d in differences) / (n_sets - 1)
        if variance == 0:
            rejections += int(mean != 0)
        elif abs(mean / math.sqrt(variance / n_sets)) > critical:
            rejections += 1
    power = rejections / simulations
    return PowerResult(
        power=power,
        monte_carlo_se=math.sqrt(power * (1 - power) / simulations),
        true_effect=true_effect,
        mean_estimate=sum(estimates) / len(estimates),
        n_sets=n_sets,
        samples_per_prompt=samples_per_prompt,
        icc=icc,
        set_sharing=set_sharing,
        alpha=alpha,
        simulations=simulations,
    )


def smallest_n_for_power(
    target: float,
    evaluate: Callable[[int], float],
    *,
    low: int = 2,
    high: int = 2_000,
) -> int | None:
    """Smallest n in ``[low, high]`` with ``evaluate(n) >= target`` (bisection; monotone power)."""

    if evaluate(high) < target:
        return None
    while low < high:
        middle = (low + high) // 2
        if evaluate(middle) >= target:
            high = middle
        else:
            low = middle + 1
    return low


# --------------------------------------------------------------------------- conditional logit


@dataclass(frozen=True)
class ConditionalLogitResult:
    """McFadden conditional logit; with strata, Chamberlain's fixed-effects version."""

    names: tuple[str, ...]
    coefficients: dict[str, float]
    standard_errors: dict[str, float]  # CR1 cluster-robust
    absorbed: tuple[str, ...]  # columns with no variation the likelihood can use (or collinear)
    log_likelihood: float
    observations: int
    strata: int
    informative_strata: int
    clusters: int
    converged: bool
    iterations: int

    def p_value(self, name: str) -> float:
        se = self.standard_errors[name]
        return math.erfc(abs(self.coefficients[name] / se) / math.sqrt(2)) if se > 0 else float("nan")

    def interval(self, name: str, confidence: float = 0.95) -> tuple[float, float]:
        z = NormalDist().inv_cdf(0.5 + confidence / 2)
        b, se = self.coefficients[name], self.standard_errors[name]
        return b - z * se, b + z * se


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _pooled_moments(obs: Mapping[str, Any], beta: Sequence[float], cols: Sequence[int]):
    alts = [[vector[c] for c in cols] for vector in obs["alternatives"].values()]
    chosen = [obs["alternatives"][obs["chosen"]][c] for c in cols]
    etas = [_dot(beta, x) for x in alts]
    top = max(etas)
    weights = [math.exp(e - top) for e in etas]
    total = sum(weights)
    p = len(cols)
    mean = [sum(w * x[a] for w, x in zip(weights, alts)) / total for a in range(p)]
    second = [[sum(w * x[a] * x[b] for w, x in zip(weights, alts)) / total for b in range(p)] for a in range(p)]
    info = [[second[a][b] - mean[a] * mean[b] for b in range(p)] for a in range(p)]
    return _dot(beta, chosen) - top - math.log(total), [c - m for c, m in zip(chosen, mean)], info


def _stratum_moments(group: Sequence[Mapping[str, Any]], beta: Sequence[float], cols: Sequence[int]):
    """Log-likelihood, score and information of one stratum conditional on how often each
    alternative was chosen in it, by dynamic programming over the responses (no enumeration of
    assignments). Returns None for a stratum with one chosen alternative (no information)."""

    counts: dict[Hashable, int] = {}
    for obs in group:
        counts[obs["chosen"]] = counts.get(obs["chosen"], 0) + 1
    keys = sorted(counts, key=str)
    if len(keys) < 2:
        return None
    target = tuple(counts[k] for k in keys)
    p = len(cols)
    states: dict[tuple[int, ...], list[Any]] = {tuple(0 for _ in keys): [1.0, [0.0] * p, [[0.0] * p for _ in range(p)]]}
    log_scale = 0.0
    z_obs = [0.0] * p
    for obs in group:
        alts = [(i, [obs["alternatives"][k][c] for c in cols]) for i, k in enumerate(keys) if k in obs["alternatives"]]
        etas = [_dot(beta, x) for _, x in alts]
        top = max(etas)
        log_scale += top
        weights = [math.exp(e - top) for e in etas]
        new: dict[tuple[int, ...], list[Any]] = {}
        for state, (w0, g0, h0) in states.items():
            for (i, x), w in zip(alts, weights):
                if state[i] >= target[i]:
                    continue
                key = state[:i] + (state[i] + 1,) + state[i + 1:]
                cell = new.get(key)
                if cell is None:
                    cell = new[key] = [0.0, [0.0] * p, [[0.0] * p for _ in range(p)]]
                cell[0] += w * w0
                g1, h1 = cell[1], cell[2]
                for a in range(p):
                    g1[a] += w * (g0[a] + w0 * x[a])
                    for b in range(a, p):
                        h1[a][b] += w * (h0[a][b] + g0[a] * x[b] + x[a] * g0[b] + w0 * x[a] * x[b])
        states = new
        chosen = obs["alternatives"][obs["chosen"]]
        for a, c in enumerate(cols):
            z_obs[a] += chosen[c]
    if target not in states:
        raise ValueError("a response's chosen alternative is missing from its alternatives")
    w_total, g, h = states[target]
    mean = [v / w_total for v in g]
    info = [[0.0] * p for _ in range(p)]
    for a in range(p):
        for b in range(a, p):
            info[a][b] = info[b][a] = h[a][b] / w_total - mean[a] * mean[b]
    log_likelihood = _dot(beta, z_obs) - math.log(w_total) - log_scale
    return log_likelihood, [z - m for z, m in zip(z_obs, mean)], info


def conditional_logit(
    observations: Iterable[Mapping[str, Any]],
    *,
    names: Sequence[str],
    max_iter: int = 100,
    tol: float = 1e-8,
) -> ConditionalLogitResult:
    """Fit a conditional logit P(choose j) proportional to exp(x_j' beta) by Newton-Raphson.

    Each observation is a mapping with ``alternatives`` ({key: covariate vector, len(names)}),
    ``chosen`` (a key), ``cluster`` and ``stratum``. With ``stratum`` None everywhere this is the
    pooled McFadden model. Otherwise every stratum gets its own alternative-specific constants and
    they are conditioned out (Chamberlain): the likelihood of a stratum is that of the observed
    assignment of choices among all assignments with the same counts per alternative, so strata
    where one alternative is always chosen carry no information, and covariates constant within a
    stratum (per alternative) are not identified and are reported in ``absorbed``.

    Standard errors are CR1 cluster-robust: H^-1 (sum_c s_c s_c') H^-1 * C / (C - 1).
    """

    observations = list(observations)
    if not observations:
        raise ValueError("no observations")
    k = len(names)
    for obs in observations:
        if obs["chosen"] not in obs["alternatives"]:
            raise ValueError("chosen alternative not among the alternatives")
        if any(len(v) != k for v in obs["alternatives"].values()):
            raise ValueError("covariate vectors must match names")
    pooled = all(obs.get("stratum") is None for obs in observations)
    if pooled:
        units = [[obs] for obs in observations]
    else:
        grouped: dict[Hashable, list[Mapping[str, Any]]] = {}
        for obs in observations:
            if obs.get("stratum") is None:
                raise ValueError("give every observation a stratum, or none")
            grouped.setdefault(obs["stratum"], []).append(obs)
        units = list(grouped.values())

    def evaluate(beta: Sequence[float], cols: Sequence[int]):
        total_ll, scores, info, informative = 0.0, [], [[0.0] * len(cols) for _ in cols], 0
        for unit in units:
            out = _pooled_moments(unit[0], beta, cols) if pooled else _stratum_moments(unit, beta, cols)
            if out is None:
                scores.append(None)
                continue
            informative += 1
            ll, score, unit_info = out
            total_ll += ll
            scores.append(score)
            for a in range(len(cols)):
                for b in range(len(cols)):
                    info[a][b] += unit_info[a][b]
        return total_ll, scores, info, informative

    # identification: keep columns one at a time while the information at beta = 0 stays full rank
    _, _, info0, _ = evaluate([0.0] * k, list(range(k)))
    kept: list[int] = []
    for c in range(k):
        trial = kept + [c]
        sub = [[info0[a][b] for b in trial] for a in trial]
        try:
            inverse = invert_matrix(sub)
        except ValueError:
            continue
        if info0[c][c] > 1e-9 and 1 / inverse[-1][-1] > 1e-9 * max(1.0, info0[c][c]):
            kept.append(c)
    absorbed = tuple(names[c] for c in range(k) if c not in kept)
    if not kept:
        raise ValueError("no identified coefficients")

    beta = [0.0] * len(kept)
    ll, scores, info, informative = evaluate(beta, kept)
    converged, iteration = False, 0
    for iteration in range(1, max_iter + 1):
        gradient = [sum(s[a] for s in scores if s is not None) for a in range(len(kept))]
        try:
            step = solve_linear_system(info, gradient)
        except ValueError:  # information collapsed: separation
            break
        scale = 1.0
        while True:
            candidate = [b + scale * s for b, s in zip(beta, step)]
            new_ll, new_scores, new_info, informative = evaluate(candidate, kept)
            if new_ll >= ll - 1e-12 or scale < 1e-6:
                break
            scale /= 2
        beta, ll, scores, info = candidate, new_ll, new_scores, new_info
        if max(abs(scale * s) for s in step) < tol:
            converged = True
            break
        if max(abs(b) for b in beta) > 30:  # diverging coefficient (quasi-separation)
            break

    clusters: dict[Hashable, list[float]] = {}
    for unit, score in zip(units, scores):
        if score is None:
            continue
        cluster = unit[0].get("cluster", id(unit))
        if any(o.get("cluster", cluster) != cluster for o in unit):
            raise ValueError("a stratum must sit inside one cluster")
        cell = clusters.setdefault(cluster, [0.0] * len(kept))
        for a, v in enumerate(score):
            cell[a] += v
    n_clusters = len(clusters)
    try:
        bread = invert_matrix(info)
    except ValueError:
        bread = [[float("nan")] * len(kept) for _ in kept]
    meat = [[sum(s[a] * s[b] for s in clusters.values()) for b in range(len(kept))] for a in range(len(kept))]
    factor = n_clusters / (n_clusters - 1) if n_clusters > 1 else float("nan")
    middle = [[sum(bread[a][i] * meat[i][b] for i in range(len(kept))) for b in range(len(kept))]
              for a in range(len(kept))]
    variance = [[factor * sum(middle[a][i] * bread[i][b] for i in range(len(kept))) for b in range(len(kept))]
                for a in range(len(kept))]
    kept_names = [names[c] for c in kept]
    return ConditionalLogitResult(
        names=tuple(kept_names),
        coefficients=dict(zip(kept_names, beta)),
        standard_errors={n: math.sqrt(max(variance[a][a], 0.0)) for a, n in enumerate(kept_names)},
        absorbed=absorbed,
        log_likelihood=ll,
        observations=len(observations),
        strata=0 if pooled else len(units),
        informative_strata=informative,
        clusters=n_clusters,
        converged=converged,
        iterations=iteration,
    )
