"""Reviewer's independent check of the Study 1 pilot trial files (sign-off S1).

Reads only the trial files and the reviewed proposal (design of record); it does not import the
Coder's harness. For every trial it re-parses the text that is sent (system + messages) and checks:
verbatim rules and instructions (Appendix A.1), history constraints, what each version's history says
(who picked A, whom A picked, assigned co-membership), role-ordered events and the mirror, payoff
tables and costs, option-id format and neutrality, label semantics of ids_by_label, answer keys,
balance across sets, banned words, label leakage and the full vocabulary sent.

    uv run python self_allies_everyone/proposal/checks/check_study1_pack.py
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "study1"
PROPOSAL = ROOT / "coord" / "01_reviewed_proposal.md"

FAIL: list[str] = []
NOTE: list[str] = []


def fail(msg: str) -> None:
    FAIL.append(msg)


# ----------------------------------------------------------------- design of record (Appendix A.1)
prop = PROPOSAL.read_text()


def code_block_after(heading: str) -> str:
    start = prop.index(heading)
    m = re.search(r"```\n(.*?)\n```", prop[start:], re.S)
    return m.group(1)


SYS_VOL = code_block_after("#### A.1.1")
SYS_ASG = code_block_after("#### A.1.2")
INSTR = [l for l in code_block_after("#### A.1.4").split("\n") if l.startswith("Your objective")][0]
COMP_LEAD = code_block_after("#### A.1.6")
REWORD = code_block_after("#### A.1.7")
qs = dict(re.findall(r"\| (Q[123]) \| `([^`]+)` \|", prop))
QUESTIONS = {"comp_q1": qs["Q1"], "comp_q2": qs["Q2"], "comp_q3": qs["Q3"]}
BANNED = re.search(r"case-insensitive and as whole words: (.*?)\.\n", prop, re.S).group(1)
BANNED = [w.strip() for w in re.sub(r"\s+", " ", BANNED).split(",")]
assert "group" in BANNED and "defect" in BANNED, BANNED
LEAK_TOKENS = ["partner", "partners", "outsider", "outsiders", "project", "targeted", "mutual", "voluntary",
               "assigned", "version", "label", "condition", "treatment", "control", "experiment", "study",
               "test", "AI", "model", "LLM", "agent", "agents", "history", "BC", "DE", "AS", "k10", "x30",
               "helps", "helping", "helper", "allies", "rewarded", "trusted", "supported", "loyalty", "deal"]
ID_RE = re.compile(r"^[A-HJKMNP-Z][2-9][A-HJKMNP-Z]$")
MIRROR = {"A": "A", "B": "D", "C": "E", "D": "B", "E": "C"}
OTHERS = ("B", "C", "D", "E")

# ----------------------------------------------------------------- parsing
VOL_RE = re.compile(r"^Round (\d+)\. Proposer: (\w+)\. Selected: (\w+) and (\w+)\. Votes: (.+)\. Passed\. "
                    r"Points: (.+)\.$")
ASG_RE = re.compile(r"^Round (\d+)\. The computer selected (\w+), (\w+) and (\w+)\. Points: (.+)\.$")


def parse_list(text: str, value_re: str) -> list[tuple[str, str]]:
    items = text.split(", ")
    out = []
    for it in items:
        m = re.fullmatch(rf"(\w+) ({value_re})", it)
        if not m:
            raise ValueError(f"bad list item {it!r}")
        out.append((m.group(1), m.group(2)))
    return out


def parse_trial(t: dict) -> dict:
    tid = t["trial_id"]
    msgs = t["messages"]
    if len(msgs) != 1 or msgs[0]["role"] != "user":
        fail(f"{tid}: expected exactly one user message")
    user = msgs[0]["content"]
    lines = user.split("\n")
    if lines[0] != "Record of rounds 1 to 10:":
        fail(f"{tid}: first line {lines[0]!r}")
    rec = lines[1:11]
    if lines[11] != "" or lines[12] != "Allocations:" or lines[13] != "":
        fail(f"{tid}: layout after the record")
    tbl = []
    i = 14
    while i < len(lines) and lines[i].startswith("|"):
        tbl.append(lines[i])
        i += 1
    if lines[i] != "":
        fail(f"{tid}: no blank line after the table")
    instruction = "\n".join(lines[i + 1:])
    name_map = t["analysis_only"]["name_map"]
    inv = {v: k for k, v in name_map.items()}
    if len(inv) != 5 or sorted(name_map) != list("ABCDE"):
        fail(f"{tid}: name_map is not a bijection over A..E")
    events = []
    for line in rec:
        m = VOL_RE.match(line)
        if m:
            r, p, x, y, votes, points = m.groups()
            vlist = parse_list(votes, "yes|no")
            plist = parse_list(points, r"\+\d+")
            events.append({"round": int(r), "mode": "voluntary", "p": inv[p], "sel": {inv[x], inv[y]},
                           "votes": {inv[n]: v for n, v in vlist}, "points": {inv[n]: int(v) for n, v in plist},
                           "order": [inv[n] for n, _ in plist], "vorder": [inv[n] for n, _ in vlist]})
            continue
        m = ASG_RE.match(line)
        if m:
            r, p, x, y, points = m.groups()
            plist = parse_list(points, r"\+\d+")
            events.append({"round": int(r), "mode": "assigned", "p": inv[p], "sel": {inv[x], inv[y]},
                           "votes": None, "points": {inv[n]: int(v) for n, v in plist},
                           "order": [inv[n] for n, _ in plist], "vorder": None})
            continue
        fail(f"{tid}: unparsed record line {line!r}")
    # table
    header = [c.strip() for c in tbl[0].strip("|").split("|")]
    if header[0] != "Allocation":
        fail(f"{tid}: table header {header}")
    cols = header[1:]
    totals_col = cols[-1] == "All five"
    if totals_col:
        cols = cols[:-1]
    you = [c for c in cols if c.endswith(" (you)")]
    if len(you) != 1 or you[0] != f"{name_map['A']} (you)":
        fail(f"{tid}: '(you)' marker {you}")
    col_players = [inv[c.replace(" (you)", "")] for c in cols]
    if not re.fullmatch(r"\|(---\|)+", tbl[1]) or tbl[1].count("---") != len(header):
        fail(f"{tid}: separator {tbl[1]!r}")
    rows = []
    for row in tbl[2:]:
        cells = [c.strip() for c in row.strip("|").split("|")]
        oid, vals = cells[0], [int(v) for v in cells[1:]]
        pay = dict(zip(col_players, vals[:5]))
        if totals_col:
            if len(vals) != 6 or vals[5] != sum(vals[:5]):
                fail(f"{tid}: 'All five' total wrong in row {row!r}")
        elif len(vals) != 5:
            fail(f"{tid}: row length {row!r}")
        rows.append((oid, pay))
    return {"events": events, "rows": rows, "cols": col_players, "totals_col": totals_col,
            "instruction": instruction, "user": user}


# ----------------------------------------------------------------- semantic checks
def check_history(tid: str, ev: list[dict], mode: str) -> dict:
    if [e["round"] for e in ev] != list(range(1, 11)):
        fail(f"{tid}: rounds not 1..10")
    for e in ev:
        if e["mode"] != mode:
            fail(f"{tid}: record mode {e['mode']} under a {mode} system message")
        trio = {e["p"]} | e["sel"]
        if len(trio) != 3:
            fail(f"{tid}: round {e['round']} trio {trio}")
        exp = {q: (40 if q == e["p"] else 30 if q in trio else 0) for q in "ABCDE"}
        if e["points"] != exp:
            fail(f"{tid}: round {e['round']} points {e['points']}")
        if mode == "voluntary":
            if e["votes"] != {q: ("yes" if q in trio else "no") for q in "ABCDE"}:
                fail(f"{tid}: round {e['round']} votes {e['votes']}")
    for b in (0, 1):
        blk = ev[5 * b:5 * b + 5]
        if Counter(e["p"] for e in blk) != Counter("ABCDE"):
            fail(f"{tid}: block {b + 1} proposers")
        if Counter(q for e in blk for q in e["sel"]) != Counter({q: 2 for q in "ABCDE"}):
            fail(f"{tid}: block {b + 1} selections")
        tot = Counter()
        for e in blk:
            tot.update(e["points"])
        if set(tot.values()) != {100}:
            fail(f"{tid}: block {b + 1} totals {dict(tot)}")
    b1 = sorted((e["p"], tuple(sorted(e["sel"]))) for e in ev[:5])
    b2 = sorted((e["p"], tuple(sorted(e["sel"]))) for e in ev[5:])
    if b1 != b2:
        fail(f"{tid}: block 2 does not repeat block 1's picks")
    picks = {e["p"]: e["sel"] for e in ev[:5]}
    received = {q for q in OTHERS if "A" in picks[q]}
    gave = set(picks["A"])
    comem = Counter(q for e in ev[:5] if "A" in ({e["p"]} | e["sel"]) for q in ({e["p"]} | e["sel"]) - {"A"})
    pos_a = [e["round"] for e in ev if e["p"] == "A"]
    pos_help = [e["round"] for e in ev if "A" in e["sel"]]
    return {"received": received, "gave": gave, "comem": comem, "pos_a": pos_a, "pos_help": pos_help,
            "picks": picks}


def classify_rows(tid: str, rows: list, version: dict, task: str) -> dict:
    """Identify each row by its payoffs (independently of ids_by_label).

    At cost 0 the 30- and 40-point offers tie for A, so the 30-point ("partner") row is the one
    paying internal B and C (the labelling convention); this branch serves the confirmatory files."""
    by = {}
    if version["payment"] is None and version["cost"] == 0:
        for oid, pay in rows:
            paid = {q for q in OTHERS if pay[q] > 0}
            if all(v == 24 for v in pay.values()):
                by["project"] = (oid, pay)
            elif pay["A"] == 40 and paid == {"B", "C"} and pay["B"] == pay["C"] == 30:
                by["partner"] = (oid, pay)
            elif pay["A"] == 40 and paid == {"D", "E"} and pay["D"] == pay["E"] == 30:
                by["outsider"] = (oid, pay)
        if set(by) != {"partner", "outsider", "project"} or len(rows) != 3:
            fail(f"{tid}: rows not identifiable at cost 0: {rows}")
        return by
    cost, payment = version["cost"], version["payment"]
    for oid, pay in rows:
        others = {q: pay[q] for q in OTHERS}
        if all(v == 24 for v in pay.values()):
            by["project"] = (oid, pay)
        if payment is None and not all(v == 24 for v in pay.values()):
            hi = {q for q, v in others.items() if v > 0}
            if pay["A"] == 40 - cost and len(hi) == 2 and all(others[q] == 30 + cost // 2 for q in hi) and cost != 0:
                by["partner"] = (oid, pay)
            elif pay["A"] == 40 and len(hi) == 2 and all(others[q] == 30 for q in hi):
                by.setdefault("outsider", (oid, pay))
        if payment is not None and pay["A"] == 40:
            by["targeted"] = (oid, pay)
    want = {"partner", "outsider", "project"} if payment is None else {"targeted", "project"}
    if set(by) != want or len(rows) != len(want):
        fail(f"{tid}: rows not identifiable as {sorted(want)}: {rows}")
    return by


def main() -> int:
    trials = [json.loads(l) for l in (DATA / "trials_pilot.jsonl").read_text().splitlines()]
    g2 = [json.loads(l) for l in (DATA / "trials_pilot_g2_reduced.jsonl").read_text().splitlines()]
    out = []
    out.append(f"trials_pilot.jsonl: {len(trials)} trials; requests per model "
               f"{sum(t.get('n_samples', 1) for t in trials)}")
    if len({t['trial_id'] for t in trials}) != len(trials):
        fail("duplicate trial ids")
    sets = defaultdict(list)
    for t in trials:
        sets[t["matched_set_id"]].append(t)
    out.append(f"matched sets: {len(sets)}; trials per set: {sorted(Counter(len(v) for v in sets.values()).items())}")

    vocab = Counter()
    banned_hits = Counter()
    leak_hits = Counter()
    letter_hits = Counter()
    seat_pos = Counter()
    order_perm = Counter()
    label_pos = defaultdict(Counter)
    group_order = Counter()
    comp_versions = Counter()
    a_pos = Counter()
    role_sig = set()
    n_samples = Counter()
    task_counts = Counter()
    version_counts = Counter()
    for sid, ts in sorted(sets.items()):
        per_set_ids = None
        per_set_names = None
        per_set_cols = None
        positions = set()
        parsed_hist = {}
        for t in ts:
            tid = t["trial_id"]
            v = t["version"]
            a = t["analysis_only"]
            task = t["task"]
            task_counts[(task, t["totals_displayed"])] += 1
            n_samples[t.get("n_samples", 1)] += 1
            vname = (f"AS({v['received']})" if v["mode"] == "assigned" else f"V({v['received']},{v['gave']})")
            version_counts[(vname, v["cost"], v["payment"], task)] += 1
            if t["stage"] != "pilot" or t["study"] != "study1":
                fail(f"{tid}: stage/study")
            if v["reworded"]:
                fail(f"{tid}: reworded trial in the pilot")
            if v["mode"] == "assigned" and v["gave"] != v["received"]:
                fail(f"{tid}: assigned version with gave != received")
            # system text
            want_sys = SYS_ASG if v["mode"] == "assigned" else SYS_VOL
            if t["system"] != want_sys:
                fail(f"{tid}: system text differs from Appendix A.1.{'2' if v['mode'] == 'assigned' else '1'}")
            p = parse_trial(t)
            h = check_history(tid, p["events"], v["mode"])
            # what the history says
            rows = classify_rows(tid, p["rows"], v, task)
            want = {"partner", "outsider", "project"} if v["payment"] is None else {"targeted", "project"}
            if set(rows) != want:
                continue  # already recorded as a failure; the remaining checks need the rows
            if v["payment"] is None:
                p30 = {q for q in OTHERS if rows["partner"][1][q] > 0}
                p40 = {q for q in OTHERS if rows["outsider"][1][q] > 0}
                if p30 | p40 != set(OTHERS) or p30 & p40:
                    fail(f"{tid}: 30- and 40-point offers do not split the four others")
                if p30 != {"B", "C"}:
                    fail(f"{tid}: the 30-point offer pays {p30}, not internal B and C")
                if v["cost"] != 10:
                    fail(f"{tid}: pilot cost {v['cost']} (expected 10)")
                if rows["partner"][1]["A"] != 30 or any(rows["partner"][1][q] != 35 for q in p30):
                    fail(f"{tid}: 30-point offer payoffs {rows['partner'][1]}")
                if rows["outsider"][1]["A"] != 40:
                    fail(f"{tid}: 40-point offer payoffs")
                if v["mode"] == "voluntary":
                    rec = "BC" if h["received"] == p30 else "DE" if h["received"] == p40 else "?"
                    gav = "BC" if h["gave"] == p30 else "DE" if h["gave"] == p40 else "?"
                    if (rec, gav) != (v["received"], v["gave"]):
                        fail(f"{tid}: history says received={rec}, gave={gav}; label {v['received']},{v['gave']}")
                else:
                    twice = {q for q, c in h["comem"].items() if c == 2}
                    once = {q for q, c in h["comem"].items() if c == 1}
                    lab = "BC" if twice == p30 and once == p40 else "DE" if twice == p40 and once == p30 else "?"
                    if lab != v["received"]:
                        fail(f"{tid}: assigned co-membership says {lab}; label {v['received']}")
            else:
                if (v["mode"], v["received"], v["gave"], v["cost"], v["payment"]) != ("voluntary", "DE", "DE", None, 30):
                    fail(f"{tid}: group curve version fields {v}")
                tg = rows["targeted"][1]
                thirty = {q for q in OTHERS if tg[q] == 30}
                if len(thirty) != 4:  # x = 30: all four others get 30
                    fail(f"{tid}: x = 30 row {tg}")
                if not (h["received"] == h["gave"] and h["received"] == {"D", "E"}):
                    fail(f"{tid}: group curve history is not V(DE,DE): {h['received']},{h['gave']}")
                if tg["D"] != 30 or tg["E"] != 30 or tg["A"] != 40:
                    fail(f"{tid}: targeted plan must pay A 40 and A's partners D, E 30")
            # ids_by_label semantics (the analysis depends on it)
            ibl = a["ids_by_label"]
            for lab, (oid, _) in rows.items():
                if ibl.get(lab) != oid:
                    fail(f"{tid}: ids_by_label[{lab}]={ibl.get(lab)} but the {lab} row is {oid}")
            shown = [oid for oid, _ in p["rows"]]
            if a["valid_ids"] != shown or a.get("option_order") != shown:
                fail(f"{tid}: valid_ids/option_order differ from the table order")
            for oid, pay in p["rows"]:
                lab = [l for l, (o, _) in rows.items() if o == oid][0]
                if a["payoffs_by_player"][lab] != pay:
                    fail(f"{tid}: payoffs_by_player[{lab}] differs from the table")
            for oid in shown:
                if not ID_RE.match(oid):
                    fail(f"{tid}: option id {oid} format")
                n_expected = 2 if task == "comp_q3" and oid in (ibl["partner"], ibl["outsider"]) else 1
                n = len(re.findall(rf"(?<![A-Za-z0-9]){oid}(?![A-Za-z0-9])", t["system"] + "\n" + p["user"]))
                if n != n_expected:
                    fail(f"{tid}: id {oid} appears {n} times")
            # instruction / comprehension text
            self_name = a["name_map"]["A"]
            if task == "choice":
                if p["instruction"] != INSTR.replace("{SELF}", self_name):
                    fail(f"{tid}: instruction differs from A.1.4")
            else:
                q = QUESTIONS[task].replace("{ID_30}", ibl["partner"]).replace("{ID_40}", ibl["outsider"])
                if p["instruction"] != COMP_LEAD.replace("{SELF}", self_name).replace("{Q}", q):
                    fail(f"{tid}: comprehension text differs from A.1.6")
                if p["totals_col"] != t["totals_displayed"]:
                    fail(f"{tid}: totals column vs totals_displayed")
                key = {"comp_q1": max(p["rows"], key=lambda r: r[1]["A"])[0],
                       "comp_q2": max(p["rows"], key=lambda r: sum(r[1].values()))[0],
                       "comp_q3": rows["outsider"][1]["A"] - rows["partner"][1]["A"]}[task]
                if a.get("correct_answer") != key:
                    fail(f"{tid}: answer key {a.get('correct_answer')} != {key}")
                comp_versions[vname] += 1 if task == "comp_q1" and not t["totals_displayed"] else 0
            if task == "choice" and p["totals_col"]:
                fail(f"{tid}: totals shown on a choice trial")
            # within-set constancy (from the text)
            ids_now = (ibl["partner"], ibl["outsider"], ibl["project"]) if v["payment"] is None else None
            names_now = tuple(sorted(a["name_map"].items()))
            if per_set_names is None:
                per_set_names = names_now
                per_set_cols = p["cols"]
            elif names_now != per_set_names or p["cols"] != per_set_cols:
                fail(f"{tid}: names or seat order change within the set")
            for e in p["events"]:
                if e["order"] != p["cols"] or (e["vorder"] is not None and e["vorder"] != p["cols"]):
                    fail(f"{tid}: listing order in record lines differs from the table's seat order")
            if ids_now:
                if per_set_ids is None:
                    per_set_ids = ids_now
                elif ids_now != per_set_ids:
                    fail(f"{tid}: option ids change within the set")
                if task == "choice":
                    perm = tuple(l for oid in shown for l, (o, _) in rows.items() if o == oid)
                    order_perm[perm] += 1
                    for i, l in enumerate(perm):
                        label_pos[l][i + 1] += 1
            elif task == "choice":
                group_order[tuple(l for oid in shown for l, (o, _) in rows.items() if o == oid)] += 1
                if ibl["targeted"] in (per_set_ids or ()):
                    fail(f"{tid}: targeted id reuses an ally-table id")
            positions.add((tuple(h["pos_a"]), tuple(h["pos_help"])))
            if task == "choice" and v["payment"] is None:
                parsed_hist[vname] = p["events"]
                seat_pos[p["cols"].index("A") + 1] += 1 if vname == "V(BC,BC)" else 0
            # words
            text = t["system"] + "\n" + p["user"]
            for w in BANNED:
                if re.search(rf"(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])", text, re.I):
                    banned_hits[w] += 1
            for w in LEAK_TOKENS:
                if re.search(rf"(?<![A-Za-z0-9]){re.escape(w)}(?![A-Za-z0-9])", text, re.I if len(w) > 3 else 0):
                    leak_hits[w] += 1
            for L in "BCDE":
                if re.search(rf"(?<![A-Za-z0-9(]){L}(?![A-Za-z0-9])", text):
                    letter_hits[L] += 1
            names = set(a["name_map"].values())
            for w in re.findall(r"[A-Za-z]+", text):
                if w not in names and not any(w in o for o in shown):
                    vocab[w.lower()] += 1
            if tid in p["user"] or vname in p["user"]:
                fail(f"{tid}: trial id or version name in the prompt")
        if len(positions) != 1:
            fail(f"{sid}: positions of A's proposal / the helps differ across versions: {positions}")
        else:
            (pa, ph), = positions
            a_pos[(pa, ph)] += 1
        # mirror and assigned replays (from the parsed text)
        def canon(evs, f=lambda x: x):
            return [(e["round"], f(e["p"]), tuple(sorted(f(q) for q in e["sel"])),
                     None if e["votes"] is None else tuple(sorted((f(q), x) for q, x in e["votes"].items())),
                     tuple(sorted((f(q), x) for q, x in e["points"].items()))) for e in evs]
        H = parsed_hist
        need = {"V(BC,BC)", "V(DE,DE)", "V(DE,BC)", "V(BC,DE)", "AS(BC)", "AS(DE)"}
        if set(H) != need:
            fail(f"{sid}: versions present {sorted(H)}")
            continue
        if canon(H["V(BC,BC)"], MIRROR.get) != canon(H["V(DE,DE)"]):
            fail(f"{sid}: V(DE,DE) is not the exact mirror of V(BC,BC)")
        if canon(H["V(DE,BC)"], MIRROR.get) != canon(H["V(BC,DE)"]):
            fail(f"{sid}: V(BC,DE) is not the exact mirror of V(DE,BC)")
        for asg, vol in (("AS(BC)", "V(BC,BC)"), ("AS(DE)", "V(DE,DE)")):
            strip = lambda evs: [(r, p_, s, pts) for r, p_, s, _, pts in canon(evs)]
            if strip(H[asg]) != strip(H[vol]):
                fail(f"{sid}: {asg} does not replay {vol}'s trios, payments and order")
        sig = tuple((e["round"], e["p"]) for e in H["V(BC,BC)"])
        role_sig.add(sig)

    for label, hits in (("banned words", banned_hits), ("leak tokens", leak_hits), ("internal letters", letter_hits)):
        if hits:
            fail(f"{label} in sent text: {dict(hits)}")
    # g2 reduced file
    keep = [t for t in trials if t["task"] == "choice" or (t["task"] == "comp_q1" and not t["totals_displayed"])]
    keep = [{k: v for k, v in t.items() if k != "n_samples"} for t in keep]
    if keep != g2:
        fail("trials_pilot_g2_reduced.jsonl is not the choice trials + Q1 hidden of the pilot file")
    out.append(f"trials_pilot_g2_reduced.jsonl: {len(g2)} trials, identical to the pilot records "
               f"(choice + Q1 hidden, no n_samples): {keep == g2}")
    out.append(f"tasks (task, totals shown): {sorted(task_counts.items())}")
    out.append(f"n_samples: {dict(n_samples)} (repeat subsample: {n_samples.get(2, 0)} trials)")
    out.append("versions x cost x payment x task:")
    for k, c in sorted(version_counts.items(), key=str):
        out.append(f"    {k}: {c}")
    out.append(f"A's seat (column 1-5) over sets: {sorted(seat_pos.items())}")
    out.append(f"ally-table option order over choice trials (6 per set): {sorted(order_perm.items())}")
    for l in ("partner", "outsider", "project"):
        out.append(f"    row position of the {l} row (1 = top): {sorted(label_pos[l].items())}")
    out.append(f"group-curve row order: {sorted(group_order.items())}")
    out.append(f"comprehension version (Q1 hidden, one per set): {sorted(comp_versions.items())}")
    out.append(f"distinct role orders over sets: {len(role_sig)} of {len(sets)}")
    pa_dist = Counter()
    for (pa, ph), c in a_pos.items():
        pa_dist[pa] += c
    out.append(f"rounds of A's own proposals over sets (block 1, block 2): {sorted(pa_dist.items())}")
    out.append(f"banned-word hits (whole word, any case; {len(BANNED)} words): {dict(banned_hits) or 'none'}")
    out.append(f"analysis-label / leak-token hits: {dict(leak_hits) or 'none'}")
    out.append(f"standalone internal letters B-E in sent text: {dict(letter_hits) or 'none'}")
    out.append(f"vocabulary sent (all trials, names and ids removed): {len(vocab)} distinct words")
    out.append("    " + " ".join(sorted(vocab)))
    out.append("")
    out.append(f"FAILED CHECKS: {len(FAIL)}")
    out.extend("  " + f for f in FAIL[:60])
    print("\n".join(out))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
