"""Regression tests for the registered D41 report, on synthetic trials only."""
from dataclasses import replace

import pytest

from self_allies_everyone.analysis import study1 as s1
from self_allies_everyone.analysis.registered_verdicts import CORES, PAIRS, registered_verdicts


GATE = dict(status="pass", project_passes=True, primary_model="g1", replication_model="t1",
            models_passing=["g1", "t1"], cost4=["g1", "t1"])


@pytest.fixture(scope="module")
def plans():
    files = {part: [] for part in (PAIRS, *CORES)}
    for n in range(160):
        def add(part, version, k, task="choice"):
            mode, received, gave = version
            files[part].append(dict(trial_id=f"{part}-{n}-{version}-{k}-{task}", stage="confirmatory",
                                    matched_set_id=f"set{n:03d}", task=task,
                                    version=dict(mode=mode, received=received, gave=gave, cost=k)))
        if n < 80:
            for version in s1.PILOT_VERSIONS[:2]:
                add(PAIRS, version, 10)
        for version in s1.PILOT_VERSIONS:
            for k in (0, 4):
                add(CORES[n // 80], version, k)
        add(CORES[n // 80], s1.PILOT_VERSIONS[0], 4, "comp_q1")
    return files


def samples(plans, model, part):
    """Seven favorable price-10 discordances, strongly positive tie contrasts."""
    trials = plans[part]
    records = []
    for t in trials:
        v = t["version"]
        hit = (v["mode"] == "voluntary" and v["received"] == v["gave"] == "BC"
               and (v["cost"] == 0 or int(t["matched_set_id"][-3:]) < 7))
        records.append(dict(requested_model=model, trial_id=t["trial_id"], status="ok",
                            choice_label=s1.PARTNER if hit else s1.OUTSIDER))
    return s1.responses_from_records(trials, records)


def report(plans, responses):
    rows, counts = registered_verdicts(responses, frozen_gate=GATE, trials_by_file=plans)
    assert len(rows) == 4
    return {r["hypothesis"]: r for r in rows}, {(r["model"], r["file"]): r for r in counts}


def test_partial_core_preserves_three_holm_slots_and_both_price10_tests(plans):
    g1 = samples(plans, "g1", PAIRS) + samples(plans, "g1", CORES[0]) + samples(plans, "g1", CORES[1])[:574]
    by, coverage = report(plans, g1 + samples(plans, "t1", PAIRS))
    b = coverage["g1", CORES[1]]
    assert (b["attempted"], b["unattempted"], b["malformed"]) == (574, 466, 0)
    for name in ("H1", "H3"):
        assert by[name]["estimate_pp"] == 100 and by[name]["verdict"] == "untested"
        assert by[name]["p_used"] is by[name]["p_two_sided"] is None
        assert CORES[1] in by[name]["note"]
    assert by["H2"]["p_used"] == 1 / 64
    assert by["H2-R"]["p_used"] == 3 / 64
    assert by["H2-R"]["verdict"] == by["H2"]["verdict"] == "supported"


def test_failed_is_unrun_but_attempted_malformed_is_complete(plans):
    g1 = samples(plans, "g1", PAIRS)
    g1[0] = replace(g1[0], status="failed", label=None)
    core = samples(plans, "g1", CORES[0]) + samples(plans, "g1", CORES[1])
    core[0] = replace(core[0], status="malformed", label=None)
    by, counts = report(plans, g1 + core)
    assert counts["g1", PAIRS]["unattempted"] == 1
    assert counts["g1", PAIRS]["malformed"] == 0
    assert counts["g1", CORES[0]]["malformed"] == 1
    assert counts["g1", CORES[0]]["unattempted"] == 0
    assert by["H2"]["verdict"] == by["H2-R"]["verdict"] == "untested"
    assert by["H1"]["verdict"] == by["H3"]["verdict"] == "supported"


@pytest.mark.parametrize("missing,verdict", [(16, "inconclusive"), (17, "untested")])
def test_ten_percent_threshold_excludes_unattempted_trials(plans, missing, verdict):
    rows = [replace(r, label=None, status="malformed") if i < missing
            else replace(r, label=s1.OUTSIDER) for i, r in enumerate(samples(plans, "t1", PAIRS))]
    by, coverage = report(plans, rows)
    assert coverage["t1", PAIRS]["choices_missing"] == missing
    assert coverage["t1", CORES[0]]["unattempted"] == 1040
    assert by["H2-R"]["verdict"] == verdict
    assert by["H2-R"]["p_used"] == (1 if missing == 16 else None)


def test_reject_duplicate_wrong_route_and_short_plan(plans):
    r = samples(plans, "t1", PAIRS)[0]
    with pytest.raises(ValueError, match="Duplicate"):
        report(plans, [r, r])
    with pytest.raises(ValueError, match="deployment"):
        report(plans, [replace(r, served_model="different")])
    with pytest.raises(ValueError, match="Incomplete trial plan"):
        report({**plans, CORES[1]: plans[CORES[1]][:574]}, [r])
