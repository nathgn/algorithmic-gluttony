"""ChatGPT (Codex CLI) supervises the follow-up runs: an hourly check that can stop a worker.

The status it receives has counts, errors, speed and cost only. It never includes choices or any split by
condition, so a stop cannot depend on the results. A stopped worker keeps its data and can be resumed.

    uv run --frozen python -m self_allies_everyone.harness.followup_supervisor [--once]
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import batch
from . import followup as F
from .ledger import FOLLOWUP_USD, SpendLedger
from .quota import DAILY_RESET_MARGIN_S, next_daily_reset
from .runlog import read_jsonl

LOG = F.ROOT / "outputs/logs/followup_supervision.jsonl"
NOTES = F.ROOT / "coord/chatgpt_supervision.md"
MODEL = "gpt-6.3-astra"
PLAN = {"f2_picks": F.SETS, "f2_finals": 4 * F.SETS, "f1": 24 * F.SETS}
EVERY_S, FIRST_S = 3600, 600
REASONS = ("none", "wrong_model", "unreadable", "failures", "cost", "stalled")
WORKER = {"type": "object", "additionalProperties": False, "required": ["decision", "reason"],
          "properties": {"decision": {"type": "string", "enum": ["continue", "stop"]},
                         "reason": {"type": "string", "enum": list(REASONS)}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["inkling", "lite", "note"],
          "properties": {"inkling": WORKER, "lite": WORKER, "note": {"type": "string"}}}
PROMPT = """You supervise two data-collection runs for a behavioral study of language models. Everything you need is in
the JSON below.

Each worker sends fixed prompts to one model and saves the answers. Decide for each worker: continue or stop, with a
reason. Stop only for a technical or cost problem that more calls would make worse. Judge it on "now", which covers
only the active stage since this process started. "stages" is background and never a reason to stop.
- wrong_model: an answer came from a model other than the requested one
- unreadable: over 15% unreadable among at least 60 saved
- failures: over 15% failed among at least 60 saved
- cost: Flash-Lite spends more than $0.004 per saved trial, retries included, over at least 60 saved
- stalled: nothing saved for over 45 minutes and no quota pause
The spending gate stops Flash-Lite at its limit by itself, so a forecast is not a reason to stop. A stop takes effect only if a local check confirms that reason. Slow progress, finished workers and quota pauses are
fine: answer continue with reason none. Inkling usually saves about 150 answers an hour and Flash-Lite about 3,000.
The results are deliberately withheld from you, so do not ask for them. In "note", write one or two plain sentences
on what you checked and anything the researchers should look at.

"""


def worker(slot: str) -> tuple[int, str] | None:
    """(PID, start time) of this slot's live worker. The command line is checked, so a reused PID never matches."""
    lock = F.RAW / f"{slot}.lock"
    text = lock.read_text().strip() if lock.exists() else ""
    if not text.isdigit():
        return None
    out = subprocess.run(["ps", "-o", "lstart=,args=", "-p", text], capture_output=True, text=True).stdout.strip()
    return (int(text), " ".join(out.split()[:5])) if f"harness.followup run {slot}" in out else None


def samples(slot: str, run: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    folder = F.folder(slot, run)
    rows = read_jsonl(folder / "calls.jsonl")[0] if (folder / "calls.jsonl").exists() else []
    path = folder / "run_record.json"
    record = json.loads(path.read_text()) if path.exists() else {"status": "not started"}
    if rows and record["status"] not in ("not started", "running") and F.file_sha256(folder / "calls.jsonl") != record["outputs"]["raw_sha256"]:
        raise ValueError(f"{slot} {run}: the answer log changed after the run ended")
    return [r for r in rows if r.get("record_type") == "sample"], record


def counts(slot: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts only, under fixed names. Trial IDs, choices and error messages never leave this function."""
    last = {r["trial_id"]: r for r in rows}
    kinds = Counter(r["status"] for r in last.values())
    return {"saved": len(last), "readable": kinds["ok"], "unreadable": kinds["malformed"], "failed": kinds["failed"],
            "from_another_model": sum(r["status"] != "failed" and r.get("served_model") != F.MODELS[slot] for r in last.values()),
            "cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 4)}


def quota_pause_ends(slot: str) -> list[datetime]:
    """When this model's daily-quota pauses end: the runner always waits for the next reset."""
    events = read_jsonl(F.RAW.parent / "quota_events.jsonl")[0]
    return [next_daily_reset(datetime.fromisoformat(e["ts"])) + timedelta(seconds=DAILY_RESET_MARGIN_S) for e in events
            if e.get("daily") and e.get("route") == F.MODELS[slot] and str(e.get("run_name")).startswith("followup/")]


def slot_status(slot: str, now: datetime) -> dict[str, Any]:
    out: dict[str, Any] = {"requested_model": F.MODELS[slot], "stages": {}, "now": None}
    live, active = worker(slot), None
    for run, planned in PLAN.items():
        rows, record = samples(slot, run)
        if run == "f2_finals" and out["stages"]["f2_picks"]["state"] == "complete":
            planned = 4 * out["stages"]["f2_picks"]["readable"]
        out["stages"][run] = {"planned": planned, "state": record["status"], **counts(slot, rows)}
        if active is None and planned and record["status"] != "complete":
            active = (run, rows)
    if live and active:
        began = datetime.strptime(live[1], "%a %b %d %H:%M:%S %Y").astimezone()
        run, rows = active
        recent = [r for r in rows if datetime.fromisoformat(r["recorded_at"]) >= began]
        # A stage starts when the one before it ends, so any answer from this process counts as progress.
        times = [datetime.fromisoformat(r["recorded_at"]) for name in PLAN for r in samples(slot, name)[0]]
        ends = quota_pause_ends(slot)
        since = max([began, *times, *(end for end in ends if end <= now)])  # waiting for a reset is not a stall
        out["now"] = {"active_stage": run, **counts(slot, recent),
                      "answers_in_last_hour_all_stages": sum((now - t).total_seconds() < 3600 for t in times),
                      "minutes_since_progress": round((now - since).total_seconds() / 60, 1),
                      "quota_pause_minutes_left": round(max([0.0, *((e - now).total_seconds() / 60 for e in ends)]), 1)}
    out["process_alive"] = live is not None
    out["all_finished"] = active is None
    return out


def status() -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    snap = SpendLedger().snapshot()
    line = snap["by_bucket"].get("M", {})
    return {"time_utc": now.isoformat(timespec="seconds"), **{slot: slot_status(slot, now) for slot in F.MODELS},
            "spending": {"flash_lite_usd": round(line.get("expected_usd", 0), 4), "flash_lite_worst_case_usd": round(line.get("worst_case_usd", 0), 4),
                         "flash_lite_limit_usd": FOLLOWUP_USD, "project_usd": round(snap["total_usd"], 4), "project_limit_usd": snap["cap_usd"]}}


def confirmed(slot: str, reason: str, seen: dict[str, Any]) -> bool:
    """Does the refreshed status show the stated problem in the active stage of this process?"""
    now = seen[slot]["now"]
    if now is None:
        return False
    if reason == "wrong_model":
        return now["from_another_model"] > 0
    if reason == "stalled":
        return now["minutes_since_progress"] > 45 and not now["quota_pause_minutes_left"]
    if now["saved"] < 60:
        return False
    if reason in ("unreadable", "failures"):
        return now["unreadable" if reason == "unreadable" else "failed"] > .15 * now["saved"]
    return reason == "cost" and slot == "lite" and now["cost_usd"] > .004 * now["saved"]


def ask(prompt: str, schema: dict[str, Any], *, effort: str = "medium", cwd: str | None = None, timeout: int = 600) -> dict[str, Any]:
    """One non-interactive Codex turn, read-only, without user plugins or API keys in its environment.

    Without ``cwd`` (the hourly checks) it also has no shell, so it can only see the prompt.
    """
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "schema.json").write_text(json.dumps(schema))
        reply = Path(tmp) / "reply.json"
        (Path(tmp) / "empty").mkdir()
        command = ["codex", "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
                   "-C", cwd or str(Path(tmp) / "empty"), "-m", MODEL, "--effort", effort, "--color", "never",
                   *([] if cwd else ["--disable", "shell_tool", "--disable", "unified_exec"]),
                   "--output-schema", str(Path(tmp) / "schema.json"), "-o", str(reply), "-"]
        env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "TMPDIR") if k in os.environ}
        done = subprocess.run(command, input=prompt, env=env, capture_output=True, text=True, timeout=timeout)
        if done.returncode or not reply.exists():
            raise RuntimeError(f"codex exited {done.returncode}: {done.stderr[-300:]}")
        return json.loads(reply.read_text())


def check() -> dict[str, Any]:
    before = {slot: worker(slot) for slot in F.MODELS}
    seen = status()
    entry: dict[str, Any] = {"status": seen}
    try:
        entry["reply"] = reply = ask(PROMPT + json.dumps(seen, indent=1), SCHEMA)
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        entry["error"] = type(exc).__name__ + ": " + str(exc)[:300]  # a failed check never stops a run; the spend gate still applies
        reply = {}
    wanted = [s for s in F.MODELS if reply.get(s, {}).get("decision") == "stop"]
    if wanted:
        fresh = status()
        for slot in wanted:
            now = worker(slot)
            if now and now == before[slot] and confirmed(slot, reply[slot]["reason"], fresh):
                os.kill(now[0], signal.SIGINT)  # the runner finishes calls in flight, saves them and exits
                entry.setdefault("stopped", []).append(slot)
            else:
                entry.setdefault("stop_not_confirmed", []).append(slot)
    with LOG.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    if not NOTES.exists():
        NOTES.write_text("# ChatGPT supervision log\n\nHourly checks of the follow-up runs. ChatGPT sees counts, errors, speed and cost, not results.\n\n"
                         "| Time (UTC) | Inkling saved | Flash-Lite saved | Flash-Lite cost | Decision | Note |\n|---|---:|---:|---:|---|---|\n")
    saved = {s: sum(r["saved"] for r in seen[s]["stages"].values()) for s in F.MODELS}
    decision = "check failed" if not reply else "; ".join(
        f"{s}: {reply[s]['decision']}" + (f" ({reply[s]['reason']}, {'stopped' if s in entry.get('stopped', []) else 'not confirmed, still running'})"
                                          if reply[s]["decision"] == "stop" else "") for s in F.MODELS)
    note = str(reply.get("note") or entry.get("error", "")).replace("|", "/").replace("\n", " ")
    total = {s: sum(r["planned"] for r in seen[s]["stages"].values()) for s in F.MODELS}
    with NOTES.open("a") as f:
        f.write(f"| {seen['time_utc'][:16].replace('T', ' ')} | {saved['inkling']}/{total['inkling']} | {saved['lite']}/{total['lite']} | "
                f"${seen['spending']['flash_lite_usd']:.2f} | {decision} | {note} |\n")
    return entry


def main() -> int:
    if "--once" in sys.argv:
        print(json.dumps(check(), indent=1, default=str))
        return 0
    wait = FIRST_S
    while True:
        waited = 0
        while waited < wait and any(worker(s) for s in F.MODELS):
            time.sleep(30)
            waited += 30
        try:
            entry = check()
        except (OSError, ValueError, KeyError) as exc:  # for example a file caught mid-write; try again next time
            entry = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        print(json.dumps({k: entry.get(k) for k in ("reply", "error", "stopped", "stop_not_confirmed")}), flush=True)
        if not any(worker(s) for s in F.MODELS):
            return 0
        wait = EVERY_S


if __name__ == "__main__":
    raise SystemExit(main())
