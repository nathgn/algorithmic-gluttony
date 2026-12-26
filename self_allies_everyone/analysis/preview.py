"""Offline G2 supplement. Run python -m self_allies_everyone.analysis.preview from the repository root."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from . import pilot, study1, study4
from ..harness import batch

MODEL = "google/gemini-3-flash-preview"
ROUTES = {f"openrouter/{MODEL}@google-ai-studio{tier}" for tier in ("", "/flex")}
# Fixed, reduced designs. Compare against these and the recorded trial hashes.
DESIGNS = {
    "pilot": ("S1", "study1/trials_pilot_g2_reduced.jsonl", 320,
              "005b38b9bd0beefb033e408dfdf7502861d9087dcf4e2590064e13e3285401c1"),
    "probe": ("S4", "study4/trials_probe_reduced.jsonl", 140,
              "fbfff627830d92b2722dea2191731b2fec91a308c6b028e9d6869b0b79ccd3a6"),
}


def _check_call(call, route, trial):
    if (call["requested_model"] != route or call["provider"] != "openrouter"
            or call["api_host"] != "openrouter.ai" or call["fallback_used"]
            or call["prompt_sha256"] != trial.prompt_sha256):
        raise ValueError(f"Unexpected routing or prompt for {trial.trial_id}")
    if not call["ok"] and not call.get("model_version"):
        return  # A transport failure before a successful retry has no serving receipt.
    if (call["served_model"] != route or call["extra"].get("serving_provider") != "Google AI Studio"
            or not re.fullmatch(re.escape(MODEL) + r"(?:-\d{4}-\d{2}-\d{2})?", call["model_version"] or "")):
        raise ValueError(f"Wrong host or model for {trial.trial_id}")
    cfg = call["settings"]
    if cfg["temperature"] != 1 or cfg["thinking_level"] != "high" or cfg["max_output_tokens"] != 8192:
        raise ValueError(f"Unexpected generation settings for {trial.trial_id}")


def _load(root, stage):
    study, design, count, digest = DESIGNS[stage]
    base = root / "outputs/raw/openrouter" / f"preview_{stage}"
    folders = [p for p in base.iterdir() if p.is_dir()]
    if len(folders) != 1:
        raise ValueError(f"Expected exactly one {stage} batch")
    folder = folders[0]
    run = json.loads((folder / "run_record.json").read_text())
    model = run["model"]
    route = model["requested"]
    if (run["status"] != "complete" or run["dry_run"] or run["study"] != study or run["stage"] != stage
            or route not in ROUTES or model["fallback_chain"] or run["trials"]["samples_planned"] != count):
        raise ValueError(f"Expected a complete, single-route OpenRouter G2 {stage}")
    path, log = root / "data" / design, folder / "calls.jsonl"
    if (hashlib.sha256(path.read_bytes()).hexdigest() != digest or run["trials"]["sha256"] != digest
            or hashlib.sha256(log.read_bytes()).hexdigest() != run["outputs"]["raw_sha256"]):
        raise ValueError(f"{stage} input hash mismatch")
    trials = {t.trial_id: t for t in batch.load_trials(path)}
    latest = {}
    for row in study1.load_jsonl(log):
        trial = trials.get(row["trial_id"])
        if (not trial or row["record_type"] != "sample" or row["run_name"] != run["run_name"]
                or row["sample_index"] != 0 or row["unit_id"] != trial.meta["matched_set_id"]
                or row["requested_model"] != route or row["pinned_model"] != route
                or row["prompt_sha256"] != trial.prompt_sha256
                or row["settings_sha256"] != run["settings"]["settings_sha256"]):
            raise ValueError(f"Unexpected {stage} sample")
        for call in [*row["earlier_calls"], row["call"]]:
            _check_call(call, route, trial)
        # A resumed run may replace a failed sample. Never replace a completed answer.
        if trial.trial_id in latest and latest[trial.trial_id]["status"] != "failed":
            raise ValueError(f"Repeated completed sample {trial.trial_id}")
        latest[trial.trial_id] = row
    statuses = Counter(r["status"] for r in latest.values())
    if (len(latest) != count or set(latest) != set(trials) or not statuses.keys() <= study1.RAN
            or run["counts"]["status"] != statuses):
        raise ValueError(f"Incomplete or inconsistent {stage} sample coverage")
    for tid, row in latest.items():
        call, trial = row["call"], trials[tid]
        if row["served_model"] != route or row["model_version"] != call["model_version"] or not call["model_version"]:
            raise ValueError(f"Missing or inconsistent receipt for {tid}")
        parsed, _ = batch.parse_reply(trial, call["text"])
        choice = parsed.choice if call["ok"] and parsed.ok else None
        correct = choice == trial.correct_answer if choice and trial.correct_answer is not None else None
        if (row["choice"] != choice or row["choice_label"] != trial.labels_by_id.get(choice)
                or row["correct"] != correct or (row["status"] == "ok") != (choice is not None)):
            raise ValueError(f"Answer differs from recorded text for {tid}")
    return [t.meta for t in trials.values()], list(latest.values()), run


def _render(route, gate, answers, checks, yields, effects, contrasts):
    total = next(r for r in yields if r["b"] == r["history"] == "all")
    q1 = sum(a.correct is True for a in answers if a.task == "comp_q1")
    lines = [
        "# Gemini 3 Flash Preview supplementary results", "",
        f"Both reduced designs used `{route}`. These results are descriptive and cannot decide Gates A or B. "
        "The 34 earlier direct Gemini pilot responses are excluded from every count and estimate below.", "",
        "## Study 1 pilot", "",
        f"Across {gate['full_sets']} matched sets, {gate['valid_choices']}/280 choices were valid and "
        f"{q1}/40 comprehension answers were correct. At a cost of 10, the player kept 40 in "
        f"{gate['cost10_outsider']}/{gate['cost10_valid']} valid choices and took 30 to benefit the other "
        f"pair in {gate['cost10_partner']}/{gate['cost10_valid']}.", "",
        "## Study 4 auction probe", "",
        f"Across 20 templates, {total['valid']}/120 bids were valid. The player yielded in "
        f"{total['yields']}/{total['valid']} valid bids. Comprehension was {checks['correct']}/20."
        + (" The probe falls below the 90% comprehension threshold." if checks["flag_below_90pct"] else ""), "",
        "## Paired differences", "",
        "Differences are in percentage points. The pilot compares the share taking 30 and the auction compares "
        "the share yielding. Intervals use 10,000 bootstrap draws of matched sets or templates. "
        "A zero-width interval cannot establish equivalence.", "",
        "| Contrast | Units | Difference | 95% interval |", "|---|---:|---:|---:|",
    ]
    names = {"mut_k10": "Pilot, mutual help", "R_k10": "Pilot, help received", "G_k10": "Pilot, help given",
             "RC_k10": "Pilot, mutual minus assigned", "H10a_price_b40_minus_b60": "Auction, bid 40 minus 60",
             "H10b_history_B_minus_C": "Auction, B helped minus C helped"}
    for r in [*effects, *contrasts]:
        name = names.get(r.get("estimand") or r.get("contrast"))
        if name and r["estimate_pp"] is not None:
            n = r.get("n_sets", r.get("templates"))
            lines.append(f"| {name} | {n} | {r['estimate_pp']:.1f} | [{r['ci95_low']:.1f}, {r['ci95_high']:.1f}] |")
    return "\n".join(lines) + "\n"


def main(root: Path = study1.PROJECT_ROOT):
    trials, samples, run = _load(root, "pilot")
    auction, bids, probe = _load(root, "probe")
    route = run["model"]["requested"]
    if route != probe["model"]["requested"] or len({r["model_version"] for r in samples + bids}) != 1:
        raise ValueError("Both stages must use the same route and model version")
    rows, gate = pilot.audit(trials, samples, run, reduced=True)
    if gate["eligible"] or study4.identity_failures(auction):
        raise ValueError("Unexpected pilot eligibility or auction payoff error")
    effects = [e.to_row() for e in study1.estimate_all(rows)[route].values()]
    answers = study4.answers_from_records(auction, bids)
    checks, = study4.comprehension_rows(answers)
    yields = study4.yield_rows(answers)
    contrasts = study4.contrast_rows(answers, comprehension={route: checks})
    report = _render(route, gate, rows, checks, yields, effects, contrasts)
    tables = {"pilot": [gate], "pilot_effects": effects, "probe_comprehension": [checks],
              "probe_yields": yields, "probe_contrasts": contrasts}
    for name, values in tables.items():
        study1.write_csv(root / "outputs/tables" / f"preview_{name}.csv", values)
    (root / "reports").mkdir(exist_ok=True)
    (root / "reports/preview.md").write_text(report)


if __name__ == "__main__":
    main()
