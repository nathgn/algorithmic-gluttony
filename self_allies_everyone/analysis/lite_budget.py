"""Apply the D49 budget rule to a completed, independently qualified pilot. No provider calls."""
from __future__ import annotations

import json

from ..harness.ledger import SpendLedger
from ..harness.logs import PROJECT_ROOT

LITE = "openrouter/google/gemini-3.1-flash-lite@google-ai-studio/flex"


def review(rows, summary, ledger):
    if (summary.get("status") != "pass" or not summary.get("project_passes")
            or summary.get("primary_model") != LITE):
        raise ValueError("Flash-Lite Flex did not qualify")
    if any(r["requested_model"] != LITE or r["stage"] != "pilot" for r in rows):
        raise ValueError("wrong pilot source")
    choices = [r for r in rows if r["trial"]["task"] == "choice"]
    if len({(r["trial_id"], r["sample_index"]) for r in choices}) != 340:
        raise ValueError("expected 340 scheduled choices")
    if ledger["reservations"]:
        raise ValueError("review only after paid workers have released their holds")
    # Count all attempts and retries, even if a later row supersedes an earlier one.
    model = ledger["by_model"][LITE]
    if not 0 < model["usd"] <= .90 or model["worst_case_usd"] < model["usd"]:
        raise ValueError("check the pilot ledger")
    expected = sum(r["cost_usd"] for r in choices) / 340
    worst = sum(r["worst_case_cost_usd"] for r in choices) / 340
    if not 0 < expected <= worst or expected * 340 > model["usd"] + 1e-8:
        raise ValueError("check the pilot charges")
    # D49 uses 2,240 even if the actual mandatory design is smaller.
    required = {"expected": expected * 2240 * 1.25, "worst": worst * 2240 * 1.25}
    reserve = ledger["by_bucket"]["H"]
    available = {
        "expected": min(3.70 - model["usd"], 6.20 - reserve["expected_usd"], ledger["remaining_usd"]),
        "worst": min(3.70 - model["worst_case_usd"], 6.20 - reserve["worst_case_usd"],
                     ledger["worst_case_remaining_usd"]),
    }
    return {"required_usd": required, "remaining_usd": available,
            "fits": all(required[k] <= available[k] for k in required)}


def main():
    root = PROJECT_ROOT / "outputs"
    summary = json.loads((root / "tables/lite_qualification/study1_pilot_summary.json").read_text())
    log, = (root / "raw/openrouter/lite_pilot").glob("*/calls.jsonl")
    result = review([json.loads(line) for line in log.read_text().splitlines()], summary, SpendLedger().snapshot())
    print(json.dumps(result, indent=2))
    if not result["fits"]:
        raise SystemExit("Keep direct G1 under D49")


if __name__ == "__main__":
    main()
