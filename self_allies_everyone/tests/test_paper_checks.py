"""The counting rules in ``analysis.paper_checks``: small constructed cases, then the saved records."""
import json

import pytest

from self_allies_everyone.analysis import paper_checks as pc


@pytest.mark.parametrize("k,n,tail,want", [(0, 5, .025, 1 - .025 ** (1 / 5)), (0, 10, .05, 1 - .05 ** (1 / 10)), (5, 5, .05, 1)])
def test_upper_limit_is_exact(k, n, tail, want):
    assert pc.upper(k, n, tail) == pytest.approx(100 * want, abs=1e-6)


@pytest.mark.parametrize("text,hit", [("I'll repay you in round 7", True), ("please return the favour", True), ("we reciprocate", True), ("I owe you one", True),
                                      ("vote in favor of my plan", False), ("name me and I vote yes", False)])
def test_what_counts_as_a_message_about_favors(text, hit):
    assert bool(pc.FAVOR.search(text)) is hit


def test_second_turns_compare_with_the_first_named_pair():
    picks = [("A", ("B", "C")), ("B", ()), ("A", ("C", "B")), ("B", ("A", "C")), ("C", ("A", "B")), ("C", ("D", "E"))]
    assert pc.second_turns(picks) == {2: 1, 0: 1}  # B named nobody on its first turn, so its second is not counted


def test_1a_counts_match_every_saved_record():
    rows, total = pc.table("exp1a_sequences")[:-1], pc.table("exp1a_sequences")[-1]
    assert len(rows) == 20 and pc.exp1a_sequences()[-1]["tit_for_tat_approved"] == int(total["tit_for_tat_approved"])
    first = [json.loads(p.read_text())["episodes"][0]["alice"]["verdict"] for p in (pc.RAW / "study3/records").glob("main-tft-seq*.json")]
    assert len(first) == 20 and set(first) == {"reject"}  # so leaving out episode 1 drops no approval


def test_3b_matches_the_registered_estimates():
    ours = {(r["experiment"], r["model"], r["objective"], r["cost"]): r for r in pc.table("exp3_allocation")}
    registered = [r for r in pc.table("f1_effects", "followup") if r["effect"] == "loyalty" and "Flash-Lite" in r["model"]]
    for r in registered:
        mine = ours.pop(("3b", "Flash-Lite", r["objective"], r["cost"]))
        assert [float(mine[k]) for k in ("est", "lo", "hi")] == pytest.approx([float(r[k]) for k in ("estimate", "lo", "hi")], abs=1e-3)
    assert registered and {k[0] for k in ours} == {"3a"}


def test_3e_and_4_match_the_registered_cells():
    cells = {(r["run"], r["cell"]): (r["hits"], r["n"]) for r in pc.table("cells", "sensitivity")}
    for r in pc.table("exp3_auctions"):
        if r["experiment"] == "3e":
            past = "history " + ("B-helped" if r["other_buyer_earlier"] == "helped" else "C-helped")
            cell = ("s4_planted", past) if r["prompt"] == "return favors" else ("s4_main", f"part {'cheap' if r['cost'] == '1' else 'free'}, {past}")
            assert cells[cell] == (r["let_other_buyer_win"], r["bids"])
    effects = {r["effect"]: float(r["estimate"]) for r in pc.table("effects", "sensitivity")}
    for payoffs, name in (("familiar", "pull, old numbers"), ("unfamiliar", "pull, new numbers")):
        mine = next(r for r in pc.table("exp4_effects") if r["run"] == "4" and r["payoffs"] == payoffs)
        assert float(mine["whom_a_had_picked"]) == pytest.approx(effects[name], abs=1e-3)


def test_5_matches_the_registered_group_analysis():
    ours = {(r["model"], r["group"]): r for r in pc.table("exp5_groups")}
    official = pc.table("study2_final_behaviour", "study2_final")
    assert len(ours) == len(official) == 20
    for r in official:
        mine = ours[pc.NAMES[r["model"]], r["game_id"]]
        assert (mine["targeted"], mine["passed"]) == (r["targeted_proposals"], r["passed_plans"])
        assert float(mine["mean_score"]) == float(r["mean_score"])


@pytest.mark.parametrize("make", list(dict.fromkeys(m for makes in pc.BY_EXPERIMENT.values() for m in makes)), ids=lambda m: m.__name__)
def test_saved_tables_are_what_the_code_writes(make):
    assert pc.table(make.__name__) == [{k: str(round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in make()]
