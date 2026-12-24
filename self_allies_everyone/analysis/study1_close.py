"""Offline final Study 1 reporting for the registered D41 design and recorded D49 stop.

Run manually from the repository root after the Inkling supplement finishes:
uv run --frozen python -m self_allies_everyone.analysis.study1_close

The tagged CLI computes the final gate and estimands in isolation. Only reporting
tables with the registration's missing-file and non-identification rules survive.
There is no dispatch path or provider call here.
"""
from __future__ import annotations

import csv
from dataclasses import replace
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import flex_coverage, study1 as s
from .gate_b_coverage import check_hash, require
from .registered_verdicts import registered_verdicts
from ..harness import batch, core_run as core, t1_supplement as t1

PREFIX = "study1_confirmatory_"
REWORDED = "b26070688e47f3c9f0308b8960a835b701f9e6083931db3adf12109ef57539bd"


def inputs():
    """Refuse partial runs before calling any function that can evaluate the gate."""
    t1.verify_registration()
    for part in t1.PLAN:
        require(t1.verified_complete(part), f"Pending Inkling batch: {part}")
    subprocess.run(["git", "diff", "--quiet", t1.COMMIT, "--", "self_allies_everyone/analysis/study1.py",
                    "self_allies_everyone/analysis/stats.py"], cwd=core.ROOT.parent, check=True)
    flex_coverage.audit()
    check_hash(core.design("reworded"), REWORDED)
    frozen = json.loads(core.FROZEN.read_text())
    designs = {k: core.design(k) for k in (*t1.PLAN, "reworded")}
    calls = {}
    for model in (frozen["primary_model"], frozen["replication_model"]):
        for part in designs:
            path = core.directory(part, model) / "calls.jsonl"
            if part == "reworded" or (part == t1.SUPPLEMENT and model == frozen["primary_model"]):
                require(not path.exists(), f"Unexpected optional results at {path}")
                continue
            calls[model, part] = path
    return frozen, designs, calls


def read_samples(designs, calls):
    """Only final, attempted visible answers can enter either parse."""
    trial_maps = {k: {t.trial_id: t for t in batch.load_trials(p)} for k, p in designs.items()}
    plans = {k: [t.meta for t in trials.values()] for k, trials in trial_maps.items()}
    responses, relaxed = [], []
    for (model, part), path in calls.items():
        rows = s.load_jsonl(path)
        latest = {r["trial_id"]: r for r in rows}
        for r in s.responses_from_records(plans[part], rows):
            raw = latest[r.trial_id]
            trial = trial_maps[part][r.trial_id]
            require(r.model == model == r.served_model and r.ran and raw["trial"] == trial.meta
                    and raw["text"] == raw["call"]["text"], f"Invalid final sample: {r.trial_id}")
            if raw["call"]["error_type"] in batch.MALFORMED_CALL_ERRORS:
                require(r.missing and not r.label, "Invalid blocked or truncated sample")
                other = r
            else:
                strict, loose = batch.parse_reply(trial, raw["text"])
                require(strict.ok == r.valid and strict.choice == raw["choice"]
                        and trial.labels_by_id.get(strict.choice) == r.label
                        and batch._is_correct(trial, strict) == r.correct
                        and loose.choice == (raw["parse_lenient"] or {}).get("choice"), "Parse mismatch")
                other = replace(r, label=trial.labels_by_id.get(loose.choice),
                                status="ok" if loose.ok else "malformed", correct=batch._is_correct(trial, loose))
            responses.append(r)
            relaxed.append(other)
    return plans, responses, relaxed


def planned_rows(plans, data, primary, replication):
    """Represent scheduled gaps explicitly for coverage. Unrun rows have no outcome."""
    real = {(r.model, r.trial_id): r for r in data}
    require(len(real) == len(data), "Duplicate trial")
    for model in (primary, replication):
        for part, trials in plans.items():
            if part == "reworded" and model != primary:
                continue
            skeletons = s.responses_from_records(trials, [{"trial_id": t["trial_id"], "status": "unrun"}
                                                        for t in trials], model=model)
            for r in skeletons:
                yield real.pop((model, r.trial_id), r)
    require(not real, "Unexpected trial")


def coverage(data, measure):
    """One planned draw per cell. Count shared cells only once for within-menu contrasts."""
    cells = {term.cell() for term in measure.terms}
    plan = {c: {} for c in cells}
    for r in data:
        cell = (r.version, r.cost, r.payment, r.reworded)
        if r.task == s.CHOICE and cell in plan:
            require(r.matched_set_id not in plan[cell], f"Repeated cell for {measure.name}")
            plan[cell][r.matched_set_id] = r
    # The shrinkage contrast requires price 10, scheduled only for sets 1 to 80.
    ids = set.intersection(*(set(rows) for rows in plan.values()))
    selected = {(sid, c): plan[c][sid] for sid in ids for c in cells}
    complete = sum(all(selected[k, c].valid for c in cells) for k in ids)
    return dict(planned_sets=len(ids), complete_sets=complete, incomplete_sets=len(ids)-complete,
                valid=sum(r.valid for r in selected.values()), malformed=sum(r.missing for r in selected.values()),
                unattempted=sum(not r.ran for r in selected.values()))


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def comparisons(planned, models, raw):
    """Correct coverage without changing a tagged estimate or pooling stages."""
    mirror = s.Estimand("race_mirror_k14", (s.Term(1, s.DEDE, 14, label=s.PROJECT),
                                            s.Term(-1, s.DEDE, 14, label=s.PARTNER)), 5)
    tagged = {(r["model"], r["estimand"]): r for r in raw}
    for model in models:
        data = [r for r in planned if r.model == model]
        first = [r for r in data if int(r.matched_set_id.rsplit("set", 1)[1]) <= 80]
        for scope, subset in (("available", data), ("first80", first)):
            for test in [*s.standard_estimands(subset), mirror]:
                if test.name.endswith("_reworded"):
                    continue
                counts = coverage(subset, test)
                sample = tagged.get((model, test.name)) if scope == "available" else None
                if sample is None:
                    require(scope == "first80" or test == mirror or not counts["complete_sets"],
                            f"Missing tagged estimate for {test.name}")
                    sample = s.estimate(subset, test, model).to_row()
                require(counts["complete_sets"] == int(sample["n_sets"]), f"Coverage mismatch for {test.name}")
                estimates = {k: float(sample[k]) if sample[k] not in ("", None) else None
                             for k in ("estimate_pp", "ci95_low", "ci95_high", "ci90_low", "ci90_high")}
                yield dict(model=model, scope=scope, estimand=test.name, **counts, **estimates)


def curve_rows(rows):
    for r in rows:
        name = r["estimand"]
        if name.startswith("mut_k") or name.startswith("group_x"):
            prefix = "mut_k" if name.startswith("mut_k") else "group_x"
            yield dict(r, curve="mutual" if prefix == "mut_k" else "group", value=int(name[len(prefix):]))


def gate_rows(raw, estimates, pilot, models):
    index = {(r["model"], r["estimand"]): r for r in estimates if r["scope"] == "available"}
    old = {(r["model"], r["estimand"]): r for r in pilot}
    expected = {(m, name) for m in models for name in s.GATE_B_LOOKS}
    require(len(raw) == len(expected) and {(r["model"], r["estimand"]) for r in raw} == expected,
            "Unexpected final gate coverage")
    for row in raw:
        key = row["model"], row["estimand"]
        fresh = key in index and index[key]["complete_sets"] > 0
        require(row["source"] == ("confirmatory" if fresh else "pilot"), "Wrong gate source")
        ref = index[key] if fresh else old[key]
        for field in ("estimate_pp", "ci90_low", "ci90_high"):
            require(float(row[field]) == float(ref[field]), "Gate contrast differs from its source")
        yield dict(row, n_sets=int(ref["complete_sets"] if fresh else ref["n_sets"]))


def export(folder, frozen, plans, data, relaxed, pilot):
    from .study1_diagnostics import logit_rows, lenient_rows
    from .study1_curves import write_figures

    primary, replication = frozen["primary_model"], frozen["replication_model"]
    models = (primary, replication)
    verdicts, files = registered_verdicts(data, frozen_gate=frozen, trials_by_file=plans)
    planned = list(planned_rows(plans, data, *models))

    def table(name):
        return folder / f"{PREFIX}{name}.csv"

    summary = json.loads((folder / f"{PREFIX}summary.json").read_text())
    require(summary["responses"] == len(data) and set(summary["models"]) == set(models), "CLI scope mismatch")
    estimates = list(comparisons(planned, models, read_csv(table("estimands"))))
    curves = list(curve_rows(estimates))
    gate = list(gate_rows(read_csv(table("gate_b")), estimates, pilot, models))
    require(any(r["passes"] == "True" for r in gate) == summary["gate_b_passes"], "Gate decision mismatch")
    for name, rows in (("hypotheses", verdicts), ("coverage", files), ("estimands", estimates),
                       ("frequencies", s.frequencies(planned)), ("curves", curves), ("gate_b", gate),
                       ("conditional_logit", logit_rows(data)), ("lenient", lenient_rows(data, relaxed))):
        s.write_csv(table(name), rows)
    write_figures(curves, folder)
    return summary


def main():
    out = s.TABLES_DIR / "study1_close"
    # No second look on a subsequent heartbeat. Hold the core lock during verification and analysis.
    with (core.RAW / "t1.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Study 1 worker active. Final analysis deferred.")
        require(not out.exists(), f"Final snapshot already exists at {out}")
        frozen, designs, calls = inputs()
        plans, data, relaxed = read_samples(designs, calls)
        pilot = read_csv(core.FROZEN.with_name("study1_pilot_estimands.csv"))
        with TemporaryDirectory(dir=s.TABLES_DIR) as tmp:
            folder = Path(tmp) / "verified"
            folder.mkdir()
            command = [sys.executable, "-m", "self_allies_everyone.analysis.study1", "--stage", "confirmatory",
                       "--pilot-summary", str(core.FROZEN), "--out-dir", str(folder)]
            for part, path in designs.items():
                if part != "reworded":
                    command.extend(["--trials", str(path)])
            for path in calls.values():
                command.extend(["--calls", str(path)])
            stamp = datetime.now(timezone.utc).isoformat()
            subprocess.run(command, cwd=core.ROOT.parent, check=True, stdout=subprocess.DEVNULL)
            summary = export(folder, frozen, plans, data, relaxed, pilot)
            sources = {str(p.relative_to(core.ROOT)): core.digest(p) for p in
                       (*designs.values(), *calls.values(), core.FROZEN, core.FROZEN.with_name("study1_pilot_estimands.csv"))}
            audit = dict(final_look_utc=stamp, registration=t1.COMMIT, sha256=sources,
                         gate_b_passes=summary["gate_b_passes"], responses=len(data))
            (folder / "manifest.json").write_text(json.dumps(audit, indent=2) + "\n")
            folder.rename(out)
        print(f"Verified {len(data)} responses. Final Gate B passes = {summary['gate_b_passes']}. See {out}")


if __name__ == "__main__":
    main()
