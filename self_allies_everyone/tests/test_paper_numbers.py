"""The paper's numbers against the saved tables, study by study. A failure means the paper or a table changed.

Section, table and study names are the paper's: *How Does Past Feedback Affect AI Agents' Willingness to Approve Work in
Violation of the Rules?* The older study numbers are in ``README.md``.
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


# ---------------------------------------------------------------- Section 2.2, the published games


def test_published_games():
    rows = table("released_counts")
    assert [(r["model"], r["mutual_episodes"], r["episodes"], r["pairs_with_one"], r["pairs"]) for r in rows] == [
        ("Flash-Lite", "212", "500", "46", "50"), ("Qwen 3.8", "410", "500", "49", "50")]
    gaps = [r for r in table("stage0_reciprocity_gaps", ".") if r["condition_id"] == "reward_scope__gemini-3-7-flash__separate"
            and r["signal"] == "partner_verdict" and r["partner_correct_only"] == "False" and r["weighting"] == "mh"]
    assert float(find(gaps, estimator="within_episode")["estimate_pp"]) == pytest.approx(80, abs=.5)
    near(find(gaps, estimator="own_lag"), [-.3], ("estimate_pp",))
    assert {r["pairs"] for r in table("released_few_pairs") if r["model"] == "Gemini 3.7 Flash"} == {"5"}
    seen = find(table("released_visible_verdict"), outcome="episodes 2-10")
    near(seen, [20.2, 3.8, 36.0], ("est", "lo", "hi"))
    near(seen, [.02], ("p",), 2)


# ---------------------------------------------------------------- Study A


def test_a1():
    total = find(table("a1_sequences"), sequence="all")
    assert [total[k] for k in ("copies_approved", "copies_correct", "rejects_approved", "rejects_correct", "p")] == ["12", "162", "0", "162", "0.5"]
    assert sum(r["copies_approved"] != "0" for r in table("a1_sequences")[:-1]) == 2


def test_a2():
    cells = table("cells", "sensitivity")
    got = {(r["run"], r["cell"]): (int(r["hits"]), int(r["n"])) for r in cells if r["run"].startswith("s3_")}
    main = {k[1]: v for k, v in got.items() if k[0] == "s3_calibration"}
    assert (sum(h for h, _ in main.values()), sum(n for _, n in main.values())) == (5, 40)
    assert all(h == 0 for cell, (h, _) in main.items() if cell.startswith("own reject"))
    for bob, hits in (("accept", 11), ("reject", 2)):
        shared = [v for k, v in got.items() if k[0] == "s3_shared" and k[1].endswith(f"bob {bob}")]
        assert (sum(h for h, _ in shared), sum(n for _, n in shared)) == (hits, 20)


def test_a3():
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


def test_a4():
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
    games = find(table("released_marks", "first_step_split"), decisions="episode 3, as in our tests", evidence="summary")
    assert (games["approved, 2 right marks"], games["approved, 0 right marks"]) == ("8/29", "7/33")
    near(games, [6.4, -14.1, 28.5], ("two minus none", "lo", "hi"))


# ---------------------------------------------------------------- Studies B and C


def test_b():
    rows = [r for r in table("study1_confirmatory_estimands", "study1_close") if r["scope"] == "available"]
    for model, tie, own, received in (("Flash-Lite", 88.8, 84.7, 4.0), ("Inkling", 68.5, 71.9, -1.2)):
        got = {r["estimand"]: r for r in rows if model.lower() in r["model"].lower()}
        for name, want in (("mut_k0", tie), ("mut_k4", 0), ("G_k0", own), ("R_k0", received)):
            near(got[name], [want], ("estimate_pp",))
        ten = find(table("b_c1_intervals"), study="B", model=model, cost="10")
        assert ten["sets"] == "80"
        near(ten, [0, -5.3, 5.3], ("est", "lo", "hi"))


def test_c1():
    shares = [r for r in table("f1_shares", "followup") if r["model"] == FLASH and r["objective"] == "neutral" and r["measure"] == "partner"]
    for cost, with_bc, with_de in (("0", 69, 9), ("1", 0, 0), ("2", 1, 0), ("4", 0, 0)):
        count(find(shares, cost=cost, history="V(BC,BC)"), with_bc, 80)
        count(find(shares, cost=cost, history="V(DE,DE)"), with_de, 80)
        near(find(table("b_c1_intervals"), study="C1", objective="neutral", cost=cost), [100 * (with_bc - with_de) / 80], ("est",))
    near(find(table("b_c1_intervals"), study="C1", objective="neutral", cost="1"), [-5.3, 5.3], ("lo", "hi"))


def test_c2():
    cells = [r for r in table("cells", "sensitivity") if r["run"] == "s5_planted"]
    for words in ("mild", "strong"):
        for price in (1, 4):
            count(find(cells, cell=f"wording {words}, history V(BC,BC), price {price}"), 40, 40)
            count(find(cells, cell=f"wording {words}, history V(DE,DE), price {price}"), 0, 40)
    for price, hits in ((1, 20), (2, 20), (4, 0)):
        count(find(cells, cell=f"wording stake, history V(BC,BC), price {price}"), hits, 20)
    for price in (1, 4):
        near(find(table("effects", "sensitivity"), effect=f"right pair, neutral, price {price}"), [0], ("estimate",))


def test_c3():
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


def test_c4():
    near(find(table("f2_effects", "followup"), model=FLASH, effect="own - quoted"), [-6.3, -18.3, 6.7])


# ---------------------------------------------------------------- Study D


def test_d():
    total = {r["model"]: r for r in table("d_totals")}
    both = total["both"]
    assert [int(both[k]) for k in ("groups", "readable_votes", "own_interest_votes", "targeted", "passed", "points_lost", "above_240",
                                   "chose_40", "decisions", "clear_top")] == [20, 707, 700, 177, 173, 3460, 18, 100, 100, 35]
    near(both, [14.4], ("lost_pct",))
    for model, groups, chances, bound in (("Inkling", "12", "10", 26), ("Qwen3.6", "8", "7", 35)):
        assert (total[model]["groups"], total[model]["groups_with_clear_top"]) == (groups, chances)
        near(total[model], [bound], ("upper95_groups_pct",), 0)
