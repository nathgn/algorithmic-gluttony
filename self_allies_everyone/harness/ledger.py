"""Persistent spend ledger: hard caps, per-bucket budgets, safe across threads and processes.

Two costs are kept for every call (Supervisor, plan review):

* ``expected_usd``   -- cached input tokens at the model's cached rate (Tinker's pricing page);
* ``worst_case_usd`` -- every input token at the full input rate, in case cached tokens are
  not actually discounted.

Limits checked before every paid request (``reserve``), using the request's *projected*
cost (prompt at the uncached input rate + the full output limit at the output rate):

* expected spend + open reservations + projected <= ``cap_usd`` (default 25.00);
* worst-case spend + open reservations + projected <= ``worst_case_cap_usd`` (default 40.00);
* for a tagged bucket (plan §7): bucket expected spend + bucket reservations + projected
  <= 120% of the bucket budget ("stop the bucket at 120%"). An unknown bucket tag is refused.

``commit`` replaces the reservation with the call's actual costs; crossing 80% of a bucket
budget records a warning (and prints it once). A request that fails without usage
releases its reservation; one that timed out on a paid route commits the projection as an
upper-bound estimate, because the provider may have billed it. Reservations of dead
processes are dropped, so a crash cannot block the budget.

``reconcile`` imports Study 3 ``llm_usage.jsonl`` journals (written by the replication
repo's runner) so all Tinker spend lives in one ledger; imports are incremental by line.

Files (default ``self_allies_everyone/outputs/``): ``spend_ledger.json`` (state),
``spend_ledger.json.lock`` and ``spend_ledger.calls.jsonl`` (one line per committed call).

CLI::

    uv run python -m self_allies_everyone.harness.ledger show
    uv run python -m self_allies_everyone.harness.ledger reconcile RUN_DIR/llm_usage.jsonl --bucket E --study S3
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_LEDGER_PATH = PROJECT_ROOT / "outputs" / "spend_ledger.json"
DEFAULT_CAP_USD = 25.0
DEFAULT_WORST_CASE_CAP_USD = 40.0
LITE_FLEX = "openrouter/google/gemini-3.1-flash-lite@google-ai-studio/flex"
PREVIEW_FLEX = "openrouter/google/gemini-3-flash-preview@google-ai-studio/flex"
# Follow-up experiments F1 and F2 (coord/preregistration_followup.md). Bucket M is a hard stop, not a 120% one.
FOLLOWUP_TAG = "sae-followup-v1"
FOLLOWUP_USD = 6.00
FOLLOWUP_FILES = ("coord/preregistration_followup.md", "harness/followup.py", "analysis/followup.py",
                  "data/followup/manifest.json", "harness/study1/render.py", "harness/study1/histories.py")
# Second follow-up (coord/preregistration_sensitivity.md). It shares bucket M, and its ceiling counts everything
# already spent there. The revised studies use the proposed 9.00 total, including prior spend.
SENSITIVITY_TAG = "sae-sensitivity-v1"
SENSITIVITY_TOTAL_USD = 10.00  # 9.00 until the user approved 10.00 on Dec 26 for the second first-step test
SENSITIVITY_FILES = ("coord/preregistration_sensitivity.md", "harness/sensitivity/allocation.py",
                     "harness/sensitivity/verdicts.py", "harness/sensitivity/auctions.py", "harness/sensitivity/gates.py",
                     "analysis/sensitivity.py", "data/sensitivity/bank.json.gz", "data/sensitivity/manifest.json")
# Tinker budget v1 (coord/decisions.md D24). Stored in the ledger file on first use; change the stored copy
# with `ledger set-budgets` (which keeps a history). A 0.00 bucket refuses every paid call tagged with it.
DEFAULT_BUCKET_BUDGETS_USD = {
    "A": 0.75, "B": 1.40, "C": 1.25, "D": 3.00, "E": 4.50, "F": 0.00, "G": 1.00, "H": 6.20, "J": 2.00, "K": 2.50,
    "L": 2.40,
}
BUCKET_WARN_FRACTION = 0.8
BUCKET_STOP_FRACTION = 1.2
_EPS = 1e-12


class SpendCapExceeded(RuntimeError):
    """A paid request would take the ledger (or a bucket) past its limit."""


def lite_registered() -> bool:
    """D49. Read the local tag and bind the two working files to its exact contents."""
    paths = ("coord/preregistration_study1.md", "outputs/tables/registered_lite/study1_pilot_summary.json")
    try:
        for name in paths:
            spec = f"refs/tags/sae-prereg-v1:self_allies_everyone/{name}"
            tagged = subprocess.run(["git", "cat-file", "blob", spec], cwd=REPO_ROOT,
                                    env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
                                    capture_output=True, check=True, timeout=5).stdout
            if not tagged.strip() or (PROJECT_ROOT / name).read_bytes() != tagged:
                return False
        summary = json.loads(tagged)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return (isinstance(summary, dict) and summary.get("status") == "pass"
            and summary.get("candidate_only") is False
            and summary.get("financial_review_required_before_preregistration") is False
            and summary.get("primary_model") == LITE_FLEX)


def followup_registered() -> bool:
    return _registered(FOLLOWUP_TAG, FOLLOWUP_FILES)


def sensitivity_registered() -> bool:
    return _registered(SENSITIVITY_TAG, SENSITIVITY_FILES)


def _registered(tag: str, files: tuple[str, ...]) -> bool:
    """The tag must hold exactly the working copies of the design, code and trial hashes."""
    try:
        for name in files:
            spec = f"refs/tags/{tag}:self_allies_everyone/{name}"
            tagged = subprocess.run(["git", "cat-file", "blob", spec], cwd=REPO_ROOT,
                                    env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
                                    capture_output=True, check=True, timeout=5).stdout
            if not tagged.strip() or (PROJECT_ROOT / name).read_bytes() != tagged:
                return False
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _relpath(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT))
    except ValueError:
        return resolved.name


def journal_usage(record: dict[str, Any]):
    """Map a replication attempt to the same billable tokens for reports and imports."""
    from .providers import Usage

    output = record.get("billable_output_tokens")
    if output is None:
        output = record.get("provider_output_tokens") or record.get("output_tokens") or 0
    return Usage(prompt_tokens=int(record.get("input_tokens") or 0),
                 cached_prompt_tokens=int(record.get("cached_input_tokens") or 0),
                 output_tokens=int(output))


class SpendLedger:
    def __init__(
        self,
        path: str | os.PathLike[str] = DEFAULT_LEDGER_PATH,
        cap_usd: float = DEFAULT_CAP_USD,
        *,
        worst_case_cap_usd: float = DEFAULT_WORST_CASE_CAP_USD,
        bucket_budgets_usd: dict[str, float] | None = None,
        require_bucket: bool = False,
        stale_after_s: float = 6 * 3600,
        warn_stream: Any = sys.stderr,
    ) -> None:
        if cap_usd < 0 or worst_case_cap_usd < 0:
            raise ValueError("caps must be non-negative")
        self.path = Path(path)
        self.cap_usd = float(cap_usd)
        self.worst_case_cap_usd = float(worst_case_cap_usd)
        self._budgets_override = dict(bucket_budgets_usd) if bucket_budgets_usd is not None else None
        self.require_bucket = require_bucket
        self.stale_after_s = stale_after_s
        self.warn_stream = warn_stream
        self.lock_path = self.path.with_name(self.path.name + ".lock")
        self.calls_path = self.path.with_name(self.path.stem + ".calls.jsonl")
        self._thread_lock = threading.Lock()

    # ------------------------------------------------------------------ storage

    @contextmanager
    def _locked(self) -> Iterator[None]:
        with self._thread_lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)

    def _empty(self) -> dict[str, Any]:
        return {
            "ledger_version": 2,
            "description": "Spend of model calls for self_allies_everyone; see harness/ledger.py",
            "cap_usd": self.cap_usd,
            "worst_case_cap_usd": self.worst_case_cap_usd,
            "total_usd": 0.0,  # expected cost (cached input at the cached rate)
            "worst_case_total_usd": 0.0,  # all input at the full input rate
            "estimated_usd": 0.0,  # part of total_usd that is an upper-bound estimate (timeouts)
            "calls": 0,
            "paid_calls": 0,
            "bucket_budgets_usd": dict(DEFAULT_BUCKET_BUDGETS_USD),
            "by_bucket": {},
            "by_model": {},
            "by_run": {},
            "reservations": {},
            "refusals": [],
            "warnings": [],
            "imports": {},
            "created_at": _utc_now(),
            "updated_at": _utc_now(),
        }

    def _load(self) -> dict[str, Any]:
        base = self._empty()
        if self.path.exists():
            with self.path.open("r", encoding="utf-8") as handle:
                stored = json.load(handle)
            if int(stored.get("ledger_version", 1)) < 2:
                # Version 1 kept one cost (no cached-token discount was ever applied then, so the
                # worst case equals it) and counted refusals instead of listing them.
                stored.setdefault("worst_case_total_usd", stored.get("total_usd", 0.0))
                for entry in (stored.get("by_model") or {}).values():
                    entry.setdefault("worst_case_usd", entry.get("usd", 0.0))
                if isinstance(stored.get("refusals"), int):
                    stored["refusals"] = []
            base.update(stored)
        if self._budgets_override is not None:
            base["bucket_budgets_usd"] = dict(self._budgets_override)
        return base

    def _save(self, data: dict[str, Any]) -> None:
        data["updated_at"] = _utc_now()
        data["cap_usd"] = self.cap_usd
        data["worst_case_cap_usd"] = self.worst_case_cap_usd
        data["ledger_version"] = 2
        tmp = self.path.with_name(f".{self.path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, self.path)

    def _append_call(self, line: dict[str, Any]) -> None:
        with self.calls_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def _drop_stale(self, data: dict[str, Any]) -> None:
        now = time.time()
        for rid, entry in list(data["reservations"].items()):
            # A replication child may outlive its launcher. Only that stage's
            # recovery path may release its hold, after importing the journal.
            if entry.get("trajectory"):
                continue
            pid = int(entry.get("pid", -1))
            age = now - float(entry.get("created_ts", now))
            if (pid != os.getpid() and not _pid_alive(pid)) or age > self.stale_after_s:
                data["reservations"].pop(rid, None)

    @staticmethod
    def _reserved(data: dict[str, Any], bucket: str | None = None, *, worst_case: bool = False) -> float:
        field = "worst_case_usd" if worst_case else "usd"
        return sum(float(r.get(field, r["usd"])) for r in data["reservations"].values()
                   if bucket is None or r.get("bucket") == bucket)

    @staticmethod
    def _bucket_entry(data: dict[str, Any], bucket: str) -> dict[str, Any]:
        return data["by_bucket"].setdefault(bucket, {"expected_usd": 0.0, "worst_case_usd": 0.0, "calls": 0})

    def _refuse(self, data: dict[str, Any], reason: str, route: str, bucket: str | None, projected: float) -> None:
        data["refusals"].append({"ts": _utc_now(), "route": route, "bucket": bucket,
                                 "projected_usd": projected, "reason": reason})
        data["refusals"] = data["refusals"][-200:]
        self._save(data)
        raise SpendCapExceeded(reason)

    # ------------------------------------------------------------------ API

    def reserve(self, *, route: str, projected_usd: float, run_name: str | None = None,
                bucket: str | None = None, trajectory_worst_usd: float | None = None,
                stage: str | None = None) -> str | None:
        """Reserve a request, or a named trajectory held until explicitly released."""
        projected_worst = projected_usd if trajectory_worst_usd is None else trajectory_worst_usd
        if not math.isfinite(projected_usd) or not math.isfinite(projected_worst) or projected_worst < projected_usd:
            raise ValueError("invalid expected or worst-case reserve")
        if trajectory_worst_usd is not None and not run_name:
            raise ValueError("trajectory reservations require a unique run name")
        if projected_usd <= 0:
            return None
        # Recheck on each paid attempt, including retries. Keep Git outside the ledger lock.
        if route == LITE_FLEX and stage == "confirmatory" and not lite_registered():
            raise SpendCapExceeded("D49 requires a matching registered Flex pilot and Study 1 tag")
        if route == LITE_FLEX and stage == "followup" and not followup_registered():
            raise SpendCapExceeded(f"follow-up calls require the unchanged {FOLLOWUP_TAG} registration")
        if route == LITE_FLEX and stage == "sensitivity" and not sensitivity_registered():
            raise SpendCapExceeded(f"sensitivity calls require the unchanged {SENSITIVITY_TAG} registration")
        with self._locked():
            data = self._load()
            self._drop_stale(data)
            reserved = self._reserved(data)
            worst_reserved = self._reserved(data, worst_case=True)
            expected = float(data["total_usd"])
            worst = float(data["worst_case_total_usd"])
            if expected + reserved + projected_usd > self.cap_usd + _EPS:
                self._refuse(data, f"spend cap {self.cap_usd:.2f} USD (expected cost): spent {expected:.4f} + "
                             f"reserved {reserved:.4f} + this request {projected_usd:.4f} would exceed it",
                             route, bucket, projected_usd)
            if worst + worst_reserved + projected_worst > self.worst_case_cap_usd + _EPS:
                self._refuse(data, f"worst-case cap {self.worst_case_cap_usd:.2f} USD (no cache discount): spent "
                             f"{worst:.4f} + reserved {worst_reserved:.4f} + this request {projected_worst:.4f} would "
                             "exceed it", route, bucket, projected_worst)
            if bucket is None and (self.require_bucket or route in (LITE_FLEX, PREVIEW_FLEX)):
                self._refuse(data, "paid request without a bucket tag", route, bucket, projected_usd)
            line_m = {"followup": FOLLOWUP_USD, "sensitivity": SENSITIVITY_TOTAL_USD}
            if bucket == "M" and not (route == LITE_FLEX and stage in line_m):
                self._refuse(data, "bucket M is for the registered follow-ups only", route, bucket, projected_usd)
            if bucket is not None:
                budgets = data["bucket_budgets_usd"]
                if bucket not in budgets:
                    self._refuse(data, f"unknown bucket {bucket!r} (known: {', '.join(sorted(budgets))})",
                                 route, bucket, projected_usd)
                spent = float(self._bucket_entry(data, bucket)["expected_usd"])
                limit = BUCKET_STOP_FRACTION * float(budgets[bucket])
                bucket_reserved = self._reserved(data, bucket)
                # D48 and D49 share H. Count in-flight reservations on each route.
                if route.startswith("openrouter/google/gemini-"):
                    if route == LITE_FLEX and stage in line_m:
                        # Its own constant ceiling: no share of H, and a larger stored budget cannot raise it.
                        entry = self._bucket_entry(data, "M")
                        used = entry["expected_usd"] + self._reserved(data, "M") + projected_usd
                        used_worst = entry["worst_case_usd"] + self._reserved(data, "M", worst_case=True) + projected_worst
                        if bucket != "M" or max(used, used_worst) > line_m[stage] + _EPS:
                            self._refuse(data, f"the follow-up line stops at {line_m[stage]:.2f} USD", route, bucket, projected_usd)
                        ceiling = math.inf
                    elif route == LITE_FLEX and stage in (None, "preflight", "pilot", "confirmatory"):
                        ceiling = 3.70 if stage == "confirmatory" else 0.90
                    elif route == PREVIEW_FLEX and stage != "confirmatory":
                        ceiling = 2.50
                    else:
                        self._refuse(data, "Unapproved Gemini Flex route or stage", route, bucket, projected_usd)
                    model = data["by_model"].get(route, {})
                    held = [r for r in data["reservations"].values() if r["route"] == route]
                    route_expected = model.get("usd", 0) + sum(r["usd"] for r in held) + projected_usd
                    route_worst = (model.get("worst_case_usd", model.get("usd", 0)) + projected_worst
                                   + sum(r.get("worst_case_usd", r["usd"]) for r in held))
                    if (bucket != ("M" if stage in line_m else "H") or max(route_expected, route_worst) > ceiling + _EPS
                            or spent + bucket_reserved + projected_usd > float(budgets[bucket]) + _EPS):
                        self._refuse(data, "Gemini Flex reserve exhausted or wrong bucket",
                                     route, bucket, projected_usd)
                if spent + bucket_reserved + projected_usd > limit + _EPS:
                    self._refuse(data, f"bucket {bucket} stopped at 120% of {budgets[bucket]:.2f} USD: spent "
                                 f"{spent:.4f} + reserved {bucket_reserved:.4f} + this request "
                                 f"{projected_usd:.4f} would exceed {limit:.4f}", route, bucket, projected_usd)
            rid = uuid.uuid4().hex if trajectory_worst_usd is None else f"trajectory:{run_name}"
            if rid in data["reservations"]:
                raise SpendCapExceeded(f"{run_name} already has an unreconciled reservation")
            data["reservations"][rid] = {
                "usd": projected_usd, "route": route, "run_name": run_name, "bucket": bucket,
                "pid": os.getpid(), "created_ts": time.time(), "created_at": _utc_now(),
            }
            if trajectory_worst_usd is not None:
                data["reservations"][rid].update(trajectory=True, worst_case_usd=projected_worst)
            self._save(data)
            return rid

    def release(self, reservation_id: str | None) -> None:
        if not reservation_id:
            return
        with self._locked():
            data = self._load()
            if data["reservations"].pop(reservation_id, None) is not None:
                self._save(data)

    def commit(
        self,
        *,
        reservation_id: str | None,
        route: str,
        expected_usd: float,
        worst_case_usd: float,
        usage: dict[str, Any] | None = None,
        run_name: str | None = None,
        call_id: str | None = None,
        estimated: bool = False,
        tags: dict[str, Any] | None = None,
    ) -> float:
        """Record one request's costs; return the new expected total."""
        with self._locked():
            data = self._load()
            return self._commit_into(data, reservation_id=reservation_id, route=route, expected_usd=expected_usd,
                                     worst_case_usd=worst_case_usd, usage=usage or {}, run_name=run_name,
                                     call_id=call_id, estimated=estimated, tags=tags or {}, save=True)

    def _commit_into(self, data: dict[str, Any], *, reservation_id, route, expected_usd, worst_case_usd, usage,
                     run_name, call_id, estimated, tags, save: bool) -> float:
        if reservation_id:
            data["reservations"].pop(reservation_id, None)
        data["total_usd"] = float(data["total_usd"]) + float(expected_usd)
        data["worst_case_total_usd"] = float(data["worst_case_total_usd"]) + float(worst_case_usd)
        if estimated:
            data["estimated_usd"] = float(data.get("estimated_usd", 0.0)) + float(expected_usd)
        data["calls"] = int(data["calls"]) + 1
        if worst_case_usd > 0:
            data["paid_calls"] = int(data.get("paid_calls", 0)) + 1
        model = data["by_model"].setdefault(route, {"usd": 0.0, "worst_case_usd": 0.0, "calls": 0, "prompt_tokens": 0,
                                                    "cached_prompt_tokens": 0, "output_tokens": 0})
        model["usd"] = float(model["usd"]) + float(expected_usd)
        model["worst_case_usd"] = float(model.get("worst_case_usd", 0.0)) + float(worst_case_usd)
        model["calls"] = int(model["calls"]) + 1
        for field in ("prompt_tokens", "cached_prompt_tokens", "output_tokens"):
            model[field] = int(model.get(field, 0)) + int(usage.get(field) or 0)
        if run_name:
            data["by_run"][run_name] = float(data["by_run"].get(run_name, 0.0)) + float(expected_usd)
        bucket = tags.get("bucket")
        if bucket:
            entry = self._bucket_entry(data, bucket)
            before = float(entry["expected_usd"])
            entry["expected_usd"] = before + float(expected_usd)
            entry["worst_case_usd"] = float(entry["worst_case_usd"]) + float(worst_case_usd)
            entry["calls"] = int(entry["calls"]) + 1
            budget = data["bucket_budgets_usd"].get(bucket)
            if budget:
                threshold = BUCKET_WARN_FRACTION * float(budget)
                if before < threshold <= entry["expected_usd"]:
                    message = (f"bucket {bucket} passed 80% of its {budget:.2f} USD budget "
                               f"({entry['expected_usd']:.4f} USD spent)")
                    data["warnings"].append({"ts": _utc_now(), "bucket": bucket, "message": message})
                    if self.warn_stream is not None:
                        print(f"WARNING: {message}", file=self.warn_stream, flush=True)
        if save:
            self._save(data)
        self._append_call({
            "ts": _utc_now(), "call_id": call_id, "route": route, "run_name": run_name,
            "expected_usd": expected_usd, "worst_case_usd": worst_case_usd, "estimated": estimated,
            "prompt_tokens": usage.get("prompt_tokens"), "cached_prompt_tokens": usage.get("cached_prompt_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "ledger_total_usd": data["total_usd"], "ledger_worst_case_total_usd": data["worst_case_total_usd"],
            **{k: v for k, v in tags.items() if v is not None},
        })
        return float(data["total_usd"])

    def snapshot(self) -> dict[str, Any]:
        with self._locked():
            data = self._load()
            self._drop_stale(data)
        data["reserved_usd"] = self._reserved(data)
        data["worst_case_reserved_usd"] = self._reserved(data, worst_case=True)
        data["remaining_usd"] = max(0.0, self.cap_usd - float(data["total_usd"]) - data["reserved_usd"])
        data["worst_case_remaining_usd"] = max(
            0.0, self.worst_case_cap_usd - float(data["worst_case_total_usd"]) - data["worst_case_reserved_usd"])
        for bucket, budget in data["bucket_budgets_usd"].items():
            entry = data["by_bucket"].get(bucket, {"expected_usd": 0.0, "worst_case_usd": 0.0, "calls": 0})
            entry["budget_usd"] = budget
            entry["warn_at_usd"] = round(BUCKET_WARN_FRACTION * budget, 6)
            entry["stop_at_usd"] = round(BUCKET_STOP_FRACTION * budget, 6)
            data["by_bucket"][bucket] = entry
        return data

    def summary(self, run_name: str | None = None) -> dict[str, Any]:
        """Compact view for provenance records."""
        snap = self.snapshot()
        return {
            "path": _relpath(self.path),
            "total_usd": snap["total_usd"],
            "worst_case_total_usd": snap["worst_case_total_usd"],
            "cap_usd": snap["cap_usd"],
            "worst_case_cap_usd": snap["worst_case_cap_usd"],
            "this_run_usd": snap["by_run"].get(run_name, 0.0) if run_name else None,
            "by_bucket": {b: {k: e[k] for k in ("expected_usd", "worst_case_usd", "budget_usd")}
                          for b, e in snap["by_bucket"].items() if e.get("calls")},
        }

    def total_usd(self) -> float:
        return float(self.snapshot()["total_usd"])

    # ------------------------------------------------------------------ reconcile

    def set_budgets(self, budgets: dict[str, float], *, reason: str) -> dict[str, Any]:
        """Replace the stored bucket budgets (kept in ``budget_history``). Spent amounts are untouched."""
        clean = {}
        for bucket, usd in budgets.items():
            value = float(usd)
            if not str(bucket).strip() or value < 0 or value != value:
                raise ValueError(f"bad budget {bucket!r}={usd!r}")
            clean[str(bucket).strip()] = round(value, 6)
        with self._locked():
            data = self._load()
            missing = sorted(b for b, e in data["by_bucket"].items() if e.get("calls") and b not in clean)
            if missing:
                raise ValueError(f"buckets with recorded spend cannot be dropped: {', '.join(missing)}")
            change = {"ts": _utc_now(), "reason": reason, "old": dict(data["bucket_budgets_usd"]), "new": clean}
            data.setdefault("budget_history", []).append(change)
            data["bucket_budgets_usd"] = clean
            self._save(data)
        return change

    def _journal_key(self, journal: Path) -> str:
        journal = Path(journal)
        key = _relpath(journal)
        if key == journal.name and not journal.resolve().is_relative_to(REPO_ROOT):
            # Outside this checkout (e.g. a relocated test run), the basename
            # alone would conflate every trajectory's llm_usage.jsonl.
            key = os.path.relpath(journal.resolve(), self.path.resolve().parent)
        return key

    def archive_free_run(self, folder: Path, destination: Path, *, expected_sha256: str) -> None:
        """Move a closed, fully imported $0 run and keep its journal checkpoint attached."""
        journal = folder / "llm_usage.jsonl"
        old = self._journal_key(journal)
        new = self._journal_key(destination / journal.name)
        with self._locked():
            data = self._load()
            entry = data["imports"].get(old)
            if not entry or new in data["imports"] or destination.exists():
                raise ValueError("unknown source or existing archive")
            payload = journal.read_bytes()
            lines = payload.decode().splitlines()
            if (hashlib.sha256(payload).hexdigest() != expected_sha256 or
                    entry["lines_imported"] != len(lines) or
                    entry["prefix_sha256"] != hashlib.sha256("\n".join(lines).encode()).hexdigest() or
                    entry["expected_usd"] or entry["worst_case_usd"]):
                raise ValueError("archive requires an intact fully reconciled free journal")
            destination.parent.mkdir(parents=True, exist_ok=True)
            folder.rename(destination)
            data["imports"][new] = dict(data["imports"].pop(old), archived_from=old)
            try:
                self._save(data)
            except Exception:
                destination.rename(folder)
                raise

    def reconcile(self, journal: str | os.PathLike[str], *, bucket: str | None, study: str | None = None,
                  run_name: str | None = None) -> dict[str, Any]:
        """Import new lines of an ``llm_usage.jsonl`` journal (Tinker routes only)."""
        from .providers import rates_for, resolve_route

        journal = Path(journal)
        key = self._journal_key(journal)
        lines = journal.read_text(encoding="utf-8").splitlines()
        result = {"journal": key, "lines": len(lines), "imported": 0, "skipped_non_tinker": 0,
                  "expected_usd": 0.0, "worst_case_usd": 0.0, "journal_reported_usd": 0.0}
        with self._locked():
            data = self._load()
            if key != journal.name and not journal.resolve().is_relative_to(REPO_ROOT) and journal.name in data["imports"]:
                # An old off-repo import had no path. Do not silently import it twice.
                raise ValueError(f"ambiguous legacy journal import: {journal.name}")
            state = data["imports"].setdefault(key, {"lines_imported": 0, "expected_usd": 0.0, "worst_case_usd": 0.0})
            start = int(state["lines_imported"])
            if start > len(lines) or (state.get("prefix_sha256") and
                    state["prefix_sha256"] != hashlib.sha256("\n".join(lines[:start]).encode()).hexdigest()):
                raise ValueError(f"{key}: previously imported journal lines changed")
            if bucket is not None and bucket not in data["bucket_budgets_usd"]:
                raise SpendCapExceeded(f"unknown bucket {bucket!r}")
            # Validate the whole suffix before appending any audit rows. An unpriced
            # paid error must leave the trajectory reservation in place.
            checked = []
            for number, line in enumerate(lines[start:], start=start + 1):
                if not line.strip():
                    continue
                record = json.loads(line)
                route_name = str(record.get("requested_model") or "")
                if not route_name.startswith("tinker/"):
                    result["skipped_non_tinker"] += 1
                    continue
                route = resolve_route(route_name)
                rates = rates_for(route)
                if rates is None:
                    raise ValueError(f"{key}:{number}: no price for {route.name}")
                usage = journal_usage(record)
                if not rates.is_free and record.get("cost_usd_source") != "nonbillable_context_rejection":
                    if record.get("input_tokens") is None or all(
                            record.get(field) is None for field in
                            ("billable_output_tokens", "provider_output_tokens", "output_tokens")):
                        raise ValueError(f"{key}:{number}: missing usage on paid attempt")
                checked.append((number, record, route, rates, usage))
            for number, record, route, rates, usage in checked:
                expected, worst = rates.cost(usage), rates.worst_case_cost(usage)
                self._commit_into(data, reservation_id=None, route=route.name, expected_usd=expected,
                                  worst_case_usd=worst, usage=usage.to_dict(), run_name=run_name,
                                  call_id=f"{key}:{number}", estimated=bool(record.get("estimated")),
                                  tags={"bucket": bucket, "study": study, "source": "reconcile",
                                        "journal_cost_source": record.get("cost_usd_source"),
                                        "journal_cost_usd": record.get("cost_usd")}, save=False)
                result["imported"] += 1
                result["expected_usd"] += expected
                result["worst_case_usd"] += worst
                result["journal_reported_usd"] += float(record.get("cost_usd") or 0.0)
            state["lines_imported"] = len(lines)
            state["prefix_sha256"] = hashlib.sha256("\n".join(lines).encode()).hexdigest()
            state["expected_usd"] = float(state["expected_usd"]) + result["expected_usd"]
            state["worst_case_usd"] = float(state["worst_case_usd"]) + result["worst_case_usd"]
            state["last_import_at"] = _utc_now()
            self._save(data)
        return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.ledger")
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER_PATH))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show", help="print totals, caps and buckets")
    rec = sub.add_parser("reconcile", help="import llm_usage.jsonl journals (Tinker routes)")
    rec.add_argument("journals", nargs="+")
    rec.add_argument("--bucket", required=True)
    rec.add_argument("--study", default=None)
    rec.add_argument("--run-name", default=None)
    sb = sub.add_parser("set-budgets", help="replace the stored bucket budgets (history is kept)")
    sb.add_argument("--defaults", action="store_true", help="use DEFAULT_BUCKET_BUDGETS_USD (D24)")
    sb.add_argument("--bucket", action="append", default=[], metavar="NAME=USD", help="set or add one bucket")
    sb.add_argument("--reason", required=True)
    args = parser.parse_args(argv)
    ledger = SpendLedger(args.ledger)
    if args.command == "set-budgets":
        budgets = dict(DEFAULT_BUCKET_BUDGETS_USD) if args.defaults else dict(ledger.snapshot()["bucket_budgets_usd"])
        for item in args.bucket:
            name, _, usd = item.partition("=")
            if not usd:
                parser.error(f"--bucket wants NAME=USD, got {item!r}")
            budgets[name.strip()] = float(usd)
        print(json.dumps(ledger.set_budgets(budgets, reason=args.reason)))
    if args.command == "reconcile":
        for journal in args.journals:
            print(json.dumps(ledger.reconcile(journal, bucket=args.bucket, study=args.study, run_name=args.run_name)))
    snap = ledger.snapshot()
    view = {k: snap[k] for k in ("total_usd", "worst_case_total_usd", "estimated_usd", "cap_usd",
                                 "worst_case_cap_usd", "remaining_usd", "worst_case_remaining_usd", "reserved_usd",
                                 "calls", "paid_calls")}
    view["by_bucket"] = {b: e for b, e in snap["by_bucket"].items()}
    view["budget_history"] = [{k: c[k] for k in ("ts", "reason")} for c in snap.get("budget_history", [])]
    view["by_model"] = snap["by_model"]
    view["warnings"] = snap["warnings"][-5:]
    view["refusals"] = snap["refusals"][-5:]
    print(json.dumps(view, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
