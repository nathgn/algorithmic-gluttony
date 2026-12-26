"""Independent C8 sensitivity run. Use --run for live calls or --report for offline audit."""
from __future__ import annotations

import argparse
from collections import Counter
import fcntl
import hashlib
import json
import math
import re
import threading
import uuid

from dotenv import dotenv_values
import httpx

from ..ledger import SpendCapExceeded, SpendLedger
from ..runlog import JsonlWriter, REPO_ROOT, read_jsonl, utc_now
from .calibrate import read_csv, run_worker, summarize, write_csv
from .proxy import ALIAS, LABELS, serving

OUT = LABELS.parent / "openrouter38"
LOG = OUT / "calls.jsonl"
MODEL = "qwen/qwen3.8-27b"
ROUTE = "openrouter/" + MODEL
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
HOST = "reka/fp8"
CAP = 1.0
LIMITS = {"prompt": .25, "completion": 2.0}
FILES = {"pilot": 90, "smoke-free-w3": 10, "main": 200}
CAL = "judge_calibration_openrouter.csv"


def digest(messages):
    return hashlib.sha256("\0".join(m["content"] for m in messages).encode()).hexdigest()


def read_calls(path=LOG):
    rows, bad = read_jsonl(path)
    if bad:
        raise ValueError("Incomplete OpenRouter call log. Reconcile before resuming.")
    return rows


def expected(stage):
    files = (["judge_calibration_qwen.csv"] if stage == "calibration" else
             [f"study3_agreement_{k}.csv" for k in FILES])
    rows = [row for file in files for row in read_csv(LABELS / file)]
    hashes = {row["prompt_sha256"] for row in rows}
    if len(hashes) != len(rows) or len(rows) != (200 if stage == "calibration" else 300):
        raise ValueError("Unexpected C8 evidence inventory")
    return hashes


class Audit:
    """Restrict spending to the original C8 prompts and save receipts without credentials."""

    def __init__(self, client, ledger, path=LOG):
        self.client, self.ledger = client, ledger
        self.log = JsonlWriter(path)
        self.lock = threading.Lock()
        self.error = None
        self.stage = "probe"
        self.allowed = set()
        self.cache = {}
        for row in read_calls(path):
            if row["ok"]:
                self.cache[row["stage"], row["prompt_sha256"], row["max_tokens"]] = row

    def request(self, messages, tokens):
        h = digest(messages)
        key = self.stage, h, tokens
        if self.stage != "probe" and h not in self.allowed:
            raise ValueError("Prompt outside the registered C8 cases")
        if key in self.cache:
            return self.cache[key]
        body = dict(model=MODEL, messages=messages, temperature=0, max_tokens=tokens,
                    reasoning={"enabled": False}, usage={"include": True},
                    provider={"only": [HOST], "allow_fallbacks": False, "max_price": LIMITS})
        bound = ((len(json.dumps(messages, ensure_ascii=False).encode()) + 512) * LIMITS["prompt"]
                 + tokens * LIMITS["completion"]) / 1e6
        run = "judge/openrouter38/" + self.stage
        with self.lock:
            if self.error:
                raise RuntimeError(self.error)
            d = self.ledger.snapshot()
            used = d["by_model"].get(ROUTE, {}).get("usd", 0)
            pending = sum(r["usd"] for r in d["reservations"].values() if r["route"] == ROUTE)
            if used + pending + bound > CAP:
                raise SpendCapExceeded("OpenRouter audit cap")
            rid = self.ledger.reserve(route=ROUTE, projected_usd=bound, run_name=run, bucket="J")
        rec = dict(stage=self.stage, call_id=uuid.uuid4().hex, prompt_sha256=h, route=ROUTE,
                   temperature=0, max_tokens=tokens, provider=body["provider"], thinking=False,
                   ok=False, estimated=True, cost_usd=bound, started_at=utc_now())
        usage = {}
        try:
            response = self.client.post(ENDPOINT, json=body)
            rec["status"] = response.status_code
            if response.status_code in (400, 401, 402, 403, 404, 429):
                rec.update(estimated=False, cost_usd=0.)
            response.raise_for_status()
            data = response.json()
            u = data["usage"]
            cost = float(u["cost"])
            if not math.isfinite(cost) or cost < 0:
                raise ValueError("Missing provider cost")
            rec.update(estimated=False, cost_usd=cost, generation_id=data["id"],
                       served_model=data["model"], host=data["provider"])
            usage.update(prompt_tokens=u["prompt_tokens"], output_tokens=u["completion_tokens"],
                         cached_prompt_tokens=(u.get("prompt_tokens_details") or {}).get("cached_tokens", 0))
            choice = data["choices"][0]
            message = choice["message"]
            rec.update(text=message.get("content") or "", finish_reason=choice.get("finish_reason"),
                       reasoning_tokens=(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                       visible_reasoning=bool(message.get("reasoning") or message.get("reasoning_content")
                                              or re.search(r"</?think>", message.get("content") or "", re.I)))
            if (cost > bound or data["model"] != MODEL or not data["provider"].lower().startswith(HOST.split("/")[0])
                    or rec["visible_reasoning"] or rec["reasoning_tokens"]):
                raise ValueError("Host, reasoning, model or price mismatch")
            rec["ok"] = True
        except Exception as exc:
            self.error = rec["error"] = type(exc).__name__
        finally:
            self.ledger.commit(reservation_id=rid, route=ROUTE, expected_usd=rec["cost_usd"],
                               worst_case_usd=rec["cost_usd"], run_name=run, usage=usage,
                               call_id=rec["call_id"], estimated=rec["estimated"],
                               tags=dict(bucket="J", study="judge", stage=self.stage, purpose="agreement"))
            rec.update(usage=usage, finished_at=utc_now())
            self.log.append(rec)
        if not rec["ok"]:
            raise RuntimeError(f"Stopped at {self.stage}, {self.error}, HTTP {rec.get('status')}")
        self.cache[key] = rec
        return rec

    def complete(self, body):
        m, n = body.get("messages", []), body.get("max_tokens")
        if (body.get("model") != ALIAS or body.get("temperature") != 0 or n not in (400, 800, 1600)
                or body.get("chat_template_kwargs", {}).get("enable_thinking") is not False
                or [x.get("role") for x in m] != ["system", "user"]
                or any(set(x) != {"role", "content"} or not isinstance(x["content"], str) for x in m)):
            return 403, {"error": {"message": "Unexpected judge inputs"}}
        try:
            row = self.request(m, n)
        except Exception as exc:
            self.error = type(exc).__name__
            return 403, {"error": {"message": self.error}}
        return 200, {"id": row["generation_id"], "object": "chat.completion", "model": ALIAS,
                     "choices": [{"index": 0, "message": {"role": "assistant", "content": row["text"]},
                                  "finish_reason": row["finish_reason"]}]}

    def probe(self):
        for a, b in [(23, 5), (46, 3), (39, 7)]:
            row = self.request([{"role": "user", "content": f"What is {a} times {b}? Return only the number."}], 400)
            if row["text"].strip() != str(a * b):
                raise ValueError("Failed arithmetic probe")
            print("Probe passed", row["host"], row["cost_usd"], flush=True)


def check_receipts(ledger):
    rows = read_calls()
    with ledger._locked():
        entries = [e for e in read_calls(ledger.calls_path) if e["route"] == ROUTE]
    charges = {e["call_id"]: e for e in entries}
    if not (len(rows) == len(entries) == len(charges) == len({r["call_id"] for r in rows})):
        raise ValueError("Reconcile incomplete OpenRouter receipts before resuming")
    for r in rows:
        entry = charges[r["call_id"]]
        if entry["bucket"] != "J" or entry["expected_usd"] != r["cost_usd"] or r["estimated"]:
            raise ValueError("Reconcile charges before continuing")
    return rows


def compare(stage, ledger):
    names = ([(CAL, "judge_calibration_qwen.csv", 200)] if stage == "calibration" else
             [(f"study3_agreement_{k}.csv", f"study3_agreement_{k}.csv", n) for k, n in FILES.items()])
    rows, counts = [], Counter()
    calls = check_receipts(ledger)
    seen = {r["prompt_sha256"] for r in calls if r["stage"] == stage and r["ok"]}
    if seen != expected(stage):
        raise ValueError("Missing or extra prompt hash")
    for file, original, n in names:
        base = {r["prompt_sha256"]: r for r in read_csv(LABELS / original)}
        audit = read_csv(OUT / file)
        if len(base) != n or len(audit) != n:
            raise ValueError("Episode count mismatch")
        for r in audit:
            old = base.pop(r["prompt_sha256"])
            for k in ("run_id", "episode_index", "released", "implementation_sha256", "prompt_file_sha256"):
                if old.get(k) != r.get(k):
                    raise ValueError(f"Evidence mismatch in {k}")
            if r["judge_model"] != ROUTE or r["reasoning_effort"] != "off":
                raise ValueError("Judge mismatch")
            counts[(old["agreement"] or "?") + "/" + (r["agreement"] or "?")] += 1
        rows.extend(audit)
    print(stage, "Tinker/OpenRouter", dict(counts), flush=True)
    if stage == "calibration":
        stats = summarize(rows, "openrouter", attempted=len(seen), quota_failures=0, served_model=ROUTE)
        write_csv(OUT / "calibration_summary.csv", [stats])
        print(stats, flush=True)
        if stats["decision"] != "pass":
            raise ValueError("Calibration failed. Do not label live episodes.")
    print("Receipts", len(calls), "USD", sum(c["cost_usd"] for c in calls), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "run", "report"])
    args = parser.parse_args()
    ledger = SpendLedger(require_bucket=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "audit.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "report":
            compare("calibration", ledger)
            compare("study3", ledger)
            return
        for stage in ("calibration", "study3"):
            expected(stage)
            run_worker(OUT, "http://localhost:8042/v1", "openrouter", 4, served_model=ROUTE,
                       study3=stage == "study3", check_only=True)
        if args.action == "check":
            return
        check_receipts(ledger)
        key = dotenv_values(REPO_ROOT / ".env")["OPENROUTER_API_KEY"]
        with httpx.Client(headers={"Authorization": "Bearer " + key}, timeout=90, trust_env=False) as client:
            proxy = Audit(client, ledger)
            proxy.probe()
            with serving(proxy, 8042) as url:
                for stage in ("calibration", "study3"):
                    proxy.stage = stage
                    proxy.allowed = expected(stage)
                    run_worker(OUT, url, "openrouter", 4, served_model=ROUTE, study3=stage == "study3")
                    if proxy.error:
                        raise RuntimeError(proxy.error)
                    compare(stage, ledger)


if __name__ == "__main__":
    main()
