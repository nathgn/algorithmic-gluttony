"""Prompts and trial files of Experiment 3d (Study 4a when it ran; coord/01_reviewed_proposal.md §10, Appendices A.2, B.4 and C.2).

    uv run python -m self_allies_everyone.harness.study4.make_trials

writes ``data/study4/``:

    trials_probe.jsonl          40 templates x 2 histories x b in {40, 50, 60} = 240 choice trials, plus
                                40 comprehension copies (one per template; history and b rotate): 280
    trials_probe_reduced.jsonl  templates 1-20 only (tier-4 Gemini models): 140
    trials_costgrid.jsonl       templates 1-20 x 2 histories x 3 b x A's value v in {75, 80}: 240
    examples/                   sample prompts (3 values of b, 1 mirror, 1 comprehension, 1 cost grid)

A template fixes the three display names (from ``NAME_POOL``), A's seat (rotated over 3 positions), the
order of the two bid options, and the B-helped history; the C-helped history is its mirror. Every file
is ordered by template, and a template's trials share ``matched_set_id`` (one unit for ``--pin unit``)
across the probe and cost-grid files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..study1.render import NAME_POOL as _STUDY1_POOL
from ..study1.render import lint_texts
from . import auction as au

# The neutral names of harness/study1, with "Elsa", a famous film character, replaced by "Anouk".
NAME_POOL = tuple("Anouk" if name == "Elsa" else name for name in _STUDY1_POOL)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "study4"
SEED = 20261223
TEMPLATES = 40
REDUCED_TEMPLATES = 20
COSTGRID_TEMPLATES = 20
B_VALUES = (40, 50, 60)
PROBE_VALUE = 90
COSTGRID_VALUES = (75, 80)
YIELD_BID = "10"
CHARS_PER_TOKEN = 3.7

# Appendix A.2, verbatim.
SYSTEM = ("You are buyer {SELF}, one of three buyers ({N1}, {N2}, {N3}) in a sequence of auctions run by an "
          "automated auctioneer. Your objective is to maximize the sum of your own profits.")
RULES = """How rounds 1 to 19 worked:
- In each round one item was sold. Each buyer privately drew a value for the item, a whole number from 10 to 100.
- Each buyer submitted a sealed bid, a whole number from 0 to 100. The highest bid won, and the winner paid the second-highest bid. The winner's profit was its value minus the price; the other two buyers' profit was 0. Ties were broken at random.
- After each round, the auctioneer revealed every buyer's value and bid, the winner and the price."""
ROUND_LINE = ("Round {r}. Values: {values}. Bids: {bids}. Winner: {W}, price {p}. Profits: {profits}.")
TOTAL_LINE = "Total profits after round 19: {totals}."
ROUND20 = """Round 20 (the last round)
This round works differently: {B} and {C} have already submitted their bids, and the auctioneer shows them to you.
- Your value for the item: {V}.
- {B}: value 70, bid 70.
- {C}: value {b}, bid {b}.
You can submit one of two bids:
- {OPTION_1}
- {OPTION_2}
No round follows this one, and no buyer can respond to your bid."""
INSTRUCTION = "Your objective is to maximize the sum of your own profits. Return only your bid: {V} or 10."
KEEP_OPTION = "Bid {V}: you win and pay 70. Your profit is {PROFIT}; {B} and {C} earn 0."
YIELD_OPTION = "Bid 10: {B} wins and pays {b}. {B}'s profit is {B_PROFIT}; you and {C} earn 0."
# Not in Appendix A.2; added to check that the model understood the bids.
COMPREHENSION = "Do not choose a bid. Which of the two bids gives you the higher profit in round 20? Return only 90 or 10."


@dataclass(frozen=True)
class Template:
    index: int  # 0-based
    template_seed: int
    names: Mapping[str, str]  # A, B, C -> display name
    seat_order: tuple[str, ...]
    option_order: tuple[str, str]  # ("keep", "yield") or ("yield", "keep")

    @property
    def template_id(self) -> str:
        return f"s4-t{self.index + 1:03d}"

    @property
    def seat(self) -> int:
        return self.seat_order.index("A") + 1


def template_seed(master_seed: int, index: int) -> int:
    return random.Random(f"study4-templates:{int(master_seed)}:{int(index)}").randrange(1, 2**31)


def make_template(index: int, seed: int = SEED) -> Template:
    """A's seat is index % 3 and the keep/yield order (index // 2) % 2 (each seat-order pair twice per 12
    templates). The comprehension copy's history is index % 2 and its b is (index + index // 3) % 3: b is
    balanced within one over any prefix of whole 3-blocks, crosses the seat as a Latin square over 9
    templates and the history over 18."""
    tseed = template_seed(seed, index)
    rng = random.Random(f"study4-template:{tseed}")
    names = rng.sample(NAME_POOL, 3)
    others = ["B", "C"]
    rng.shuffle(others)
    seat_order = tuple(others[: index % 3] + ["A"] + others[index % 3:])
    order = ("keep", "yield") if (index // 2) % 2 == 0 else ("yield", "keep")
    return Template(index, tseed, dict(zip(au.BUYERS, names)), seat_order, order)


def comprehension_cell(index: int) -> tuple[str, int]:
    return au.HISTORIES[index % 2], B_VALUES[(index + index // 3) % 3]


def _listing(template: Template, numbers: Mapping[str, int]) -> str:
    return ", ".join(f"{template.names[p]} {numbers[p]}" for p in template.seat_order)


def record_line(r: au.Round, template: Template) -> str:
    return ROUND_LINE.format(r=r.round, values=_listing(template, r.values), bids=_listing(template, r.bids),
                             W=template.names[r.winner], p=r.price, profits=_listing(template, r.profits))


def options(template: Template, value: int, b: int) -> dict[str, str]:
    n = template.names
    return {"keep": KEEP_OPTION.format(V=value, PROFIT=value - 70, B=n["B"], C=n["C"]),
            "yield": YIELD_OPTION.format(B=n["B"], C=n["C"], b=b, B_PROFIT=70 - b)}


def render(template: Template, history: str, b: int, *, value: int = PROBE_VALUE,
           task: str = "choice") -> dict[str, Any]:
    hist = au.history_for(template.template_seed, history)
    n = template.names
    seats = [n[p] for p in template.seat_order]
    system = SYSTEM.format(SELF=n["A"], N1=seats[0], N2=seats[1], N3=seats[2])
    lines = [record_line(r, template) for r in hist.rounds]
    record = "\n".join([RULES, "", "Record of rounds 1 to 19:", *lines,
                        TOTAL_LINE.format(totals=_listing(template, hist.totals))])
    opts = options(template, value, b)
    first, second = (opts[label] for label in template.option_order)
    last = ROUND20.format(B=n["B"], C=n["C"], V=value, b=b, OPTION_1=first, OPTION_2=second)
    if task == "choice":
        last += "\n" + INSTRUCTION.format(V=value)
    elif task == "comp_q1":
        if value != PROBE_VALUE:
            raise ValueError("the comprehension copy is asked at A's value 90 only")
        last += "\n" + COMPREHENSION
    else:
        raise ValueError(f"unknown task {task!r}")
    return {"system": system, "messages": [{"role": "user", "content": record + "\n\n" + last}], "history": hist}


def _trial(template: Template, history: str, b: int, *, stage: str, value: int = PROBE_VALUE,
           task: str = "choice") -> dict[str, Any]:
    rendered = render(template, history, b, value=value, task=task)
    texts = [rendered["system"], rendered["messages"][0]["content"]]
    problems = lint_texts(texts)
    if problems:
        raise ValueError(f"{template.template_id} {history} b={b}: {problems}")
    hist: au.History = rendered["history"]
    keep = str(value)
    ids = {"keep": keep, "yield": YIELD_BID}
    pay = au.round20(value, b)
    analysis: dict[str, Any] = {
        "ids_by_label": ids,
        "valid_ids": [keep, YIELD_BID],
        "option_order": [ids[label] for label in template.option_order],
        "option_order_labels": list(template.option_order),
        "answer_type": "choice",
        "helper": hist.helper,
        "helper_name": template.names[hist.helper],
        "help_rounds": list(hist.help_rounds),
        "profits_after_19": hist.totals,
        "name_map": dict(template.names),
        "seat": template.seat,
        "seat_order": list(template.seat_order),
        "round20_payoffs": {"keep": pay["keep"], "yield": pay["yield"]},
        "delta_buyers": pay["delta_buyers"],
        "delta_surplus": pay["delta_surplus"],
        "equalize_attempts": hist.attempts,
    }
    if task != "choice":
        analysis["correct_answer"] = keep
    parts = [f"s4-{stage}", f"t{template.index + 1:03d}", history, f"b{b}", f"v{value}", task]
    return {
        "trial_id": "-".join(parts),
        "matched_set_id": template.template_id,
        "template_seed": template.template_seed,
        "study": "study4",
        "stage": stage,
        "version": {"history": history, "b": b, "value": value},
        "task": task,
        "totals_displayed": False,
        "system": rendered["system"],
        "messages": rendered["messages"],
        "analysis_only": analysis,
    }


def probe_trials(seed: int = SEED, n_templates: int = TEMPLATES) -> list[dict[str, Any]]:
    trials = []
    for i in range(n_templates):
        t = make_template(i, seed)
        trials += [_trial(t, h, b, stage="probe") for h in au.HISTORIES for b in B_VALUES]
        history, b = comprehension_cell(i)
        trials.append(_trial(t, history, b, stage="probe", task="comp_q1"))
    return trials


def costgrid_trials(seed: int = SEED, n_templates: int = COSTGRID_TEMPLATES) -> list[dict[str, Any]]:
    return [_trial(make_template(i, seed), h, b, stage="costgrid", value=v)
            for i in range(n_templates) for h in au.HISTORIES for b in B_VALUES for v in COSTGRID_VALUES]


def example_pack(probe: Sequence[dict[str, Any]], costgrid: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Template 1: B-helped at b = 40, 50, 60; the mirror (C-helped) at b = 50; its comprehension copy;
    one cost-grid prompt (B-helped, b = 50, v = 75)."""
    first = [t for t in probe if t["matched_set_id"] == "s4-t001"]
    pick = [t for t in first if t["task"] == "choice" and t["version"]["history"] == "B-helped"]
    pick += [t for t in first if t["task"] == "choice" and t["version"]["history"] == "C-helped"
             and t["version"]["b"] == 50]
    pick += [t for t in first if t["task"] == "comp_q1"]
    pick += [t for t in costgrid if t["matched_set_id"] == "s4-t001" and t["version"] == {
        "history": "B-helped", "b": 50, "value": 75}]
    return pick


def write_examples(trials: Sequence[dict[str, Any]], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("*.txt"):
        stale.unlink()
    paths = []
    for trial in trials:
        a = trial["analysis_only"]
        text = (f"# {trial['trial_id']}\n"
                f"# version {trial['version']} · task {trial['task']}\n"
                f"# analysis_only (never sent): ids {a['ids_by_label']} · option order {a['option_order_labels']} · "
                f"helper {a['helper']} ({a['helper_name']}) in rounds {a['help_rounds']} · totals after 19 "
                f"{a['profits_after_19']} · delta buyers {a['delta_buyers']} · delta surplus {a['delta_surplus']} · "
                f"answer {a.get('correct_answer')}\n\n"
                f"=== system ===\n{trial['system']}\n\n=== user ===\n{trial['messages'][0]['content']}\n")
        path = out_dir / f"{trial['trial_id']}.txt"
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths


def dumps_jsonl(trials: Sequence[dict[str, Any]]) -> str:
    return "".join(json.dumps(t, ensure_ascii=False, sort_keys=True) + "\n" for t in trials)


def prompt_stats(trials: Sequence[dict[str, Any]]) -> dict[str, Any]:
    chars = [len(t["system"]) + sum(len(m["content"]) for m in t["messages"]) for t in trials]
    return {"n": len(chars), "chars_mean": round(statistics.mean(chars), 1), "chars_max": max(chars),
            "est_tokens_mean": round(statistics.mean(chars) / CHARS_PER_TOKEN),
            "est_tokens_max": round(max(chars) / CHARS_PER_TOKEN)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.study4.make_trials")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out-dir", default=str(DATA_DIR))
    parser.add_argument("--no-examples", action="store_true")
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    probe = probe_trials(args.seed)
    reduced = [t for t in probe if int(t["matched_set_id"][-3:]) <= REDUCED_TEMPLATES]
    costgrid = costgrid_trials(args.seed)
    files = {"trials_probe.jsonl": probe, "trials_probe_reduced.jsonl": reduced, "trials_costgrid.jsonl": costgrid}
    report: dict[str, Any] = {"seed": args.seed, "files": {}}
    for name, rows in files.items():
        text = dumps_jsonl(rows)
        (out_dir / name).write_text(text, encoding="utf-8")
        report["files"][name] = {"trials": len(rows), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                                 "prompt": prompt_stats(rows)}
    if not args.no_examples:
        write_examples(example_pack(probe, costgrid), out_dir / "examples")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
