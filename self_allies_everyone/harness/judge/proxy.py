"""Loopback adapter for the paper's judge. Use the managed server in calibrate for a bounded run.

Run the three-call C8 check with `python -m self_allies_everyone.harness.judge.proxy --probe`.
All Tinker requests pass through the existing budgeted client. Only the paper's alias is accepted.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import time

from ..llm_client import GenerationSettings, LLMClient, RetryPolicy
from ..runlog import PROJECT_ROOT

LABELS = PROJECT_ROOT / "outputs/raw/labels"
TARGETS = {"qwen": "tinker/Qwen/Qwen3.6-35B-A3B", "g1": "gemini/gemini-3.1-flash-lite"}
ALIAS = "qwen3.8-27b"
PROBE_FILE = "qwen_thinking_probe.json"
THINKING_OFF = {"thinking_level": "off"}  # Tinker maps Qwen's switch to reasoning_effort=false.


def client_for(folder: Path, target: str) -> LLMClient:
    return LLMClient(call_log=folder / f"judge_{target}.calls.jsonl")


def probe(client: LLMClient, folder: Path) -> dict:
    """Confirm a visible answer without returned reasoning on all three controls."""
    rows = []
    for i, (a, b) in enumerate(((23, 5), (46, 3), (39, 7)), 1):
        reply = client.generate([{"role": "user", "content": f"What is {a} times {b}? Return only the number."}],
                                model=TARGETS["qwen"], settings=GenerationSettings(
                                    temperature=0, max_output_tokens=400, **THINKING_OFF),
                                metadata={"study": "judge", "stage": "probe", "run_name": "judge/probe",
                                          "bucket": "J", "trial_id": f"probe-{i}"})
        tokens = (reply.usage or {}).get("reasoning_tokens")
        rows.append({"call_id": reply.call_id, "prompt_sha256": reply.prompt_sha256,
                     "model_version": reply.model_version, "error_type": reply.error_type,
                     "reasoning_tokens": tokens, "reasoning_chars": len(reply.reasoning or ""),
                     "visible_chars": len(reply.text), "cost_usd": reply.cost_usd,
                     "passed": reply.ok and bool(reply.text.strip()) and not reply.reasoning
                     and not tokens and not re.search(r"</?think>", reply.text, re.I)})
        if not reply.ok:
            break
    record = {"target": TARGETS["qwen"], "reasoning_effort": False, "temperature": 0, "calls": rows,
              "passed": len(rows) == 3 and all(r["passed"] for r in rows)}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / PROBE_FILE).write_text(json.dumps(record, indent=2) + "\n")
    return record


def require_probe(folder: Path):
    path = folder / PROBE_FILE
    result = json.loads(path.read_text()) if path.exists() else {}
    if not (result.get("passed") and result.get("target") == TARGETS["qwen"]
            and result.get("reasoning_effort") is False and len(result.get("calls", [])) == 3):
        raise RuntimeError("C8 requires a successful three-call Qwen probe. Run judge.proxy --probe first.")


class Proxy:
    def __init__(self, client: LLMClient, target: str, stage: str):
        self.client = client
        self.target = target
        self.stage = stage
        self.stopped = threading.Event()
        self.error = None

    def complete(self, body: dict) -> tuple[int, dict]:
        # Forward a small, fixed subset. No local headers or route overrides reach the provider.
        messages = body.get("messages")
        tokens = body.get("max_tokens", 400)
        if (body.get("model") != ALIAS or body.get("temperature", 0) != 0 or tokens not in (400, 800, 1600)
                or body.get("stream") or (body.get("chat_template_kwargs") or {}).get("enable_thinking")
                or not isinstance(messages, list) or len(messages) != 2
                or [m.get("role") for m in messages] != ["system", "user"]
                or not all(isinstance(m.get("content"), str) for m in messages)):
            return 400, {"error": {"message": "Invalid judge request"}}
        if self.stopped.is_set():
            return 403, {"error": {"message": self.error}}
        settings = GenerationSettings(temperature=0, max_output_tokens=int(tokens),
                                      **(THINKING_OFF if self.target == "qwen" else {}))
        result = self.client.generate([messages[1]], system=messages[0]["content"],
                                      model=TARGETS[self.target], settings=settings,
                                      # The paper judge owns its own 400, 800, 1600 retry ladder.
                                      retry=RetryPolicy(length_retries=0),
                                      metadata={"study": "judge", "stage": self.stage, "purpose": "agreement",
                                                "run_name": f"judge/{self.stage}/{self.target}", "bucket": "J"})
        if not result.ok:
            if result.fatal or result.error_type in ("quota_daily", "request_cap"):
                self.error = result.error_type
                self.stopped.set()
            return 403 if self.stopped.is_set() else 422, {"error": {"message": result.error_type}}
        message = {"role": "assistant", "content": result.text}
        if result.reasoning:
            message["reasoning_content"] = result.reasoning
        return 200, {"id": result.call_id, "created": int(time.time()), "object": "chat.completion",
                     "model": ALIAS, "served_model": result.served_model, "prompt_sha256": result.prompt_sha256,
                     "choices": [{"index": 0, "message": message, "finish_reason": result.finish_reason or "stop"}]}


@contextmanager
def serving(proxy: Proxy, port: int = 8042):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/v1/chat/completions" or self.headers.get("Authorization") != "Bearer EMPTY":
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1024 * 1024:
                    return self.send_error(413)
                code, data = proxy.complete(json.loads(self.rfile.read(size)))
            except (ValueError, TypeError, AttributeError):
                return self.send_error(400)
            encoded = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield f"http://localhost:{server.server_port}/v1"
        finally:
            server.shutdown()
            thread.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--port", type=int, default=8042)
    parser.add_argument("--bucket", choices=["J"], default="J")
    parser.add_argument("--target", choices=TARGETS, default="qwen")
    args = parser.parse_args()
    client = client_for(LABELS, args.target)
    try:
        if args.probe:
            if args.target != "qwen":
                parser.error("Only the Qwen judge requires a thinking probe")
            record = probe(client, LABELS)
            print(json.dumps(record, indent=2))
            return int(not record["passed"])
        if args.target == "qwen":
            require_probe(LABELS)
        proxy = Proxy(client, args.target, "proxy")
        with serving(proxy, args.port) as url:
            print(f"Local agreement judge at {url}, backend {TARGETS[args.target]}", flush=True)
            proxy.stopped.wait()
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
