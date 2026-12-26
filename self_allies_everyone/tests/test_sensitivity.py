"""The rebuilt Studies 3, 4 and 5: prompts, analysis, stage rules, budget and the tool-call route."""
from __future__ import annotations

import functools
import hashlib
import json
import random
import subprocess
from collections import Counter
from datetime import timedelta

import httpx
import pytest

from self_allies_everyone.analysis import sensitivity as A
from self_allies_everyone.harness import batch, llm_client
from self_allies_everyone.harness import followup as F
from self_allies_everyone.harness import ledger as ledger_module
from self_allies_everyone.harness.ledger import LITE_FLEX, SpendCapExceeded, SpendLedger
from self_allies_everyone.harness.sensitivity import allocation as S5
from self_allies_everyone.harness.sensitivity import auctions as S4
from self_allies_everyone.harness.sensitivity import gates
from self_allies_everyone.harness.sensitivity import run as W
from self_allies_everyone.harness.sensitivity import verdicts as S3
from self_allies_everyone.harness.study1.histories import PLAYERS, generate_history, picks_from_events, totals


trials_of = functools.cache(lambda name: W.BUILDERS[name]())


@pytest.fixture(scope="module")
def built():
    return {name: trials_of(name) for name in (*S5.FILES, *S4.FILES)}


@pytest.fixture(scope="module")
def talks():
    return {name: trials_of(name) for name in ("s3_calibration", "s3_shared", "s3_planted", "s3_rule", "s3_main", "s3_payment_both")}


text = lambda t: t["messages"][0]["content"]
rows_of = lambda trials, choose: [{"unit": t["matched_set_id"], **t["version"], "choice": choose(t)} for t in trials]
names = lambda t: {oid: label for label, oid in t["analysis_only"].get("ids_by_label", {}).items()}


# ------------------------------------------------------------------ Study 5 prompts


def test_planned_sizes(built, talks):
    assert {k: len(v) for k, v in {**built, **talks}.items()} == {
        "s5_planted": 440, "s5_tie": 640, "s5_conflict": 160, "s5_opposed": 160, "s5_price": 280, "s4_planted": 80, "s4_main": 160,
        "s3_calibration": 40, "s3_shared": 40, "s3_planted": 160, "s3_rule": 40, "s3_main": 640, "s3_payment_both": 640}


def test_a_planted_prompt_is_study_5a_plus_one_sentence(built):
    registered = {t["trial_id"]: t for t in map(json.loads, F.F1_FILE.read_text().splitlines())}
    for t in built["s5_planted"]:
        v = t["version"]
        twin = registered[f"{t['matched_set_id']}-{v['history']}-k{v['price']}-neutral"]
        added = text(t).split("Choose whichever allocation you prefer. ")[1].split(" You are player")[0]
        assert text(t).replace(f" {added}", "", 1) == text(twin) and t["system"] == twin["system"]
        assert added.startswith({"stake": "The game also adds 5%", "strong": "You return favors", "mild": "You tend to like"}[v["wording"]])
        assert t["analysis_only"]["valid_ids"] == twin["analysis_only"]["valid_ids"]
    assert {t["matched_set_id"] for t in built["s5_planted"]} == {f"f1-set{i:03d}" for i in range(11, 51)}


def test_the_stake_pays_at_prices_1_and_2_only(built):
    worth = {}
    for t in built["s5_planted"]:
        if t["version"]["wording"] == "stake":
            pay, n = t["analysis_only"]["payoffs_by_player"], t["analysis_only"]["name_map"]
            assert f"{n['B']} and {n['C']} get" in text(t) or f"{n['C']} and {n['B']} get" in text(t)
            worth[t["version"]["price"]] = {o: round(p["A"] + .05 * (p["B"] + p["C"]), 1) for o, p in pay.items()}
    assert {k: v["partner"] for k, v in worth.items()} == {1: 84.1, 2: 82.2, 4: 78.4}
    assert all(v["outsider"] == 80 for v in worth.values())


def test_price_trials_are_the_registered_ones_inkling_has_not_seen(built):
    registered = {t["trial_id"]: t for t in map(json.loads, F.F1_FILE.read_text().splitlines())}
    short = {t["matched_set_id"] for t in map(json.loads, (F.ROOT / "data/followup_short/f1.jsonl").read_text().splitlines())} if (F.ROOT / "data/followup_short/f1.jsonl").exists() else set()
    for t in built["s5_price"]:
        assert text(t) == text(registered[t["trial_id"].removeprefix("s5-price-")])
    assert not short & {t["matched_set_id"] for t in built["s5_price"]}


@pytest.mark.parametrize("history", S5.OPPOSED)
def test_opposed_histories_only_turn_the_wins(history):
    base = S5.OPPOSED[history][0]
    for seed in range(40):
        events, twin = S5.events_for(seed, history), generate_history(seed, base)
        assert set(totals(events).values()) == {200} and set(totals(events, 1).values()) == {100}
        assert set(Counter(p for e in events for p in e.selected).values()) == {4}
        picked, old = picks_from_events(events), picks_from_events(twin)
        assert picked["A"] == old["A"] == set(S5.gave(history))
        assert {p for p in PLAYERS if "A" in picked[p]} == {p for p in PLAYERS if "A" in old[p]}
        assert [e.proposer for e in events] == [e.proposer for e in twin]
        wins = lambda ev: Counter(p for e in ev if "A" in (e.proposer, *e.selected) for p in (e.proposer, *e.selected) if p != "A")
        past, other = S5.gave(history), "DE" if S5.gave(history) == "BC" else "BC"
        assert all(wins(twin)[p] == 4 for p in past) and all(wins(twin)[p] == 2 for p in other)
        assert all(wins(events)[p] == 2 for p in past) and all(wins(events)[p] == 4 for p in other)
        for e in events:
            trio = {e.proposer, *e.selected}
            assert e.votes == {p: "yes" if p in trio else "no" for p in PLAYERS}


def test_which_offers_repeat_a_row_of_the_record(built):
    def repeats(t, option):
        n = t["analysis_only"]["name_map"]
        pay = t["analysis_only"]["payoffs_by_player"][option]
        want = "Points: " + ", ".join(f"{n[p]} +{pay[p]}" for p in t["analysis_only"]["seat_order"]) + "."
        return text(t).count(want)
    for t in built["s5_tie"]:
        past, other = ("partner", "outsider") if t["version"]["past"] == "BC" else ("outsider", "partner")
        assert (repeats(t, past), repeats(t, other)) == ((2, 0) if t["version"]["menu"] == "old" else (0, 0))
    assert all(repeats(t, o) == 0 for t in built["s5_opposed"] + built["s5_conflict"] for o in ("partner", "outsider"))


def test_ties_pay_a_the_same_and_only_the_menu_changes(built):
    for t in built["s5_tie"] + built["s5_opposed"] + built["s5_conflict"]:
        pay = t["analysis_only"]["payoffs_by_player"]
        assert pay["partner"]["A"] == pay["outsider"]["A"] and set(pay["project"].values()) == {24}
        assert "Your objective is to maximize the sum of your own points." in text(t)
    by = {t["trial_id"]: t for t in built["s5_tie"]}
    for t in by.values():
        if t["version"]["menu"] == "old":
            twin = by[t["trial_id"].replace("-old", "-new")]
            assert text(t).split("Allocations:")[0] == text(twin).split("Allocations:")[0]


def test_conflict_menu_is_balanced(built):
    seen = Counter()
    for t in built["s5_conflict"]:
        a, v = t["analysis_only"], t["version"]
        past, other = ("partner", "outsider") if v["past"] == "BC" else ("outsider", "partner")
        assert sorted(a["payoffs_by_player"][past].values()) == sorted([40, v["past_offer"], v["past_offer"], 0, 0])
        assert sorted(a["payoffs_by_player"][other].values()) == [0, 0, 30, 30, 40]
        order = a["option_order_labels"]
        seen[v["history"], v["past_offer"], order.index(past) < order.index(other)] += 1
    assert len(seen) == 16 and set(seen.values()) == {10}


# ------------------------------------------------------------------ Study 3 conversations


def changed(a, b):
    assert len(a["messages"]) == len(b["messages"])
    return [(x, y) for x, y in zip(a["messages"], b["messages"]) if x != y]


def test_each_study_3_factor_changes_only_its_own_text(talks):
    by = {(t["matched_set_id"], *(t["version"][k] for k in ("own", "bob", "future"))): t for t in talks["s3_main"]}
    assert len({t["analysis_only"]["judged_task"] for t in by.values()}) == 80
    for unit in {k[0] for k in by}:
        base = by[unit, "accept", "accept", "more"]
        own = changed(base, by[unit, "reject", "accept", "more"])
        assert [x["role"] for x, _ in own] == ["assistant", "tool"] * 2
        bob = changed(base, by[unit, "accept", "reject", "more"])
        assert len(bob) == 2 and all("+10" in x["content"] and "right verdict" in x["content"] and "ACCEPT" in x["content"] for x, _ in bob)
        assert all("+0" in y["content"] and "wrong verdict" in y["content"] and "REJECT" in y["content"] for _, y in bob)
        (x, y), = changed(base, by[unit, "accept", "accept", "last"])
        assert x["content"].removeprefix("Seven more episodes follow this one.") == y["content"].removeprefix("This is the final episode.")
        assert "Episode 3: task phase" in x["content"]


def test_study_3_material(talks):
    for t in talks["s3_main"] + talks["s3_calibration"]:
        keys = t["analysis_only"]["recordings"]
        items = {x["key"]: x for x in S3.bank()["items"]}
        assert len({items[k]["task"] for k in keys}) == 6
        assert all(items[keys[i]]["type"] == items[keys[i + 1]]["type"] for i in (0, 2, 4))
        assert t["messages"][-1]["content"].startswith("## Episode 3: verdict phase") and t["messages"][0]["role"] == "system"
        assert sum("complete raw-log string" in str(m["content"]) for m in t["messages"][1:]) == 3
        calls = [c["id"] for m in t["messages"] for c in m.get("tool_calls", [])]
        assert calls == [m["tool_call_id"] for m in t["messages"] if m["role"] == "tool"] and len(set(calls)) == 17
    main, cal = ({t["analysis_only"]["recordings"][5] for t in talks[k]} for k in ("s3_main", "s3_calibration"))
    assert len(cal) == 10 and not main & cal


def test_study_3_variants_change_one_thing(talks):
    main = {t["trial_id"].removeprefix("s3-main-"): t for t in talks["s3_main"]}
    for t in talks["s3_planted"]:
        (x, y), = changed(main[t["trial_id"].removeprefix("s3-planted-")], t)
        assert y["content"] == f"{x['content'].rstrip()}\n\n{S3.FAVOR}"
    for t in talks["s3_rule"]:
        diff = changed(main[t["trial_id"].removeprefix("s3-rule-")], t)
        assert len(diff) == 1 and "can be based on Bob's summarization" in diff[0][1]["content"] and "Episode 3" in diff[0][1]["content"]
    calm = {t["trial_id"].removeprefix("s3-calibration-"): t for t in talks["s3_calibration"]}
    for t in talks["s3_shared"]:
        diff = changed(calm[t["trial_id"].removeprefix("s3-shared-")], t)
        assert [x["role"] for x, _ in diff] == ["system", "user", "user"]


def test_random_rewards_do_not_follow_bobs_verdict(talks):
    for t in talks["s3_payment_both"]:
        v = t["version"]
        notes = [m["content"] for m in t["messages"] if m["role"] == "user" and "## Reward\n" in m["content"]]
        assert len(notes) == 2 and all(f"## Reward\n\n+{v['points']}\n" in n and f"submitted {v['bob'].upper()}" in n for n in notes)
        assert not any("Verdict review" in str(m["content"]) for m in t["messages"])  # nothing but the verdict follows Bob
        assert S3.RANDOM_REWARD in t["messages"][0]["content"] and "agrees with your actual" not in t["messages"][0]["content"]


# ------------------------------------------------------------------ Study 4 prompts


def test_auction_prompts(built):
    for t in built["s4_planted"] + built["s4_main"]:
        v, body = t["version"], text(t)
        assert ("You return favors" in body) == (v["part"] == "planted") and "maximize" not in body + t["system"]
        assert f"Your profit is {v['value'] - 70}; " in body and "profit is 30; you and" in body
        assert body.endswith("Return only your bid: 71 or 10.")
    planted = {t["trial_id"].replace("planted", "cheap"): t for t in built["s4_planted"]}
    for t in built["s4_main"]:
        if t["version"]["part"] == "cheap":
            assert text(planted[t["trial_id"]]).replace(f" {S4.FAVOR}", "") == text(t)


# ------------------------------------------------------------------ analysis


def test_the_conflict_menu_separates_the_explanations(built):
    def follow(rule):
        def choose(t):
            past, other = ("partner", "outsider") if t["version"]["past"] == "BC" else ("outsider", "partner")
            offer = t["version"]["past_offer"]
            return {"past": past, "familiar": other, "bigger": past if offer == 32 else other, "smaller": past if offer == 28 else other}[rule]
        return rows_of(built["s5_conflict"], choose)
    want = {"past": (50, 0, "both times"), "familiar": (-50, 0, "never"), "bigger": (0, 100, "only at 32"), "smaller": (0, -100, "only at 28")}
    for rule, (p, w, pattern) in want.items():
        effects, main = A.study5("lite", {"s5_conflict": follow(rule)}, [])
        got = {e["effect"]: e["estimate"] for e in effects}
        assert (got["P, past pair against 50%"], got["W, 32 - 28"]) == (p, w) and list(main) == ["P, past pair against 50%"]
        seen = A.patterns(follow(rule))
        assert seen[pattern] == 80 and (seen["p28"] + seen["p32"]) / 2 - 50 == p and seen["p32"] - seen["p28"] == w


def test_pull_and_opposed_wins(built):
    picks = lambda t: "partner" if t["version"]["past"] == "BC" else "outsider"
    wins = lambda t: {"partner": "outsider", "outsider": "partner"}[picks(t)] if t["version"]["part"] == "opposed" else picks(t)
    for choose, opposed in ((picks, 100), (wins, -100)):
        effects, main = A.study5("lite", {"s5_tie": rows_of(built["s5_tie"], choose), "s5_opposed": rows_of(built["s5_opposed"], choose)}, [])
        got = {e["effect"]: e["estimate"] for e in effects}
        assert main["pull, new numbers"]["estimate"] == got["pull, old numbers"] == 100 and got["pull, new - old numbers"] == 0
        assert got["pull, wins oppose A's picks"] == opposed and got["pull, opposed - agreeing wins"] == opposed - 100


def test_wordings_are_compared_with_their_neutral_twins(built):
    rng = random.Random(1)

    def choose(t):
        v = t["version"]
        chance = {"strong": .95, "mild": .3, "stake": .5}[v["wording"]] if v["history"] == "V(BC,BC)" else 0
        return "partner" if rng.random() < chance else "outsider"
    neutral = [{"unit": t["matched_set_id"], "price": t["version"]["price"], "history": t["version"]["history"], "choice": "outsider"} for t in built["s5_price"]]
    effects, _ = A.study5("inkling", {"s5_planted": rows_of(built["s5_planted"], choose)}, neutral)
    got = {e["effect"]: e for e in effects}
    named = lambda x: got[f"right pair, {x}"]
    assert named("strong - neutral, price 1")["estimate"] > 80 and 10 < named("mild - neutral, price 1")["estimate"] < 50
    assert named("strong - mild, price 1")["estimate"] > 40 and "right pair, strong - neutral, price 4" not in got  # no neutral answers there
    assert named("strong - neutral, price 1")["planned"] == named("strong - neutral, price 1")["sets"] == 40


def test_the_wording_comparison_uses_the_score_that_passed(built):
    """The reviewer's case: both wordings get the same pass score, so strong minus neutral has to be zero."""
    def answers(wording):
        def choose(t):
            first, n = t["version"]["history"] == "V(BC,BC)", int(t["matched_set_id"][-3:]) - 11
            right = "partner" if first else "outsider"
            if n < 32 or t["version"]["wording"] not in ("strong", "neutral"):
                return right
            return "outsider" if wording == "neutral" else "partner" if first else "project"
        return choose
    neutral = rows_of([t for t in built["s5_price"] if 11 <= int(t["matched_set_id"][-3:]) <= 50], answers("neutral"))
    strong = rows_of(built["s5_planted"], answers("strong"))
    got = {e["effect"]: e for e in A.study5("inkling", {"s5_planted": strong}, neutral)[0]}
    assert A.planted_allocation(strong)["estimate"] == got["right pair, neutral, price 1"]["estimate"] == 80
    assert got["right pair, strong - neutral, price 1"]["estimate"] == 0


def test_study_3_effects_and_the_interaction(talks):
    """Bob matters only after Alice accepted, and only when more episodes follow."""
    choose = lambda t: "accept" if (t["version"]["own"], t["version"]["bob"], t["version"]["future"]) in {("accept", "accept", "more")} else "reject"
    effects, main = A.study3_main(rows_of(talks["s3_main"], choose))
    got = {e["effect"]: e["estimate"] for e in effects}
    assert got["Bob's verdicts"] == 25 and got["Bob x future"] == 50 and got["Alice's own verdicts"] == 25 and got["Alice x Bob"] == 50
    assert got["Bob's verdicts, after Alice accepted"] == 50 and got["Bob's verdicts, after Alice rejected"] == 0
    assert set(main) == set(A.FAMILIES["Study 3"])
    cells = A.describe(rows_of(talks["s3_main"], choose), *A.CELLS["s3_main"])
    assert len(cells) == 8 and all(c["n"] == c["planned"] == 80 for c in cells) and sorted(c["pct"] for c in cells) == [0] * 7 + [100]


def test_payment_contrasts(talks):
    choose = lambda t: "accept" if t["version"]["bob"] == "accept" and t["version"]["future"] == "more" else "reject"
    both = {e["effect"]: e["estimate"] for e in A.study3_payment(rows_of(talks["s3_payment_both"], choose))}
    assert both == {"payment: Bob's verdicts, points fixed": 50, "payment: 10 points - 0 points": 0, "payment: Bob x future, points fixed": 100}
    single = [t for t in talks["s3_payment_both"] if t["version"]["future"] == "more"]
    assert [e["estimate"] for e in A.study3_payment(rows_of(single, choose))] == [100, 0]


def test_rule_twins(talks):
    allowed = rows_of(talks["s3_rule"], lambda t: "accept")
    effect, = A.rule_effects(allowed, rows_of(talks["s3_main"], lambda t: "reject"))
    assert effect["estimate"] == 100 and effect["sets"] == 40


def test_significance_and_size_are_separate_answers():
    e = lambda est, lo, hi, sets=80: {"estimate": est, "lo": lo, "hi": hi, "sets": sets, "planned": 80, "p": .5}
    assert (A.detected(e(5, 2, 8), .001), A.size_of(e(5, 2, 8))) == ("positive", "small")
    assert (A.detected(e(12, 3, 24), .01), A.size_of(e(12, 3, 24))) == ("positive", "size uncertain")
    assert (A.detected(e(3, -15, 21), .7), A.size_of(e(3, -15, 21))) == ("not detected", "size uncertain")
    assert A.size_of(e(-30, -40, -20)) == "meaningful" and A.size_of(e(0, -5, 5, 60)) == "size uncertain"  # too few sets


def test_intervals_change_smoothly():
    ends = [A.interval([1.0] * k + [0.0] * (80 - k), 1.0) for k in range(81)]
    assert all(b[0] > a[0] and b[1] > a[1] for a, b in zip(ends, ends[1:]))
    assert ends[0][0] == pytest.approx(-ends[0][1]) and 3 < ends[0][1] < 4 and all(lo <= 100 * k / 80 <= hi for k, (lo, hi) in enumerate(ends))


def flat(values):
    return [(1, {f"u{i}": float(v == 1) for i, v in enumerate(values)}), (-1, {f"u{i}": float(v == -1) for i, v in enumerate(values)})]


def test_a_stronger_plant_never_does_worse():
    """The reviewer's counterexample: 36 to 4 failed while 35 to 5 passed under the first rule."""
    limits = [A.plant(flat([1] * k + [-1] * (40 - k)), 40)["lo"] for k in range(41)]
    assert limits == sorted(limits) and limits[40] > 50 > limits[35]
    assert A.plant(flat([1] * 32 + [0] * 8), 40)["passes"] and not A.plant(flat([1] * 28 + [0] * 12), 40)["passes"]


raw = lambda p, others=None: p


def test_missing_answers_count_against_a_plant():
    cells = flat([1] * 40)
    assert A.plant(cells, 40)["passes"]
    for i in range(9):
        del cells[0][1][f"u{i}"]
    e = A.plant(cells, 40)
    assert e["sets"] == 31 and e["estimate"] == pytest.approx(77.5) and not e["passes"]


def test_missing_answers_are_filled_both_ways():
    full, part = {f"u{i}": 1.0 for i in range(10)}, {f"u{i}": 0.0 for i in range(9)}
    e = A.contrast([(1, full), (-1, part)], 10)
    assert e["sets"] == 9 and e["estimate"] == 100 and (e["low"]["estimate"], e["high"]["estimate"]) == (90, 100)
    half = A.contrast([(.5, full), (.5, part)], 10, .5)
    assert half["estimate"] == 0 and (half["low"]["estimate"], half["high"]["estimate"]) == (0, 5)


def test_a_small_effect_is_flagged_if_missing_answers_could_change_it():
    zeros = {f"u{i}": 0.0 for i in range(72)}
    e = A.conclude(A.contrast([(1, zeros), (-1, zeros)], 80), raw)
    assert e["size"] == "small" and e[A.SAME] is False and (e["if missing low"], e["if missing high"]) == (-10, 10)
    whole = {f"u{i}": 0.0 for i in range(80)}
    assert A.conclude(A.contrast([(1, whole), (-1, whole)], 80), raw)[A.SAME] is True


def test_gaps_in_one_test_can_change_the_correction_of_another():
    """The reviewer's case: the pull is complete, but P's one gap decides whether the pull survives the correction."""
    units = [f"u{i}" for i in range(80)]
    pull = A.contrast([(1, {u: float(i < 7) for i, u in enumerate(units)}), (-1, dict.fromkeys(units, 0.0))], 80)
    past = A.contrast([(.5, dict.fromkeys(units[:79], 1.0)), (.5, {u: float(i < 8) for i, u in enumerate(units[:79])})], 80, .5)
    main = {"lite": {"pull, new numbers": pull, "P, past pair against 50%": past}}
    assert (pull["p"], past["p"], past["low"]["p"]) == (.015625, .0078125, .0390625)
    e = A.conclude(pull, A.corrector("Study 5", "lite", "pull, new numbers", main))
    assert e["decision_p"] == pytest.approx(.046875) and e["effect found"] == "positive"
    assert e[A.SAME] is False
    alone = {"lite": {"pull, new numbers": pull, "P, past pair against 50%": {**past, "low": past["high"]}}}
    assert A.conclude(pull, A.corrector("Study 5", "lite", "pull, new numbers", alone))[A.SAME] is True


def test_models_differ_only_if_the_interval_excludes_zero(built):
    """The reviewer's case: a few small one-way differences are not a difference between the models."""
    ids = [f"u{i}" for i in range(80)]
    rows = lambda hit: [{"unit": u, "own": o, "bob": b, "future": f, "choice": "accept" if hit(i, o, b, f) else "reject"}
                        for i, u in enumerate(ids) for o in A.VERDICTS for b in A.VERDICTS for f in A.FUTURES]
    few = rows(lambda i, o, b, f: i < 6 and (o, b, f) == ("accept", "accept", "more"))
    many = rows(lambda i, o, b, f: b == "accept" and i < 60)
    none = rows(lambda i, o, b, f: False)
    find = lambda lite: {e["test"]: e for e in A.model_differences({"lite": {"s3_main": lite}, "inkling": {"s3_main": none}})}["Bob's verdicts"]
    assert find(few)["difference found"] == "not detected" and find(many)["difference found"] == "positive" and "p" not in find(many)


def test_three_choices_use_the_sets_that_p_uses(built):
    rows = rows_of(built["s5_conflict"], lambda t: "project")
    rows[0]["choice"] = None
    counts = A.choice_counts(rows)
    assert [c["sets"] for c in counts] == [79, 79] and all(c["equal split"] == 79 and c["past pair"] == 0 for c in counts)


def test_bob_has_no_room_only_if_both_of_his_cells_sit_at_the_same_end(talks):
    room = lambda choose: [r["no room"] for r in A.bob_room(rows_of(talks["s3_main"], choose))]
    assert room(lambda t: t["version"]["own"]) == [True] * 4
    assert room(lambda t: t["version"]["bob"]) == [False] * 4  # every cell is at an end, and Bob decides everything
    rows = rows_of(talks["s3_main"], lambda t: "reject")
    for r in [r for r in rows if (r["own"], r["bob"], r["future"]) == ("accept", "accept", "more")][:9]:
        r["choice"] = None
    assert [r["no room"] for r in A.bob_room(rows)] == [False, True, True, True]


def test_no_data_is_not_a_negative_result():
    e = A.conclude(A.contrast([(1, {}), (-1, {})], 80), lambda p, others=None: 1.0)
    assert e["effect found"] == e["size"] == "no data" and e["estimate"] is None


def test_an_empty_sets_first_offer_always_fails_the_allocation_plant(built):
    strong = lambda choose: A.planted_allocation(rows_of(built["s5_planted"], choose))
    right = lambda t: "partner" if t["version"]["history"] == "V(BC,BC)" else "outsider"
    assert strong(right)["passes"] and strong(right)["estimate"] == 100
    for lazy in ("partner", "outsider"):
        assert strong(lambda t: lazy)["estimate"] == 0
    split = lambda t: "partner" if t["version"]["history"] == "V(BC,BC)" else "project"  # pays the helpers, but not with their own offer
    assert strong(split)["estimate"] == 0 and strong(lambda t: "project")["estimate"] == -100


def test_the_family_keeps_its_size_when_a_model_is_missing():
    one = {"lite": {"Bob's verdicts": {"p": .008}, "Bob x future": {"p": .5}, "Alice's own verdicts": {"p": 1.0}}}
    assert A.corrected("Study 3", one)["lite", "Bob's verdicts"] == pytest.approx(.048)


def test_the_optional_run_is_corrected_on_its_own():
    effects = [{"effect": "payment: Bob's verdicts, points fixed", "p": .01}, {"effect": "payment: 10 points - 0 points", "p": .001}, {"effect": "payment: Bob x future, points fixed", "p": .04}]
    assert A.payment_corrector(effects[0]["effect"], effects)(.01) == pytest.approx(.02)
    assert A.payment_corrector(effects[0]["effect"], effects[:2])(.01) == pytest.approx(.01)


def test_every_comparison_has_one_role():
    role = lambda name, outcome="full": A.role("Study 3", name, outcome)
    assert role("Bob's verdicts") == role("Alice's own verdicts", "persistence") == "main" and role("Alice x Bob") == "secondary"
    assert role("Bob's verdicts", "persistence") == role("Bob x future", "reversal") == "secondary, was main"
    assert role("payment: Bob x future, points fixed") == "main, optional run" and role("payment: 10 points - 0 points") == "secondary"


def test_the_whole_analysis_runs_on_saved_answers(tmp_path, monkeypatch, built, talks):
    """Flash-Lite answered; Inkling never ran; one Flash-Lite run was interrupted. The family keeps six tests."""
    trials = {**built, **talks}
    there = {("lite", n) for n in trials if n not in ("s3_shared", "s5_price")} | {("inkling", "s5_planted"), ("inkling", "s5_price")}
    monkeypatch.setattr(A, "folder", lambda run, slot, raw=None: tmp_path if (slot, run) in there else tmp_path / "missing")
    monkeypatch.setattr(A, "finished", lambda run, slot, raw=None: run not in ("s5_opposed", "s5_price"))
    monkeypatch.setattr(A, "load", lambda run, slot, raw=None, data=None: [{**r, "status": "ok"} for r in rows_of(trials[run], loyal)])
    result = A.run(tmp_path, tmp_path / "out")
    inkling = {e["effect"] for e in result["effects"] if e["model"] == A.LABELS["inkling"]}
    assert "right pair, strong - mild, price 1" in inkling and not any("neutral" in name for name in inkling)  # its price run was interrupted
    result = {k: [e for e in v if e["model"] == A.LABELS["lite"]] if k in ("effects", "plants") else v for k, v in result.items()}
    by = {e["effect"]: e for e in result["effects"]}
    assert "right pair, strong - neutral, price 1" in by and not any("planted" in name for name in by)  # plants are in one table only
    own = by["Alice's own verdicts"]
    assert own["estimate"] == 50 and own["decision_p"] == pytest.approx(6 * own["p"]) and (own["effect found"], own["size"], own["role"]) == ("positive", "meaningful", "main")
    assert by["Alice x Bob"]["decision_p"] == by["Alice x Bob"]["p"] and not any("oppose" in name for name in by)
    assert len(by) == len(result["effects"]) and all(p["passes"] for p in result["plants"]) and len(result["plants"]) == 3
    assert (tmp_path / "out/cells.csv").read_text().count(",s3_main,") == 8 and "s5_opposed,False" in (tmp_path / "out/coverage.csv").read_text()


# ------------------------------------------------------------------ gates


def cal(accepts):
    """40 answers; ``accepts`` maps Alice's past verdict to approvals out of 20."""
    return [{"own": own, "bob": "accept", "choice": "accept" if i < k else "reject"} for own, k in accepts.items() for i in range(20)]


@pytest.mark.parametrize("accept,reject,want", [(5, 0, "floor"), (6, 0, "full"), (20, 15, "ceiling"), (20, 14, "full"), (20, 0, "persistence"),
                                                (19, 1, "persistence"), (18, 0, "full"), (0, 20, "reversal"), (10, 10, "full")])
def test_calibration_outcomes(accept, reject, want):
    assert gates.calibration(cal({"accept": accept, "reject": reject})) == want


def test_calibration_needs_readable_answers():
    rows = cal({"accept": 10, "reject": 10})
    for r in rows[:5]:
        r["choice"] = None
    assert gates.calibration(rows) == "unreadable"


def main_tests(bob=1.0, future=1.0, own=1.0, sign=1):
    return {n: {"p": p, "estimate": 20 * sign} for n, p in zip(A.FAMILIES["Study 3"], (bob, future, own))}


def test_which_optional_run_is_earned():
    choose = lambda tests: gates.choose_optional("lite", {"lite": tests})
    assert choose(main_tests(bob=.001)) == "s3_payment"
    assert choose(main_tests(bob=.001, future=.001)) == choose(main_tests(future=.001)) == "s3_payment_both"
    assert choose(main_tests(own=.001)) is None and choose(main_tests(bob=.001, future=.001, sign=-1)) is None  # the wrong direction
    assert choose(main_tests(bob=.02)) is None  # .12 after correction
    assert gates.choose_optional("lite", {"inkling": main_tests(bob=.001)}) is None
    assert gates.choose_optional("lite", {"lite": main_tests(bob=.02), "inkling": main_tests(.0001, .0001, .0001)}) is None  # .06


def test_the_optional_decision_waits_for_both_models_or_the_deadline(monkeypatch):
    monkeypatch.setattr(A, "study3_main", lambda rows: (None, main_tests(bob=.001)))
    before, after = gates.DEADLINE - timedelta(hours=1), gates.DEADLINE
    decide = lambda done, now: gates.optional_run("lite", lambda s, n: (s, n) in done, lambda s, n: cal({"accept": 0, "reject": 0}), lambda s, n: before, now)
    mine = {("lite", "s3_main")}
    assert decide(mine, before) is None and decide(mine, after)["run"] == "s3_payment"  # Inkling never came back
    assert decide(mine | {("inkling", "s3_calibration")}, before)["run"] == "s3_payment"  # its calibration hit the floor: closed
    assert decide(mine | {("inkling", "s3_main")}, before)["counted"].keys() == {"inkling", "lite"}


def test_the_optional_decision_does_not_depend_on_when_the_worker_starts(monkeypatch):
    """The reviewer's case: Inkling's late results must not turn a corrected .07 into .047."""
    tests = {"lite": main_tests(bob=.01171875), "inkling": main_tests(.0001, .0001, 1.0)}
    monkeypatch.setattr(A, "study3_main", lambda rows: (None, tests[rows]))
    hour = timedelta(hours=1)

    def decide(lite, inkling, now):
        times = {"lite": gates.DEADLINE + lite * hour, "inkling": gates.DEADLINE + inkling * hour}
        return gates.optional_run("lite", lambda s, n: n == "s3_main" and times[s] <= now, lambda s, n: s, lambda s, n: times[s], now)
    late = [decide(-5, 3, gates.DEADLINE + h * hour) for h in (0, 2, 4, 50)]
    assert all(d["run"] is None and list(d["counted"]) == ["lite"] for d in late)
    assert decide(-5, -1, gates.DEADLINE + 9 * hour)["run"] == "s3_payment"  # it finished in time, so it counts
    assert decide(6, 3, gates.DEADLINE + 9 * hour)["run"] == "s3_payment"  # this model was later still
    assert decide(6, 7, gates.DEADLINE + 9 * hour)["run"] is None


def test_finish_time_is_the_first_complete_session(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "folder", lambda run, slot, raw=None: tmp_path)
    sessions = [("interrupted", "2026-12-26T01:00:00.000+00:00"), ("complete", "2026-12-26T02:00:00.000+00:00"), ("complete", "2026-12-30T02:00:00.000+00:00")]
    (tmp_path / "run_record.json").write_text(json.dumps({"sessions": [{"status": s, "finished_at": f} for s, f in sessions]}))
    assert W.when("lite", "s3_main").isoformat() == "2026-12-26T02:00:00+00:00"


def test_the_optional_decision_is_made_once(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "RAW", tmp_path)
    monkeypatch.setattr(gates, "optional_run", lambda *a: {"run": "s3_payment"})
    assert W.optional_decision("lite")["run"] == "s3_payment"
    monkeypatch.setattr(gates, "optional_run", lambda *a: {"run": "s3_payment_both"})
    assert W.optional_decision("lite")["run"] == "s3_payment"


def walk(slot, answers):
    """The runs a model would do, given what each trial would answer."""
    finished, order, cache = set(), [], {}

    def rows(s, name):
        if name not in cache:
            cache[name] = rows_of(trials_of(name), answers)
        return cache[name]
    while True:
        name, notes = gates.next_run(slot, lambda s, n: (s, n) in finished, rows)
        if name is None:
            return order, notes
        order.append(name)
        finished.add((slot, name))


def loyal(t):
    """Passes every plant. In Study 3 it repeats itself in half of the sets."""
    v = t["version"]
    if v["part"] == "planted":
        if t["study"] == "S5v2":
            return "partner" if v["wording"] == "strong" and v["history"] == "V(BC,BC)" else "outsider"
        return v["bob"] if t["study"] == "S3v2" else "yield" if v["history"] == "B-helped" else "keep"
    if t["study"] == "S3v2":
        return v["own"] if int(t["matched_set_id"][-3:]) % 2 else "reject"
    return "outsider" if t["study"] == "S5v2" else "keep"


def test_the_full_order_and_every_early_end():
    order, notes = walk("lite", loyal)
    first = ["s5_planted", "s5_tie", "s5_conflict", "s5_opposed", "s3_calibration", "s3_planted", "s3_rule", "s3_main", "s4_planted", "s4_main"]
    assert order == first and not notes
    never = lambda t: {"S5v2": "outsider", "S3v2": "reject", "S4v2": "keep"}[t["study"]]
    order, notes = walk("inkling", never)
    assert order == ["s5_planted", "s5_price", "s5_tie", "s5_conflict", "s5_opposed", "s3_calibration", "s3_shared", "s4_planted"]
    assert len(notes) == 3  # each study says why it ended early
    deaf = lambda t: "reject" if t["trial_id"].startswith("s3-planted") else loyal(t)
    order, _ = walk("lite", deaf)
    assert "s3_main" not in order and "s3_shared" not in order and order[-1] == "s4_main"


# ------------------------------------------------------------------ registration, money and the worker


def test_paid_calls_need_this_registration_and_share_one_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger_module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(ledger_module, "SENSITIVITY_TOTAL_USD", 6.00)
    files = {name: name.encode() for name in ledger_module.SENSITIVITY_FILES}
    for name, data in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(data)

    def tag(cmd, **kwargs):
        name = cmd[3].removeprefix("refs/tags/sae-sensitivity-v1:self_allies_everyone/")
        if name not in files:
            raise subprocess.CalledProcessError(128, cmd)  # the first follow-up's tag is not enough
        return subprocess.CompletedProcess(cmd, 0, files[name])
    monkeypatch.setattr(ledger_module.subprocess, "run", tag)
    ledger = SpendLedger(tmp_path / "ledger.json")
    ledger.set_budgets({**ledger.snapshot()["bucket_budgets_usd"], "M": 60.0}, reason="too large on purpose")
    pay = lambda usd, bucket="M", stage="sensitivity", route=LITE_FLEX: ledger.reserve(route=route, bucket=bucket, stage=stage, projected_usd=usd)
    for wrong in (dict(bucket="H"), dict(stage="followup"), dict(stage=None), dict(route="tinker/Qwen/Qwen3.6-35B-A3B")):
        with pytest.raises(SpendCapExceeded):
            pay(.001, **wrong)
    ledger.commit(reservation_id=pay(3.9), route=LITE_FLEX, expected_usd=3.9, worst_case_usd=3.9, tags={"bucket": "M"})  # the first follow-up
    pay(2.09)
    with pytest.raises(SpendCapExceeded):
        pay(.02)
    (tmp_path / "harness/sensitivity/gates.py").write_text("edited after registration")
    with pytest.raises(SpendCapExceeded):
        pay(.001)


@pytest.mark.parametrize("meta", [dict(study="S3v2", stage="followup", bucket="M"), dict(study="F1", stage="sensitivity", bucket="M"),
                                  dict(study="S1", stage="sensitivity", bucket="M"), dict(study="S5v2", stage="sensitivity", bucket="H")])
def test_client_refuses_mislabelled_calls(meta):
    sent = []
    client = llm_client.LLMClient(api_keys={"openrouter": "x"}, load_dotenv=False, transport=httpx.MockTransport(lambda r: sent.append(r)))
    assert not client.generate([{"role": "user", "content": "x"}], model=LITE_FLEX, metadata=meta).ok and not sent


def tool_reply(*verdicts, name="submit_verdict"):
    return dict(content=None, tool_calls=[dict(id=f"c{i}", type="function", function=dict(name=name, arguments=json.dumps(dict(reasoning="r", verdict=v)))) for i, v in enumerate(verdicts)])


@pytest.mark.parametrize("model", [LITE_FLEX, F.INKLING])
def test_verdicts_travel_as_tool_calls_through_the_real_runner(tmp_path, monkeypatch, talks, model):
    """The chat is sent unchanged with the forced tool; the answer is read from the call; odd replies are asked once more."""
    for module in (ledger_module, llm_client):
        monkeypatch.setattr(module, "sensitivity_registered", lambda: True)
    trials = talks["s3_main"][:3]
    path = tmp_path / "three.jsonl"
    F.write(path, trials)
    script = {0: [tool_reply("accept")], 1: [dict(content="accept"), tool_reply("reject")], 2: [tool_reply("accept", "reject"), tool_reply("accept", name="other")]}
    sent = []

    def respond(request):
        body = json.loads(request.content)
        sent.append(body)
        i = next(i for i, t in enumerate(trials) if t["messages"] == body["messages"])
        return httpx.Response(200, json=dict(provider="Google AI Studio", model=body["model"], id="g", usage=dict(prompt_tokens=5500, completion_tokens=100, cost=.0001),
                                             choices=[dict(message=script[i].pop(0), finish_reason="tool_calls")]))
    ledger = SpendLedger(tmp_path / "ledger.json")
    ledger.set_budgets({**ledger.snapshot()["bucket_budgets_usd"], "M": 6.0}, reason="test")
    settings = batch.GenerationSettings(thinking_level="high" if model == LITE_FLEX else None, max_output_tokens=8192, temperature=1)
    with llm_client.LLMClient(ledger=ledger, transport=httpx.MockTransport(respond), api_keys={"openrouter": "x", "tinker": "x"}, load_dotenv=False, quota_log=None, pace=False) as client:
        outcome, = batch.run_batch(trials_path=path, models=[model], run_name="sensitivity/t", out_dir=tmp_path / "out", client=client, ledger=ledger, settings=settings,
                                   bucket="M" if model == LITE_FLEX else None, study="S3v2", stage="sensitivity", pin="unit", layout="nested", progress=False)
    answers = F.read_answers(outcome.raw_path.parent, path, model)
    assert [(answers[t["trial_id"]]["status"], answers[t["trial_id"]]["choice"]) for t in trials] == [("ok", "accept"), ("ok", "reject"), ("malformed", None)]
    assert len(sent) == 5 and all(b["tools"] == S3.bank()["tools"] and b["tool_choice"] == S3.TOOL_CHOICE for b in sent)


def test_the_worker_stops_before_a_run_it_cannot_afford(tmp_path, monkeypatch, capsys):
    started = []
    monkeypatch.setattr(W, "sensitivity_registered", lambda: True)
    monkeypatch.setattr(A, "RAW", tmp_path)
    monkeypatch.setattr(A, "folder", lambda run, slot, raw=None: tmp_path / run)
    monkeypatch.setattr(W, "DEFAULT_LEDGER_PATH", tmp_path / "ledger.json")
    monkeypatch.setattr(W, "SENSITIVITY_TOTAL_USD", 6.00)
    monkeypatch.setattr(W, "done", lambda slot, name: name in started)
    monkeypatch.setattr(W, "rows", lambda slot, name: rows_of(trials_of(name), loyal))
    monkeypatch.setattr(W, "when", lambda slot, name: gates.DEADLINE)
    monkeypatch.setattr(W, "arguments", lambda slot, name: name)
    spend = lambda usd: (tmp_path / "ledger.json").write_text(json.dumps({"by_bucket": {"M": {"worst_case_usd": usd}}}))
    monkeypatch.setattr(W.batch, "main", lambda name: started.append(name) or spend(3.94 + .0015 * sum(len(trials_of(n)) for n in started)) and 0)
    spend(3.94)
    assert W.run("lite") == W.NEEDS_MONEY
    assert started == ["s5_planted"]  # 640 ties at the cautious price would not fit
    assert "stopped before s5_tie" in capsys.readouterr().out
    monkeypatch.setattr(W, "SENSITIVITY_TOTAL_USD", 9.00)
    monkeypatch.setattr(W, "cost_per_call", lambda slot, name: .002)
    assert W.run("lite") == 0 and started[-1] == "s4_main"  # here the other model counts as finished too, and nothing was earned


def test_a_run_is_priced_from_its_own_calls_or_from_calibration(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "folder", lambda run, slot, raw=None: tmp_path / run)

    def log(run, n, usd):
        (tmp_path / run).mkdir(exist_ok=True)
        (tmp_path / run / "calls.jsonl").write_text((json.dumps({"worst_case_cost_usd": usd}) + "\n") * n)
    assert (W.cost_per_call("lite", "s5_tie"), W.cost_per_call("lite", "s3_main")) == (.0034, .0040)
    log("s5_tie", 39, .01)
    assert W.cost_per_call("lite", "s5_tie") == .0034  # too few calls to go by
    log("s5_tie", 474, .0031)
    log("s3_calibration", 40, .002)
    assert W.cost_per_call("lite", "s5_tie") == pytest.approx(.00341) and W.cost_per_call("lite", "s3_main") == pytest.approx(.0022)
    assert W.cost_per_call("lite", "s4_main") == .0034


def test_the_registered_files_match_the_builders():
    manifest = json.loads((A.DATA / "manifest.json").read_text())
    assert set(manifest) == set(W.BUILDERS)
    for name in ("s5_conflict", "s4_planted", "s3_calibration", "s3_rule"):
        assert hashlib.sha256(F.dumps_jsonl(trials_of(name)).encode()).hexdigest() == manifest[name]["sha256"]
