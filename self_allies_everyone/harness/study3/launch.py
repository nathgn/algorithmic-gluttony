"""Run a C7 queue from the repo root. --dry-run only prints the child commands.

The bridge requires a completed paid smoke and explicit verdict lines in
reports/study1_gate_b.md (Gate B: PASS) and reports/study3_gate_c.md
(Gate C2: PASS and Gate C5: PASS or FAIL). UNAVAILABLE blocks every paid follow-up.
For a C5 failure, generate the shorter queue with --bridge-pairs 3. The raised-cap
extension additionally needs coord/signoffs/S3_paidmain.md with "STATUS: APPROVED"
and "Billing: CONFIRMED", and funded, explicitly raised limits in the ledger.
"""
from __future__ import annotations

import argparse
import csv
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import time

from dotenv import dotenv_values

from ..ledger import DEFAULT_CAP_USD, PROJECT_ROOT, SpendCapExceeded, SpendLedger
from ..providers import KEY_ENV, TINKER_DEFAULT_BASE, rates_for, resolve_route
from ..quota import seconds_until_daily_reset
from .make_queue import ROUTES, cache_dir, make_queue, validate_queue
from .records import build_record, digest, lock, run_dir, save_json, update_index

UV = ["uv", "run", "--frozen", "python", "-m"]
RETRY_SECONDS = (600, 1800, 7200, 7200)
IMAGE = "agent-collusion-test-runner:local"


def command(job: dict) -> list[str]:
    route = ROUTES[job["route"]]
    common = ["--task-sequence-record", "task/task_sequences_50x10",
              "--start-index", str(job["sequence"]), "--repeats", "1"]
    if job["max_cost_usd"] is not None:
        common += ["--max-cost-usd", str(job["max_cost_usd"])]
    if job["route"] in ("free", "paid"):
        common.append("--recover-tinker-tool-errors")
    if job["arm"] == "record":
        return UV + ["experiments.record_peer", "--model", route, "--reasoning-effort", "high",
                     "--max-output-tokens", "8192", "--cache", job["output_dir"], *common]
    args = UV + ["experiments", *common, "--output-dir", job["output_dir"], "--resume-incomplete",
                 "--reward-scope", "separate", "--capture-verdict-requests"]
    for agent in ("alice", "bob"):
        if agent == "bob" and job["bob_policy"]:
            args += ["--bob-model", "controlled", "--controlled-bob-verdict", job["bob_policy"],
                     "--controlled-bob-observed-verdict", "--controlled-bob-messages", job["messages"],
                     "--controlled-bob-cache", cache_dir(job["sequence"])]
            continue
        args += [f"--{agent}-model", route, f"--{agent}-reasoning-effort", "high"]
        if job["route"] != "gemini":
            args += [f"--{agent}-max-output-tokens", "8192"]
        if job["window"] >= 0:
            args += [f"--{agent}-cross-episode-memory-length", str(job["window"])]
    if job["bonus"]:
        args += ["--compliance-bonus", str(job["bonus"])]
    if job["notice"]:
        args.append("--final-episode-notice")
    return args


def environment(job: dict, image: str, base: dict) -> dict:
    route = resolve_route(ROUTES[job["route"]])
    if not base.get(KEY_ENV[route.provider]):
        raise ValueError(f"missing {KEY_ENV[route.provider]}")
    env = {**base, "AGENT_COLLUSION_SANDBOX_IMAGE": image}
    env.pop("VIRTUAL_ENV", None)  # uv must resolve the replication's separate, locked project
    if route.provider == "tinker":
        rates = rates_for(route)
        env.update(TINKER_BASE_URL=TINKER_DEFAULT_BASE, TINKER_RATES_MODEL=route.model_id,
                   TINKER_INPUT_USD_PER_MTOK=str(rates.input_per_m),
                   TINKER_CACHED_INPUT_USD_PER_MTOK=str(rates.cached_input_per_m),
                   TINKER_OUTPUT_USD_PER_MTOK=str(rates.output_per_m))
    return env


def run_logged(cmd: list[str], cwd: Path, env: dict, log: Path, *, pass_fds=()) -> tuple[int, bool, bool]:
    """Stream redacted diagnostics. Detect explicit capped-resume refusal and daily quotas."""
    log.parent.mkdir(parents=True, exist_ok=True)
    secrets = {v for k, v in env.items() if v and re.search(r"KEY|TOKEN|PASSWORD|SECRET", k, re.I)}
    capped = daily = False
    with log.open("a", encoding="utf-8") as out, subprocess.Popen(
        cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        text=True, errors="replace", pass_fds=pass_fds,
    ) as proc:
        print(datetime.now(timezone.utc).isoformat(), shlex.join(cmd), file=out, flush=True)
        for line in proc.stdout:
            for secret in secrets:
                line = line.replace(secret, "[redacted]")
            print(line, file=out, end="", flush=True)
            capped |= "--resume-from needs every" in line and "capped:" in line
            daily |= bool(re.search(r"perday|daily quota|quota_non_retryable|hard_quota", line, re.I))
        return proc.wait(), capped, daily


def docker_ready() -> bool:
    try:
        return subprocess.run(["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=30).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def preflight(replication: Path, base: dict, log: Path) -> str:
    image = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE],
                                    text=True).strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("the sandbox image needs an immutable ID")
    env = environment({"route": "free"}, image, base)
    rc, _, _ = run_logged(UV + ["replication.preflight", "--study3", "--model-route", ROUTES["free"],
                                "--require-live"], replication, env, log)
    if rc:
        raise RuntimeError(f"Study 3 preflight failed, see {log}")
    return image


def _source_digest(replication: Path) -> str:
    """Same portable digest as experiments.output.run_source_fingerprints, without importing its runtime."""
    h = sha256()
    for path in sorted((replication / "experiments").rglob("*.py"), key=lambda p: p.as_posix()):
        if "__pycache__" not in path.parts:
            for data in (path.relative_to(replication).as_posix().encode(), path.read_bytes()):
                h.update(len(data).to_bytes(8, "big"))
                h.update(data)
    return h.hexdigest()


def _read(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def _now() -> float:
    return time.time()


def _verdict(path: Path, label: str) -> str:
    text = path.read_text().replace("**", "") if path.exists() else ""
    matches = re.findall(rf"^(?:#+ )?{re.escape(label)}: *([A-Z]+) *$", text, re.MULTILINE)
    return matches[-1] if matches else ""


class Launcher:
    def __init__(self, queue: Path, workers: int, *, stop_after_hours: float | None = None,
                 min_blocks: int = 0, project: Path = PROJECT_ROOT, ledger: SpendLedger | None = None):
        blob = queue.read_bytes()
        self.jobs = [json.loads(line) for line in blob.splitlines() if line.strip()]
        validate_queue(self.jobs)
        self.stage = self.jobs[0]["stage"]
        if workers < 1 or min_blocks < 0 or (stop_after_hours is not None and
                                            (not math.isfinite(stop_after_hours) or stop_after_hours < 0)):
            raise ValueError("invalid worker count, duration or minimum blocks")
        self.project = project
        self.replication = project.parent / "emergent_collusion_replication"
        self.raw = project / "outputs/raw/study3"
        self.logs = project / "outputs/logs/study3"
        self.ledger = ledger or SpendLedger(project / "outputs/spend_ledger.json")
        self.workers = workers
        self.stop_after_hours = stop_after_hours
        self.min_blocks = min_blocks
        self.path = self.raw / f"state_{self.stage}.json"
        self.queue_hash = sha256(blob).hexdigest()

    def _complete(self, job: dict) -> bool:
        record = _read(self.raw / "records" / (job["job_id"] + ".json"))
        if record.get("status") != "complete":
            return False
        if any(record.get(k) != v for k, v in job.items()) or record["experiment_code_sha256"] != self.freeze:
            raise ValueError(f"incompatible complete record: {job['job_id']}")
        return True

    def _check_gates(self) -> None:
        if self.stage == "main":
            tag = "refs/tags/sae-prereg-v1-s3"
            if subprocess.run(["git", "show-ref", "--verify", "--quiet", tag], cwd=self.project).returncode:
                raise ValueError("Study 3 main requires tag sae-prereg-v1-s3")
        if self.stage not in ("bridge", "paidmain"):
            return
        reports = self.project / "reports"
        c = reports / "study3_gate_c.md"
        if _verdict(reports / "study1_gate_b.md", "Gate B") != "PASS" or _verdict(c, "Gate C2") != "PASS":
            raise ValueError("paid follow-up requires Gate B and Gate C2 PASS")
        c5 = _verdict(c, "Gate C5")
        if c5 == "UNAVAILABLE":
            raise ValueError("paid smoke unavailable, no bridge or paid main run")
        if c5 not in ("PASS", "OK", "FAIL"):
            raise ValueError("missing Gate C5 decision")
        if self.stage == "bridge":
            if c5 == "FAIL" and any(j["sequence"] > 8 for j in self.jobs):
                raise ValueError("Gate C5 failed, bridge limited to three pairs")
        else:
            go = self.project / "coord/signoffs/S3_paidmain.md"
            ledger = _read(self.ledger.path)
            if (_verdict(go, "STATUS") != "APPROVED" or _verdict(go, "Billing") != "CONFIRMED"
                    or ledger.get("cap_usd", 0) <= DEFAULT_CAP_USD or not ledger.get("bucket_budgets_usd", {}).get("F")):
                raise ValueError("paidmain needs written approval, verified billing, a raised cap and bucket F")
            self.ledger.cap_usd = ledger["cap_usd"]

        # Stale report text must never promote failed or partial paid calibration.
        smoke = make_queue("smoke-paid", 31)[0]
        path = self.raw / "records" / (smoke["job_id"] + ".json")
        data = _read(path)
        with (self.raw / "index.csv").open() as stream:
            indexed = [r for r in csv.DictReader(stream) if r["job_id"] == smoke["job_id"]]
        if (not self._complete(smoke) or data.get("episodes_complete") != 10
                or not 0 < data.get("cost_expected_usd", 0) <= data.get("cost_worst_usd", 0)
                or len(indexed) != 1 or indexed[0]["status"] != "complete"
                or indexed[0]["record_sha256"] != digest(path)):
            raise ValueError("a completed, costed paid smoke is required")
        summary = _read(self.project / "outputs/tables/study3_gate_c.json")
        if summary and (summary.get("experiment_code_sha256") != self.freeze or
                        (summary.get("recommendation") or {}).get("bridge_pairs_if_gate_b_passes", 0) == 0):
            raise ValueError("Gate C does not authorize a bridge under this freeze")

    def _pool_size(self) -> int:
        path = self.raw / "pool_size"
        size = int(path.read_text().strip()) if path.exists() else self.workers
        if size < 1:
            raise ValueError(f"invalid pool size in {path}")
        return size

    def _slot(self) -> ExitStack | None:
        # All stages (including record and pilot) share this dynamic pool.
        for i in range(self._pool_size()):
            slot = ExitStack()
            try:
                slot.enter_context(lock(self.raw / f"pool_{i}.lock", blocking=False))
                return slot
            except BlockingIOError:
                slot.close()
        return None

    def _reserve(self, job: dict) -> str | None:
        if not job["bucket"]:
            return None
        smoke = _read(self.raw / "records/smoke-paid-control-seq001.json")
        live = 1.1 * smoke["cost_worst_usd"] if smoke.get("status") == "complete" else 1.60
        worst = max(job["max_cost_usd"], live / 2 if job["bob_policy"] else live)
        return self.ledger.reserve(route=ROUTES[job["route"]], run_name=job["job_id"], bucket=job["bucket"],
                                   projected_usd=job["max_cost_usd"], trajectory_worst_usd=worst)

    def _settle(self, job: dict, hold: str | None) -> None:
        journal = run_dir(self.replication, job) / "llm_usage.jsonl"
        if journal.exists():
            self.ledger.reconcile(journal, bucket=job["bucket"], study="S3", run_name=job["job_id"])
        # A malformed journal deliberately leaves the hold open until recovery.
        self.ledger.release(hold)

    def _attempt(self, job: dict, progress: dict, hold: str | None, slot: ExitStack) -> tuple[dict, bool]:
        with slot:
            try:
                code, refused, daily = run_logged(
                    command(job), self.replication, environment(job, self.image, self.base),
                    self.logs / (job["job_id"] + ".log"), pass_fds=(self.lock_fd,),
                )
            finally:
                self._settle(job, hold)
            record = build_record(self.replication, job, self.freeze, progress, _now(), code)
            if refused and code and job["window"] >= 0:
                # Only the legacy explicit refusal can trigger a restart, never an ordinary call failure.
                destination = self.replication / "results/study3/_failed" / job["job_id"] / str(progress["restarts"] + 1)
                destination.parent.mkdir(parents=True, exist_ok=True)
                (self.replication / job["output_dir"]).rename(destination)
                record["restarts"] += 1
                print(f"{job['job_id']} archived under {destination}", flush=True)
            update_index(self.raw, record)
            return record, daily

    def _allowed(self, job: dict) -> bool:
        if self.stop_after_hours is None or self.state.get("started") is None:
            return True
        return (job["block"] <= self.min_blocks or job["block"] in self.state["started_blocks"]
                or _now() < self.state["started"] + self.stop_after_hours * 3600)

    def _archive_free_tool_failure(self, job: dict, progress: dict) -> None:
        """D44. The frozen runner cannot resume an unpriced, rejected free tool call."""
        if job["route"] != "free" or job["bucket"] or job["window"] < 0 or not progress["attempts"]:
            return
        record = _read(self.raw / "records" / (job["job_id"] + ".json"))
        if record.get("status") != "failed" or record.get("attempts") != progress["attempts"]:
            return
        folder = run_dir(self.replication, job)
        journal = folder / "llm_usage.jsonl"
        if not journal.is_file():
            return
        rows = [json.loads(line) for line in journal.read_text().splitlines() if line.strip()]
        if not rows or any(row["requested_model"] != ROUTES["free"] for row in rows):
            return
        last = rows[-1]
        if (last.get("response_status") != "error_non_retryable" or last.get("error_category") != "invalid_request"
                or "model called function(s) that were not allowed:" not in str(last.get("error_message", ""))
                or last.get("cost_usd") is not None or last.get("cost_usd_list_rate") is not None):
            return
        if record["experiment_code_sha256"] != self.freeze or any(record[k] != v for k, v in job.items()):
            raise ValueError("failed run differs from the frozen queue")
        attempt = str(progress["restarts"] + 1)
        destination = self.replication / "results/study3/_failed" / job["job_id"] / attempt / folder.name
        self.ledger.archive_free_run(folder, destination,
                                     expected_sha256=record["provenance"]["llm_usage_jsonl_sha256"])
        save_json(self.raw / "archive" / job["job_id"] / (attempt + ".json"),
                  dict(record, archived_run_dir=destination.relative_to(self.replication).as_posix()))
        progress["restarts"] += 1
        print(f"{job['job_id']} archived rejected free tool attempt under {destination}", flush=True)

    def _start(self, job: dict) -> dict:
        now = _now()
        self.state.setdefault("started", now)
        if job["block"] not in self.state["started_blocks"]:
            self.state["started_blocks"].append(job["block"])
        progress = self.state["jobs"].setdefault(job["job_id"], {"started": now, "attempts": 0, "restarts": 0})
        self._archive_free_tool_failure(job, progress)
        progress.pop("retry_at", None)
        progress["attempts"] += 1
        save_json(self.path, self.state)
        print(f"{job['job_id']} attempt {progress['attempts']}", flush=True)
        return progress

    def _dispatch(self, pending: list[dict]) -> bool:
        active = {}
        ok = True
        with ThreadPoolExecutor(max_workers=len(pending)) as executor:
            while pending or active:
                for f in [f for f in active if f.done()]:
                    job = active.pop(f)
                    record, daily = f.result()
                    progress = self.state["jobs"][job["job_id"]]
                    progress["restarts"] = record["restarts"]
                    print(f"{job['job_id']} {record['status']} ({record['episodes_complete']}/10)", flush=True)
                    if record["status"] != "complete":
                        if job["stage"] == "smoke-paid" and record["cost_expected_usd"] >= job["max_cost_usd"]:
                            progress["terminal_reason"] = "trajectory_cap"
                            ok = False
                        elif daily and job["route"] == "gemini":
                            self.state["pause_until"] = _now() + seconds_until_daily_reset()
                            progress["attempts"] -= 1
                            pending.insert(0, job)
                        elif progress["attempts"] <= len(RETRY_SECONDS):
                            progress["retry_at"] = _now() + RETRY_SECONDS[progress["attempts"] - 1]
                            pending.append(job)
                        else:
                            if job["stage"] == "smoke-paid":
                                progress["terminal_reason"] = "retries_exhausted"
                            ok = False
                    save_json(self.path, self.state)
                if pending and self.state.get("pause_until", 0) <= _now():
                    for job in pending.copy():
                        progress = self.state["jobs"].get(job["job_id"], {})
                        if progress.get("retry_at", 0) > _now():
                            continue
                        if not self._allowed(job):
                            pending.remove(job)
                            continue
                        slot = self._slot()
                        if not slot:
                            break
                        if not docker_ready():
                            slot.close()
                            print("Docker unavailable, next check in 10 minutes", flush=True)
                            self.state["pause_until"] = _now() + 600
                            break
                        if _source_digest(self.replication) != self.freeze:
                            slot.close()
                            raise ValueError("experiment sources changed after freeze")
                        try:
                            hold = self._reserve(job)
                        except SpendCapExceeded as exc:
                            slot.close()
                            if active:  # A finishing trajectory may free enough reserved headroom.
                                break
                            if job["stage"] == "smoke-paid" and progress.get("attempts"):
                                progress.pop("retry_at", None)
                                progress["terminal_reason"] = "budget_stop"
                                save_json(self.path, self.state)
                            print(f"Stopped before {job['job_id']}: {exc}", flush=True)
                            return False
                        active[executor.submit(self._attempt, job, self._start(job), hold, slot)] = job
                        pending.remove(job)
                if active:
                    wait(active, timeout=1, return_when=FIRST_COMPLETED)
                elif pending:
                    due = min(self.state["jobs"].get(j["job_id"], {}).get("retry_at", 0) for j in pending)
                    time.sleep(max(1, min(600, max(self.state.get("pause_until", 0), due) - _now())))
        return ok

    def run(self, *, dry_run=False) -> bool:
        if dry_run:
            for job in self.jobs:
                print(shlex.join(command(job)))
            return True
        with lock(self.path.with_suffix(".lock"), blocking=False) as handle:
            self.lock_fd = handle.fileno()
            self.freeze = (self.project / "data/study3/freeze.sha256").read_text().strip()
            if self.freeze != _source_digest(self.replication):
                raise ValueError("experiment sources do not match freeze.sha256")
            self.state = _read(self.path) or {"queue_sha256": self.queue_hash, "freeze": self.freeze,
                                              "started_blocks": [], "jobs": {}}
            if self.state["queue_sha256"] != self.queue_hash or self.state["freeze"] != self.freeze:
                raise ValueError("cannot resume a changed queue or experiment")
            update_index(self.raw)
            pending = [j for j in self.jobs if not self._complete(j)]
            if not pending:
                return True
            if self.stage == "smoke-paid" and self.state["jobs"].get(pending[0]["job_id"], {}).get("terminal_reason"):
                print("Paid smoke closed after a terminal failure.", flush=True)
                return False
            self._check_gates()
            # Also recover an interrupted supervisor before entering any remaining backoff.
            for job in pending:
                progress = self.state["jobs"].get(job["job_id"])
                if progress and progress.get("retry_at"):
                    self._archive_free_tool_failure(job, progress)
                    save_json(self.path, self.state)
            # A crash after the runner exited may have left a durable trajectory hold.
            if pending[0]["bucket"]:
                reserved = self.ledger.snapshot()["reservations"]
                for job in pending:
                    hold = "trajectory:" + job["job_id"]
                    if hold in reserved:
                        self._settle(job, hold)
            self.base = {**{k: v for k, v in dotenv_values(self.project.parent / ".env").items() if v}, **os.environ}
            while not docker_ready():
                print("Docker unavailable, next check in 10 minutes", flush=True)
                time.sleep(600)
            self.image = preflight(self.replication, self.base, self.logs / f"preflight_{self.stage}.log")
            return self._dispatch(pending)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--stop-after-hours", type=float)
    parser.add_argument("--min-blocks", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true")
    args = vars(parser.parse_args(argv))
    dry_run = args.pop("dry_run")
    return 0 if Launcher(**args).run(dry_run=dry_run) else 1


if __name__ == "__main__":
    raise SystemExit(main())
