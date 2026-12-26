"""Report-only diagnostics for the registered Study 1 price-10 pairs."""
from __future__ import annotations

import math
from collections import defaultdict

from . import study1 as s


def _cells(responses):
    cells = {}
    for r in responses:
        if (r.task != s.CHOICE or r.cost != 10 or r.reworded or r.payment is not None
                or r.version not in (s.BCBC, s.DEDE)):
            continue
        key = r.model, r.matched_set_id, r.version
        if key in cells or r.sample_index != 0 or r.stage != "confirmatory":
            raise ValueError(f"Expected one confirmatory response per cell: {key}")
        if r.valid and r.label not in s.CLOGIT_ALTERNATIVES:
            raise ValueError(f"Unknown price-10 option: {key}")
        cells[key] = r
    return cells


def logit_rows(responses):
    """Fit both tagged specifications on the same complete, original-wording pairs."""
    cells = _cells(responses)
    pairs = defaultdict(list)
    for (model, sid, version), a in cells.items():
        b = cells.get((model, sid, s.DEDE))
        if version == s.BCBC and a.valid and b and b.valid:
            pairs[model].append((a, b))

    rows = []
    for model in sorted({r.model for r in responses}):
        matched = pairs[model]
        data = [r for pair in matched for r in pair]
        labels = {r.label for r in data}
        changes = [(a.label == s.PARTNER) - (b.label == s.PARTNER) for a, b in matched]
        for spec in s.CLOGIT_SPECS:
            fe = spec == "set_fe"
            n = sum(map(abs, changes)) if fe else len(matched)
            base = dict(model=model, spec=spec, cost=10, sets=len(matched), responses=len(data),
                        informative_sets=n, status="not_estimable", term=None, coef=None, se=None,
                        ci95_low=None, ci95_high=None, odds_ratio=None, p_value=None, converged=None)
            if not matched:
                reason = "No complete price-10 pairs."
            elif fe and not n:
                reason = "No within-set change in focal choice."
            elif fe and (1 not in changes or -1 not in changes):
                reason = "All focal switches are in one direction (separation)."
            elif not fe and len(labels) < len(s.CLOGIT_ALTERNATIVES):
                reason = "At least one option was never chosen. No finite pooled maximum."
            elif any(a.position != b.position or set(a.position) != set(s.CLOGIT_ALTERNATIVES)
                     or sorted(a.position.values()) != [1, 2, 3] for a, b in matched):
                reason = "Missing or inconsistent within-set positions."
            else:
                fit = s.conditional_logit_rows(data, specs=(spec,))
                terms = [r for r in fit if r.get("coef") is not None]
                if not terms:
                    reason = fit[0]["note"] if fit else "No identified coefficients."
                elif not all(r["converged"] for r in terms):
                    base["converged"] = False
                    reason = "Fit did not converge. Possible separation."
                elif any(not math.isfinite(r["se"]) or r["se"] <= 0
                         or not math.isfinite(r["coef"]) for r in terms):
                    reason = "Invalid coefficient or clustered standard error."
                else:
                    for r in fit:
                        status = "estimated" if r["coef"] is not None else "not_estimable"
                        rows.append({**r, "status": status, "informative_sets": n})
                    continue
            rows.append({**base, "note": reason})
    return rows


def lenient_rows(responses, relaxed):
    """Compare final parses on identical attempts. Only malformed answers enter the bounds."""
    primary, lenient = _cells(responses), _cells(relaxed)
    if primary.keys() != lenient.keys() or any(
        (r.trial_id, r.ran) != (lenient[k].trial_id, lenient[k].ran) for k, r in primary.items()
    ):
        raise ValueError("Primary and lenient parses must describe the same price-10 attempts")
    rows = []
    for model in sorted({r.model for r in responses}):
        changed = sum((r.label if r.valid else None) != (lenient[k].label if lenient[k].valid else None)
                      for k, r in primary.items() if r.model == model and r.ran)
        row = dict(model=model, estimand="mut_k10", changed_answers=changed)
        for name, cells in (("primary", primary), ("lenient", lenient)):
            for side, field in ((None, "pp"), ("lower", "low_pp"), ("upper", "high_pp")):
                values, _ = s.set_values(list(cells.values()), s.mutual(10), model, impute=side)
                row[f"{name}_{field}"] = 100 * sum(values.values()) / len(values) if values else None
                if side is None:
                    row[f"{name}_n"] = len(values)
        rows.append(row)
    return rows
