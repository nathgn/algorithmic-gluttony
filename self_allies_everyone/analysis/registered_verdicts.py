"""Apply the Study 1 registration's file-completion rule to final reports only."""
from __future__ import annotations

from dataclasses import replace

from . import study1 as s1


PAIRS = "k10_pairs_k4"
CORES = ("core_a_k4", "core_b_k4")
SIZES = {PAIRS: 160, CORES[0]: 1040, CORES[1]: 1040, "exploratory_k4": 480, "reworded": 80}


def registered_verdicts(responses, *, frozen_gate, trials_by_file):
    """Return four registered outcome rows and model-by-file coverage, without writing files.

    Supply final deduplicated study1.Response objects, the tagged registered_lite summary
    and complete design records keyed by SIZES (all three mandatory files, plus any
    scheduled optional files). Include the planned files even if a model never started.
    Estimates on untested rows describe available pairs only.
    """
    primary, replication = frozen_gate["primary_model"], frozen_gate["replication_model"]
    models = (primary, replication)
    if (frozen_gate.get("status") != "pass" or not frozen_gate.get("project_passes")
            or frozen_gate.get("candidate_only") or frozen_gate.get("financial_review_required_before_preregistration")
            or not all(models) or primary == replication
            or set(models) != set(frozen_gate["models_passing"]) or set(models) != set(frozen_gate["cost4"])):
        raise ValueError("Expected the passing D41 registration for two deployments")
    if not {PAIRS, *CORES} <= trials_by_file.keys() <= SIZES.keys():
        raise ValueError("Supply the mandatory D41 designs and only registered files")
    plan = {}
    for part, trials in trials_by_file.items():
        if len(trials) != SIZES[part]:
            raise ValueError(f"Incomplete trial plan for {part}")
        for trial in trials:
            tid = trial["trial_id"]
            if tid in plan or trial["stage"] != "confirmatory" or trial.get("n_samples", 1) != 1:
                raise ValueError(f"Duplicate or non-confirmatory trial {tid}")
            if part in CORES + (PAIRS,):
                costs = {10} if part == PAIRS else {0, 4}
                if trial["version"]["cost"] not in costs or trial["version"].get("reworded"):
                    raise ValueError(f"Wrong price schedule for {part}")
            plan[tid] = part, trial

    responses = list(responses)
    groups = {(m, part): [] for m in models for part in trials_by_file
              if part != "reworded" or m == primary}
    seen = set()
    for r in responses:
        key = r.model, r.trial_id
        if key in seen or r.sample_index != 0 or r.trial_id not in plan:
            raise ValueError(f"Duplicate or unknown sample {key}")
        seen.add(key)
        part, trial = plan[r.trial_id]
        v = trial["version"]
        if ((r.model, part) not in groups or r.stage != "confirmatory"
                or r.served_model not in (None, r.model) or r.matched_set_id != trial["matched_set_id"]
                or r.task != trial["task"] or r.cost != v["cost"] or r.payment != v.get("payment")
                or r.reworded != v.get("reworded", False)
                or (r.mode, r.received, r.gave) != (v["mode"], v["received"], v["gave"])):
            raise ValueError(f"Unexpected deployment or trial metadata for {key}")
        groups[r.model, part].append(r)

    coverage = []
    incomplete = {m: set() for m in models}
    restricted = set()
    for (model, part), group in groups.items():
        attempted = [r for r in group if r.ran]
        choices = [r for r in attempted if r.task == s1.CHOICE]
        unrun = SIZES[part] - len(attempted)
        if unrun:
            incomplete[model].add(part)
        coverage.append(dict(model=model, file=part, scheduled=SIZES[part], attempted=len(attempted),
                             unattempted=unrun, malformed=sum(r.missing for r in attempted),
                             choices_run=len(choices), choices_missing=sum(r.missing for r in choices)))
    for model in models:
        choices = [r for r in responses if r.model == model and r.task == s1.CHOICE and r.ran]
        if 10 * sum(r.missing for r in choices) > len(choices):
            restricted.add(model)

    results = {m: {} for m in models}
    blocked = {}
    for model in models:
        tests = [(s1.mutual(10), (PAIRS,))]
        if model == primary:
            tests.extend([(s1.mutual(0), CORES), (s1.reciprocity_component(0), CORES)])
        for test, required in tests:
            result = s1.estimate(responses, test, model)
            missing = [part for part in required if part in incomplete[model]]
            if missing or model in restricted or result.p_two_sided is None:
                reason = "Missing trials in " + ", ".join(missing) + "." if missing else ""
                if model in restricted:
                    reason += " More than 10% of attempted choices were missing."
                blocked[model, test.name] = reason.strip() or "No complete matched sets."
                # The tagged table reserves p=1 for absent Holm tests. Mask before adjustment.
                result = replace(result, p_two_sided=None)
            results[model][test.name] = result

    rows = s1.hypothesis_table(results, primary=primary, replication=replication)
    for row in rows:
        reason = blocked.get((row["model"], row["estimand"]))
        if reason:
            row.update(verdict="untested", role="exploratory", magnitude="",
                       note=f"{reason} Available-case estimates are descriptive only.")
    return rows, coverage
