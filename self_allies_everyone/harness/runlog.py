"""Append-only JSONL logs with checkpoint/resume, and per-run provenance records.

Raw outputs are append-only: a record is never rewritten. A sample that is attempted
again (for example after an API failure) gets a new line, and readers take the **last**
record per key (``trial_id::sample_index``). A crash can leave at most one truncated
final line; the reader skips and counts it, and the writer starts the next record on a
fresh line.

Provenance follows the style of the replication repo's ``provenance/runs/`` records:
git state, code and input hashes, model routes, settings, counts, sessions (one per
start or resume), failures and output hashes. Paths are stored relative to the repo.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import threading
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]  # self_allies_everyone/
REPO_ROOT = PROJECT_ROOT.parent
HARNESS_DIR = Path(__file__).resolve().parent


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    if hasattr(value, "to_dict"):
        return value.to_dict()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def dumps(record: Any) -> str:
    return json.dumps(record, ensure_ascii=False, default=_json_default)


def sample_key(trial_id: str, sample_index: int) -> str:
    return f"{trial_id}::{int(sample_index)}"


def relpath(path: str | os.PathLike[str] | None) -> str | None:
    """Repo-relative path when possible (keeps home directories out of records)."""
    if path is None:
        return None
    resolved = Path(path).resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT))
    except ValueError:
        return resolved.name


def file_sha256(path: str | os.PathLike[str]) -> str | None:
    path = Path(path)
    if not path.exists():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------- JSONL


class JsonlWriter:
    """Thread-safe append-only JSONL writer; every record is flushed and fsynced."""

    def __init__(self, path: str | os.PathLike[str], *, fsync: bool = True) -> None:
        self.path = Path(path)
        self.fsync = fsync
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._repair_tail()

    def _repair_tail(self) -> None:
        """If a crash left a partial last line, start the next record on a new line."""
        if not self.path.exists() or self.path.stat().st_size == 0:
            return
        with self.path.open("rb") as handle:
            handle.seek(-1, os.SEEK_END)
            last = handle.read(1)
        if last != b"\n":
            with self.path.open("ab") as handle:
                handle.write(b"\n")

    def append(self, record: Mapping[str, Any]) -> None:
        line = dumps(record)
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
                handle.flush()
                if self.fsync:
                    os.fsync(handle.fileno())


def read_jsonl(path: str | os.PathLike[str]) -> tuple[list[dict[str, Any]], list[int]]:
    """Return ``(records, bad_line_numbers)``; unreadable lines are skipped, not fatal."""
    path = Path(path)
    records: list[dict[str, Any]] = []
    bad: list[int] = []
    if not path.exists():
        return records, bad
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError:
                bad.append(number)
                continue
            if isinstance(record, dict):
                records.append(record)
            else:
                bad.append(number)
    return records, bad


def latest_by_key(records: Iterable[Mapping[str, Any]], key_field: str = "key") -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for record in records:
        key = record.get(key_field)
        if key is not None:
            latest[str(key)] = dict(record)
    return latest


# Failures worth retrying automatically on resume: the model never answered because
# of the service, not because of the prompt.
TRANSIENT_FAILURES = frozenset(
    {
        "timeout",
        "transport",
        "rate_limited",
        "unavailable",
        "server_error",
        "exhausted_retries",
        "empty_response",
        "bad_response",
        "request_cap",
        "quota_daily",
        "client_exception",
    }
)


@dataclass
class ResumeState:
    """What an existing raw file already holds, keyed by ``trial_id::sample_index``."""

    latest: dict[str, dict[str, Any]] = field(default_factory=dict)
    bad_lines: list[int] = field(default_factory=list)
    n_lines: int = 0

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> "ResumeState":
        records, bad = read_jsonl(path)
        sample_records = [r for r in records if r.get("record_type", "sample") == "sample"]
        return cls(latest=latest_by_key(sample_records), bad_lines=bad, n_lines=len(records))

    def is_done(self, key: str, *, retry_failed: bool = True, retry_all_failed: bool = False) -> bool:
        record = self.latest.get(key)
        if record is None:
            return False
        status = record.get("status")
        if status in ("ok", "malformed"):
            return True
        if status == "failed":
            if retry_all_failed:
                return False
            if retry_failed and record.get("error_type") in TRANSIENT_FAILURES:
                return False
            return True
        return False

    def status_counts(self) -> Counter:
        return Counter(str(r.get("status")) for r in self.latest.values())


# --------------------------------------------------------------------------- provenance


def git_info(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    def run(*args: str) -> str | None:
        try:
            out = subprocess.run(
                ["git", *args], cwd=repo_root, capture_output=True, text=True, timeout=10, check=True
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return out.stdout.strip()

    status = run("status", "--porcelain", "--", "self_allies_everyone/harness")
    return {
        "commit": run("rev-parse", "HEAD"),
        "branch": run("rev-parse", "--abbrev-ref", "HEAD"),
        "harness_dirty": bool(status) if status is not None else None,
    }


def harness_code_hashes() -> dict[str, Any]:
    files = {}
    digest = hashlib.sha256()
    for path in sorted(HARNESS_DIR.glob("*.py")):
        content = path.read_bytes()
        files[path.name] = hashlib.sha256(content).hexdigest()
        digest.update(path.name.encode() + b"\0" + content + b"\0")
    return {"code_sha256": digest.hexdigest(), "files": files}


def environment_info() -> dict[str, Any]:
    try:
        import httpx

        httpx_version = httpx.__version__
    except Exception:  # pragma: no cover
        httpx_version = None
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(terse=True),
        "httpx": httpx_version,
        "uv_lock_sha256": file_sha256(REPO_ROOT / "uv.lock"),
    }


def write_json_atomic(path: str | os.PathLike[str], data: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def load_json(path: str | os.PathLike[str]) -> dict[str, Any] | None:
    path = Path(path)
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _quantiles(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"n": 0, "mean": None, "median": None, "p90": None, "max": None}
    ordered = sorted(values)

    def q(p: float) -> float:
        index = min(len(ordered) - 1, max(0, round(p * (len(ordered) - 1))))
        return round(ordered[index], 3)

    return {
        "n": len(ordered),
        "mean": round(sum(ordered) / len(ordered), 3),
        "median": q(0.5),
        "p90": q(0.9),
        "max": round(ordered[-1], 3),
    }


def summarize_samples(latest: Mapping[str, Mapping[str, Any]], all_records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Counts, usage, cost and latency for a raw file (latest record per key + every call)."""
    status = Counter(str(r.get("status")) for r in latest.values())
    failures_by_type = Counter(
        str(r.get("error_type")) for r in latest.values() if r.get("status") == "failed"
    )
    calls: dict[str, Mapping[str, Any]] = {}
    for record in all_records:
        for call in [record.get("call"), *(record.get("earlier_calls") or [])]:
            if isinstance(call, Mapping) and call.get("call_id"):
                calls[str(call["call_id"])] = call
    served = Counter(str(c.get("served_model")) for c in calls.values() if c.get("served_model"))
    versions = Counter(str(c.get("model_version")) for c in calls.values() if c.get("model_version"))
    errors = Counter()
    statuses = Counter()
    http_attempts = 0
    for call in calls.values():
        for attempt in call.get("attempts") or []:
            http_attempts += 1 if attempt.get("sent", True) else 0
            if attempt.get("status") is not None:
                statuses[str(attempt["status"])] += 1
            if attempt.get("error_type"):
                errors[str(attempt["error_type"])] += 1
    usage_totals = Counter()
    for call in calls.values():
        usage = call.get("usage") or {}
        for field_name in ("prompt_tokens", "cached_prompt_tokens", "output_tokens", "reasoning_tokens", "total_tokens"):
            usage_totals[field_name] += int(usage.get(field_name) or 0)
    latencies = [float(c["latency_s"]) for c in calls.values() if c.get("ok") and c.get("latency_s") is not None]
    return {
        "samples_recorded": len(latest),
        "status": dict(status),
        "failures_by_error_type": dict(failures_by_type),
        "calls": len(calls),
        "http_attempts": http_attempts,
        "retries": sum(int(c.get("retries") or 0) for c in calls.values()),
        "fallback_used": sum(1 for c in calls.values() if c.get("fallback_used")),
        "length_retries": sum(1 for c in calls.values() if c.get("length_retry_used")),
        "attempt_errors_by_type": dict(errors),
        "attempt_http_status": dict(statuses),
        "served_models": dict(served),
        "model_versions": dict(versions),
        "usage": dict(usage_totals),
        "cost_usd": round(sum(float(c.get("cost_usd") or 0.0) for c in calls.values()), 10),
        "worst_case_cost_usd": round(sum(float(c.get("worst_case_cost_usd") or 0.0) for c in calls.values()), 10),
        "cost_by_variant": {
            variant: {
                "calls": sum(1 for c in calls.values() if c.get("variant") == variant),
                "expected_usd": round(sum(float(c.get("cost_usd") or 0.0) for c in calls.values()
                                          if c.get("variant") == variant), 10),
                "worst_case_usd": round(sum(float(c.get("worst_case_cost_usd") or 0.0) for c in calls.values()
                                            if c.get("variant") == variant), 10),
            }
            for variant in sorted({str(c.get("variant")) for c in calls.values() if c.get("variant")})
        },
        "cost_includes_estimates": any(c.get("cost_estimated") for c in calls.values()),
        "latency_s": _quantiles(latencies),
    }
