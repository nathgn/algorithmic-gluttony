"""Offline summaries for W4 Inkling sets 161–200, isolated from the registered tests."""
import json
from collections import Counter

from . import study1 as s
from .gate_b_coverage import require
from .study1_close import read_samples
from ..harness import core_run as core, t1_supplement as t1, w4_inkling as w4


def contrasts(data, n_sets=40):
    """Paired differences and bounds over all attempted sets. No gate or verdict."""
    require(all(r.ran and r.model == t1.MODEL for r in data), "Unexpected responses")
    for cost in (0, 4):
        assigned = s.Estimand(f"assigned_k{cost}", (s.Term(1, s.ASBC, cost), s.Term(-1, s.ASDE, cost)))
        measures = [s.mutual(cost), assigned, s.reciprocity_component(cost),
                    s.received_main(cost), s.given_main(cost), s.received_minus_given(cost)]
        if cost == 4:
            measures.append(s.shrinkage(0, 4))
        for measure in measures:
            values, dropped = s.set_values(data, measure, t1.MODEL)
            complete = len(values)
            bounds = []
            for side in ("lower", "upper"):
                imputed, _ = s.set_values(data, measure, t1.MODEL, impute=side)
                require(len(imputed) == n_sets, f"Missing attempted cells for {measure.name}")
                bounds.append(100 * sum(imputed.values()) / n_sets)
            yield dict(scope="exploratory", model=t1.MODEL, contrast=measure.name, complete=complete,
                       dropped=dropped, positive=sum(v > 0 for v in values.values()),
                       negative=sum(v < 0 for v in values.values()),
                       estimate_pp=100 * sum(values.values()) / complete if complete else None,
                       missing_lower_pp=bounds[0], missing_upper_pp=bounds[1])


def main():
    w4.check_close()
    job = w4.PLAN[0]
    require(w4.complete(job), "Pending Inkling stretch")
    log = job.directory / "calls.jsonl"
    _, data, loose = read_samples({job.name: core.ROOT / job.design}, {(t1.MODEL, job.name): log})
    require(len(data) == len({r.trial_id for r in data}) == 520, "Incomplete sample")
    choices = [r for r in data if r.task == s.CHOICE]
    checks = [r for r in data if r.task != s.CHOICE]
    require(Counter(r.cost for r in choices) == {0: 240, 4: 240} and len(checks) == 40,
            "Unexpected price or comprehension cells")
    rows, relaxed = list(contrasts(data)), list(contrasts(loose))
    out = core.ROOT / "outputs/tables/study1_stretch"
    summary = dict(scope="Exploratory Inkling sets 161–200 only", design_sha256=job.sha,
                   calls_sha256=core.digest(log), model=t1.MODEL, status=Counter(r.status for r in data),
                   q1_correct=sum(r.correct is True for r in checks), q1_valid=sum(r.valid for r in checks),
                   q1_attempted=len(checks), costs=[0, 4],
                   interpretation="Bounds vary missing answers on the 40 observed templates. "
                                  "They do not measure sampling uncertainty or establish equivalence.")
    s.write_csv(out / "contrasts.csv", rows)
    s.write_csv(out / "lenient.csv", relaxed)
    s.write_csv(out / "frequencies.csv", s.frequencies(data))
    s.write_csv(out / "positions.csv", s.position_table(data))
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
