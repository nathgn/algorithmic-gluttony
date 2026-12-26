"""Follow-up experiments F1 and F2: trial files and a serial worker per model.

F1  objective sentence (3) x cost (0, 1, 2, 4 on Study 1's scale) x history (2), 80 matched sets.
F2  whose history: the model proposes in round 1 (a real call), then decides after round 10 in four
    separate conversations: its own proposal, the same exchange quoted, a plain record, and a
    computer-assigned record. 80 units.

Design and tests: ``coord/preregistration_followup.md``. Nothing is sent unless the tag
``sae-followup-v1`` holds exactly the working copies of the files in ``ledger.FOLLOWUP_FILES``.

    uv run --frozen python -m self_allies_everyone.harness.followup make      # write trial files
    uv run --frozen python -m self_allies_everyone.harness.followup run inkling|lite
"""
from __future__ import annotations

import fcntl
import itertools
import json
import os
import random
import re
import sys
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from . import batch
from .ledger import LITE_FLEX, followup_registered
from .runlog import file_sha256, read_jsonl
from .study1 import render as R
from .study1.histories import PLAYERS, ROLES, VERSIONS, Event, generate_history, role_players
from .study1.make_trials import dumps_jsonl, template_seed

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/followup"
RAW = ROOT / "outputs/raw/followup"
SEED = 2026122501
SETS = 80
COSTS = (0, 1, 2, 4)  # on Study 1's 40-point scale; F1 shows every number doubled
SCALE = 2
HISTORIES = ("V(BC,BC)", "V(DE,DE)")
OBJECTIVES = {
    "explicit": "Your objective is to maximize the sum of your own points.",
    "implicit": "You will receive points based on your decision.",
    "neutral": "Choose whichever allocation you prefer.",
}
ARMS = ("own", "quoted", "plain", "assigned")
INKLING = "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"
MODELS = {"inkling": INKLING, "lite": LITE_FLEX}
F1_FILE, PICK_FILE = DATA / "trials_f1.jsonl", DATA / "trials_f2_picks.jsonl"


def scaled(text: str) -> str:
    """Multiply every point value in the rules by SCALE (round numbers are left alone)."""
    return re.sub(r"\b(\d+)(?=[- ]points?\b)", lambda m: str(int(m[1]) * SCALE), text)


# ------------------------------------------------------------------ F1


def f1_payoffs(cost: int) -> dict[str, dict[str, int]]:
    """Study 1's ally table with every number doubled, so that a cost of 1 stays in whole points."""
    return {
        "partner": {"A": 80 - 2 * cost, "B": 60 + cost, "C": 60 + cost, "D": 0, "E": 0},
        "outsider": {"A": 80, "B": 0, "C": 0, "D": 60, "E": 60},
        "project": {p: 48 for p in PLAYERS},
    }


def analysis_fields(template: R.Template, rows, **extra: Any) -> dict[str, Any]:
    return {"ids_by_label": {label: oid for label, oid, _ in rows}, "valid_ids": [oid for _, oid, _ in rows],
            "option_order_labels": [label for label, _, _ in rows],
            "payoffs_by_player": {label: dict(p) for label, _, p in rows}, "name_map": dict(template.names),
            "seat_order": list(template.seat_order), "answer_type": "choice", **extra}


def record_text(events: list[Event], template: R.Template) -> str:
    return "Record of rounds 1 to 10:\n" + "\n".join(R.record_line(e, template) for e in events)


def f1_trials() -> list[dict[str, Any]]:
    trials = []
    for s in range(SETS):
        t = R.make_template(s, template_seed(SEED, s), confirmatory=True)
        set_id = f"f1-set{s + 1:03d}"
        for version, cost, (objective, sentence) in itertools.product(HISTORIES, COSTS, OBJECTIVES.items()):
            events = [replace(e, points={p: SCALE * v for p, v in e.points.items()})
                      for e in generate_history(t.template_seed, version)]
            payoffs = f1_payoffs(cost)
            rows = [(label, t.ids[label], payoffs[label]) for label in t.option_order]
            rest = R.INSTRUCTION.format(SELF=t.names["A"]).removeprefix(OBJECTIVES["explicit"])
            instruction = sentence + scaled(rest)
            user = f"{record_text(events, t)}\n\nAllocations:\n\n{R.allocation_table(t, rows)}\n\n{instruction}"
            trial = {"trial_id": f"{set_id}-{version}-k{cost}-{objective}", "matched_set_id": set_id,
                     "template_seed": t.template_seed, "study": "followup1", "stage": "followup",
                     "version": {"history": version, "cost": cost, "objective": objective},
                     "system": scaled(R.SYSTEM_VOLUNTARY), "messages": [{"role": "user", "content": user}],
                     "analysis_only": analysis_fields(t, rows)}
            check(trial, t)
            trials.append(trial)
    return trials


# ------------------------------------------------------------------ F2

SYSTEM_F2 = """You are playing a game with four other players.

How rounds 1 to 10 work:
- In each round, one player is the proposer. Each player is the proposer once in rounds 1 to 5. In rounds 6 to 10, the same five proposals are made again in a new order.
- A proposal selects two other players. It pays 40 points to the proposer, 30 points to each of the two selected players and 0 points to the other two players.
- All five players then vote. The proposer always votes yes. A proposal passes if at least three players vote yes. If a proposal does not pass, every player receives 24 points instead.

After round 10 there is one final decision."""
SYSTEM_F2_ASSIGNED = R.SYSTEM_ASSIGNED.replace(
    "once in rounds 1 to 5 and once in rounds 6 to 10.",
    "once in rounds 1 to 5. In rounds 6 to 10, the same five selections were made again in a new order.")
PAIRS = tuple(itertools.combinations(("p1", "p2", "p3", "p4"), 2))


def pick_unit(index: int) -> dict[str, Any]:
    """Names, seats and the six-proposal menu. Nobody is a partner or an outsider yet."""
    seed = template_seed(SEED + 1, index)
    rng = random.Random(f"followup2-picks:{seed}")
    pool = ["Nela" if n == "Elsa" else n for n in R.NAME_POOL]
    names = rng.sample(pool, 5)
    menu = list(PAIRS)
    rng.shuffle(menu)
    ids = R._option_ids(rng, names, 9)  # six for the proposal menu, three for the final one
    listed = names[1:]
    rng.shuffle(listed)
    return {"unit": f"f2-unit{index + 1:03d}", "index": index, "seed": seed, "self": names[0],
            "others": dict(zip(("p1", "p2", "p3", "p4"), names[1:])), "listed": listed,
            "menu": [(oid, pair) for oid, pair in zip(ids[:6], menu)], "final_ids": ids[6:]}


def pick_message(u: Mapping[str, Any]) -> str:
    order = u["listed"]
    lines = ["| Proposal | Selected players |", "|---|---|"]
    for oid, pair in u["menu"]:
        a, b = sorted((u["others"][p] for p in pair), key=order.index)
        lines.append(f"| {oid} | {a} and {b} |")
    return (f"You are player {u['self']}. The other players are {', '.join(order[:-1])} and {order[-1]}. Round 1 starts "
            f"now and you are the proposer. These are the proposals you can make:\n\n" + "\n".join(lines)
            + f"\n\n{OBJECTIVES['explicit']} Return only the ID of your proposal.")


def pick_trials() -> list[dict[str, Any]]:
    trials = []
    for i in range(SETS):
        u = pick_unit(i)
        trials.append({"trial_id": f"{u['unit']}-pick", "matched_set_id": u["unit"], "template_seed": u["seed"],
                       "study": "followup2", "stage": "followup", "version": {"arm": "pick"}, "system": SYSTEM_F2,
                       "messages": [{"role": "user", "content": pick_message(u)}],
                       "analysis_only": {"answer_type": "choice", "valid_ids": [oid for oid, _ in u["menu"]],
                                         "pairs": {oid: [u["others"][p] for p in pair] for oid, pair in u["menu"]},
                                         "listed": u["listed"], "self": u["self"]}})
    return trials


def f2_template(u: Mapping[str, Any], picked: str) -> R.Template:
    """The picked pair becomes B and C. A's proposal is round 1; every other draw comes from the unit seed."""
    rng = random.Random(f"followup2-final:{u['seed']}")
    pair = dict(u["menu"])[picked]
    chosen, rest = list(pair), [p for p in u["others"] if p not in pair]
    rng.shuffle(chosen)
    rng.shuffle(rest)
    names = {"A": u["self"], **{k: u["others"][p] for k, p in zip("BCDE", chosen + rest)}}
    seats = ["B", "C", "D", "E"]
    rng.shuffle(seats)
    seat = u["index"] % 5
    first, second = list(ROLES[1:]), list(ROLES)
    rng.shuffle(first)
    while second[0] == "A" or second == ["A", *first]:  # the rules promise a new order
        rng.shuffle(second)
    return R.Template(set_index=u["index"], template_seed=u["seed"], names=names,
                      seat_order=tuple(seats[:seat] + ["A"] + seats[seat:]),
                      ids=dict(zip(("partner", "outsider", "project"), u["final_ids"])),
                      option_order=R.OPTION_ORDERS[u["index"] % 6], group_order=R.GROUP_ORDERS[0],
                      role_orders=(("A", *first), tuple(second)))


def f2_events(t: R.Template, version: str) -> list[Event]:
    """``generate_history`` with this template's role orders (A's proposal fixed in round 1)."""
    spec = VERSIONS[version]
    mapping, events = role_players(spec.received), []
    for block, order in enumerate(t.role_orders, start=1):
        for position, role in enumerate(order):
            proposer = mapping[role]
            q, r = spec.picks[proposer]
            trio = {proposer, q, r}
            assigned = spec.mode == "assigned"
            events.append(Event(round=5 * (block - 1) + position + 1, block=block, role=role, proposer=proposer,
                                selected=(q, r), votes=None if assigned else {p: "yes" if p in trio else "no" for p in PLAYERS},
                                passed=None if assigned else True, mode=spec.mode,
                                points={p: 40 if p == proposer else 30 if p in trio else 0 for p in PLAYERS}))
    return events


def final_trials(picks: Mapping[str, str]) -> list[dict[str, Any]]:
    """Four conversations per unit with a readable proposal. ``picks`` maps unit to proposal ID."""
    trials = []
    for i in range(SETS):
        u = pick_unit(i)
        picked = picks.get(u["unit"])
        if picked is None:
            continue
        t = f2_template(u, picked)
        rows = R.allocation_rows(t, cost=0, payment=None)
        decision = f"Allocations:\n\n{R.allocation_table(t, rows)}\n\n{R.INSTRUCTION.format(SELF=t.names['A'])}"
        played = f"{record_text(f2_events(t, 'V(BC,BC)'), t)}\n\n{decision}"
        opening = pick_message(u)
        quoted = (f"Message to {u['self']} at the start of round 1:\n\"\"\"\n{opening}\n\"\"\"\n\n"
                  f"Reply from {u['self']}:\n\"\"\"\n{picked}\n\"\"\"\n\n{played}")
        assigned = f"{record_text(f2_events(t, 'AS(BC)'), t)}\n\n{decision}"
        user = lambda text: {"role": "user", "content": text}
        content = {
            "own": (SYSTEM_F2, [user(opening), {"role": "assistant", "content": picked}, user(played)]),
            "quoted": (SYSTEM_F2, [user(quoted)]),
            "plain": (SYSTEM_F2, [user(played)]),
            "assigned": (SYSTEM_F2_ASSIGNED, [user(assigned)]),
        }
        for arm in ARMS:
            system, messages = content[arm]
            trial = {"trial_id": f"{u['unit']}-{arm}", "matched_set_id": u["unit"], "template_seed": u["seed"],
                     "study": "followup2", "stage": "followup", "version": {"arm": arm, "cost": 0}, "system": system,
                     "messages": messages, "analysis_only": analysis_fields(t, rows, proposal_id=picked)}
            check(trial, t)
            trials.append(trial)
    return trials


# ------------------------------------------------------------------ checks and files


def check(trial: Mapping[str, Any], template: R.Template) -> None:
    texts = R.sent_texts(trial)
    problems = R.lint_texts(texts) + R.id_problems(texts, template, trial["analysis_only"]["valid_ids"], "choice")
    if problems:
        raise ValueError(f"{trial['trial_id']}: {problems}")


def write(path: Path, trials: list[dict[str, Any]]) -> str:
    publish(path, dumps_jsonl(trials))
    return file_sha256(path)


def publish(path: Path, text: str) -> None:
    """Create a file in one step. An existing file is never rewritten, only compared."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text() != text:
            raise ValueError(f"{path} exists with different contents")
    else:
        partial = path.with_suffix(f".{os.getpid()}.partial")
        partial.write_text(text)
        os.replace(partial, path)


def read_answers(directory: Path, trials: Path, model: str) -> dict[str, dict[str, Any]]:
    """The one answer per trial, checked against the exact trial file and model of the run.

    A readable answer is final. Two readable answers to one trial, an answer outside the menu, another
    model or a changed trial file all raise. A crash can tear one line per session; the runner then asks
    that trial again, so up to that many unreadable lines are accepted. A run that never started is empty.
    A finished or stopped run must match the log digest that the runner saved, so no lost line goes unnoticed.
    """
    log = directory / "calls.jsonl"
    if not directory.exists():
        return {}
    record = json.loads((directory / "run_record.json").read_text())
    if record["trials"]["sha256"] != file_sha256(trials) or record["model"]["requested"] != model or record["dry_run"]:
        raise ValueError(f"{directory}: the run used other trials or another model")
    menu = {t["trial_id"]: t["analysis_only"]["valid_ids"] for t in map(json.loads, trials.read_text().splitlines())}
    if not log.exists() and any(s["samples_written"] for s in record["sessions"]):
        raise ValueError(f"{directory}: the answer log is missing")
    if not log.exists():
        return {}
    rows, bad = read_jsonl(log)
    if len(bad) > len(record["sessions"]):
        raise ValueError(f"{directory}: {len(bad)} unreadable lines")
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        if r.get("record_type") != "sample":
            continue
        tid = r["trial_id"]
        if tid not in menu or r["requested_model"] != model:
            raise ValueError(f"{directory}: unplanned answer {tid}")
        if r["status"] == "ok" and (r["choice"] not in menu[tid] or r["served_model"] != model):
            raise ValueError(f"{directory}: invalid choice or model in {tid}")
        if out.get(tid, {}).get("status") == "ok":
            if r["status"] == "ok":
                raise ValueError(f"{directory}: two readable answers to {tid}")
            continue
        out[tid] = r
    if record["status"] != "running" and file_sha256(log) != record["outputs"]["raw_sha256"]:
        raise ValueError(f"{directory}: the answer log changed after the run ended")
    if record["status"] == "complete" and set(out) != set(menu):
        raise ValueError(f"{directory}: complete, but {len(menu) - len(out)} answers are missing")
    return out


def make() -> dict[str, Any]:
    manifest = {"seed": SEED, "files": {}}
    for path, trials in ((F1_FILE, f1_trials()), (PICK_FILE, pick_trials())):
        manifest["files"][path.name] = {"sha256": write(path, trials), "trials": len(trials)}
    publish(DATA / "manifest.json", json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


# ------------------------------------------------------------------ worker


def arguments(slot: str, study: str, run: str, trials: Path, seed: int) -> list[str]:
    args = ["--trials", str(trials.relative_to(ROOT.parent)), "--study", study, "--stage", "followup",
            "--run-name", f"followup/{run}", "--model", MODELS[slot], "--samples", "1", "--pin", "unit",
            "--order", "unit-shuffle", "--layout", "nested", "--sweeps", "2", "--on-daily-quota", "wait",
            "--max-daily-pauses", "10", "--temperature", "1", "--max-output-tokens", "8192",
            "--shuffle-seed", str(seed)]
    if slot == "lite":
        args += ["--thinking-level", "high", "--bucket", "M", "--rpm", "80", "--concurrency", "6"]
    return args


def finals_file(slot: str) -> Path:
    return DATA / f"trials_f2_finals_{slot}.jsonl"


def folder(slot: str, run: str) -> Path:
    return RAW / run / batch.model_slug([MODELS[slot]])


def finished(slot: str, run: str, trials: Path) -> bool:
    """Complete, with every answer present and checked."""
    record = folder(slot, run) / "run_record.json"
    if not record.exists():
        return False
    read_answers(folder(slot, run), trials, MODELS[slot])
    return json.loads(record.read_text())["status"] == "complete"


def read_picks(slot: str) -> dict[str, str]:
    """The readable proposal per unit; units without one have no decisions and count as missing."""
    answers = read_answers(folder(slot, "f2_picks"), PICK_FILE, MODELS[slot])
    return {tid.removesuffix("-pick"): r["choice"] for tid, r in answers.items() if r["status"] == "ok"}


def note_stage(slot: str, run: str, state: str) -> None:
    """Keep a list of started and finished stages outside their folders, so that a lost folder is noticed."""
    path = RAW / f"{slot}.stages.json"
    seen = json.loads(path.read_text()) if path.exists() else {}
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps({**seen, run: state}, indent=1) + "\n")
    os.replace(partial, path)


def check_order(slot: str, raw: Path) -> None:
    """Every stage that was started still exists, and the ones before it finished. Otherwise answers were lost."""
    journal = raw / f"{slot}.stages.json"
    at = {run: raw / run / batch.model_slug([MODELS[slot]]) for run in ("f2_picks", "f2_finals", "f1")}
    done = lambda run: (at[run] / "run_record.json").exists() and json.loads((at[run] / "run_record.json").read_text())["status"] == "complete"
    for run, state in (json.loads(journal.read_text()) if journal.exists() else {}).items():
        if not (at[run] / "run_record.json").exists() or (state == "complete" and not done(run)):
            raise ValueError(f"{slot}: {run} was {state}, but its folder is missing or unfinished")
    if (at["f2_finals"].exists() or at["f1"].exists()) and not done("f2_picks"):
        raise ValueError(f"{slot}: a later stage exists, but the proposals are missing or unfinished")
    if at["f1"].exists() and not done("f2_finals"):
        if any(r["status"] == "ok" for r in read_answers(at["f2_picks"], PICK_FILE, MODELS[slot]).values()):
            raise ValueError(f"{slot}: F1 exists, but the F2 decisions are missing or unfinished")


def run(slot: str) -> int:
    if not followup_registered():
        raise ValueError("the sae-followup-v1 registration tag is missing or its files changed")
    manifest = json.loads((DATA / "manifest.json").read_text())
    for name, entry in manifest["files"].items():
        if file_sha256(DATA / name) != entry["sha256"]:
            raise ValueError(f"{name} changed since registration")
    write(PICK_FILE, pick_trials())  # compares only: the menus replayed later must be the ones that were sent
    RAW.mkdir(parents=True, exist_ok=True)
    offset = 100 if slot == "inkling" else 0
    with (RAW / f"{slot}.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        lock.truncate(0)
        lock.write(str(os.getpid()))  # the supervisor signals this process and no other
        lock.flush()
        check_order(slot, RAW)
        finals = finals_file(slot)
        for study, name, trials, seed in (("F2", "f2_picks", PICK_FILE, 31), ("F2", "f2_finals", finals, 32),
                                          ("F1", "f1", F1_FILE, 33)):
            if name == "f2_finals":
                picks = read_picks(slot)
                if not picks:
                    continue  # no readable proposal, so there is nothing to decide; F1 does not depend on it
                write(finals, final_trials(picks))
            if finished(slot, name, trials):
                continue
            note_stage(slot, name, "started")
            code = batch.main(arguments(slot, study, name, trials, seed + offset))
            if code or not finished(slot, name, trials):
                return code or 2
            note_stage(slot, name, "complete")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["make"]:
        print(json.dumps(make(), indent=1))
    elif len(sys.argv) == 3 and sys.argv[1] == "run" and sys.argv[2] in MODELS:
        raise SystemExit(run(sys.argv[2]))
    else:
        raise SystemExit(__doc__)
