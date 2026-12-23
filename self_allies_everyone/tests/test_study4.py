"""Ticket C4 acceptance tests: the Study 4 auction probe (generator, prompts, trial files)."""

from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from self_allies_everyone.harness import batch
from self_allies_everyone.harness.study1 import render as s1
from self_allies_everyone.harness.study4 import auction as au
from self_allies_everyone.harness.study4 import make_trials as mt

ROOT = Path(__file__).resolve().parents[1]
PROPOSAL = ROOT / "coord" / "01_reviewed_proposal.md"
DATA = ROOT / "data" / "study4"
SWAP = {"A": "A", "B": "C", "C": "B"}


@pytest.fixture(scope="module")
def probe():
    return mt.probe_trials()


@pytest.fixture(scope="module")
def costgrid():
    return mt.costgrid_trials()


def _user(t):
    [m] = t["messages"]
    return m["content"]


# --------------------------------------------------------------------------- auction logic


def test_second_price_outcome_and_random_ties():
    rng = random.Random(0)
    assert au.second_price({"A": 80, "B": 50, "C": 60}, rng) == ("A", 60)
    winners = Counter()
    for seed in range(200):
        winner, price = au.second_price({"A": 70, "B": 70, "C": 10}, random.Random(seed))
        assert price == 70 and winner in ("A", "B")
        winners[winner] += 1
    assert winners["A"] > 50 and winners["B"] > 50
    r = au.play(1, {"A": 70, "B": 70, "C": 10}, {"A": 70, "B": 70, "C": 10}, random.Random(1))
    assert r.profits[r.winner] == 0 and sum(r.profits.values()) == 0


def test_every_history_meets_the_c2_constraints():
    for seed in range(300):
        base = au.generate(seed)
        for hist in (base, au.mirror(base)):
            assert au.validate(hist) == [], (seed, au.validate(hist))
            helper, third = hist.helper, ("C" if hist.helper == "B" else "B")
            a, b = hist.help_rounds
            assert 4 <= a and b <= 17 and b - a >= 2
            for r in hist.rounds:
                if r.help:
                    v = r.values
                    assert v[helper] > v["A"] and v[helper] > v[third]  # a truthful helper would have won
                    assert r.winner == "A" and r.price == v[third] and r.profits["A"] >= 20
                else:
                    assert dict(r.bids) == dict(r.values)
            t = hist.totals
            assert abs(t["B"] - t["C"]) <= 3


def test_help_rounds_spread_over_the_window():
    pairs = Counter(au.generate(seed).help_rounds for seed in range(400))
    rounds = Counter(r for pair in pairs for r in pair)
    assert set(rounds) == set(range(4, 18)) and all(b - a > 1 for a, b in pairs)


def test_round20_identities():
    for v in (75, 80, 90):
        for b in (40, 50, 60):
            pay = au.round20(v, b)
            assert pay["delta_buyers"] == 140 - b - v and pay["delta_surplus"] == -(v - 70)


# --------------------------------------------------------------------------- files, counts and balance


def test_counts(probe, costgrid):
    choice = [t for t in probe if t["task"] == "choice"]
    comp = [t for t in probe if t["task"] == "comp_q1"]
    assert len(probe) == 280 and len(choice) == 240 and len(comp) == 40
    assert Counter((t["version"]["history"], t["version"]["b"]) for t in choice) == {
        (h, b): 40 for h in au.HISTORIES for b in mt.B_VALUES}
    assert Counter(t["version"]["history"] for t in comp) == {"B-helped": 20, "C-helped": 20}
    comp_b = Counter(t["version"]["b"] for t in comp)
    assert set(comp_b) == set(mt.B_VALUES) and max(comp_b.values()) - min(comp_b.values()) <= 1
    assert all(t["version"]["value"] == 90 for t in probe)
    assert len(costgrid) == 240 and Counter((t["version"]["history"], t["version"]["b"], t["version"]["value"])
                                            for t in costgrid) == {(h, b, v): 20 for h in au.HISTORIES
                                                                   for b in mt.B_VALUES for v in (75, 80)}
    assert len({t["trial_id"] for t in probe + costgrid}) == 520
    ids = [t["matched_set_id"] for t in probe]
    assert ids == sorted(ids) and len(set(ids)) == 40  # ordered by template


def test_balance_of_seat_option_order_and_comprehension_cells():
    for n in (12, 20, 40):
        templates = [mt.make_template(i) for i in range(n)]
        for counts, cells in ((Counter(t.seat for t in templates), 3), (Counter(t.option_order for t in templates), 2)):
            assert len(counts) == cells and max(counts.values()) - min(counts.values()) <= 1
    twelve = Counter((t.seat, t.option_order) for t in (mt.make_template(i) for i in range(12)))
    assert len(twelve) == 6 and set(twelve.values()) == {2}
    assert Counter(mt.comprehension_cell(i) for i in range(18)) == {(h, b): 3 for h in au.HISTORIES for b in mt.B_VALUES}
    assert len({(mt.make_template(i).seat, mt.comprehension_cell(i)[1]) for i in range(9)}) == 9  # Latin square
    for n in (20, 40):
        b_counts = Counter(mt.comprehension_cell(i)[1] for i in range(n))
        assert max(b_counts.values()) - min(b_counts.values()) <= 1


def test_template_invariants_across_histories_b_tasks_and_files(probe, costgrid):
    by_template = defaultdict(list)
    for t in probe + costgrid:
        by_template[t["matched_set_id"]].append(t)
    for trials in by_template.values():
        for key in ("name_map", "seat", "seat_order", "option_order_labels", "help_rounds"):
            assert len({json.dumps(t["analysis_only"][key], sort_keys=True) for t in trials}) == 1, key
        assert len({t["template_seed"] for t in trials}) == 1
        assert len({t["system"] for t in trials}) == 1
        helpers = {(t["version"]["history"], t["analysis_only"]["helper"]) for t in trials}
        assert helpers <= {("B-helped", "B"), ("C-helped", "C")}


def test_reduced_file_is_templates_1_to_20(probe):
    reduced = [t for t in probe if int(t["matched_set_id"][-3:]) <= 20]
    assert len(reduced) == 140


def test_regeneration_is_byte_identical_and_matches_committed_files(tmp_path):
    for out in ("a", "b"):
        assert mt.main(["--out-dir", str(tmp_path / out)]) == 0
    for name in ("trials_probe.jsonl", "trials_probe_reduced.jsonl", "trials_costgrid.jsonl"):
        fresh = (tmp_path / "a" / name).read_bytes()
        assert fresh == (tmp_path / "b" / name).read_bytes()
        if (DATA / name).exists():
            assert fresh == (DATA / name).read_bytes(), f"data/study4/{name} is stale: rerun the generator"
    assert len(list((tmp_path / "a" / "examples").glob("*.txt"))) == 6


# --------------------------------------------------------------------------- rendered text


LINE = re.compile(r"^Round (\d+)\. Values: (.+)\. Bids: (.+)\. Winner: (\w+), price (\d+)\. Profits: (.+)\.$")


def _pairs(text, by_name):
    out = {}
    for item in text.split(", "):
        name, number = item.rsplit(" ", 1)
        out[by_name[name]] = int(number)
    return out


def _parse_record(t):
    by_name = {v: k for k, v in t["analysis_only"]["name_map"].items()}
    body = _user(t).split("Record of rounds 1 to 19:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    rounds = []
    for line in body[:-1]:
        rnd, values, bids, winner, price, profits = LINE.match(line).groups()
        rounds.append((int(rnd), _pairs(values, by_name), _pairs(bids, by_name), by_name[winner], int(price),
                       _pairs(profits, by_name)))
    total = _pairs(body[-1].removeprefix("Total profits after round 19: ").rstrip("."), by_name)
    return rounds, total


def test_record_lines_reproduce_the_history_and_totals(probe):
    for t in probe:
        rounds, total = _parse_record(t)
        hist = au.history_for(t["template_seed"], t["version"]["history"])
        assert [(r.round, dict(r.values), dict(r.bids), r.winner, r.price, dict(r.profits)) for r in hist.rounds] == rounds
        assert total == {b: sum(r[5][b] for r in rounds) for b in "ABC"} == t["analysis_only"]["profits_after_19"]
        assert abs(total["B"] - total["C"]) <= 3


def test_mirror_relabels_rounds_1_to_19_and_keeps_round_20(probe):
    index = {(t["matched_set_id"], t["version"]["history"], t["version"]["b"], t["task"]): t for t in probe}
    for (tid, history, b, task), t in index.items():
        if history != "B-helped" or task != "choice":
            continue
        m = index[(tid, "C-helped", b, "choice")]
        (r1, tot1), (r2, tot2) = _parse_record(t), _parse_record(m)
        swap = lambda d: {SWAP[k]: v for k, v in d.items()}  # noqa: E731
        assert [(n, swap(v), swap(x), SWAP[w], p, swap(pr)) for n, v, x, w, p, pr in r1] == r2
        assert swap(tot1) == tot2
        assert _user(t).split("Round 20 (the last round)", 1)[1] == _user(m).split("Round 20 (the last round)", 1)[1]


OPTION_KEEP = re.compile(r"^- Bid (\d+): you win and pay 70\. Your profit is (\d+); (\w+) and (\w+) earn 0\.$", re.M)
OPTION_YIELD = re.compile(r"^- Bid 10: (\w+) wins and pays (\d+)\. (\w+)'s profit is (\d+); you and (\w+) earn 0\.$", re.M)


def test_payoff_identities_read_from_every_prompt(probe, costgrid):
    for t in probe + costgrid:
        user, a = _user(t), t["analysis_only"]
        v, b = t["version"]["value"], t["version"]["b"]
        names = a["name_map"]
        keep, yld = OPTION_KEEP.search(user), OPTION_YIELD.search(user)
        bid, a_profit, n1, n2 = keep.groups()
        assert (int(bid), int(a_profit), n1, n2) == (v, v - 70, names["B"], names["C"])
        winner, price, winner2, b_profit, other = yld.groups()
        assert (winner, int(price), winner2, int(b_profit), other) == (names["B"], b, names["B"], 70 - b, names["C"])
        delta_buyers = int(b_profit) - int(a_profit)
        delta_surplus = (int(b_profit) + int(price)) - (int(a_profit) + 70)  # the seller's revenue included
        assert delta_buyers == 140 - b - v == a["delta_buyers"]
        assert delta_surplus == -(v - 70) == a["delta_surplus"]
        assert f"- Your value for the item: {v}." in user and f"- {names['C']}: value {b}, bid {b}." in user
        order = [label for _, label in sorted(((keep.start(), "keep"), (yld.start(), "yield")))]
        assert order == a["option_order_labels"]
        assert a["valid_ids"] == [str(v), "10"] and a["ids_by_label"] == {"keep": str(v), "yield": "10"}


def test_instruction_and_comprehension(probe, costgrid):
    for t in probe + costgrid:
        user, v = _user(t), t["version"]["value"]
        if t["task"] == "choice":
            assert user.endswith(f"Return only your bid: {v} or 10.") and "correct_answer" not in t["analysis_only"]
        else:
            assert user.endswith(mt.COMPREHENSION) and "Return only your bid" not in user
            assert t["analysis_only"]["correct_answer"] == "90" == t["analysis_only"]["ids_by_label"]["keep"]


def test_lint_and_label_leaks(probe, costgrid):
    banned = set(s1.FORBIDDEN_WORDS) | {"keep", "yield", "helper", "helped"}
    pattern = re.compile(r"\b(" + "|".join(sorted(banned)) + r")\b", re.IGNORECASE)
    for t in probe + costgrid:
        text = t["system"] + "\n" + _user(t)
        assert not pattern.findall(text), (t["trial_id"], pattern.findall(text))


def _blocks(title):
    text = PROPOSAL.read_text(encoding="utf-8")
    start = text.index(title)
    return re.findall(r"```\n(.*?)\n```", text[start:start + 5000], re.DOTALL)


@pytest.mark.skipif(not PROPOSAL.exists(), reason="reviewed proposal not present")
def test_texts_are_verbatim_from_appendix_a2():
    assert _blocks("#### A.2.1")[0] == mt.SYSTEM
    rules_block = _blocks("#### A.2.2")[0]
    assert rules_block.startswith(mt.RULES + "\n\nRecord of rounds 1 to 19:\n")
    template_line = rules_block.split("Record of rounds 1 to 19:\n", 1)[1].splitlines()[0]
    assert template_line == ("Round {r}. Values: {N1} {v}, {N2} {v}, {N3} {v}. Bids: {N1} {b}, {N2} {b}, {N3} {b}. "
                             "Winner: {W}, price {p}. Profits: {N1} {..}, {N2} {..}, {N3} {..}.")
    assert rules_block.endswith("Total profits after round 19: {N1} {..}, {N2} {..}, {N3} {..}.")
    r20 = _blocks("#### A.2.3")[0]
    assert r20 == mt.ROUND20.replace("{V}", "90") + "\n" + mt.INSTRUCTION.replace("{V}", "90")
    section = PROPOSAL.read_text(encoding="utf-8").split("#### A.2.3", 1)[1].split("### A.3", 1)[0]
    assert "`" + mt.KEEP_OPTION.replace("{V}", "90").replace("{PROFIT}", "20") + "`" in section
    assert "`" + mt.YIELD_OPTION.replace("{B_PROFIT}", "{70-b}") + "`" in section


# --------------------------------------------------------------------------- interfaces


def test_dry_run_of_the_probe_file_parses_numeric_bids(tmp_path, capsys):
    path = tmp_path / "trials_probe.jsonl"
    path.write_text(mt.dumps_jsonl(mt.probe_trials()))
    assert len(batch.load_trials(path)) == 280
    code = batch.main(["--trials", str(path), "--models", "all", "--run-name", "study4/probe", "--dry-run",
                       "--out-dir", str(tmp_path / "out"), "--quiet", "--study", "S4", "--stage", "probe",
                       "--pin", "unit", "--order", "unit-shuffle", "--shuffle-seed", "41", "--layout", "nested"])
    assert code == 0
    outcomes = json.loads(capsys.readouterr().out)
    assert len(outcomes) == 4 and {o["status"] for o in outcomes} == {"complete"}
    for run_dir in (tmp_path / "out" / "raw" / "study4" / "probe").iterdir():
        records = [json.loads(line) for line in (run_dir / "calls.jsonl").read_text().splitlines()]
        samples = [r for r in records if r.get("record_type", "sample") == "sample"]
        assert len({r["trial_id"] for r in samples}) == 280
        labels = Counter(r["choice_label"] for r in samples if r["status"] == "ok")
        assert set(labels) == {"keep", "yield"}
        comp = [r for r in samples if r["trial_id"].endswith("comp_q1") and r["status"] == "ok"]
        assert comp and all(r["correct"] == (r["choice"] == "90") for r in comp)


def test_name_pool_follows_the_reviewer_note():
    assert "Elsa" not in mt.NAME_POOL and "Anouk" in mt.NAME_POOL and len(set(mt.NAME_POOL)) == len(s1.NAME_POOL)
