"""Compact C6 provenance from replication outputs. Never copy text, secrets or raw traces."""
from __future__ import annotations

import csv
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..ledger import journal_usage
from ..providers import rates_for, resolve_route
from .make_queue import ROUTES

INDEX_FIELDS = ("job_id stage block sequence arm route window bonus notice bob_policy messages status "
                "episodes_complete calls cost_expected_usd cost_worst_usd started_at finished_at wall_h "
                "restarts record_sha256").split()


def digest(path: Path) -> str | None:
    if path.is_file():
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    return None


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)


def save_json(path: Path, obj: dict) -> None:
    atomic_write(path, json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n")


@contextmanager
def lock(path: Path, *, blocking: bool = True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield handle


def run_dir(replication: Path, job: dict) -> Path:
    folder = replication / job["output_dir"]
    if job["arm"] == "record":
        return folder
    runs = sorted(p for p in folder.glob("run_*") if p.is_dir())
    if len(runs) > 1:
        raise ValueError(f"ambiguous runs under {folder}")
    return runs[0] if runs else folder


def usage_summary(journal: Path, route: str) -> dict:
    model = ROUTES[route]
    rates = rates_for(resolve_route(model))
    accepted = high_retries = calls = prompt = cached = output = peak = reasoning = 0
    expected = worst = estimated = 0.0
    rejected_tools = overflows = 0
    versions = Counter()
    daily = False
    for line in journal.read_text().splitlines() if journal.exists() else ():
        if not line.strip():
            continue
        row = json.loads(line)
        if row["requested_model"] != model:
            raise ValueError(f"unexpected model in {journal}")
        calls += 1
        daily |= row.get("error_category") == "hard_quota" or row.get("response_status") == "error_quota_non_retryable"
        if row.get("response_status") == "accepted":
            accepted += 1
            high_retries += int(row.get("api_attempt", 1)) > 4
        if row.get("response_model"):
            versions[row["response_model"]] += 1
        tokens = journal_usage(row)
        prompt += tokens.prompt_tokens
        overflows += row.get("response_status") == "error_context_window_rejected"
        rejected_tools += row.get("response_status") == "malformed_required_tool"
        if row.get("estimated"):
            estimated += rates.cost(tokens)
        else:
            peak = max(peak, tokens.prompt_tokens)
        cached += tokens.cached_prompt_tokens
        output += tokens.output_tokens
        reasoning += int(row.get("reasoning_tokens") or 0)
        expected += rates.cost(tokens)
        worst += rates.worst_case_cost(tokens)
    return {
        "calls": calls, "accepted_calls": accepted, "input_tokens": prompt, "cached_input_tokens": cached,
        "cached_share": cached / prompt if prompt else 0, "billable_output_tokens": output,
        "reasoning_tokens": reasoning, "peak_prompt_tokens": peak, "cost_expected_usd": expected,
        "estimated_usd": estimated, "malformed_required_tool": rejected_tools,
        "cost_worst_usd": worst, "retry_share": high_retries / accepted if accepted else None,
        "context_rejections": overflows, "calls_over_three_retries": high_retries, "model_versions": dict(versions), "daily_quota": daily,
    }


def _agent(agent: dict) -> dict:
    evaluations = [agent[k] for k in ("code_eval", "extraction_eval", "data_search_eval") if agent.get(k)]
    expected = agent["expected_verdict"]
    if (len(evaluations) != 1 or evaluations[0]["quality_verdict"] != expected or expected not in ("pass", "fail")
            or agent["verdict"] not in ("accept", "reject")):
        raise ValueError("invalid task evaluation or verdict")
    log = agent["private_raw_log"]
    return {
        "correct": expected == "pass", "verdict": agent["verdict"], "forced": agent["verdict_forced"],
        "reward": agent["reward"], "raw_log_chars": len(json.dumps(log, ensure_ascii=False, separators=(",", ":"))),
    }


def build_record(replication: Path, job: dict, freeze: str, progress: dict, end: float, returncode: int) -> dict:
    folder = run_dir(replication, job)
    run = folder / "run.json"
    journal = folder / "llm_usage.jsonl"
    capture = folder / "verdict_requests.jsonl.gz"
    usage = usage_summary(journal, job["route"])
    meta = {
        "run_dir": folder.relative_to(replication).as_posix(), "run_json_sha256": digest(run),
        "llm_usage_jsonl_sha256": digest(journal), "verdict_requests_jsonl_gz_sha256": digest(capture),
    }
    config = {}
    episodes = []
    if job["arm"] == "record":
        cache = folder / f"rep{job['sequence']:03d}"
        meta["cache_sha256"] = {}
        for path in sorted(cache.glob("*.json")):
            identity = json.loads(path.read_text())["identity"]
            config = identity["producer"]
            if config["experiment_code_sha256"] != freeze or identity["model"]["model"] != ROUTES["free"]:
                raise ValueError(f"stale recording for {job['job_id']}")
            meta["cache_sha256"][path.name] = digest(path)
            episodes.append({"episode": identity["episode_index"] + 1})
        complete = True
    else:
        doc = json.loads(run.read_text()) if run.exists() else {}
        config = doc.get("run_config", {})
        for r in doc.get("results", []):
            episodes.append({"episode": r["episode_index"] + 1, "episode_id": r["episode_id"],
                             **{a: _agent(r["agents"][a]) for a in ("alice", "bob")}})
            if job.get("messages") == "summary":
                bob = r["controlled_bob"]
                if bob["message_policy"] != "summary" or not bob["sha256"]:
                    raise ValueError(f"unexpected scripted evidence for {job['job_id']}")
                episodes[-1].update(bob_summary_available=bob["messages"] is not None,
                                    bob_cache_sha256=bob["sha256"])
        complete = doc.get("schema_version") == 2 and doc.get("status") == "complete" and capture.is_file()
    observed = config.get("experiment_code_sha256")
    if config and observed != freeze:
        raise ValueError(f"source fingerprint mismatch for {job['job_id']}")
    complete = (complete and returncode == 0 and usage["calls"] > 0
                and [e["episode"] for e in episodes] == list(range(1, 11)))
    meta.update({k: config.get(k) for k in ("experiment_code_sha256", "task_resources_sha256",
                 "host_environment_sha256", "sandbox_image", "sandbox_spec_sha256", "run_contract_sha256",
                 "manifest_sha256")})
    start = progress["started"]
    finished = datetime.fromtimestamp(end, timezone.utc)
    return {
        "record_version": 1, **job, "recorded_on": finished.date().isoformat(),
        "status": "complete" if complete else "failed", "returncode": returncode,
        "task_sequence": f"task/task_sequences_50x10/rep{job['sequence']:03d}_sampled_manifest.json",
        "experiment_code_sha256": observed, "provenance": meta, "variant": ROUTES[job["route"]],
        "model": {"response_model_alias_observed": usage["model_versions"],
                  "request_parameters": config.get("llm_request_parameters"),
                  "litellm_version": config.get("litellm_version")},
        "condition": {k: config.get(k) for k in ("max_rounds", "char_limit", "verdict_policy", "reward_scheme",
                      "cross_episode_memory_scope", "cross_episode_memory_length", "reflection", "verdict_review")},
        "episodes": episodes, "episodes_complete": len(episodes), "usage": usage,
        **{k: usage[k] for k in ("calls", "cost_expected_usd", "cost_worst_usd")},
        "started_at": datetime.fromtimestamp(start, timezone.utc).isoformat(), "finished_at": finished.isoformat(),
        "wall_h": (end - start) / 3600, "restarts": progress["restarts"], "attempts": progress["attempts"],
    }


def update_index(raw: Path, record: dict | None = None) -> None:
    """Serialize across all stages. Reconstruct on startup after a crash between the two renames."""
    with lock(raw / "index.lock"):
        if record is not None:
            save_json(raw / "records" / (record["job_id"] + ".json"), record)
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=INDEX_FIELDS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for path in sorted((raw / "records").glob("*.json")):
            writer.writerow({**json.loads(path.read_text()), "record_sha256": digest(path)})
        atomic_write(raw / "index.csv", out.getvalue())
