"""Read-only Study 1 confirmation audit. Run after preregistration and generation.

    uv run --frozen python self_allies_everyone/proposal/checks/check_study1_confirmatory.py --seed SEED

By default audit both mutually exclusive schedules. Use --schedule standard or
--schedule k4 for one. Each schedule includes the stretch core and rewording.
Only the Reviewer's pilot parser is reused. No harness code is imported.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import random
import re
import sys
from pathlib import Path

if __package__:
    from . import check_study1_pack as pilot
else:
    import check_study1_pack as pilot


# §7.2 in internal A, B, C, D, E order. The two assigned versions replay
# the corresponding voluntary pair. Set numbers are one-based in filenames
# and identifiers, zero-based in the template seed stream.
PICKS = {
    "V(BC,BC)": ("BC", "AD", "AE", "BE", "CD"),
    "V(DE,DE)": ("DE", "CD", "BE", "AB", "AC"),
    "V(DE,BC)": ("BC", "DE", "DE", "AB", "AC"),
    "V(BC,DE)": ("DE", "AD", "AE", "BC", "BC"),
}
MUTUAL = ("V(BC,BC)", "V(DE,DE)")
VERSIONS = (*PICKS, "AS(BC)", "AS(DE)")
ORDERS = tuple(itertools.permutations(("partner", "outsider", "project")))
LEAK = re.compile(r"\b(?:" + "|".join(map(re.escape, pilot.BANNED + pilot.LEAK_TOKENS)) + r"|[BCDE])\b")
LEAK_LOWER = {w.lower() for w in pilot.BANNED + [w for w in pilot.LEAK_TOKENS if len(w) > 3]}


def require(ok, issue):
    if not ok:
        raise ValueError(issue)


def schedule(k4):
    """File and set membership from C2 and D41, independent of trial metadata."""
    suffix, price = ("_k4", 4) if k4 else ("", 10)
    core = [(v, k, None, "choice", False) for v in VERSIONS for k in (0, price)]
    for part, start, end in (("a", 1, 80), ("b", 81, 160), ("c", 161, 200)):
        rows = {}
        for n in range(start, end + 1):
            i = n - 1
            q1 = VERSIONS[(i + i // 6) % 6]
            rows[n] = core + [(q1, price, None, "comp_q1", False)]
        yield f"trials_conf_core_{part}{suffix}.jsonl", rows
    if k4:
        pairs = [(v, 10, None, "choice", False) for v in MUTUAL]
        yield "trials_conf_k10_pairs_k4.jsonl", dict.fromkeys(range(1, 81), pairs)
    extra = [(v, k, None, "choice", False) for v in MUTUAL for k in ((14,) if k4 else (4, 14))]
    extra += [("V(DE,DE)", None, x, "choice", False) for x in (0, 10, 20, 30)]
    yield f"trials_conf_exploratory{suffix}.jsonl", dict.fromkeys(range(1, 81), extra)
    reworded = [(v, 10, None, "choice", True) for v in MUTUAL]
    yield "trials_conf_reworded.jsonl", dict.fromkeys(range(1, 41), reworded)


def identity(n, spec):
    history, k, x, task, rw = spec
    price = f"k{k}" if x is None else f"x{x}"
    suffix = "-rw-choice" if rw else "-comp_q1-hidden" if task == "comp_q1" else "-choice"
    return f"s1-confirmatory-set{n:03d}-{history}-{price}{suffix}"


def check_history(t, parsed, history):
    """The exact pick table plus a shared role order implies both mirrors and assigned replays."""
    a, v = t["analysis_only"], t["version"]
    events = parsed["events"]
    h = pilot.check_history(t["trial_id"], events, v["mode"])
    key = f"V({v['received']},{v['gave']})"
    require(tuple("".join(sorted(h["picks"][p])) for p in "ABCDE") == PICKS[key], "§7.2 pick table")
    require(h["received"] == set(v["received"]) and h["gave"] == set(v["gave"]), "history labels")
    if history.startswith("AS"):
        counts = {q: 2 if q in v["received"] else 1 for q in "BCDE"}
        require(h["comem"] == counts, "assigned co-membership")
    people = "ABCDE" if v["received"] == "BC" else "ADEBC"
    roles = dict(zip(people, ("A", "h1", "h2", "o1", "o2")))
    observed = [roles[e["p"]] for e in events]
    require(a["role_orders"] == [observed[:5], observed[5:]], "role order")
    for e in events:
        require(e["order"] == parsed["cols"] and e["vorder"] in (None, parsed["cols"]), "listing order")


def check_table(t, parsed, n):
    a, v = t["analysis_only"], t["version"]
    k, x = v["cost"], v["payment"]
    expected = {"project": (24,) * 5}
    if x is None:
        expected.update(partner=(40 - k, 30 + k // 2, 30 + k // 2, 0, 0), outsider=(40, 0, 0, 30, 30))
        order = ORDERS[(n - 1) % 6]
    else:
        expected["targeted"] = (40, x, x, 30, 30)
        order = ("targeted", "project") if n % 2 else ("project", "targeted")
    payoffs = {lab: dict(zip("ABCDE", values)) for lab, values in expected.items()}
    require(a["payoffs_by_player"] == payoffs, "analysis payoffs")
    require(a["option_order_labels"] == list(order), "unbalanced option order")
    shown = [oid for oid, _ in parsed["rows"]]
    require(len(set(shown)) == len(shown) == len(order), "missing or duplicate option")
    require(shown == a["valid_ids"] == a["option_order"], "option order")
    require(a["ids_by_label"] == dict(zip(order, shown)), "option labels")
    text = t["system"] + "\n" + parsed["user"]
    for label, (oid, row) in zip(order, parsed["rows"]):
        require(row == payoffs[label], f"rendered {label} payoff")
        require(pilot.ID_RE.fullmatch(oid) and text.count(oid) == 1, f"option code {oid}")
    require(a["answer_type"] == "choice", "answer type")
    if t["task"] == "comp_q1":
        best = [oid for oid, row in parsed["rows"] if row["A"] == 40]
        require(best == [a["correct_answer"]], "Q1 answer")
    else:
        require("correct_answer" not in a, "answer supplied for choice")


def check_trial(t, n, spec, seed, templates, codes, histories, base):
    history, k, x, task, rw = spec
    tid, a = t["trial_id"], t["analysis_only"]
    assigned = history.startswith("AS")
    received, *gave = re.findall("BC|DE", history)
    mode = "assigned" if assigned else "voluntary"
    version = dict(received=received, gave=gave[0] if gave else received, mode=mode,
                   cost=k, payment=x, reworded=rw)
    require(t["version"] == version and t["task"] == task, "version or task")
    require(t["study"] == "study1" and t["stage"] == "confirmatory", "stage")
    require(t["matched_set_id"] == f"confirmatory-set{n:03d}", "matched set")
    require(t.get("n_samples", 1) == 1 and t["totals_displayed"] is False, "samples or totals")
    require(t["template_seed"] == seed, "template seed")
    require(t["system"] == (pilot.SYS_ASG if assigned else pilot.SYS_VOL), "system message")
    parsed = pilot.parse_trial(t)
    names, cols = a["name_map"], parsed["cols"]
    require(sorted(cols) == list("ABCDE") and a["seat_order"] == cols, "table seats")
    require(cols.index("A") == (n - 1) % 5 == a["seat"] - 1, "seat rotation")
    require("Elsa" not in names.values(), "retired name")
    require(not parsed["totals_col"], "totals visible")
    text = t["system"] + "\n" + parsed["user"]
    require(not LEAK.search(text) and LEAK_LOWER.isdisjoint(re.findall(r"\b[a-z]+\b", text.lower())),
            "banned word or leaked label")
    check_history(t, parsed, history)
    check_table(t, parsed, n)
    if pilot.FAIL:
        raise ValueError(pilot.FAIL[0])
    instruction = pilot.REWORD if rw else pilot.INSTR
    if task == "comp_q1":
        instruction = pilot.COMP_LEAD.replace("{Q}", pilot.QUESTIONS[task])
    require(parsed["instruction"] == instruction.replace("{SELF}", names["A"]), "Appendix A.1 instruction")
    template = (names, cols, a["role_orders"])
    require(templates.setdefault(n, template) == template, "template changes within set")
    assigned_codes = codes.setdefault(n, {})
    for label, oid in a["ids_by_label"].items():
        require(assigned_codes.setdefault(label, oid) == oid, "option code changes within set")
    require(len(set(assigned_codes.values())) == len(assigned_codes), "option reused across tables")
    prefix = parsed["user"].removesuffix(parsed["instruction"])
    record = prefix.split("\n\nAllocations:", 1)[0]
    require(histories.setdefault((n, history), record) == record, "record changes across prices")
    if rw:
        require(prefix == base[tid.replace("-rw-", "-")], "rewording changes more than instruction")
    elif k == 10 and task == "choice" and history in MUTUAL:
        base[tid] = prefix


def audit(directory, seed, schedules=("standard", "k4")):
    require(seed != 20261223, "pilot seed cannot be reused")
    pilot.FAIL.clear()
    seeds = {i + 1: random.Random(f"study1-sets:{seed}:{i}").randrange(1, 2**31) for i in range(200)}
    require(len(set(seeds.values())) == 200, "template seed collision")
    templates, codes, histories, shared = {}, {}, {}, {}
    reports = []
    for branch in schedules:
        require(branch in ("standard", "k4"), "unknown schedule")
        ids, prompts, base = set(), set(), {}
        for name, plan in schedule(branch == "k4"):
            rows = (directory / name).read_text().splitlines()
            expected = {identity(n, s): (n, s) for n, specs in plan.items() for s in specs}
            require(len(rows) == len(expected), f"{name} expected {len(expected)} rows, got {len(rows)}")
            last_set = 0
            for line_no, line in enumerate(rows, 1):
                try:
                    t = json.loads(line)
                    tid = t["trial_id"]
                    require(tid not in ids, f"duplicate ID {tid}")
                    require(tid in expected, f"unexpected ID {tid}")
                    n, spec = expected.pop(tid)
                    require(n >= last_set, "sets out of order")
                    last_set = n
                    prompt = (t["system"], t["messages"][0]["content"])
                    require(prompt not in prompts, f"duplicate prompt {tid}")
                    ids.add(tid)
                    prompts.add(prompt)
                    check_trial(t, n, spec, seeds[n], templates, codes, histories, base)
                    digest = hashlib.sha256(json.dumps(t, sort_keys=True).encode()).digest()
                    require(shared.setdefault(tid, digest) == digest, "different records for a shared ID")
                except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                    raise ValueError(f"{name}:{line_no} {exc}") from exc
        reports.append(f"{branch} PASS | {len(ids)} unique IDs and prompts | 200 sets | 80 reworded")
    repeats = [n for n, (_, _, orders) in templates.items() if orders[0] == orders[1]]
    reports.append(f"Diagnostic only | identical block permutations in {len(repeats)} sets {repeats}")
    return reports


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=pilot.DATA)
    parser.add_argument("--seed", type=int, required=True, help="fresh master seed from preregistration")
    parser.add_argument("--schedule", choices=("both", "standard", "k4"), default="both")
    args = parser.parse_args(argv)
    try:
        branches = ("standard", "k4") if args.schedule == "both" else (args.schedule,)
        print("\n".join(audit(args.data, args.seed, branches)))
    except (OSError, ValueError) as exc:
        print(f"FAIL | {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
