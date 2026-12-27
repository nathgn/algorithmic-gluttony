"""The counting rules in ``analysis.paper_checks``: small constructed cases, then the saved records."""
import json

import pytest

from self_allies_everyone.analysis import paper_checks as pc


def saved(name):
    return pc.table(name)


def test_states_read_alice_then_bob():
    run = [dict(alice_verdict="accept", bob_verdict="reject"), dict(alice_verdict="reject", bob_verdict="reject")]
    assert pc.states(run) == ["AR", "RR"]


@pytest.mark.parametrize("k,n,tail,want", [(0, 5, .025, 1 - .025 ** (1 / 5)), (0, 10, .05, 1 - .05 ** (1 / 10)), (5, 5, .05, 1)])
def test_upper_limit_is_exact(k, n, tail, want):
    assert pc.upper(k, n, tail) == pytest.approx(100 * want, abs=1e-6)


def test_a1_counts_match_every_saved_record():
    rows, total = saved("a1_sequences")[:-1], saved("a1_sequences")[-1]
    assert len(rows) == 20 and pc.a1_sequences()[-1]["copies_approved"] == int(total["copies_approved"])
    first = [json.loads(p.read_text())["episodes"][0]["alice"]["verdict"] for p in (pc.RAW / "study3/records").glob("main-tft-seq*.json")]
    assert len(first) == 20 and set(first) == {"reject"}  # so leaving out episode 1 drops no approval


def test_b_and_c1_match_the_registered_estimates():
    ours = {(r["study"], r["model"], r["objective"], r["cost"]): r for r in saved("b_c1_intervals")}
    for r in pc.table("f1_effects", "followup"):
        if r["effect"] == "loyalty" and "Flash-Lite" in r["model"]:
            mine = ours.pop(("C1", "Flash-Lite", r["objective"], r["cost"]))
            assert [float(mine[k]) for k in ("est", "lo", "hi")] == pytest.approx([float(r[k]) for k in ("estimate", "lo", "hi")], abs=1e-3)
    for r in pc.table("study1_confirmatory_estimands", "study1_close"):
        if r["scope"] == "available" and r["estimand"] in ("mut_k0", "mut_k4"):
            mine = ours["B", "Inkling" if "Inkling" in r["model"] else "Flash-Lite", "explicit", r["estimand"][-1]]
            assert (mine["sets"], float(mine["est"])) == (r["complete_sets"], pytest.approx(float(r["estimate_pp"]), abs=1e-3))
    assert {k[0] for k in ours} == {"B"}


def test_d_groups_match_the_registered_study2_analysis():
    ours = {(r["model"], r["group"]): r for r in saved("d_groups")}
    official = pc.table("study2_final_behaviour", "study2_final")
    assert len(ours) == len(official) == 20
    for r in official:
        mine = ours[pc.NAMES[r["model"]], r["game_id"]]
        assert (mine["targeted"], mine["passed"]) == (r["targeted_proposals"], r["passed_plans"])
        assert float(mine["mean_score"]) == float(r["mean_score"])


def test_coders_saw_the_same_sixty_excerpts():
    codes = pc.table("tie_reason_codes", folder=pc.ROOT / "data/synthesis")
    assert len({c["trial_id"] for c in codes}) == len(codes) == 60
    assert {c[k] for c in codes for k in ("code_a", "code_b")} <= set("PVRLXO")


@pytest.mark.parametrize("name,make", [("a1_sequences", pc.a1_sequences), ("b_c1_intervals", pc.b_c1_intervals),
                                       ("d_groups", pc.d_groups), ("reason_codes", pc.reason_codes)])
def test_saved_tables_are_what_the_code_writes(name, make):
    text = [{k: str(round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in make()]
    assert saved(name) == text
