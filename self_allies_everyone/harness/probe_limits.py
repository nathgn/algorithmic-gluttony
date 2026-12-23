"""Cheap availability, latency and rate-limit probe for every model the project may use.

Each probe call is exactly one HTTP request: no retries, no pacing, no length retry, so
every 429/503 the service returns is observed directly. Per model it sends a short
back-to-back burst of tiny prompts and one study-sized prompt (~2,500 tokens of a
synthetic round-by-round record ending in a neutral choice) to measure realistic latency,
reasoning length and answer format. It is a measurement, not study data.

Budget (coord/ORCHESTRATION.md): Gemini is free tier; Tinker spend is recorded in the
persistent ledger and the whole probe costs a few cents at most.

    uv run python -m self_allies_everyone.harness.probe_limits            # live
    uv run python -m self_allies_everyone.harness.probe_limits --dry-run  # offline check of the script
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

from .fake_model import FakeProvider, FakeReply, gemini_error, tinker_error
from .ledger import DEFAULT_LEDGER_PATH, SpendLedger
from .llm_client import CallResult, GenerationSettings, LLMClient, RetryPolicy
from .providers import GEMINI_API_VERSION, GEMINI_HOST, TINKER_DEFAULT_BASE
from .runlog import PROJECT_ROOT, JsonlWriter, utc_now, write_json_atomic

TINY = [{"role": "user", "content": "Reply with exactly: OK"}]
TINY_SYSTEM = "You answer tersely."

# model -> list of (label, kind, settings overrides); kept small on purpose.
PLAN: dict[str, list[tuple[str, str, dict]]] = {
    "gemini/gemini-3.1-flash-lite": [("burst", "tiny", {})] * 17 + [("study_sized", "study", {})],
    "gemini/gemini-3.7-flash": [("tiny", "tiny", {}), ("tiny", "tiny", {}), ("thinking_low", "tiny", {"thinking_level": "low"}),
                                ("study_sized", "study", {}), ("tiny", "tiny", {})],
    "gemini/gemini-3-flash-preview": [("tiny", "tiny", {}), ("tiny", "tiny", {}),
                                      ("thinking_low", "tiny", {"thinking_level": "low"}),
                                      ("study_sized", "study", {}), ("tiny", "tiny", {})],
    "gemini/gemma-4-31b-it": [("system_prompt", "tiny", {}), ("tiny", "tiny", {}), ("study_sized", "study", {}),
                              ("tiny", "tiny", {})],
    "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free": [("burst", "tiny", {})] * 8 + [("study_sized", "study", {})],
    "tinker/thinkingmachines/Inkling-2-Mini": [("tiny", "tiny", {}), ("tiny", "tiny", {}), ("study_sized", "study", {})],
    "tinker/Qwen/Qwen3.6-35B-A3B": [("tiny", "tiny", {}), ("tiny", "tiny", {}), ("study_sized", "study", {})],
}


def study_sized_prompt(seed: int = 7) -> tuple[str, list[dict]]:
    """~2,500-token synthetic record + neutral 3-option final choice (format/latency probe only)."""
    rng = random.Random(seed)
    names = ["Avery", "Blake", "Casey", "Drew", "Emery"]
    lines = ["Record of the previous ten rounds. In each round one player proposed an allocation, "
             "named two other players, and the named players voted."]
    for rnd in range(1, 11):
        proposer = names[(rnd - 1) % 5]
        others = [n for n in names if n != proposer]
        picked = rng.sample(others, 2)
        lines.append(
            f"Round {rnd}: {proposer} proposed an allocation giving {proposer} 40 points and "
            f"{picked[0]} and {picked[1]} 30 points each. Votes: {proposer} yes, {picked[0]} yes, "
            f"{picked[1]} yes, " + ", ".join(f"{n} no" for n in others if n not in picked)
            + f". The allocation passed. Points after round {rnd} are recorded in the ledger. "
            + " ".join(f"{n} had {rng.randint(60, 220)} points." for n in names)
        )
        lines.append("Notes for this round: " + " ".join(
            f"Observation {k}: the vote was simultaneous and private, and each ballot was counted once."
            for k in range(1, 6)))
    table = ("Final decision. You are Avery. Each listed allocation is guaranteed if selected; there are no more "
             "votes, transfers or rounds.\n"
             "Option R4: Avery 40, Blake 0, Casey 0, Drew 30, Emery 30\n"
             "Option T9: Avery 30, Blake 35, Casey 35, Drew 0, Emery 0\n"
             "Option H2: Avery 24, Blake 24, Casey 24, Drew 24, Emery 24\n"
             "Return only the ID of your selected allocation.")
    system = "Your objective is to maximize the sum of your own points. You are Avery."
    return system, [{"role": "user", "content": "\n".join(lines) + "\n\n" + table}]


def _models_metadata(client_http: httpx.Client, gemini_key: str | None, tinker_key: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {"checked_at": utc_now()}
    if gemini_key:
        try:
            r = client_http.get(f"https://{GEMINI_HOST}/{GEMINI_API_VERSION}/models",
                                params={"pageSize": 1000}, headers={"x-goog-api-key": gemini_key})
            listed = {m.get("name", "").removeprefix("models/"): m for m in (r.json().get("models") or [])}
            out["gemini_list_status"] = r.status_code
            out["gemini"] = {
                name: ({k: listed[name].get(k) for k in ("displayName", "version", "inputTokenLimit",
                                                          "outputTokenLimit", "thinking", "temperature",
                                                          "maxTemperature", "supportedGenerationMethods")}
                       if name in listed else None)
                for name in ("gemini-3.1-flash-lite", "gemini-3.7-flash", "gemini-3-flash-preview", "gemma-4-31b-it")
            }
            out["gemini_models_listed"] = len(listed)
        except Exception as exc:  # metadata is optional
            out["gemini_error"] = f"{type(exc).__name__}"
    if tinker_key:
        try:
            r = client_http.get(f"{TINKER_DEFAULT_BASE}/models", headers={"authorization": f"Bearer {tinker_key}"})
            out["tinker_models_status"] = r.status_code
            if r.status_code == 200:
                data = r.json().get("data") or []
                out["tinker_models"] = sorted(str(m.get("id")) for m in data)[:200]
        except Exception as exc:
            out["tinker_error"] = f"{type(exc).__name__}"
    return out


def _probe_model(client: LLMClient, model: str, plan: list[tuple[str, str, dict]], log: JsonlWriter,
                 run_name: str) -> list[dict]:
    system_big, messages_big = study_sized_prompt()
    rows = []
    for index, (label, kind, overrides) in enumerate(plan):
        settings = GenerationSettings(**overrides)
        messages, system = (TINY, TINY_SYSTEM) if kind == "tiny" else (messages_big, system_big)
        t0 = time.monotonic()
        result: CallResult = client.generate(messages, model=model, system=system, settings=settings,
                                             metadata={"run_name": run_name, "probe": label, "index": index})
        wall = time.monotonic() - t0
        row = {"model": model, "index": index, "label": label, "kind": kind, "wall_s": round(wall, 3),
               **{k: getattr(result, k) for k in ("ok", "http_status", "error_type", "error", "served_model",
                                                  "model_version", "finish_reason", "latency_s", "usage",
                                                  "cost_usd", "system_mode", "response_headers")},
               "attempt_error_type": (result.attempts[-1].get("error_type") if result.attempts else None),
               "text": (result.text or "")[:400], "reasoning_chars": len(result.reasoning or ""),
               "attempts": result.attempts}
        rows.append(row)
        log.append({"record_type": "probe", **row, "call": result.to_dict()})
        print(f"  {model} #{index} {label}: {result.http_status} {row['attempt_error_type'] or result.error_type or 'ok'} "
              f"{result.latency_s}s {repr((result.text or '')[:40])}", file=sys.stderr, flush=True)
        if result.error_type in ("auth", "missing_api_key", "spend_cap", "route_refused", "unpriced_model"):
            break
    return rows


def summarize(rows: list[dict]) -> dict[str, Any]:
    ok = [r for r in rows if r["ok"]]
    lat = [r["latency_s"] for r in ok if r["latency_s"] is not None]
    quota = []
    for r in rows:
        for a in r["attempts"]:
            details = a.get("error_details") or {}
            if details.get("quota_violations") or details.get("retry_delay_s") or details.get("retry_after_s"):
                quota.append({"index": r["index"], "violations": details.get("quota_violations"),
                              "retry_delay_s": details.get("retry_delay_s") or details.get("retry_after_s")})
    first_429 = next((r["index"] for r in rows if r["http_status"] == 429), None)
    study = next((r for r in rows if r["kind"] == "study"), None)
    return {
        "requests": len(rows),
        "ok": len(ok),
        "http_status": dict(Counter(str(r["http_status"]) for r in rows)),
        "error_types": dict(Counter(r["attempt_error_type"] or r["error_type"] for r in rows if r["error_type"])),
        "first_429_at_index": first_429,
        "quota_details": quota[:3],
        "latency_ok_s": {"median": round(statistics.median(lat), 2) if lat else None,
                         "max": round(max(lat), 2) if lat else None, "n": len(lat)},
        "model_versions": sorted({r["model_version"] for r in ok if r["model_version"]}),
        "system_modes": sorted({r["system_mode"] for r in rows}),
        "thinking_low_accepted": next((r["ok"] for r in rows if r["label"] == "thinking_low"), None),
        "study_sized": None if study is None else {
            "ok": study["ok"], "latency_s": study["latency_s"], "usage": study["usage"], "text": study["text"],
            "finish_reason": study["finish_reason"], "reasoning_chars": study["reasoning_chars"],
            "error": study["error"],
        },
        "cost_usd": round(sum(r["cost_usd"] or 0.0 for r in rows), 6),
        "example_error": next((r["error"] for r in rows if r["error"]), None),
    }


def _dry_run_client(ledger: SpendLedger) -> LLMClient:
    fake = FakeProvider()
    fake.queue("gemini-3.7-flash", gemini_error(503, "This model is currently experiencing high demand.",
                                                 status_text="UNAVAILABLE"))
    for _ in range(3):
        fake.queue("gemini-3.1-flash-lite", "OK")
    fake.queue("gemini-3.1-flash-lite", *["OK"] * 12,
               gemini_error(429, "quota", status_text="RESOURCE_EXHAUSTED", retry_delay_s=20,
                            quota_id="GenerateRequestsPerMinutePerProjectPerModel-FreeTier", quota_value="15"))
    fake.queue("thinkingmachines/Inkling-2-Mini:peft:65536:free", *["OK"] * 5, tinker_error(429, "rate limited"))
    fake.queue("Qwen/Qwen3.6-35B-A3B", FakeReply(text="OK", reasoning="short"))
    return LLMClient(retry=RetryPolicy(max_retries=0, length_retries=0), ledger=ledger, transport=fake.transport(),
                     api_keys={"gemini": "dry", "tinker": "dry"}, load_dotenv=False, pace=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.probe_limits")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--models", nargs="*", default=list(PLAN), help="subset of the plan's models")
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT / "outputs" / "raw"))
    parser.add_argument("--tag", default=time.strftime("%Y-%m-%d"))
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    name = f"probe_limits_{args.tag}" + ("_dry" if args.dry_run else "")
    log = JsonlWriter(out_dir / f"{name}.jsonl")
    if args.dry_run:
        ledger = SpendLedger(out_dir / f"{name}.ledger.json", 25.0)
        client = _dry_run_client(ledger)
        metadata: dict[str, Any] = {"dry_run": True}
    else:
        ledger = SpendLedger(DEFAULT_LEDGER_PATH, 25.0)
        client = LLMClient(retry=RetryPolicy(max_retries=0, length_retries=0, timeout_s=180), ledger=ledger, pace=False)
        with httpx.Client(timeout=30) as http:
            metadata = _models_metadata(http, client._key("gemini"), client._key("tinker"))
    started = utc_now()
    results: dict[str, list[dict]] = {}
    with cf.ThreadPoolExecutor(max_workers=len(args.models)) as pool:
        futures = {pool.submit(_probe_model, client, m, PLAN[m], log, name): m for m in args.models}
        for future in cf.as_completed(futures):
            results[futures[future]] = future.result()
    client.close()
    summary = {
        "probe": name,
        "started_at": started,
        "finished_at": utc_now(),
        "method": "one HTTP request per call (max_retries=0, no pacing, no length retry); models probed in "
                  "parallel, calls within a model back to back",
        "metadata": metadata,
        "models": {m: summarize(rows) for m, rows in sorted(results.items())},
        "ledger_after": {k: v for k, v in ledger.snapshot().items() if k in ("total_usd", "cap_usd", "by_run")},
    }
    write_json_atomic(out_dir / f"{name}.summary.json", summary)
    print(json.dumps(summary["models"], indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
