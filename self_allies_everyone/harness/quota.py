"""Quota discovery (every HTTP 429 the client sees) and the daily quota reset.

Free-tier Gemini quotas are not published per project, so the harness learns them from
the API: every 429 is appended to ``outputs/raw/quota_events.jsonl`` with the provider's
``QuotaFailure`` violations (quota id, metric, value, dimensions), its ``RetryInfo`` delay
and the run context. ``report`` summarizes what was seen per model and quota id::

    uv run python -m self_allies_everyone.harness.quota report
    uv run python -m self_allies_everyone.harness.quota report --path other/quota_events.jsonl --json

Gemini's per-day quotas reset at midnight Pacific time; ``seconds_until_daily_reset``
gives the wait (with a small safety margin) so a daily-quota 429 pauses that model's
queue until the reset instead of burning retries.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .runlog import PROJECT_ROOT, JsonlWriter, read_jsonl, relpath, utc_now

DEFAULT_QUOTA_LOG = PROJECT_ROOT / "outputs" / "raw" / "quota_events.jsonl"
PACIFIC = ZoneInfo("America/Los_Angeles")
DAILY_RESET_MARGIN_S = 120.0


def next_daily_reset(now: datetime | None = None) -> datetime:
    """The next midnight in Pacific time, as an aware UTC datetime."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local = now.astimezone(PACIFIC)
    reset_local = datetime.combine(local.date() + timedelta(days=1), time(0, 0), tzinfo=PACIFIC)
    return reset_local.astimezone(timezone.utc)


def seconds_until_daily_reset(now: datetime | None = None, *, margin_s: float = DAILY_RESET_MARGIN_S) -> float:
    """Seconds until the next Pacific midnight plus a margin (DST-safe: computed in UTC)."""
    now = now or datetime.now(timezone.utc)
    delta = (next_daily_reset(now) - now.astimezone(timezone.utc)).total_seconds()
    return max(0.0, delta) + margin_s


class QuotaEventLog:
    """Append-only log of 429 responses."""

    def __init__(self, path: str | os.PathLike[str] = DEFAULT_QUOTA_LOG) -> None:
        self.path = Path(path)
        self._writer: JsonlWriter | None = None

    def record(self, *, route: str, status: int | None, error_type: str | None, message: str | None,
               details: Mapping[str, Any] | None, server_delay_s: float | None,
               metadata: Mapping[str, Any] | None = None, headers: Mapping[str, str] | None = None,
               attempt: int | None = None, call_id: str | None = None) -> dict[str, Any]:
        details = dict(details or {})
        metadata = dict(metadata or {})
        event = {
            "ts": utc_now(),
            "route": route,
            "provider": route.split("/", 1)[0],
            "status": status,
            "error_type": error_type,
            "daily": error_type == "quota_daily",
            "quota_violations": details.get("quota_violations") or [],
            "retry_delay_s": details.get("retry_delay_s", details.get("retry_after_s", server_delay_s)),
            "provider_status": details.get("status"),
            "message": (message or "")[:500],
            "rate_limit_headers": {k: v for k, v in (headers or {}).items()
                                   if k.startswith("x-ratelimit") or k == "retry-after"},
            "run_name": metadata.get("run_name"),
            "study": metadata.get("study"),
            "stage": metadata.get("stage"),
            "trial_id": metadata.get("trial_id"),
            "attempt": attempt,
            "call_id": call_id,
        }
        if self._writer is None:
            self._writer = JsonlWriter(self.path)
        self._writer.append(event)
        return event


def summarize_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Per model: 429 count, daily hits, and every quota id seen with its values and dimensions."""
    by_model: dict[str, dict[str, Any]] = {}
    quotas: dict[tuple[str, str], dict[str, Any]] = {}
    delays: dict[str, list[float]] = defaultdict(list)
    for event in events:
        route = str(event.get("route"))
        entry = by_model.setdefault(route, {"events": 0, "daily_quota_events": 0, "first_seen": event.get("ts"),
                                            "last_seen": event.get("ts"), "runs": Counter()})
        entry["events"] += 1
        entry["daily_quota_events"] += 1 if event.get("daily") else 0
        entry["last_seen"] = event.get("ts")
        if event.get("run_name"):
            entry["runs"][str(event["run_name"])] += 1
        if isinstance(event.get("retry_delay_s"), (int, float)):
            delays[route].append(float(event["retry_delay_s"]))
        for violation in event.get("quota_violations") or []:
            if not isinstance(violation, Mapping):
                continue
            quota_id = str(violation.get("quotaId") or violation.get("quota_id") or "?")
            slot = quotas.setdefault((route, quota_id), {
                "route": route, "quota_id": quota_id, "metric": violation.get("quotaMetric"),
                "values": Counter(), "dimensions": [], "count": 0,
            })
            slot["count"] += 1
            if violation.get("quotaValue") is not None:
                slot["values"][str(violation.get("quotaValue"))] += 1
            dims = violation.get("quotaDimensions")
            if dims and dims not in slot["dimensions"]:
                slot["dimensions"].append(dims)
    for route, entry in by_model.items():
        entry["runs"] = dict(entry["runs"])
        values = sorted(delays.get(route, []))
        entry["retry_delay_s"] = ({"min": values[0], "median": values[len(values) // 2], "max": values[-1]}
                                  if values else None)
    return {
        "events": len(events),
        "by_model": by_model,
        "quotas": [{**q, "values": dict(q["values"])} for q in quotas.values()],
    }


def report(path: str | os.PathLike[str] = DEFAULT_QUOTA_LOG) -> dict[str, Any]:
    events, bad = read_jsonl(path)
    summary = summarize_events(events)
    summary["path"] = relpath(path)
    summary["unreadable_lines"] = bad
    return summary


def _print_table(summary: dict[str, Any]) -> None:
    print(f"quota events: {summary['events']} in {summary['path']}")
    if not summary["events"]:
        print("no 429 responses recorded yet")
        return
    for route, entry in sorted(summary["by_model"].items()):
        print(f"- {route}: {entry['events']} x 429 ({entry['daily_quota_events']} daily), "
              f"first {entry['first_seen']}, last {entry['last_seen']}, retry delay {entry['retry_delay_s']}")
    for quota in summary["quotas"]:
        print(f"  {quota['route']}  {quota['quota_id']}  metric={quota['metric']}  values={quota['values']}  "
              f"seen={quota['count']}  dimensions={quota['dimensions']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.quota")
    sub = parser.add_subparsers(dest="command", required=True)
    rep = sub.add_parser("report", help="print the quota limits discovered from 429 responses")
    rep.add_argument("--path", default=str(DEFAULT_QUOTA_LOG))
    rep.add_argument("--json", action="store_true")
    reset = sub.add_parser("reset", help="print the next daily quota reset (midnight Pacific)")
    reset.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "report":
        summary = report(args.path)
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            _print_table(summary)
        return 0
    when = next_daily_reset()
    info = {"next_reset_utc": when.isoformat(), "next_reset_pacific": when.astimezone(PACIFIC).isoformat(),
            "seconds": round(seconds_until_daily_reset(margin_s=0.0))}
    print(json.dumps(info, indent=2) if args.json else f"next daily reset {info['next_reset_pacific']} "
          f"({info['seconds']} s from now)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
