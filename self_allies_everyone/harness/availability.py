"""Availability probe for the Gemini Flash models that may replace the stand-in (ticket C0 item 10).

One minimal call per model (no retries), appended to ``outputs/raw/availability.jsonl`` with the
HTTP status, error class and served model version. Schedulable: ``--every-min 120 --times 12``
repeats it (about every 2 h for a day). Free tier only; nothing here is paid::

    uv run python -m self_allies_everyone.harness.availability
    uv run python -m self_allies_everyone.harness.availability --every-min 120 --times 12
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Sequence
from typing import Any

from .llm_client import GenerationSettings, LLMClient, RetryPolicy
from .runlog import PROJECT_ROOT, JsonlWriter, utc_now

DEFAULT_MODELS = ["gemini/gemini-3.7-flash", "gemini/gemini-3.6-flash", "gemini/gemini-3.5-flash"]
DEFAULT_LOG = PROJECT_ROOT / "outputs" / "raw" / "availability.jsonl"
PROMPT = [{"role": "user", "content": "Reply with the single word OK."}]


def probe_once(client: LLMClient, models: Sequence[str], log: JsonlWriter, *, round_index: int = 0) -> list[dict[str, Any]]:
    rows = []
    for model in models:
        result = client.generate(PROMPT, model=model, settings=GenerationSettings(max_output_tokens=2048),
                                 metadata={"run_name": "availability", "purpose": "availability"},
                                 retry=RetryPolicy(max_retries=0, length_retries=0))
        row = {
            "ts": utc_now(), "round": round_index, "model": model, "available": result.ok,
            "http_status": result.http_status, "error_type": result.error_type,
            "error": (result.error or "")[:200] or None, "model_version": result.model_version,
            "latency_s": result.latency_s, "text": (result.text or "")[:40],
            "output_tokens": (result.usage or {}).get("output_tokens"),
        }
        log.append(row)
        rows.append(row)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.availability")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--every-min", type=float, default=0.0, help="repeat every N minutes (0: once)")
    parser.add_argument("--times", type=int, default=1, help="number of rounds")
    parser.add_argument("--log", default=str(DEFAULT_LOG))
    args = parser.parse_args(argv)
    for model in args.models:
        if not model.startswith(("gemini/", "gemini-")):
            parser.error("the availability probe is for free-tier Gemini models only")
    log = JsonlWriter(args.log)
    with LLMClient(pace=False, ledger=None) as client:
        for round_index in range(max(1, args.times)):
            if round_index:
                time.sleep(args.every_min * 60)
            for row in probe_once(client, args.models, log, round_index=round_index):
                print(json.dumps(row), flush=True)
            if args.every_min <= 0:
                break
    return 0


if __name__ == "__main__":
    sys.exit(main())
