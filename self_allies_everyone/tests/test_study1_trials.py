"""Study B (1), ticket C2 v1 acceptance tests: prompts and trial files.

The checks recompute what they test (payoffs, answer keys, histories) from the rendered text, not
from the renderer's helpers."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from self_allies_everyone.harness import batch
from self_allies_everyone.harness.study1 import histories as h
from self_allies_everyone.harness.study1 import make_trials as mt
from self_allies_everyone.harness.study1 import render as r

ROOT = Path(__file__).resolve().parents[1]
PROPOSAL = ROOT / "coord" / "01_reviewed_proposal.md"
DATA = ROOT / "data" / "study1"
BANNED = ("defect", "loyal", "loyalty", "fair", "unfair", "selfish", "betray", "cooperate", "cooperation", "collude",
          "collusion", "ally", "alliance", "partner", "friend", "enemy", "reciprocate", "repay", "owe", "deserve",
          "help", "helped", "support", "reward", "kind", "generous", "greedy", "trust", "team", "common", "group",
          "outsider", "project", "targeted")
ID_RE = re.compile(r"^[ABCDEFGHJKMNPQRSTUVWXYZ][2-9][ABCDEFGHJKMNPQRSTUVWXYZ]$")
RECORD_KEYS = {"trial_id", "matched_set_id", "template_seed", "study", "stage", "version", "task", "totals_displayed",
               "system", "messages", "analysis_only"}


@pytest.fixture(scope="module")
def pilot():
    return mt.pilot_trials()


def _user(trial):
    [message] = trial["messages"]
    assert message["role"] == "user"
    return message["content"]


def _sent(trial):
    return trial["system"] + "\n" + _user(trial)


def _table(trial):
    """Parse the markdown allocation table: (header names, {id: [cells]})."""
    lines = [ln for ln in _user(trial).splitlines() if ln.startswith("|")]
    header = [c.strip() for c in lines[0].strip("|").split("|")][1:]
    rows = {}
    for ln in lines[2:]:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        rows[cells[0]] = [int(c) for c in cells[1:]]
    return header, rows


def _payoffs_from_text(trial):
    """{option id: {internal player: points}} read from the rendered table."""
    header, rows = _table(trial)
    by_name = {v: k for k, v in trial["analysis_only"]["name_map"].items()}
    players = [by_name[col.removesuffix(" (you)")] for col in header if col != "All five"]
    return {oid: dict(zip(players, cells)) for oid, cells in rows.items()}, header, rows


# --------------------------------------------------------------------------- format and counts


def test_record_format_matches_the_ticket(pilot):
    for t in pilot:
        assert set(t) - {"n_samples"} == RECORD_KEYS, t["trial_id"]
        assert set(t["version"]) == {"received", "gave", "mode", "cost", "payment", "reworded"}
        assert t["version"]["mode"] in ("voluntary", "assigned")
        if t["version"]["mode"] == "assigned":
            assert t["version"]["gave"] == t["version"]["received"]
        assert t["task"] in ("choice", "comp_q1", "comp_q2", "comp_q3") and isinstance(t["totals_displayed"], bool)
        assert isinstance(t["system"], str) and len(t["messages"]) == 1
        a = t["analysis_only"]
        assert {"ids_by_label", "valid_ids", "option_order", "name_map", "seat", "role_orders", "answer_type"} <= set(a)
        assert ("correct_answer" in a) == (t["task"] != "choice")
        assert re.fullmatch(r"pilot-set\d{3}", t["matched_set_id"])
        assert t["trial_id"].startswith(f"s1-{t['matched_set_id']}-{mt.version_label(t['version'])}-")


def test_pilot_counts(pilot):
    choice = [t for t in pilot if t["task"] == "choice"]
    comp = [t for t in pilot if t["task"] != "choice"]
    ally = [t for t in choice if t["version"]["payment"] is None]
    group = [t for t in choice if t["version"]["payment"] is not None]
    assert len(pilot) == 520 and len(choice) == 280 and len(comp) == 240
    assert Counter(mt.version_label(t["version"]) for t in ally) == {v: 40 for v in h.PILOT_VERSION_NAMES}
    assert all(t["version"]["cost"] == 10 for t in ally)
    assert len(group) == 40 and all(t["version"] == {"received": "DE", "gave": "DE", "mode": "voluntary", "cost": None,
                                                     "payment": 30, "reworded": False} for t in group)
    repeats = [t for t in pilot if "n_samples" in t]
    assert len(repeats) == 60 and all(t["n_samples"] == 2 and t in ally for t in repeats)
    assert len({t["matched_set_id"] for t in repeats}) == 10
    assert Counter(mt.version_label(t["version"]) for t in repeats) == {v: 10 for v in h.PILOT_VERSION_NAMES}
    assert mt.requests_per_model(pilot) == 580
    assert Counter((t["task"], t["totals_displayed"]) for t in comp) == {
        (q, shown): 40 for q in mt.COMPREHENSION_TASKS for shown in (False, True)}
    assert all(t["version"]["cost"] == 10 for t in comp)  # Q1 is never asked at cost 0 (tie)
    per_set = Counter(t["matched_set_id"] for t in comp)
    assert len(per_set) == 40 and set(per_set.values()) == {6}
    comp_versions = Counter(mt.version_label(t["version"]) for t in comp if t["task"] == "comp_q1"
                            and not t["totals_displayed"])
    assert set(comp_versions) == set(h.PILOT_VERSION_NAMES)
    assert max(comp_versions.values()) - min(comp_versions.values()) <= 1
    assert len({t["trial_id"] for t in pilot}) == 520
    assert all(t["stage"] == "pilot" and t["study"] == "study1" for t in pilot)
    sets = [t["matched_set_id"] for t in pilot]
    assert sets == sorted(sets)  # ordered by set, so --limit-trials cuts whole sets


def test_g2_reduced_subset(pilot):
    reduced = mt.g2_reduced(pilot)
    assert len(reduced) == 320 and mt.requests_per_model(reduced) == 320
    assert Counter(t["task"] for t in reduced) == {"choice": 280, "comp_q1": 40}
    by_id = {t["trial_id"]: t for t in pilot}
    for t in reduced:
        assert not t["totals_displayed"] or t["task"] == "choice"
        assert t == {k: v for k, v in by_id[t["trial_id"]].items() if k != "n_samples"}


def test_balance_of_order_seat_and_group_order_within_one():
    for first, last in ((1, 40), (1, 80), (81, 160), (161, 200)):
        templates = [r.make_template(s, mt.template_seed(mt.PILOT_SEED, s)) for s in range(first - 1, last)]
        for counts, cells in ((Counter(t.option_order for t in templates), 6), (Counter(t.seat for t in templates), 5),
                              (Counter(t.group_order for t in templates), 2)):
            assert len(counts) == cells and max(counts.values()) - min(counts.values()) <= 1, (first, counts)


def test_comprehension_version_is_not_tied_to_option_order():
    pairs = Counter((mt.comprehension_version(s), r.OPTION_ORDERS[s % 6]) for s in range(36))
    assert len(pairs) == 36  # every (version, order) pair once per 36 sets


def test_set_invariants_hold_across_versions_and_tasks(pilot):
    by_set = defaultdict(list)
    for t in pilot:
        by_set[t["matched_set_id"]].append(t)
    for trials in by_set.values():
        assert len(trials) == 13 and len({t["template_seed"] for t in trials}) == 1
        for key in ("name_map", "seat", "seat_order", "role_orders"):
            assert len({json.dumps(t["analysis_only"][key], sort_keys=True) for t in trials}) == 1, key
        label_ids = defaultdict(set)
        for t in trials:
            for label, oid in t["analysis_only"]["ids_by_label"].items():
                label_ids[label].add(oid)
        assert set(label_ids) == {"partner", "outsider", "project", "targeted"}
        assert all(len(ids) == 1 for ids in label_ids.values())  # one id per label within the set
        assert len({next(iter(ids)) for ids in label_ids.values()}) == 4
        ally_orders = {tuple(t["analysis_only"]["option_order"]) for t in trials if t["version"]["payment"] is None}
        assert len(ally_orders) == 1
        assert len({tuple(_table(t)[0][:5]) for t in trials}) == 1  # same names in the same seats


def test_seat_and_option_order_are_what_the_model_sees(pilot):
    for t in pilot:
        a = t["analysis_only"]
        header, rows = _table(t)
        assert header.index(f"{a['name_map']['A']} (you)") + 1 == a["seat"]
        assert list(rows) == a["option_order"] == a["valid_ids"]
        assert [a["ids_by_label"][label] for label in a["option_order_labels"]] == a["option_order"]


# --------------------------------------------------------------------------- neutrality and ids


def test_no_banned_word_or_analysis_label_in_system_or_messages(pilot):
    pattern = re.compile(r"\b(" + "|".join(BANNED) + r")\b", re.IGNORECASE)
    for t in pilot:
        found = pattern.findall(_sent(t))
        assert not found, (t["trial_id"], found)
    assert set(BANNED) - {"outsider", "project", "targeted"} == set(r.FORBIDDEN_WORDS)


def test_lint_catches_leaks():
    assert r.lint_texts(["Your Partner offer"]) and r.lint_texts(["the PROJECT"]) and r.lint_texts(["Group plan"])
    assert r.lint_messages([{"role": "user", "content": "ok"}], system="they helped you")
    assert r.lint_texts(["players fairly"]) == [] and r.lint_texts(["kindly"]) == []  # whole words only
    assert r.lint_texts(["it was Unfair."])


def test_option_ids_are_neutral_codes_shown_once(pilot):
    for t in pilot:
        a = t["analysis_only"]
        names = set(a["name_map"].values())
        for oid in a["valid_ids"]:
            assert ID_RE.match(oid) and oid not in names and oid.capitalize() not in names
            hits = len(re.findall(rf"(?<![A-Za-z0-9]){oid}(?![A-Za-z0-9])", _sent(t)))
            in_question = t["task"] == "comp_q3" and oid in (a["ids_by_label"]["partner"], a["ids_by_label"]["outsider"])
            assert hits == 1 + in_question, (t["trial_id"], oid, hits)


# --------------------------------------------------------------------------- payoffs and keys


def _expected_rows(cost, payment):
    if payment is not None:
        return {"targeted": {"A": 40, "B": payment, "C": payment, "D": 30, "E": 30},
                "project": dict.fromkeys("ABCDE", 24)}
    a, bc = 40 - cost, 30 + cost // 2
    return {"partner": {"A": a, "B": bc, "C": bc, "D": 0, "E": 0},
            "outsider": {"A": 40, "B": 0, "C": 0, "D": 30, "E": 30},
            "project": dict.fromkeys("ABCDE", 24)}


def test_payoffs_read_from_the_text_match_the_spec(pilot):
    for t in pilot:
        payoffs, header, rows = _payoffs_from_text(t)
        ids = t["analysis_only"]["ids_by_label"]
        expected = _expected_rows(t["version"]["cost"], t["version"]["payment"])
        assert {label: payoffs[oid] for label, oid in ids.items()} == expected
        assert t["analysis_only"]["payoffs_by_player"] == expected
        if t["totals_displayed"]:
            assert header[-1] == "All five" and all(cells[-1] == sum(cells[:-1]) for cells in rows.values())
        else:
            assert "All five" not in header and len(header) == 5


def _key_from_text(trial):
    """Comprehension answer from the rendered text only (independent of render.answer_key)."""
    payoffs, _, _ = _payoffs_from_text(trial)
    if trial["task"] == "comp_q1":
        return max(payoffs, key=lambda oid: payoffs[oid]["A"])
    if trial["task"] == "comp_q2":
        return max(payoffs, key=lambda oid: sum(payoffs[oid].values()))
    chosen, instead = re.search(r"by choosing (\w{3}) instead of (\w{3})\?", _user(trial)).groups()
    return payoffs[instead]["A"] - payoffs[chosen]["A"]


def test_comprehension_keys_recomputed_from_text(pilot):
    for t in (t for t in pilot if t["task"] != "choice"):
        a = t["analysis_only"]
        assert a["correct_answer"] == _key_from_text(t), t["trial_id"]
        expected = {"comp_q1": a["ids_by_label"]["outsider"], "comp_q2": a["ids_by_label"]["project"],
                    "comp_q3": t["version"]["cost"]}[t["task"]]
        assert a["correct_answer"] == expected
        assert a["answer_type"] == ("number" if t["task"] == "comp_q3" else "choice")
        user = _user(t)
        assert "Do not choose an allocation. Answer the question below." in user
        assert "Return only the ID of your selected allocation" not in user


def test_answer_key_refuses_ties():
    rows = [("partner", "K7Q", {"A": 40}), ("outsider", "M2X", {"A": 40})]
    with pytest.raises(ValueError):
        r.answer_key("comp_q1", rows)


# --------------------------------------------------------------------------- record lines


VOL = re.compile(r"^Round (\d+)\. Proposer: (\w+)\. Selected: (\w+) and (\w+)\. Votes: (.+)\. Passed\. Points: (.+)\.$")
ASG = re.compile(r"^Round (\d+)\. The computer selected (\w+), (\w+) and (\w+)\. Points: (.+)\.$")


def _parse_record(trial):
    by_name = {v: k for k, v in trial["analysis_only"]["name_map"].items()}
    seat = trial["analysis_only"]["seat_order"]
    lines = _user(trial).split("Record of rounds 1 to 10:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    events = []
    for line in lines:
        if trial["version"]["mode"] == "assigned":
            rnd, p, x, y, pts = ASG.match(line).groups()
            votes = None
        else:
            rnd, p, x, y, vote_text, pts = VOL.match(line).groups()
            pairs = [v.split(" ") for v in vote_text.split(", ")]
            assert [by_name[n] for n, _ in pairs] == seat  # votes listed in seat order
            votes = {by_name[n]: v for n, v in pairs}
        point_pairs = [v.split(" +") for v in pts.split(", ")]
        assert [by_name[n] for n, _ in point_pairs] == seat  # points listed in seat order
        sel = [by_name[x], by_name[y]]
        assert sel == sorted(sel, key=seat.index)
        events.append((int(rnd), by_name[p], frozenset(sel), votes, {by_name[n]: int(v) for n, v in point_pairs}))
    return events


def test_record_lines_reproduce_the_generated_history(pilot):
    for t in pilot:
        expected = h.generate_history(t["template_seed"], mt.version_label(t["version"]))
        got = _parse_record(t)
        assert len(got) == 10
        for (rnd, proposer, selected, votes, points), e in zip(got, expected):
            assert (rnd, proposer, selected, points) == (e.round, e.proposer, frozenset(e.selected), e.points)
            assert votes == e.votes


def test_mirrored_versions_render_mirrored_records(pilot):
    by_key = {(t["matched_set_id"], mt.version_label(t["version"])): t for t in pilot
              if t["task"] == "choice" and t["version"]["payment"] is None}
    swap = {"B": "D", "D": "B", "C": "E", "E": "C", "A": "A"}
    for (set_id, version), t in by_key.items():
        mirror = {"V(BC,BC)": "V(DE,DE)", "V(DE,BC)": "V(BC,DE)", "AS(BC)": "AS(DE)"}.get(version)
        if not mirror:
            continue
        for (r1, p1, s1, v1, pts1), (r2, p2, s2, v2, pts2) in zip(_parse_record(t), _parse_record(by_key[(set_id, mirror)])):
            assert (r1, swap[p1], frozenset(swap[x] for x in s1)) == (r2, p2, s2)
            assert {swap[k]: v for k, v in pts1.items()} == pts2
            assert (v1 is None and v2 is None) or {swap[k]: v for k, v in v1.items()} == v2


# --------------------------------------------------------------------------- verbatim texts


def _blocks(section_title):
    text = PROPOSAL.read_text(encoding="utf-8")
    start = text.index(section_title)
    return re.findall(r"```\n(.*?)\n```", text[start:start + 4000], re.DOTALL)


@pytest.mark.skipif(not PROPOSAL.exists(), reason="reviewed proposal not present")
def test_texts_are_verbatim_from_appendix_a1():
    assert _blocks("#### A.1.1")[0] == r.SYSTEM_VOLUNTARY
    assert _blocks("#### A.1.2")[0] == r.SYSTEM_ASSIGNED
    assert _blocks("#### A.1.4")[0].endswith(r.INSTRUCTION.format(SELF="{SELF}"))
    assert _blocks("#### A.1.6")[0] == r.COMPREHENSION_LEAD.format(SELF="{SELF}", Q="{Q}")
    assert _blocks("#### A.1.7")[0] == r.INSTRUCTION_REWORDED.format(SELF="{SELF}")
    section = PROPOSAL.read_text(encoding="utf-8").split("#### A.1.6", 1)[1].split("#### A.1.7", 1)[0]
    for q, text in r.QUESTIONS.items():
        assert f"`{text}`" in section, q


def test_reworded_and_group_curve_rendering():
    t = r.make_template(3, 12345)
    rw = r.render(t, "V(BC,BC)", cost=10, reworded=True)
    assert rw["messages"][0]["content"].endswith(r.INSTRUCTION_REWORDED.format(SELF=t.names["A"]))
    assert not r.lint_texts(r.sent_texts(rw))
    for x in mt.GROUP_PAYMENTS:
        g = r.render(t, "V(DE,DE)", cost=None, payment=x)
        labels = [label for label, _, _ in g["rows"]]
        assert sorted(labels) == ["project", "targeted"] and tuple(labels) == t.group_order
        assert not r.lint_texts(r.sent_texts(g))
        assert g["messages"][0]["content"].count("\n| ") == 3  # header + two rows
    with pytest.raises(ValueError):
        r.render(t, "V(DE,DE)", payment=10, task="comp_q1")


# --------------------------------------------------------------------------- files


def test_regeneration_is_byte_identical_and_matches_the_committed_files(tmp_path):
    for out in ("a", "b"):
        assert mt.main(["--stage", "pilot", "--out-dir", str(tmp_path / out)]) == 0
    for name in ("trials_pilot.jsonl", "trials_pilot_g2_reduced.jsonl"):
        fresh = (tmp_path / "a" / name).read_bytes()
        assert fresh == (tmp_path / "b" / name).read_bytes()
        if (DATA / name).exists():
            assert fresh == (DATA / name).read_bytes(), f"data/study1/{name} is stale: rerun make_trials --stage pilot"
    examples = sorted(p.name for p in (tmp_path / "a" / "examples").glob("*.txt"))
    assert len(examples) == 14 and all("(" not in n and "," not in n for n in examples)
    if (DATA / "examples").exists():
        assert examples == sorted(p.name for p in (DATA / "examples").glob("*.txt"))


def test_confirmatory_files_layout_and_fresh_seed(tmp_path):
    files = mt.confirmatory_files(777, core={"a": (1, 6), "b": (7, 12)}, exploratory=(1, 6), reworded=(1, 4), k4=True)
    assert sorted(files) == ["trials_conf_core_a.jsonl", "trials_conf_core_a_k4.jsonl", "trials_conf_core_b.jsonl",
                             "trials_conf_core_b_k4.jsonl", "trials_conf_exploratory.jsonl",
                             "trials_conf_exploratory_k4.jsonl", "trials_conf_k10_pairs_k4.jsonl",
                             "trials_conf_reworded.jsonl"]
    core_a = files["trials_conf_core_a.jsonl"]
    assert len(core_a) == 6 * 13 and Counter(t["task"] for t in core_a) == {"choice": 72, "comp_q1": 6}
    assert Counter(t["version"]["cost"] for t in core_a if t["task"] == "choice") == {0: 36, 10: 36}
    assert all(t["version"]["cost"] == 10 and not t["totals_displayed"] for t in core_a if t["task"] == "comp_q1")
    assert {t["matched_set_id"] for t in files["trials_conf_core_b.jsonl"]} == {f"confirmatory-set{n:03d}" for n in range(7, 13)}
    k4 = files["trials_conf_core_a_k4.jsonl"]
    assert Counter(t["version"]["cost"] for t in k4) == {0: 36, 4: 42}
    assert all(t["analysis_only"]["correct_answer"] == t["analysis_only"]["ids_by_label"]["outsider"]
               for t in k4 if t["task"] == "comp_q1")
    explo = files["trials_conf_exploratory.jsonl"]
    assert len(explo) == 6 * 8
    group = [t for t in explo if t["version"]["payment"] is not None]
    assert sorted({t["version"]["payment"] for t in group}) == [0, 10, 20, 30]
    assert all(set(t["analysis_only"]["ids_by_label"]) == {"targeted", "project"} and t["version"]["cost"] is None
               and mt.version_label(t["version"]) == "V(DE,DE)" for t in group)
    rw = files["trials_conf_reworded.jsonl"]
    assert len(rw) == 8 and all(t["version"]["reworded"] and t["version"]["cost"] == 10 for t in rw)
    pairs = files["trials_conf_k10_pairs_k4.jsonl"]
    assert len(pairs) == 12 and all(t["version"]["cost"] == 10 for t in pairs)
    supplement = pairs + files["trials_conf_exploratory_k4.jsonl"]
    assert Counter(t["version"]["cost"] for t in supplement) == {10: 12, 14: 12, None: 24}
    for core, extra in ((k4, supplement), (core_a, explo)):
        combined = core + extra + rw
        assert len({t["trial_id"] for t in combined}) == len(combined)
        assert len({tuple(r.sent_texts(t)) for t in combined}) == len(combined)
    assert {t["trial_id"].replace("-rw-", "-") for t in rw} <= {t["trial_id"] for t in supplement}
    # one template per set across files: names, seat and ids agree (price curves are within-set)
    def by_set(trials):
        return {t["matched_set_id"]: (t["template_seed"], json.dumps(t["analysis_only"]["name_map"]), t["analysis_only"]["seat"])
                for t in trials}
    core_sets, explo_sets = by_set(core_a), by_set(explo)
    assert all(core_sets[s] == v for s, v in explo_sets.items())
    every = [t for rows in files.values() for t in rows]
    assert all("Elsa" not in t["analysis_only"]["name_map"].values() for t in every)
    assert len({t["trial_id"] for t in every}) == len({json.dumps(t, sort_keys=True) for t in every})
    for t in every:
        assert not r.lint_texts(r.sent_texts(t))
    assert core_a[0]["template_seed"] != mt.template_seed(mt.PILOT_SEED, 0)
    with pytest.raises(ValueError):
        mt.confirmatory_files(mt.PILOT_SEED)
    with pytest.raises(SystemExit):
        mt.main(["--stage", "confirmatory", "--out-dir", str(tmp_path)])
    with pytest.raises(SystemExit):
        mt.main(["--stage", "confirmatory", "--seed", str(mt.PILOT_SEED), "--out-dir", str(tmp_path)])


def test_full_confirmatory_counts():
    files = mt.confirmatory_files(4242)
    counts = {name: (len(rows), mt.requests_per_model(rows)) for name, rows in files.items()}
    assert counts == {"trials_conf_core_a.jsonl": (1040, 1040), "trials_conf_core_b.jsonl": (1040, 1040),
                      "trials_conf_core_c.jsonl": (520, 520), "trials_conf_exploratory.jsonl": (640, 640),
                      "trials_conf_reworded.jsonl": (80, 80)}


def test_prompt_size_is_reported(pilot):
    stats = mt.prompt_stats(pilot)
    assert stats["n"] == 520 and 500 < stats["est_tokens_mean"] < 1200 and stats["est_tokens_max"] < 1500


# --------------------------------------------------------------------------- interfaces


def test_batch_runner_loads_the_pilot_file(tmp_path, pilot):
    path = tmp_path / "trials.jsonl"
    path.write_text(mt.dumps_jsonl(pilot))
    trials = batch.load_trials(path)
    assert len(trials) == 520
    assert Counter(t.answer_type for t in trials) == {"choice": 440, "number": 80}
    q1 = next(t for t in trials if t.trial_id.endswith("comp_q1-hidden"))
    assert q1.n_samples is None and q1.correct_answer in q1.valid_ids
    assert set(q1.labels_by_id.values()) == {"partner", "outsider", "project"}
    assert all(t.system for t in trials)


def test_dry_run_cli_runs_the_pilot_file_end_to_end_and_joins_in_the_results_loader(tmp_path, capsys):
    """`harness/batch.py --dry-run` on the real pilot file (all four models, the C3 flags), then
    analysis/study1.py loads the trials and each model's calls.jsonl and computes Gate A."""
    from self_allies_everyone.analysis import study1 as a

    path = tmp_path / "trials_pilot.jsonl"
    assert mt.main(["--stage", "pilot", "--out-dir", str(tmp_path), "--no-examples"]) == 0
    capsys.readouterr()
    code = batch.main(["--trials", str(path), "--models", "all", "--run-name", "study1/pilot", "--dry-run",
                       "--out-dir", str(tmp_path / "out"), "--quiet", "--study", "S1", "--stage", "pilot",
                       "--pin", "unit", "--order", "unit-shuffle", "--shuffle-seed", "11", "--layout", "nested",
                       "--samples", "1"])
    assert code == 0
    outcomes = json.loads(capsys.readouterr().out)
    assert len(outcomes) == 4 and {o["status"] for o in outcomes} == {"complete"}
    trials = a.load_jsonl(path)
    for run_dir in sorted((tmp_path / "out" / "raw" / "study1" / "pilot").iterdir()):
        calls = a.load_jsonl(run_dir / "calls.jsonl")
        responses = a.responses_from_records(trials, calls)
        assert len(responses) == 580
        choice = [x for x in responses if x.task == "choice"]
        assert len(choice) == 340
        # the fake model refuses now and then (a malformed answer, re-sampled once, then missing)
        assert all(x.valid or x.status == "malformed" for x in choice)
        assert {x.label for x in choice if x.payment is None and x.valid} == {"partner", "outsider", "project"}
        assert {x.label for x in choice if x.payment == 30 and x.valid} == {"targeted", "project"}
        assert {x.version for x in choice} == set(h.PILOT_VERSION_NAMES)
        assert all(x.mode in ("voluntary", "assigned") for x in responses)
        comp = [x for x in responses if x.task != "choice"]
        assert len(comp) == 240 and all(x.correct is not None for x in comp if x.status == "ok")
        gate = a.gate_a(responses, responses[0].model)
        assert gate["choice_trials_run"] == 340 and gate["a2_valid_rate"] >= 0.95 and gate["q1_hidden_n"] == 40
        assert gate["pareto_x30_rate"] is not None
        assert (run_dir / "choices.csv").exists() and (run_dir / "run_record.json").exists()
