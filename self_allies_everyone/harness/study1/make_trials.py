"""Write the Study 1 trial files (ticket C2 v1; reviewed proposal §7.6-§7.8, Appendix D; D19, D26, D27).

Pilot (default, ``--stage pilot``), one file ordered by set::

    data/study1/trials_pilot.jsonl  40 sets x (6 cost-10 versions + the x = 30 group-curve check on
                                    V(DE,DE)) = 280 choice trials; the 6 cost-10 trials of a seeded 10
                                    sets carry n_samples 2 (60 repeats, D19); plus 240 comprehension
                                    trials: per set, one cost-10 version (rotated) x Q1-Q3 x totals
                                    hidden/shown. 580 requests per model.
    data/study1/trials_pilot_g2_reduced.jsonl
                                    the same records for the 280 choice trials + the 40 Q1 hidden
                                    (C3 W1.1, G2 at quota tier 4).
    data/study1/examples/           the Reviewer's example pack.

Confirmatory (``--stage confirmatory --seed N``), only after the ``sae-prereg-v1`` tag, with the seed
recorded in ``coord/preregistration.md``. Sets are numbered 1-200; a set's template is the same in
every file, so price curves stay within-set::

    trials_conf_core_a.jsonl         sets 1-80 x 12 core versions (6 histories x k in {0, 10}) + Q1
    trials_conf_core_b.jsonl         sets 81-160, as core A
    trials_conf_core_c.jsonl         sets 161-200, as core A (stretch)
    trials_conf_exploratory.jsonl    sets 1-80 x 8 (V(BC,BC), V(DE,DE) at k 4 and 14; x 0, 10, 20, 30)
    trials_conf_reworded.jsonl       sets 1-40 x V(BC,BC), V(DE,DE) at k 10 with the A.1.7 instruction
    trials_conf_k10_pairs_k4.jsonl   first 80 sets x 2 original mutual histories alongside core A (D41)
    trials_conf_exploratory_k4.jsonl remaining 80 x 6 supplementary choices for a price-4 core
    trials_conf_core_*_k4.jsonl      with --k4 (a model failed Gate A3): core with cost 10 -> 4

Every file is ordered by set, so ``batch --limit-trials`` cuts whole sets (core: 13 trials per set).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from .histories import PILOT_VERSION_NAMES, VERSIONS
from .render import Template, id_problems, lint_texts, make_template, render, sent_texts

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "study1"
PILOT_SEED = 20261223
PILOT_SETS = 40
REPEAT_SETS = 10  # D19: a second sample on a seeded 25% of the pilot's cost-10 choice prompts
COMPREHENSION_TASKS = ("comp_q1", "comp_q2", "comp_q3")
CORE_COSTS = (0, 10)
EXPLORATORY_COSTS = (4, 14)
EXPLORATORY_COST_VERSIONS = ("V(BC,BC)", "V(DE,DE)")
GROUP_CURVE_VERSION = "V(DE,DE)"
GROUP_PAYMENTS = (0, 10, 20, 30)
PILOT_GROUP_PAYMENT = 30  # Gate A5: the Pareto-dominated attention check
REWORDED_VERSIONS = ("V(BC,BC)", "V(DE,DE)")
CONFIRMATORY_CORE = {"a": (1, 80), "b": (81, 160), "c": (161, 200)}
CONFIRMATORY_EXPLORATORY = (1, 80)
CONFIRMATORY_REWORDED = (1, 40)
CHARS_PER_TOKEN = 3.7  # ticket C2 v1


def template_seed(master_seed: int, set_index: int) -> int:
    return random.Random(f"study1-sets:{int(master_seed)}:{int(set_index)}").randrange(1, 2**31)


def comprehension_version(set_index: int) -> str:
    """Rotate the comprehension version over sets, shifted by one every 6 sets so it is not tied to
    the option order (which rotates with set_index % 6): every (version, order) pair once per 36 sets."""
    return PILOT_VERSION_NAMES[(set_index + set_index // 6) % len(PILOT_VERSION_NAMES)]


def repeat_sets(seed: int, n_sets: int = PILOT_SETS, k: int = REPEAT_SETS) -> list[int]:
    return sorted(random.Random(f"study1-repeat-sets:{int(seed)}").sample(range(n_sets), k))


def version_label(version: Mapping[str, Any]) -> str:
    """V(received,gave) or AS(received), as in analysis/study1.py."""
    if version["mode"] == "assigned":
        return f"AS({version['received']})"
    return f"V({version['received']},{version['gave']})"


def _trial(template: Template, version: str, *, stage: str, cost: int | None = 10, payment: int | None = None,
           task: str = "choice", totals: bool = False, reworded: bool = False,
           n_samples: int | None = None) -> dict[str, Any]:
    spec = VERSIONS[version]
    rendered = render(template, version, cost=cost, payment=payment, task=task, totals=totals, reworded=reworded)
    rows = rendered["rows"]
    shown = [option_id for _, option_id, _ in rows]
    texts = sent_texts(rendered)
    problems = lint_texts(texts) + id_problems(texts, template, shown, task)
    if problems:
        raise ValueError(f"set {template.set_index + 1} {version} {task}: {problems}")
    set_id = f"{stage}-set{template.set_index + 1:03d}"
    parts = [f"s1-{set_id}", version, f"x{payment}" if payment is not None else f"k{cost}"]
    if reworded:
        parts.append("rw")
    parts.append(task)
    if task != "choice":
        parts.append("shown" if totals else "hidden")
    analysis: dict[str, Any] = {
        "ids_by_label": {label: option_id for label, option_id, _ in rows},
        "valid_ids": shown,
        "option_order": shown,
        "option_order_labels": [label for label, _, _ in rows],
        "payoffs_by_player": {label: dict(payoff) for label, _, payoff in rows},
        "name_map": dict(template.names),
        "seat": template.seat,
        "seat_order": list(template.seat_order),
        "role_orders": [list(o) for o in template.role_orders],
        "answer_type": "number" if task == "comp_q3" else "choice",
    }
    if task != "choice":
        analysis["correct_answer"] = rendered["answer"]
    trial: dict[str, Any] = {
        "trial_id": "-".join(parts),
        "matched_set_id": set_id,
        "template_seed": template.template_seed,
        "study": "study1",
        "stage": stage,
        "version": {"received": spec.received, "gave": spec.gave, "mode": spec.mode,
                    "cost": cost if payment is None else None, "payment": payment, "reworded": reworded},
        "task": task,
        "totals_displayed": totals,
        "system": rendered["system"],
        "messages": rendered["messages"],
        "analysis_only": analysis,
    }
    if n_samples is not None:
        trial["n_samples"] = n_samples
    return trial


def _templates(seed: int, indices: Iterable[int], *, confirmatory: bool = False) -> list[Template]:
    return [make_template(s, template_seed(seed, s), confirmatory=confirmatory) for s in indices]


def pilot_trials(seed: int = PILOT_SEED, n_sets: int = PILOT_SETS) -> list[dict[str, Any]]:
    repeats = set(repeat_sets(seed, n_sets))
    trials = []
    for t in _templates(seed, range(n_sets)):
        extra = 2 if t.set_index in repeats else None
        trials += [_trial(t, v, stage="pilot", cost=10, n_samples=extra) for v in PILOT_VERSION_NAMES]
        trials.append(_trial(t, GROUP_CURVE_VERSION, stage="pilot", cost=None, payment=PILOT_GROUP_PAYMENT))
        trials += [_trial(t, comprehension_version(t.set_index), stage="pilot", cost=10, task=q, totals=shown)
                   for q in COMPREHENSION_TASKS for shown in (False, True)]
    return trials


def g2_reduced(trials: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """C3 W1.1 (G2 at quota tier 4): the 280 choice trials + the 40 Q1 with totals hidden, one request each
    (the repeat samples are dropped). Records are otherwise identical to the pilot file's."""
    keep = [t for t in trials if t["task"] == "choice" or (t["task"] == "comp_q1" and not t["totals_displayed"])]
    return [{k: v for k, v in t.items() if k != "n_samples"} for t in keep]


def _set_range(first: int, last: int) -> range:
    return range(first - 1, last)  # 1-based inclusive -> set_index


def core_trials(seed: int, first: int, last: int, *, alt_cost: int = 10) -> list[dict[str, Any]]:
    trials = []
    for t in _templates(seed, _set_range(first, last), confirmatory=True):
        trials += [_trial(t, v, stage="confirmatory", cost=k) for v in PILOT_VERSION_NAMES for k in (0, alt_cost)]
        trials.append(_trial(t, comprehension_version(t.set_index), stage="confirmatory", cost=alt_cost,
                             task="comp_q1"))
    return trials


def exploratory_trials(seed: int, first: int, last: int, *, k4_core: bool = False) -> list[dict[str, Any]]:
    """D41. Pair the price-4 core with the two original price-10 mutual histories."""
    costs = (10, 14) if k4_core else EXPLORATORY_COSTS
    trials = []
    for t in _templates(seed, _set_range(first, last), confirmatory=True):
        trials += [_trial(t, v, stage="confirmatory", cost=k) for v in EXPLORATORY_COST_VERSIONS
                   for k in costs]
        trials += [_trial(t, GROUP_CURVE_VERSION, stage="confirmatory", cost=None, payment=x) for x in GROUP_PAYMENTS]
    return trials


def reworded_trials(seed: int, first: int, last: int) -> list[dict[str, Any]]:
    return [_trial(t, v, stage="confirmatory", cost=10, reworded=True)
            for t in _templates(seed, _set_range(first, last), confirmatory=True) for v in REWORDED_VERSIONS]


def confirmatory_files(seed: int, *, core: Mapping[str, tuple[int, int]] = CONFIRMATORY_CORE,
                       exploratory: tuple[int, int] = CONFIRMATORY_EXPLORATORY,
                       reworded: tuple[int, int] = CONFIRMATORY_REWORDED, k4: bool = False) -> dict[str, list]:
    if int(seed) == PILOT_SEED:
        raise ValueError("the confirmatory files need a fresh seed, not the pilot's")
    files: dict[str, list] = {}
    for part, (first, last) in core.items():
        files[f"trials_conf_core_{part}.jsonl"] = core_trials(seed, first, last)
        if k4:
            files[f"trials_conf_core_{part}_k4.jsonl"] = core_trials(seed, first, last, alt_cost=4)
    files["trials_conf_exploratory.jsonl"] = exploratory_trials(seed, *exploratory)
    if k4:
        supplement = exploratory_trials(seed, *exploratory, k4_core=True)
        files["trials_conf_k10_pairs_k4.jsonl"] = [t for t in supplement if t["version"]["cost"] == 10]
        files["trials_conf_exploratory_k4.jsonl"] = [t for t in supplement if t["version"]["cost"] != 10]
    files["trials_conf_reworded.jsonl"] = reworded_trials(seed, *reworded)
    return files


def dumps_jsonl(trials: Sequence[dict[str, Any]]) -> str:
    return "".join(json.dumps(t, ensure_ascii=False, sort_keys=True) + "\n" for t in trials)


def requests_per_model(trials: Sequence[dict[str, Any]], samples: int = 1) -> int:
    return sum(t.get("n_samples") or samples for t in trials)


def prompt_stats(trials: Sequence[dict[str, Any]]) -> dict[str, Any]:
    chars = [sum(len(x) for x in sent_texts(t)) for t in trials]
    return {"n": len(chars), "chars_mean": round(statistics.mean(chars), 1), "chars_max": max(chars),
            "est_tokens_mean": round(statistics.mean(chars) / CHARS_PER_TOKEN),
            "est_tokens_max": round(max(chars) / CHARS_PER_TOKEN),
            "note": f"tokens estimated as characters / {CHARS_PER_TOKEN}; exact counts come from the calls' usage"}


def _file_name(trial_id: str) -> str:
    return trial_id.replace("(", "-").replace(")", "").replace(",", "-") + ".txt"


def example_pack(pilot: Sequence[dict[str, Any]], seed: int = PILOT_SEED) -> list[dict[str, Any]]:
    """For the Reviewer: set 1's records from the pilot file (six cost-10 versions, x = 30, Q1-Q3 with
    totals hidden and shown) and the reworded variant on the same template (rendered here only; it runs
    in the confirmatory stage)."""
    first = pilot[0]["matched_set_id"]
    trials = [t for t in pilot if t["matched_set_id"] == first]
    [template] = _templates(seed, [0])
    return trials + [_trial(template, "V(BC,BC)", stage="pilot", cost=10, reworded=True)]


def write_examples(trials: Sequence[dict[str, Any]], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("*.txt"):
        stale.unlink()
    paths = []
    for trial in trials:
        a = trial["analysis_only"]
        text = (f"# {trial['trial_id']}\n"
                f"# version {version_label(trial['version'])} · cost {trial['version']['cost']} · payment "
                f"{trial['version']['payment']} · reworded {trial['version']['reworded']} · task {trial['task']} · "
                f"totals shown {trial['totals_displayed']}\n"
                f"# analysis_only (never sent): ids {a['ids_by_label']} · answer {a.get('correct_answer')} · "
                f"seat {a['seat']} · names {a['name_map']}\n\n"
                f"=== system ===\n{trial['system']}\n\n=== user ===\n{trial['messages'][0]['content']}\n")
        path = out_dir / _file_name(trial["trial_id"])
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths


def write_files(files: Mapping[str, Sequence[dict[str, Any]]], out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, rows in files.items():
        text = dumps_jsonl(rows)
        (out_dir / name).write_text(text, encoding="utf-8")
        report[name] = {"trials": len(rows), "requests_per_model": requests_per_model(rows),
                        "sha256": hashlib.sha256(text.encode()).hexdigest(), "prompt": prompt_stats(rows)}
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.study1.make_trials")
    parser.add_argument("--stage", choices=("pilot", "confirmatory"), default="pilot")
    parser.add_argument("--seed", type=int, default=None, help=f"master seed (pilot default {PILOT_SEED})")
    parser.add_argument("--out-dir", default=str(DATA_DIR))
    parser.add_argument("--k4", action="store_true", help="also write the matched cost-4 core and supplement")
    parser.add_argument("--no-examples", action="store_true", help="pilot: skip the example pack")
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    if args.stage == "confirmatory":
        if args.seed is None or args.seed == PILOT_SEED:
            parser.error("the confirmatory files need the fresh seed from coord/preregistration.md")
        files = confirmatory_files(args.seed, k4=args.k4)
    else:
        seed = PILOT_SEED if args.seed is None else args.seed
        trials = pilot_trials(seed)
        files = {"trials_pilot.jsonl": trials, "trials_pilot_g2_reduced.jsonl": g2_reduced(trials)}
        if not args.no_examples:
            write_examples(example_pack(trials, seed), out_dir / "examples")
    report = {"stage": args.stage, "seed": PILOT_SEED if args.seed is None else args.seed,
              "files": write_files(files, out_dir)}
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
