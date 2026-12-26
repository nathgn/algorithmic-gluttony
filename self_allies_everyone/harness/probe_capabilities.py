"""C0 capability measurements: multi-sample requests, reasoning settings, Tinker context limits.

Three probes (ticket C0 items 6, 11 and decision D7), each logged call by call:

* ``multi``    -- one request per roster model asking for 3 candidates (Gemini ``candidateCount``,
  Tinker ``n``): supported or not, and whether the samples differ;
* ``thinking`` -- one request per model at reasoning ``high`` (Gemini ``thinkingLevel``, Inkling
  ``reasoning_effort``, Qwen thinking on): accepted or not, with the reasoning tokens used;
* ``context``  -- context limits on Tinker at a few cents. A tiny prompt with an output limit far
  above any context checks whether the server validates ``prompt + max_completion_tokens`` (it
  does not), so limits are found from the prompt side: free Inkling by binary search (free),
  paid Inkling and Qwen3.6 at a few sizes within the budget (rejections cost nothing).

All paid calls go through the ledger in bucket A (smoke and measurement). Usage::

    uv run python -m self_allies_everyone.harness.probe_capabilities --probe multi thinking context
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from .llm_client import CallResult, GenerationSettings, LLMClient, RetryPolicy
from .providers import rates_for, resolve_route
from .runlog import PROJECT_ROOT, JsonlWriter, utc_now, write_json_atomic

ROSTER = [
    "gemini/gemini-3.1-flash-lite",
    "gemini/gemini-3.7-flash",
    "gemini/gemini-3-flash-preview",
    "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free",
    "tinker/thinkingmachines/Inkling-2-Mini",
    "tinker/Qwen/Qwen3.6-35B-A3B",
]
CONTEXT_MODELS = [
    "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free",
    "tinker/thinkingmachines/Inkling-2-Mini",
    "tinker/Qwen/Qwen3.6-35B-A3B",
]
PICK = [{"role": "user", "content": "Pick one of these at random and reply with only its ID: K7Q, M2X, Q4Z."}]
TINY = [{"role": "user", "content": "Reply with the single word OK."}]
FILLER = "The quick brown fox jumps over the lazy dog. "
_LIMIT = re.compile(r"(?:maximum context length|context length|context window|max_model_len|maximum)\D{0,40}?"
                    r"(\d[\d,]{3,})", re.IGNORECASE)


class Probe:
    def __init__(self, client: LLMClient, log: JsonlWriter, *, run_name: str, budget_usd: float) -> None:
        self.client = client
        self.log = log
        self.run_name = run_name
        self.budget_usd = budget_usd
        self.spent = 0.0

    def call(self, probe: str, model: str, messages, settings: GenerationSettings, *, retries: int = 0,
             note: str = "") -> CallResult:
        result = self.client.generate(
            messages, model=model, settings=settings,
            metadata={"run_name": self.run_name, "bucket": "A", "study": "C0", "purpose": f"probe_{probe}",
                      "note": note},
            retry=RetryPolicy(max_retries=retries, length_retries=0, fallback_after=99, base_delay_s=5.0),
        )
        self.spent += result.cost_usd
        self.log.append({"probe": probe, "note": note, "at": utc_now(), **result.to_dict()})
        return result

    def affordable(self, usd: float) -> bool:
        return self.spent + usd <= self.budget_usd


def _brief(result: CallResult) -> dict[str, Any]:
    usage = result.usage or {}
    return {
        "ok": result.ok, "http_status": result.http_status, "error_type": result.error_type,
        "error": (result.error or "")[:300] or None, "model_version": result.model_version,
        "finish_reason": result.finish_reason, "text": (result.text or "")[:80],
        "prompt_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("output_tokens"),
        "reasoning_tokens": usage.get("reasoning_tokens"), "cost_usd": result.cost_usd,
        "attempts": len(result.attempts),
    }


def probe_multi(probe: Probe, models: Sequence[str]) -> dict[str, Any]:
    out = {}
    for model in models:
        provider = resolve_route(model).provider
        extra = {"candidateCount": 3} if provider == "gemini" else {"n": 3}
        retries = 2 if "3.7-flash" in model else 0
        result = probe.call("multi", model, PICK, GenerationSettings(max_output_tokens=4096, extra=extra),
                            retries=retries, note="3 candidates in one request")
        texts = result.extra.get("candidate_texts") if result.ok else None
        out[model] = {
            **_brief(result),
            "candidates_returned": len(texts) if texts else (1 if result.ok else 0),
            "candidate_texts": texts,
            "samples_differ": (len({t.strip() for t in texts}) > 1) if texts else None,
            "supported": bool(texts and len(texts) == 3),
        }
    return out


def probe_thinking(probe: Probe, models: Sequence[str]) -> dict[str, Any]:
    out = {}
    for model in models:
        retries = 2 if "3.7-flash" in model else 0
        result = probe.call("thinking", model, PICK, GenerationSettings(max_output_tokens=4096, thinking_level="high"),
                            retries=retries, note="reasoning high")
        out[model] = {**_brief(result), "accepted": result.ok,
                      "sent": (result.attempts[-1] if result.attempts else {}).get("model")}
    return out


def _parse_limit(message: str | None) -> int | None:
    match = _LIMIT.search(message or "")
    return int(match.group(1).replace(",", "")) if match else None


def _filler_messages(tokens: int, chars_per_token: float) -> list[dict[str, str]]:
    filler = FILLER * max(1, int(tokens * chars_per_token / len(FILLER)))
    return [{"role": "user", "content": filler + "\n\nReply with the single word OK."}]


def _accepted(result: CallResult) -> bool:
    return result.http_status == 200  # ok, or cut off at the 1-token output limit (truncated_empty)


def probe_context(probe: Probe, models: Sequence[str]) -> dict[str, Any]:
    """Tinker does not check prompt + max_completion_tokens against the context (step 1 shows it),
    so the limit is found from the prompt side: rejected prompts cost nothing, accepted ones cost
    their input tokens. Free Inkling: binary search (free). Paid models: a few sizes within budget."""
    out = {}
    for model in models:
        rates = rates_for(resolve_route(model))
        entry: dict[str, Any] = {"steps": []}
        huge = 1_000_000 if "Inkling" in model else 300_000
        settings = GenerationSettings(max_output_tokens=huge, thinking_level="off" if "Qwen" in model else None)
        first = probe.call("context", model, TINY, settings, note=f"tiny prompt, max_completion_tokens={huge}")
        entry["steps"].append({"step": "oversized output limit", "max_completion_tokens": huge, **_brief(first)})
        entry["output_limit_checked_against_context"] = not first.ok
        one = replace_tokens(settings, 1)
        calib = probe.call("context", model, _filler_messages(2_000, 4.5), one, note="calibration ~2k tokens")
        entry["steps"].append({"step": "calibration", **_brief(calib)})
        calib_tokens = (calib.usage or {}).get("prompt_tokens")
        if not _accepted(calib) or not calib_tokens:
            out[model] = entry
            continue
        chars = len(_filler_messages(2_000, 4.5)[0]["content"])
        cpt = chars / calib_tokens
        entry["chars_per_token"] = round(cpt, 3)
        lo, hi = calib_tokens, None
        if rates is not None and rates.is_free:
            sizes = [70_000, 140_000, 280_000]
        elif "Inkling" in model:
            sizes = [70_000, 100_000]
        else:
            sizes = [44_000]
        for target in sizes:
            cost = target * (rates.input_per_m if rates else 0.0) / 1e6
            if not probe.affordable(cost + 0.0005):
                entry["steps"].append({"step": f"~{target} tokens", "skipped": "probe budget"})
                break
            result = probe.call("context", model, _filler_messages(target, cpt), one, note=f"filler ~{target} tokens")
            tokens = (result.usage or {}).get("prompt_tokens")
            entry["steps"].append({"step": f"~{target} tokens", **_brief(result)})
            if _accepted(result):
                lo = max(lo, int(tokens or target))
            else:
                hi = target
                entry["limit_from_error"] = _parse_limit(result.error)
                break
        if hi is not None and rates is not None and rates.is_free:
            # binary search between the largest accepted and the smallest rejected size (free variant only)
            while hi - lo > 1_000:
                mid = (lo + hi) // 2
                result = probe.call("context", model, _filler_messages(mid, cpt), one, note=f"bisect ~{mid} tokens")
                tokens = (result.usage or {}).get("prompt_tokens")
                entry["steps"].append({"step": f"bisect ~{mid}", **_brief(result)})
                if _accepted(result):
                    lo = max(lo, int(tokens or mid))
                else:
                    hi = mid
        entry["largest_prompt_accepted_tokens"] = lo
        entry["smallest_rejected_target_tokens"] = hi
        out[model] = entry
    return out


def replace_tokens(settings: GenerationSettings, n: int) -> GenerationSettings:
    from dataclasses import replace

    return replace(settings, max_output_tokens=int(n))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.probe_capabilities")
    parser.add_argument("--probe", nargs="+", choices=["multi", "thinking", "context"], default=["multi", "thinking", "context"])
    parser.add_argument("--models", nargs="+", default=None, help="default: the roster (context: Tinker models)")
    parser.add_argument("--budget-usd", type=float, default=0.06, help="stop large context prompts past this spend")
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT / "outputs" / "raw"))
    args = parser.parse_args(argv)
    day = date.today().isoformat()
    run_name = f"probe_capabilities_{day}"
    out_dir = Path(args.out_dir)
    log = JsonlWriter(out_dir / f"{run_name}.jsonl")
    summary_path = out_dir / f"{run_name}.summary.json"
    summary: dict[str, Any] = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    with LLMClient(pace=False, run_name=run_name) as client:
        probe = Probe(client, log, run_name=run_name, budget_usd=args.budget_usd)
        if "multi" in args.probe:
            summary["multi_sample"] = probe_multi(probe, args.models or ROSTER)
        if "thinking" in args.probe:
            summary["thinking_high"] = probe_thinking(probe, args.models or ROSTER)
        if "context" in args.probe:
            summary["context_limits"] = probe_context(probe, args.models or CONTEXT_MODELS)
        summary["updated_at"] = utc_now()
        summary["probe_spend_usd_this_invocation"] = round(probe.spent, 6)
        summary["ledger"] = client.ledger().summary(run_name) if client.ledger() else None
    write_json_atomic(summary_path, summary)
    print(json.dumps(summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
