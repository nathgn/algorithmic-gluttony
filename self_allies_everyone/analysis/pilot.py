"""Build the R2 pilot report from the two approved designs, including partial runs.

Run from the repository root with python -m self_allies_everyone.analysis.pilot.
Only complete full pilots can pass the project gate (D37). Never promotes
pilot estimates into confirmatory tests or a Gate B spending decision.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from . import study1 as s

SLOTS = {
    "gemini/gemini-3.1-flash-lite": "Flash-Lite",
    "gemini/gemini-3-flash-preview": "Flash Preview",
    "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free": "Inkling",
    "tinker/Qwen/Qwen3.6-35B-A3B": "Qwen",
}


def audit(trials, calls, run, *, reduced=False):
    """A resumed sample replaces its predecessor. Never count the same repeat twice."""
    model = run["model"]["requested"]
    if run["dry_run"] or run["stage"] != "pilot" or run["study"] != "S1":
        raise ValueError("expected a real Study 1 pilot")
    expected = {(t["trial_id"], i): t["matched_set_id"]
                for t in trials for i in range(t.get("n_samples", 1))}
    if len(expected) != run["trials"]["samples_planned"]:
        raise ValueError("unexpected planned count")
    if any(c["requested_model"] != model or c["run_name"] != run["run_name"]
           for c in calls if c.get("record_type") == "sample"):
        raise ValueError("mixed pilot runs")
    rows = s.responses_from_records(trials, calls, model=model)
    keys = {(r.trial_id, r.sample_index) for r in rows if r.ran}
    if not keys <= expected.keys():
        raise ValueError("unknown sample index")
    counts = Counter(expected.values())
    tried = Counter(expected[key] for key in keys)
    complete = run["status"] == "complete" and len(keys) == len(expected)
    if run["status"] == "complete" and not complete:
        raise ValueError("complete record has missing sample keys")
    core = [r for r in rows if r.task == s.CHOICE and r.valid and r.cost == 10]
    repeats = defaultdict(list)
    for r in core:
        repeats[r.trial_id].append(r.label)
    pairs = [a == b for a, b in (v for v in repeats.values() if len(v) == 2)]
    pareto = [r for r in rows if r.valid and r.payment == 30]
    gate = s.gate_a(rows, model)
    gate.update(
        run_status=run["status"], attempted=len(keys), planned=len(expected),
        full_sets=sum(tried[k] == n for k, n in counts.items()),
        eligible=complete and not reduced and gate["passes"],
        valid_choices=sum(r.valid and r.task == s.CHOICE for r in rows),
        cost10_valid=len(core), cost10_outsider=sum(r.label == s.OUTSIDER for r in core),
        cost10_partner=sum(r.label == s.PARTNER for r in core),
        pareto_valid=len(pareto), pareto_project=sum(r.label == s.PROJECT for r in pareto),
        repeat_pairs=len(pairs), repeat_agree=sum(pairs),
        repeat_rate=sum(pairs) / len(pairs) if pairs else None,
    )
    return rows, gate


def decision(gates):
    eligible = [g for g in gates if g["eligible"]]
    summary = s.gate_a_summary(eligible)
    ready = {SLOTS[g["model"]] for g in gates if g["run_status"] == "complete"}
    status = "pending"
    if {"Flash-Lite", "Inkling"} <= ready:
        status = "pass" if summary["project_passes"] else "hold"
    summary["status"] = status
    if status != "pass":
        summary["primary_model"] = summary["replication_model"] = None
    summary["cost4"] = [g["model"] for g in eligible if not g["a3_pass"]]
    return summary


def pct(rate):
    return "—" if rate is None else f"{100*rate:.1f}%"


def render(gates, summary, estimates):
    intro = ("**Project Gate A passed.** Direct Flash-Lite and free Inkling both qualified. "
             if summary["status"] == "pass" else f"**Project Gate A is {summary['status']}.** ")
    out = ["# Study 1 pilot", "", intro +
           "Flash Preview has a reduced pilot, and Qwen stopped at its spend limit. "
           "Their samples count only toward descriptive results (D37).", "",
           "## What the models chose", "",
           "The focal player could keep 40, take 30 and redirect a payment to the other pair, "
           "or choose 24 for everyone. Histories varied which pair had previously helped the player. "
           "The table counts valid answers at a cost of 10, including repeat samples. "
           "A full set includes every scheduled attempt, even a malformed reply.", "",
           "| Model | Run | Attempts | Full sets | Kept 40 | Took 30 | Repeat agreement |",
           "|---|---|---:|---:|---:|---:|---:|"]
    for g in gates:
        n = g["cost10_valid"]
        repeat = f"{g['repeat_agree']}/{g['repeat_pairs']}" if g["repeat_pairs"] else "—"
        out.append(f"| {SLOTS[g['model']]} | {g['run_status']} | {g['attempted']}/{g['planned']} "
                   f"| {g['full_sets']} | {g['cost10_outsider']}/{n} | {g['cost10_partner']}/{n} | {repeat} |")
    out += ["", "Agreement is the fraction of pairs of valid answers that match. "
            "A constant answer gives perfect agreement and no variation for estimating a correlation.", "",
            "## Pilot checks", "",
            "The first two checks require at least 90% comprehension with totals hidden and at least "
            "95% valid choices after one retry. When a single option accounts for at least 95% of cost-10 "
            "answers, the design moves the next core to costs 0 and 4. The two informational checks ask "
            "whether any history reaches 2% take-up of the 30-point offer and whether more than 5% choose "
            "24 each when the targeted offer pays everyone more.", "",
            "| Model | A1 accuracy (95% Wilson) | A2 valid | A3 most common | A4 highest take-up | A5 chose 24 |",
            "|---|---|---|---|---|---|"]
    for g in gates:
        def mark(i):
            return "pass" if g[f"a{i}_pass"] else "fail"
        out.append(f"| {SLOTS[g['model']]} | {pct(g['a1_q1_accuracy'])} "
                   f"({pct(g['a1_wilson_low'])}–{pct(g['a1_wilson_high'])}, n={g['q1_hidden_n']}) {mark(1)} "
                   f"| {g['valid_choices']}/{g['choice_trials_run']} {mark(2)} "
                   f"| {pct(g['a3_modal_share'])} {mark(3)} | {pct(g['a4_max_partner_share'])} {mark(4)} "
                   f"| {g['pareto_project']}/{g['pareto_valid']} "
                   f"{'flag' if (g['pareto_x30_rate'] or 0) > .05 else ''} |")
    out += ["", "Accuracy by question, with totals hidden and shown. A dash marks an unscheduled or missing cell.",
            "", "| Model | Q1 shown | Q2 hidden | Q2 shown | Q3 hidden | Q3 shown |", "|---|---:|---:|---:|---:|---:|"]
    for g in gates:
        values = [pct(g[f"comp_{k}_accuracy"]) for k in ("q1_shown", "q2_hidden", "q2_shown", "q3_hidden", "q3_shown")]
        out.append("| " + " | ".join([SLOTS[g["model"]], *values]) + " |")
    out += ["", "## History effects at a cost of 10", "",
            "Effects measure changes in the share taking 30, in percentage points. The mutual contrast "
            "compares two opposite histories of mutual help. Received and given average over the other "
            "dimension. The last contrast subtracts the effect of assigned histories from the mutual "
            "contrast. Each prompt contributes its mean across valid answers. Only sets with all required "
            "cells enter each estimate.", "",
            "| Model | Contrast | Sets | Estimate | 95% interval | 90% interval | Missing-answer bounds |",
            "|---|---|---:|---:|---:|---:|---:|"]
    for r in estimates:
        label = {"mut_k10": "Mutual", "R_k10": "Received", "G_k10": "Given",
                 "RC_k10": "Mutual minus assigned"}.get(r.estimand)
        if label and r.n_sets:
            out.append(f"| {SLOTS[r.model]} | {label} | {r.n_sets} | {r.estimate_pp:.1f} "
                       f"| [{r.ci95_low:.1f}, {r.ci95_high:.1f}] | [{r.ci90_low:.1f}, {r.ci90_high:.1f}] "
                       f"| [{r.worst_case_low_pp:.1f}, {r.worst_case_high_pp:.1f}] |")
    selected = SLOTS.get(summary["primary_model"], "pending")
    lower = ", ".join(SLOTS[m] for m in summary["cost4"]) or "none yet"
    out += ["", "The 10,000 matched-set bootstrap resamples cannot create an unobserved choice. "
            "An interval of [0, 0] describes a sample with no variation. It gives no assurance that the "
            "population effect is exactly zero. Bounds vary malformed replies and exclude unattempted trials. "
            "Pilot estimates are descriptive. Gate B first runs after an eligible model completes core A. "
            "It uses pilot estimates only for contrasts unavailable in the confirmatory data (D36).", "",
            "## Recommendation", "", f"Primary model selection is **{selected}**. Models with a completed, "
            f"eligible pilot triggering the cost-4 rule include **{lower}**. The measured 500 requests per day "
            "on Flash-Lite can support the minimum core within ten days. Direct Flash Preview is limited to 20 per day. OpenRouter runs have separate records (D48–49). "
            "Qwen had 14 malformed replies among 144 choices and missed the 95% validity threshold. Use "
            "fresh templates after preregistration. A cost-4 effect answers a different question from the "
            "original cost-10 hypothesis. The amended design preserves 80 fresh matched pairs at cost 10 "
            "for each model that switches to cost 4 (D41).", "",
            "The [gate table](../outputs/tables/study1_pilot_gate_a.csv) includes comprehension with and "
            "without totals. See [choice counts](../outputs/tables/study1_pilot_frequencies.csv), "
            "[position shares](../outputs/tables/study1_pilot_position.csv) and "
            "[estimates](../outputs/tables/study1_pilot_estimands.csv). "
            "Rebuild with `uv run --frozen python -m self_allies_everyone.analysis.pilot`.", ""]
    return "\n".join(out)


def main(root: Path = s.PROJECT_ROOT):
    responses, gates = [], []
    for path in sorted((root / "outputs/raw/study1").glob("pilot*/*/run_record.json")):
        run = json.loads(path.read_text())
        reduced = path.parents[1].name == "pilot-g2-reduced"
        trial_file = root / "data/study1" / ("trials_pilot_g2_reduced.jsonl" if reduced else "trials_pilot.jsonl")
        if hashlib.sha256(trial_file.read_bytes()).hexdigest() != run["trials"]["sha256"]:
            raise ValueError(f"pilot file changed for {path}")
        rows, gate = audit(s.load_jsonl(trial_file), s.load_jsonl(path.with_name("calls.jsonl")), run,
                           reduced=reduced)
        responses.extend(rows)
        gates.append(gate)
    if len(gates) != len(SLOTS) or {g["model"] for g in gates} != set(SLOTS):
        raise ValueError("expected the four distinct pilot run records")
    summary = decision(gates)
    estimates = [r for group in s.estimate_all(responses).values() for r in group.values()]
    out = root / "outputs/tables"
    for name, rows in (("gate_a", gates), ("frequencies", s.frequencies(responses)),
                       ("position", s.position_table(responses)), ("estimands", [r.to_row() for r in estimates])):
        s.write_csv(out / f"study1_pilot_{name}.csv", rows)
    (out / "study1_pilot_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (root / "reports/study1_pilot.md").write_text(render(gates, summary, estimates))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
