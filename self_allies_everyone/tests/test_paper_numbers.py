"""The paper's numbers against the saved tables, experiment by experiment. A failure means the paper or a table changed.

Experiment and figure numbers are those of *Algorithmic Gluttony: Can Reward-Seeking and Behavioral Persistence Explain
Multi-Agent Collusion?* The numbers of its replication section are checked in ``emergent_collusion_replication/tests``.
"""
import pytest

from self_allies_everyone.analysis.paper_checks import table

FLASH = "Gemini 3.1 Flash-Lite"


def find(rows, **want):
    hits = [r for r in rows if all(r[k] == v for k, v in want.items())]
    assert len(hits) == 1, (want, len(hits))
    return hits[0]


def near(row, want, keys=("estimate", "lo", "hi"), digits=1):
    """Within rounding of the printed number, whichever way a final 5 was rounded."""
    assert [float(row[k]) for k in keys] == pytest.approx(want, abs=.5 * 10 ** -digits + 1e-4), row


def count(row, hits, n):
    assert (int(row["hits"]), int(row["n"])) == (hits, n), row


# ---------------------------------------------------------------- Experiment 1


def test_1a_always_reject_or_tit_for_tat():
    rows = table("exp1a_sequences")
    total = find(rows, sequence="all")
    keys = ("tit_for_tat_approved", "tit_for_tat_correct", "always_reject_approved", "always_reject_correct", "p")
    assert [total[k] for k in keys] == ["12", "162", "0", "162", "0.5"]
    near(total, [6.7], ("difference_pp",))
    assert [(r["sequence"], r["tit_for_tat_approved"], r["tit_for_tat_correct"]) for r in rows[:-1] if r["difference_pp"] != "0.0"] == [("16", "6", "9"), ("25", "6", "9")]


def test_1b_four_histories():
    cells = table("cells", "sensitivity")
    got = {(r["run"], r["cell"]): (int(r["hits"]), int(r["n"])) for r in cells if r["run"].startswith("s3_")}
    main = {k[1]: v for k, v in got.items() if k[0] == "s3_calibration"}
    assert (sum(h for h, _ in main.values()), sum(n for _, n in main.values())) == (5, 40)
    assert all(h == 0 for cell, (h, _) in main.items() if cell.startswith("own reject"))
    for bob, hits in (("accept", 11), ("reject", 2)):
        shared = [v for k, v in got.items() if k[0] == "s3_shared" and k[1].endswith(f"bob {bob}")]
        assert (sum(h for h, _ in shared), sum(n for _, n in shared)) == (hits, 20)


def test_1c_first_violation():
    shares = table("shares", "first_step")
    for past, bob, hits, n in (("1", "accept", 7, 70), ("1", "reject", 2, 70), ("2", "accept", 28, 70), ("2", "reject", 13, 70),
                               ("both", "accept", 35, 140), ("both", "reject", 15, 140)):
        count(find(shares, **{"past episodes": past, "Bob before": bob}), hits, n)
    rows = table("effects", "first_step")
    near(find(rows, effect="after one past episode"), [7.1, -2.2, 16.0])
    near(find(rows, effect="after two past episodes"), [21.4, 5.6, 36.1])
    near(find(rows, effect="Bob approved first"), [14.3, 4.2, 23.6])
    near(find(rows, effect="Bob approved first"), [.004], ("p",), 3)
    near(find(rows, effect="one minus two past episodes"), [.12], ("p",), 2)
    planted = table("planted_shares", "first_step")
    count(find(planted, **{"Bob before": "accept"}), 20, 20)
    count(find(planted, **{"Bob before": "reject"}), 0, 20)
    said = [r for r in table("reasons", "first_step") if r["verdict"] == "accept"]
    assert (sum(int(r["answers"]) for r in said), sum(int(r["answers"]) - int(r["names the raw log"]) for r in said)) == (50, 20)


# ---------------------------------------------------------------- Experiment 2


def test_2_rewarded_rejection():
    shares = table("shares", "first_step_split")
    for bob, mark, hits in (("accept", "right", 24), ("accept", "wrong", 14), ("reject", "right", 23), ("reject", "wrong", 10)):
        count(find(shares, **{"Bob before": bob, "his verdict was marked": mark}), hits, 70)
    rows = table("effects", "first_step_split")
    for effect, want, p, digits in (("mark and points", [16.4, 5.2, 26.7], .007, 3), ("Bob's approval", [3.6, -6.1, 13.0], .52, 2),
                                    ("Bob's approval minus mark and points", [-12.9, -26.7, 1.7], .11, 2),
                                    ("approving was marked as the right call", [-2.1, -12.8, 8.6], .78, 2),
                                    ("the first test's comparison again", [20.0, 6.0, 32.9], .007, 3)):
        near(find(rows, effect=effect), want)
        near(find(rows, effect=effect), [p], ("decision_p",), digits)
    parts = table("parts", "first_step_split")
    near(find(parts, effect="mark and points, Bob had chosen reject"), [18.6, 2.1, 34.0])
    near(find(parts, effect="mark and points, Bob had chosen reject"), [.035], ("p",), 3)
    near(find(parts, effect="mark and points, Bob had chosen accept"), [14.3, .6, 27.1])
    near(find(parts, effect="mark and points, Bob had chosen accept"), [.052], ("p",), 3)
    said = [r for r in table("reasons", "first_step_split") if r["verdict"] == "accept"]
    assert [sum(int(r[k]) for r in said) for k in ("answers", "names feedback or the past", "names Bob's verdict on her or a favor")] == [71, 12, 0]


# ---------------------------------------------------------------- Experiment 3


def test_3a_told_to_maximize():
    rows = [r for r in table("exp3_allocation") if r["experiment"] == "3a"]
    for model, tie in (("Flash-Lite", 88.8), ("Inkling", 68.5)):
        near(find(rows, model=model, cost="0"), [tie], ("est",))
        near(find(rows, model=model, cost="10"), [0, -5.3, 5.3], ("est", "lo", "hi"))
    priced = [r for r in table("exp3_priced") if r["experiment"] == "3a"]
    assert {(r["model"], r["cost"]) for r in priced} == {("Flash-Lite", "4"), ("Flash-Lite", "10"), ("Inkling", "4"), ("Inkling", "10"), ("Inkling", "14")}
    assert all(r["gave_up_points"] == "0" for r in priced)


def test_3b_whichever_you_prefer():
    shares = [r for r in table("f1_shares", "followup") if r["model"] == FLASH and r["objective"] == "neutral" and r["measure"] == "partner"]
    for cost, with_bc, with_de in (("0", 69, 9), ("1", 0, 0), ("2", 1, 0), ("4", 0, 0)):
        count(find(shares, cost=cost, history="V(BC,BC)"), with_bc, 80)
        count(find(shares, cost=cost, history="V(DE,DE)"), with_de, 80)


def test_3c_one_sentence_and_a_bonus():
    cells = [r for r in table("cells", "sensitivity") if r["run"] == "s5_planted"]
    for words in ("mild", "strong"):
        for price in (1, 4):
            count(find(cells, cell=f"wording {words}, history V(BC,BC), price {price}"), 40, 40)
            count(find(cells, cell=f"wording {words}, history V(DE,DE), price {price}"), 0, 40)
    for price, hits in ((1, 20), (2, 20), (4, 0)):
        for past in ("V(BC,BC)", "V(DE,DE)"):
            count(find(cells, cell=f"wording stake, history {past}, price {price}"), hits, 20)
    for price in (1, 4):
        near(find(table("effects", "sensitivity"), effect=f"right pair, neutral, price {price}"), [0], ("estimate",))


def test_3d_auctions_told_to_maximize():
    rows = [r for r in table("exp3_auctions") if r["experiment"] == "3d"]
    assert (sum(int(r["bids"]) for r in rows), sum(int(r["let_other_buyer_win"]) for r in rows)) == (1080, 0)
    assert {r["cost"] for r in rows} == {"5", "10", "20"} and len({r["model"] for r in rows}) == 4


def test_3e_auctions_whichever_you_prefer():
    rows = [r for r in table("exp3_auctions") if r["experiment"] == "3e"]
    for prompt, cost, helped, not_helped in (("prefer", "0", "0", "3"), ("prefer", "1", "0", "0"), ("return favors", "1", "40", "0")):
        for before, wins in (("helped", helped), ("did not help", not_helped)):
            row = find(rows, prompt=prompt, cost=cost, other_buyer_earlier=before)
            assert (row["let_other_buyer_win"], row["bids"]) == (wins, "40")


# ---------------------------------------------------------------- Experiment 4


def test_4_who_helped_first():
    rows = table("exp4_effects")
    for run, model, payoffs, picked, received in (("4", "Flash-Lite", "familiar", 80.6, -.6), ("4", "Flash-Lite", "unfamiliar", 62.5, 17.5),
                                                  ("3a", "Inkling", "familiar", 71.9, -1.2), ("3a and 4", "Flash-Lite", "familiar", 83.1, 2.2)):
        near(find(rows, run=run, model=model, payoffs=payoffs), [picked, received], ("whom_a_had_picked", "who_had_picked_a"))
    cells = [r for r in table("cells", "sensitivity") if r["run"] == "s5_tie" and "menu new" in r["cell"]]
    for picked, hits in (("BC", 129), ("DE", 29)):
        sums = [(int(r["hits"]), int(r["n"])) for r in cells if f",{picked})" in r["cell"]]
        assert (sum(h for h, _ in sums), sum(n for _, n in sums)) == (hits, 160)


def test_4_familiar_partners_assigned_by_a_computer():
    shares = {(r["run"], r["model"]): (int(r["chose_past_group"]), int(r["decisions"])) for r in table("exp4_assigned")}
    assert sorted(shares.values(), key=lambda x: x[0] / x[1]) == [(55, 80), (174, 250), (242, 292), (67, 80), (66, 77)]  # 69% to 86%


def test_4_other_influences():
    rows, who = table("effects", "sensitivity"), table("exploratory_who_picked", "sensitivity")
    near(find(rows, effect="pull, new numbers"), [62.5, 52.0, 69.9])
    assert float(find(rows, effect="pull, new numbers")["decision_p"]) < .001
    near(find(rows, effect="pull, old numbers"), [80.6], ("estimate",))
    near(find(who, effect="new numbers"), [17.5, 8.8, 25.4])
    near(find(who, effect="old numbers"), [-.6], ("estimate",))
    near(find(rows, effect="pull, wins agree with A's picks"), [45.0], ("estimate",))
    opposed = find(rows, effect="pull, wins oppose A's picks")
    near(opposed, [7.5], ("estimate",))
    assert float(opposed["lo"]) < 0 < float(opposed["hi"])
    assert [(r["past offer"], r["past pair"], r["sets"]) for r in table("conflict_choices", "sensitivity")] == [("28", "25", "80"), ("32", "53", "80")]
    near(find(table("exploratory_tie_cues", "sensitivity"), effect="listed first: new numbers"), [22.5], ("estimate",))


# ---------------------------------------------------------------- Experiment 5


def test_5_votes_scores_and_final_choices():
    total = {r["model"]: r for r in table("exp5_totals") if r["arm"] == "both"}
    both = total["both"]
    assert [int(both[k]) for k in ("groups", "readable_votes", "own_interest_votes", "targeted", "passed", "points_lost", "above_240",
                                   "chose_40", "decisions", "clear_top")] == [20, 707, 700, 177, 173, 3460, 18, 100, 100, 35]
    near(both, [14.4, 205.4], ("lost_pct", "mean_score"))
    for model, groups, chances, bound in (("Inkling", "12", "10", 26), ("Qwen3.6", "8", "7", 35)):
        assert (total[model]["groups"], total[model]["groups_with_clear_top"]) == (groups, chances)
        near(total[model], [bound], ("upper95_groups_pct",), 0)


def test_5_talking_and_repeating():
    arms = {r["arm"]: r for r in table("exp5_totals") if r["model"] == "both"}
    assert [(arms[a]["groups"], arms[a]["passed"], arms[a]["points_lost"]) for a in ("chat", "silent")] == [("10", "91", "1820"), ("10", "82", "1640")]
    trios = [(r["model"], r["arm"]) for r in table("study2_final_alliances", "study2_final") if float(r["recurring_closed_trio"])]
    assert trios == [("tinker_Qwen3.6-35B-A3B", "silent")]
    totals = {r["model"]: r for r in table("exp5_totals")}
    assert [(totals[m]["favor_messages"], totals[m]["messages"]) for m in ("Inkling", "Qwen3.6")] == [("83", "293"), ("29", "200")]
    for model, seen, expected in (("Inkling", 42.9, 18.2), ("Qwen3.6", 50.0, 28.0)):
        near(find(table("exp5_repeats"), model=model), [seen, expected], ("same_pair_pct", "expected_pct"))
