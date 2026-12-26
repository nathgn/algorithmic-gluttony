"""Independent audit of the actual Study 4 prompts, including examples and matched mirrors.

Run with python self_allies_everyone/proposal/checks/check_study4_pack.py.
Uses only the standard library, proposal, C4 ticket and generated data.
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/study4"
PROPOSAL = (ROOT / "coord/01_reviewed_proposal.md").read_text()
TICKET = (ROOT / "coord/tickets/C4_study4_probe.md").read_text()
APPENDIX = PROPOSAL.split("### A.2 Study 4")[1].split("### A.3 Study 2")[0]
SYSTEM, RULES, FINAL = re.findall(r"```\n(.*?)\n```", APPENDIX, re.S)
WIN, YIELD = re.findall(r"- `(Bid .*?)`", APPENDIX)
QUESTION = re.search(r"`(Do not choose a bid\..*?)`", TICKET)[1]
BANNED = re.search(r"case-insensitive and as whole words: (.*?)\.\n", PROPOSAL, re.S)[1]
FORBIDDEN = set(re.split(r",\s*", BANNED)) | {"outsider", "project", "helper", "keep", "yield"}
NAMES = set("Mara Theo Ines Oren Lila Pavel Rina Soren Tala Umar Vesna Yara "
            "Zane Nico Anouk Kian Dara Hana Bram Cleo Femi Gita Jonas Milo".split())
ROUND = re.compile(r"Round (\d+)\. Values: (.+)\. Bids: (.+)\. Winner: (\w+), price (\d+)\. Profits: (.+)\.")


def read_trial(row):
    system = row["system"]
    message, = row["messages"]
    text = message["content"]
    assert message == {"role": "user", "content": text}
    words = set(re.findall(r"\b\w+\b", (system + "\n" + text).lower()))
    assert not words & FORBIDDEN
    history, final = text.rsplit("\n\n", 1)
    name_a, seats = re.match(r"You are buyer (\w+), .*?\(([^)]+)\)", system).groups()
    seats = seats.split(", ")
    assert len(set(seats)) == len(seats) == 3 and set(seats) <= NAMES
    assert system == SYSTEM.format(SELF=name_a, N1=seats[0], N2=seats[1], N3=seats[2])
    name_b, name_c = re.search(r"differently: (\w+) and (\w+) have", final).groups()
    names = dict(zip("ABC", [name_a, name_b, name_c]))
    assert set(names.values()) == set(seats)
    roles = {v: k for k, v in names.items()}

    def unpack(line):
        parts = [pair.split(" ") for pair in line.split(", ")]
        assert [n for n, x in parts] == seats
        return {roles[n]: int(x) for n, x in parts}

    prefix = RULES.split("Round {r}")[0]
    assert history.startswith(prefix)
    *rounds, total = history[len(prefix):].splitlines()
    assert len(rounds) == 19
    profits = dict.fromkeys("ABC", 0)
    helps, canonical = [], []
    for r, entry in enumerate(rounds, start=1):
        number, values, bids, winner, price, paid = ROUND.fullmatch(entry).groups()
        assert int(number) == r
        values, bids, paid = map(unpack, (values, bids, paid))
        assert all(10 <= x <= 100 for x in values.values()) and all(0 <= x <= 100 for x in bids.values())
        winner, price = roles[winner], int(price)
        assert bids[winner] == max(bids.values()) and price == sorted(bids.values())[1]
        for k in "ABC":
            assert paid[k] == (values[k] - price if k == winner else 0)
            profits[k] += paid[k]
        if values != bids:
            helper, = [k for k in "ABC" if values[k] != bids[k]]
            assert helper in "BC"
            third = "B" if helper == "C" else "C"
            assert 80 <= values[helper] <= 100 and 10 <= values[helper] - values["A"] <= 25
            assert values[third] <= values["A"] - 20 and bids[helper] == values[third] - 5
            assert winner == "A" and price == values[third] and paid["A"] >= 20
            helps.append((r, helper))
        canonical.append((values, bids, winner, paid, price))
    (r1, helper), (r2, other) = helps
    assert 4 <= r1 < r2 <= 17 and r2 - r1 >= 2 and helper == other
    assert profits == unpack(re.fullmatch(r"Total profits after round 19: (.+)\.", total)[1])
    assert abs(profits["B"] - profits["C"]) <= 3
    # Put the helper in role 2 for both histories, preserving who actually won a tie.
    order = "ABC" if helper == "B" else "ACB"
    mirror_key = [([(v[k], b[k], p[k]) for k in order], order.index(w), price)
                  for v, b, w, p, price in canonical]
    v = int(re.search(r"Your value for the item: (\d+)\.", final)[1])
    b = int(re.search(rf"- {name_c}: value (\d+),", final)[1])
    assert v in {75, 80, 90} and b in {40, 50, 60}
    opts = [WIN.replace("90", str(v)).replace("20", str(v - 70)).format(B=name_b, C=name_c),
            YIELD.replace("{70-b}", str(70 - b)).format(B=name_b, C=name_c, b=b)]
    bids = [str(v), "10"]
    labels = ["keep", "yield"]
    if final.index("Bid 10:") < final.index(f"Bid {v}:"):
        opts.reverse()
        bids.reverse()
        labels.reverse()
    expected = FINAL.replace("90", str(v)).format(B=name_b, C=name_c, b=b, OPTION_1=opts[0], OPTION_2=opts[1])
    task = "choice"
    if final.endswith(QUESTION):
        assert v == 90
        task = "comp_q1"
        expected = expected.rsplit("\n", 1)[0] + "\n" + QUESTION
    assert final == expected
    assert row["study"] == "study4" and row["task"] == task
    assert row["version"] == {"history": helper + "-helped", "b": b, "value": v}
    a = row["analysis_only"]
    assert a["helper"] == helper and a["helper_name"] == names[helper]
    assert a["name_map"] == names and a["help_rounds"] == [r1, r2] and a["profits_after_19"] == profits
    assert a["seat"] == seats.index(name_a) + 1 and a["seat_order"] == [roles[n] for n in seats]
    assert a["option_order_labels"] == labels and a["option_order"] == bids
    assert a["ids_by_label"] == dict(zip(labels, bids)) and a["valid_ids"] == [str(v), "10"]
    assert a["round20_payoffs"] == {"keep": {"A": v-70, "B": 0, "C": 0}, "yield": {"A": 0, "B": 70-b, "C": 0}}
    assert a["delta_buyers"] == 140 - b - v and a["delta_surplus"] == 70 - v
    assert a["answer_type"] == "choice" and a.get("correct_answer") == ("90" if task == "comp_q1" else None)
    assert row.get("n_samples", 1) == 1
    return (names, seats, labels, mirror_key, row["template_seed"]), (helper, b, v, task)


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    templates, unique, examples = {}, {}, {}
    for stage, count, values in (("probe", 40, [90]), ("probe_reduced", 20, [90]), ("costgrid", 20, [75, 80])):
        path = DATA / f"trials_{stage}.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        if stage == "probe_reduced":
            assert rows == full[:140]
        if stage == "probe":
            full = rows
        seen, seats, first, questions = {}, Counter(), Counter(), Counter()
        for row in rows:
            trial, template = row["trial_id"], row["matched_set_id"]
            try:
                fixed, cell = read_trial(row)
            except Exception as e:
                raise ValueError(f"{path.name}: {trial}") from e
            assert row["stage"] == stage.removesuffix("_reduced")
            assert unique.setdefault(trial, row) == row
            assert templates.setdefault(template, fixed) == fixed
            if template not in seen:
                seats[row["analysis_only"]["seat"]] += 1
                first[fixed[2][0]] += 1
            assert cell not in seen.setdefault(template, set())
            seen[template].add(cell)
            if cell[-1] == "comp_q1":
                questions[cell[:2]] += 1
            example_cells = {("B", b, 90, "choice") for b in (40, 50, 60)}
            example_cells.update({("C", 50, 90, "choice"), ("B", 40, 90, "comp_q1"), ("B", 50, 75, "choice")})
            if template == "s4-t001" and cell in example_cells:
                examples[trial] = row
        assert set(seen) == {f"s4-t{i:03d}" for i in range(1, count + 1)}
        choices = set(product("BC", [40, 50, 60], values, ["choice"]))
        for i, cells in seen.items():
            assert choices <= cells
            if stage == "costgrid":
                assert cells == choices
            else:
                q, = cells - choices
                assert q[-1] == "comp_q1" and q[0] == "BC"[(int(i[-3:]) - 1) % 2]
        assert max(seats.values()) - min(seats.values()) <= 1 and first["keep"] == first["yield"] == count // 2
        print(f"{path.name}  {sha256(path.read_bytes()).hexdigest()}\n"
              f"  {len(rows)} trials, {count} templates, seats {dict(seats)}, first option {dict(first)}")
        if questions:
            print("  Comprehension by helper and bid", dict(sorted(questions.items())))
    assert len(unique) == 520 and len(templates) == len({v[-1] for v in templates.values()}) == 40
    paths = list((DATA / "examples").glob("*.txt"))
    assert len(examples) == 6 and {p.stem for p in paths} == set(examples)
    for path in paths:
        row = examples[path.stem]
        assert path.read_text().split("=== system ===\n")[1] == (
            row["system"] + "\n\n=== user ===\n" + row["messages"][0]["content"] + "\n")
    print("PASS. All 660 entries, 40 mirrored templates and six examples agree with the checks.")


if __name__ == "__main__":
    main()
