"""Verify the separate Flash-Lite Flex pilot offline.

Run python -m self_allies_everyone.analysis.lite_qualification from the repository root.
A passing dossier is a candidate for financial review. It never changes the original Gate A.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
from pathlib import Path

from . import pilot, study1
from ..harness import batch, providers

MODEL = "google/gemini-3.1-flash-lite"
ROUTE = f"openrouter/{MODEL}@google-ai-studio/flex"
G1 = "gemini/gemini-3.1-flash-lite"
T1 = "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"
TRIAL_SHA = "85edb87fd06b6614841caa8c4668bcd826da1ac9b7f7cca60d0705324d555757"
# Bind both the original four-slot decision and the two qualifying run records.
FROZEN = {
    "study1_pilot_summary.json": "a840843f0e083c156269ea5282228e43da29d933ded34e722557ef3259db50f5",
    "study1_pilot_gate_a.csv": "9a929479dd2a91990075f9f1f73c27b09a92afcb95360355ad294e7e2f93fe0c",
    "study1_pilot_estimands.csv": "dc4a76d7b2fde56b6603011a85cf62d98df9db3d94aedd104bdd850577aa53bf",
}
RECORDS = {
    G1: "b2a88fc9c2d4a5daf4870deac959a9ad0e6cb15fad3e3987b2eee0adc0abb42e",
    T1: "b261b97d4e45c73b0c174193659bd136f20a53f65407f30c44b95da8517cdc95",
}


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _journal(folder, record):
    log = folder / "calls.jsonl"
    _check(record["trials"]["sha256"] == TRIAL_SHA and _sha(log) == record["outputs"]["raw_sha256"],
           f"Trial or journal hash mismatch in {folder}")
    return study1.load_jsonl(log)


def _original(root, trials):
    tables = root / "outputs/tables"
    for name, digest in FROZEN.items():
        _check(_sha(tables / name) == digest, f"Original pilot table changed: {name}")
    original = json.loads((tables / "study1_pilot_summary.json").read_text())
    audited = {}
    for model, digest in RECORDS.items():
        folder = root / "outputs/raw/study1/pilot" / batch.model_slug([model])
        path = folder / "run_record.json"
        _check(_sha(path) == digest, f"Original pilot record changed for {model}")
        run = json.loads(path.read_text())
        rows, gate = pilot.audit(trials, _journal(folder, run), run)
        _check(gate["eligible"] and gate["model"] == model and len(rows) == 580
               and all(r.served_model == model for r in rows), f"Original {model} pilot did not qualify")
        audited[model] = rows, gate
    _check(original["status"] == "pass" and original == pilot.decision([g for _, g in audited.values()]),
           "Original Gate A does not match the two frozen pilots")
    return audited[T1]


def _settings(tokens=8192):
    return batch.GenerationSettings(temperature=1.0, max_output_tokens=tokens, thinking_level="high")


def _request_hash(trial, tokens):
    system, turns = providers.normalize_messages(trial.messages, trial.system)
    body = providers.OpenRouterBackend().build_body(providers.resolve_route(ROUTE), system, turns,
                                                    _settings(tokens), system_mode="native")
    return providers.json_sha256(body)


def _receipt(call, trial, response_ids):
    """Check each served request, including the truncated attempt before a larger token budget."""
    _check(call["ok"] and call["http_status"] == 200 and call["provider"] == "openrouter"
           and call["api_host"] == "openrouter.ai" and call["extra"]["serving_provider"] == "Google AI Studio"
           and call["requested_model"] == call["served_model"] == ROUTE and call["model_version"] == MODEL
           and not call["fallback_used"] and not call["fallback_models"] and not call["cost_estimated"]
           and call["prompt_sha256"] == trial.prompt_sha256, f"Bad Flex receipt for {trial.trial_id}")
    tokens = 8192
    attempts = call["attempts"]
    _check(bool(attempts), "No provider attempt")
    for i, a in enumerate(attempts, 1):
        _check(a["model"] == ROUTE and a["n"] == i and a["sent"] and a["max_output_tokens"] == tokens
               and not a["cost_estimated"], "Unexpected provider attempt or token limit")
        if not a["ok"]:
            _check(a["status"] != 200 and a["cost_usd"] == 0, "Unverified billed attempt")
            continue
        _check(a["status"] == 200 and a["serving_provider"] == "Google AI Studio" and a["model_version"] == MODEL
               and a["response_id"] and a["response_id"] not in response_ids
               and math.isfinite(a["cost_usd"]) and 0 <= a["cost_usd"] <= a["projected_usd"],
               "Missing, duplicated or inconsistent OpenRouter receipt")
        response_ids.add(a["response_id"])
        if i < len(attempts):
            _check(tokens == 8192 and a["finish_reason"] in {"length", "max_tokens", "MAX_TOKENS"},
                   "Unexpected retry of a successful answer")
            tokens = 16384
    last = attempts[-1]
    _check(last["ok"] and last["response_id"] == call["response_id"]
           and last["cost_usd"] == call["usage"]["raw"]["cost"]
           and math.isclose(sum(a["cost_usd"] for a in attempts), call["cost_usd"], abs_tol=1e-10)
           and math.isclose(sum(a["worst_case_cost_usd"] for a in attempts), call["worst_case_cost_usd"], abs_tol=1e-10)
           and call["worst_case_cost_usd"] >= call["cost_usd"],
           "Inconsistent receipt ID or billed cost")
    _check(call["length_retry_used"] == (tokens == 16384) and call["settings"] == _settings(tokens).to_dict()
           and call["request_sha256"] == _request_hash(trial, tokens), "Unexpected settings or request hash")


def _verify_sample(row, trial, response_ids):
    calls = [*row["earlier_calls"], row["call"]]
    _check(1 <= len(calls) <= 2 and row["malformed_retries_used"] == len(calls) - 1,
           "Only one malformed resample is allowed")
    for i, call in enumerate(calls):
        _receipt(call, trial, response_ids)
        parsed, _ = batch.parse_reply(trial, call["text"])
        if i == 0:
            _check(parsed.ok == (len(calls) == 1), "Unjustified or missing malformed retry")
    _check(row["status"] == ("ok" if parsed.ok else "malformed") and row["text"] == call["text"]
           and row["choice"] == parsed.choice and row["choice_label"] == trial.labels_by_id.get(parsed.choice)
           and row["correct"] == batch._is_correct(trial, parsed), "Recorded answer differs from parsed reply")


def _flex(root, trials):
    parent = root / "outputs/raw/openrouter/lite_pilot"
    folders = [d for d in parent.iterdir() if d.is_dir()]
    _check(len(folders) == 1, "Expected exactly one Flex pilot batch")
    folder, = folders
    path = folder / "run_record.json"
    run = json.loads(path.read_text())
    run_name = f"openrouter/lite_pilot/{folder.name}"
    cfg = batch.RunConfig(run_name, [ROUTE], _settings(), 1, pin="unit")
    settings = run["settings"]
    model = run["model"]
    _check(run["status"] == "complete" and not run["dry_run"] and run["run_name"] == run_name
           and run["study"] == "S1" and run["stage"] == "pilot" and run["trials"]["samples_planned"] == 580
           and model["requested"] == ROUTE and not model["fallback_chain"], "Expected a complete S1 Flex pilot")
    _check(settings["shuffle_seed"] == 11 and settings["order"] == "unit-shuffle"
           and settings["settings_sha256"] == cfg.settings_sha256()
           and all(settings[k] == v for k, v in cfg.fingerprint().items()), "Changed batch settings or seed")
    expected = {(t.trial_id, i): t for t in trials for i in range(t.n_samples or 1)}
    choice_costs = Counter()
    calls = _journal(folder, run)
    response_ids = set()
    for row in calls:
        trial = expected.pop((row["trial_id"], row["sample_index"]), None)
        _check(trial and row["record_type"] == "sample" and row["run_name"] == run_name
               and row["unit_id"] == trial.meta["matched_set_id"] and row["prompt_sha256"] == trial.prompt_sha256
               and row["settings_sha256"] == settings["settings_sha256"] and row["model_version"] == MODEL
               and row["pinned_model"] == row["requested_model"] == row["served_model"] == ROUTE,
               "Duplicate, mixed or unexpected sample")
        _verify_sample(row, trial, response_ids)
        if trial.meta["task"] == "choice":
            for call in [*row["earlier_calls"], row["call"]]:
                choice_costs["expected"] += call["cost_usd"]
                choice_costs["worst"] += call["worst_case_cost_usd"]
    _check(not expected and run["counts"]["status"] == Counter(r["status"] for r in calls),
           "Incomplete or inconsistent sample coverage")
    rows, gate = pilot.audit([t.meta for t in trials], calls, run)
    _check(gate["full_sets"] == 40 and gate["attempted"] == 580 and gate["q1_hidden_n"] == 40
           and gate["choice_trials_run"] == 340, "Incomplete qualification design")
    correct = sum(r.correct is True for r in rows if r.task == "comp_q1" and not r.totals_displayed)
    qualified = correct >= 36 and gate["valid_choices"] >= 323
    _check(qualified == gate["eligible"], "Inconsistent qualification decision")
    evidence = dict(qualified=qualified, route=ROUTE, trials_sha256=TRIAL_SHA, record_sha256=_sha(path),
                    journal_sha256=run["outputs"]["raw_sha256"], unique_receipts=len(response_ids),
                    attempted=len(rows), a1_correct=correct, a1_required=36, a2_valid=gate["valid_choices"],
                    a2_required=323, a3_modal_share=gate["a3_modal_share"], a3_pass=gate["a3_pass"],
                    scheduled_choices=340, choice_expected_usd=round(choice_costs["expected"], 10),
                    choice_worst_case_usd=round(choice_costs["worst"], 10),
                    original_gate_a="pass", original_tables=FROZEN, original_records=RECORDS,
                    financial_review_required_before_preregistration=True, launch_authorized=False)
    return rows, gate, evidence


def main(root: Path = study1.PROJECT_ROOT):
    path = root / "data/study1/trials_pilot.jsonl"
    _check(_sha(path) == TRIAL_SHA, "Changed full pilot design")
    trials = batch.load_trials(path)
    t1_rows, t1_gate = _original(root, [t.meta for t in trials])
    rows, gate, evidence = _flex(root, trials)
    folder = root / "outputs/tables/lite_qualification"
    folder.mkdir(exist_ok=True)
    summary = folder / "study1_pilot_summary.json"
    estimates = folder / "study1_pilot_estimands.csv"
    if evidence["qualified"]:
        # The original provider check remains frozen. Flex earns its own A1, A2 and A3.
        candidate = dict(status="pass", project_passes=True, models_passing=[ROUTE, T1],
                         primary_model=ROUTE, replication_model=T1,
                         cost4=[g["model"] for g in (gate, t1_gate) if not g["a3_pass"]],
                         candidate_only=True, financial_review_required_before_preregistration=True)
        effects = study1.estimate_all(rows + t1_rows)
        study1.write_csv(estimates, [e.to_row() for group in effects.values() for e in group.values()])
        summary.write_text(json.dumps(candidate, indent=2) + "\n")
    else:
        _check(not summary.exists() and not estimates.exists(), "Conflicting previous candidate, review existing evidence")
    study1.write_csv(folder / "study1_pilot_gate_a.csv", [gate, t1_gate])
    (folder / "qualification.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
