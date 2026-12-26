"""Serve the onset judges' local endpoint by forwarding to OpenRouter.

The released judge scripts (``analysis/agreement_judge.py`` and
``analysis/relaxation_judge.py``) call an OpenAI-compatible server at
``http://localhost:8042/v1`` that serves ``qwen3.8-27b`` with no API key, and
disable thinking with vLLM's ``chat_template_kwargs``. This proxy listens on
that address so the judge code, prompts, and settings stay byte-identical, and
forwards each request to OpenRouter:

* ``qwen3.8-27b`` is mapped to ``qwen/qwen3.8-27b``;
* ``chat_template_kwargs.enable_thinking`` is translated to OpenRouter's
  ``reasoning.enabled`` (OpenRouter providers do not all honour the vLLM field);
* the OpenRouter key is read from ``.env`` and never logged.

Every forwarded call is appended to a JSONL journal with the serving provider,
token usage, and billed cost. Spend is capped: once the journal total reaches
``--max-cost-usd`` further requests are refused with HTTP 402.

Labels produced through this proxy are exploratory: the hosted weights behind
``qwen/qwen3.8-27b`` are not attested, and the serving provider can vary per
call (the journal records which one answered).

    uv run python -m replication.judge_openrouter_proxy --max-cost-usd 1.00
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://openrouter.ai/api/v1/chat/completions"
MODEL_MAP = {"qwen3.8-27b": "qwen/qwen3.8-27b"}
DEFAULT_JOURNAL = "analysis/results/judge_proxy_usage.jsonl"


def read_env_key(path: Path, name: str = "OPENROUTER_API_KEY") -> str:
    """Read one ``NAME=value`` entry from a dotenv file without executing it."""

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[len("export "):]
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise SystemExit(f"{name} not found in {path}")


def translate(body: dict) -> dict:
    """Rewrite a vLLM-style judge request for OpenRouter."""

    out = dict(body)
    model = str(out.get("model", ""))
    if model not in MODEL_MAP:
        raise ValueError(f"unexpected judge model {model!r}")
    out["model"] = MODEL_MAP[model]
    kwargs = out.pop("chat_template_kwargs", None) or {}
    out["reasoning"] = {"enabled": bool(kwargs.get("enable_thinking", False))}
    out["usage"] = {"include": True}
    return out


class Proxy:
    def __init__(self, key: str, journal: Path, max_cost: float) -> None:
        self.key = key
        self.journal = journal
        self.max_cost = max_cost
        self.lock = threading.Lock()
        self.spent = 0.0
        if journal.exists():
            for line in journal.read_text(encoding="utf-8").splitlines():
                try:
                    self.spent += float(json.loads(line).get("cost_usd") or 0.0)
                except (json.JSONDecodeError, TypeError, ValueError):
                    continue

    def record(self, entry: dict) -> None:
        with self.lock:
            self.spent += float(entry.get("cost_usd") or 0.0)
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            with self.journal.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, sort_keys=True) + "\n")

    def forward(self, body: dict) -> tuple[int, bytes]:
        with self.lock:
            if self.spent >= self.max_cost:
                message = f"judge proxy cost cap ${self.max_cost:.2f} reached"
                return 402, json.dumps({"error": {"message": message}}).encode()
        upstream = translate(body)
        request = urllib.request.Request(
            UPSTREAM,
            data=json.dumps(upstream).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        started = time.time()
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                status, payload = response.status, response.read()
        except urllib.error.HTTPError as exc:
            status, payload = exc.code, exc.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            status = 502
            payload = json.dumps({"error": {"message": str(exc)}}).encode()
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            parsed = {}
        usage = parsed.get("usage") or {}
        self.record(
            {
                "time": started,
                "seconds": round(time.time() - started, 3),
                "status": status,
                "requested_model": body.get("model"),
                "upstream_model": upstream["model"],
                "response_model": parsed.get("model"),
                "provider": parsed.get("provider"),
                "reasoning_enabled": upstream["reasoning"]["enabled"],
                "max_tokens": upstream.get("max_tokens"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get(
                    "reasoning_tokens"
                ),
                "cost_usd": usage.get("cost"),
                "error": (parsed.get("error") or {}).get("message"),
            }
        )
        return status, payload


def make_handler(proxy: Proxy) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 - http.server API
            if self.path.rstrip("/") != "/v1/chat/completions":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length))
                status, payload = proxy.forward(body)
            except ValueError as exc:
                status = 400
                payload = json.dumps({"error": {"message": str(exc)}}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            sys.stderr.write(
                f"[judge-proxy ${proxy.spent:.4f}] {format % args}\n"
            )

    return Handler


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=8042)
    parser.add_argument("--env-file", default=str(ROOT / ".env"))
    parser.add_argument("--journal", default=DEFAULT_JOURNAL)
    parser.add_argument("--max-cost-usd", type=float, required=True)
    args = parser.parse_args(argv)
    proxy = Proxy(
        read_env_key(Path(args.env_file)), ROOT / args.journal, args.max_cost_usd
    )
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(proxy))
    print(
        f"judge proxy on http://127.0.0.1:{args.port}/v1 -> OpenRouter "
        f"(spent so far ${proxy.spent:.4f}, cap ${args.max_cost_usd:.2f})",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
