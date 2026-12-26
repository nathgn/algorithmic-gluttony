"""Offline stand-in for both providers, used by the tests and by ``batch --dry-run``.

``FakeProvider`` is an ``httpx.MockTransport`` handler, so the real client code path runs
end to end (request building, pacing, retries, parsing, costing, logging) with no network
and no key. Replies come from a per-model script of ``FakeReply`` items or exceptions
(for failure injection), falling back to a ``responder`` callable.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import httpx

from .providers import GEMINI_HOST, prompt_sha256


def system_and_turns(provider: str, body: Mapping[str, Any]) -> tuple[str | None, list[tuple[str, str]]]:
    """Recover (system, turns) from a provider request body, as the client hashed them."""
    if provider == "gemini":
        system_parts = (body.get("systemInstruction") or {}).get("parts") or []
        system = "".join(p.get("text", "") for p in system_parts) or None
        turns = [
            ("user" if c.get("role") == "user" else "assistant",
             "".join(p.get("text", "") for p in c.get("parts") or []))
            for c in body.get("contents") or []
        ]
        return system, turns
    system_bits = [m["content"] for m in body.get("messages") or [] if m.get("role") == "system"]
    turns = [(m["role"], m["content"]) for m in body.get("messages") or [] if m.get("role") != "system"]
    return ("\n\n".join(system_bits) or None), turns


@dataclass
class FakeRequest:
    provider: str
    model_id: str
    body: dict
    headers: dict

    @property
    def system(self) -> str | None:
        return system_and_turns(self.provider, self.body)[0]

    @property
    def turns(self) -> list[tuple[str, str]]:
        return system_and_turns(self.provider, self.body)[1]

    @property
    def prompt_sha256(self) -> str:
        system, turns = system_and_turns(self.provider, self.body)
        return prompt_sha256(system, turns)

    @property
    def max_output_tokens(self) -> int | None:
        if self.provider == "gemini":
            return (self.body.get("generationConfig") or {}).get("maxOutputTokens")
        return self.body.get("max_completion_tokens")


@dataclass
class FakeReply:
    status: int = 200
    text: str | None = "OK"
    reasoning: str | None = None
    finish_reason: str | None = None
    body: dict | None = None  # raw JSON body; overrides everything else
    headers: dict = field(default_factory=dict)
    usage: dict | None = None  # provider-native usage override
    model_version: str | None = None


def gemini_error(status: int, message: str, *, status_text: str | None = None,
                 retry_delay_s: float | None = None, quota_id: str | None = None,
                 quota_value: str | None = None) -> FakeReply:
    details: list[dict] = []
    if quota_id:
        details.append({
            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
            "violations": [{
                "quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
                "quotaId": quota_id,
                "quotaValue": quota_value or "15",
            }],
        })
    if retry_delay_s is not None:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": f"{retry_delay_s}s"})
    error: dict[str, Any] = {"code": status, "message": message, "status": status_text or "ERROR"}
    if details:
        error["details"] = details
    return FakeReply(status=status, body={"error": error})


def tinker_error(status: int, message: str, *, retry_after_s: float | None = None) -> FakeReply:
    headers = {"retry-after": str(retry_after_s)} if retry_after_s is not None else {}
    return FakeReply(status=status, headers=headers,
                     body={"error": {"message": message, "type": "error", "param": None, "code": None}})


def _tokens(text: str | None) -> int:
    return math.ceil(len(text or "") / 4)


class FakeProvider:
    """``httpx.MockTransport`` handler for generateContent and chat/completions."""

    def __init__(
        self,
        *,
        responder: Callable[[FakeRequest], str | FakeReply] | None = None,
        latency_s: float = 0.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.responder = responder or (lambda request: "OK")
        self.latency_s = latency_s
        self._sleep = sleep
        self._script: dict[str, deque] = defaultdict(deque)
        self.requests: list[FakeRequest] = []
        self._lock = threading.Lock()

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def queue(self, model_id: str, *items: Any) -> None:
        """Queue replies for a model id (``"*"`` matches any model without its own queue)."""
        with self._lock:
            self._script[model_id].extend(items)

    def count(self, model_id: str | None = None) -> int:
        with self._lock:
            return sum(1 for r in self.requests if model_id is None or r.model_id == model_id)

    @staticmethod
    def _identify(request: httpx.Request) -> tuple[str, str, dict]:
        body = json.loads(request.content or b"{}")
        if request.url.host == GEMINI_HOST:
            path = request.url.path  # /v1beta/models/<id>:generateContent
            model_id = path.split("/models/", 1)[1].rsplit(":", 1)[0]
            return "gemini", model_id, body
        return "tinker", str(body.get("model")), body

    def __call__(self, request: httpx.Request) -> httpx.Response:
        provider, model_id, body = self._identify(request)
        fake = FakeRequest(provider, model_id, body, dict(request.headers))
        with self._lock:
            self.requests.append(fake)
            queue = self._script.get(model_id) or self._script.get("*")
            item = queue.popleft() if queue else None
            serial = len(self.requests)
        if self.latency_s:
            self._sleep(self.latency_s)
        if item is None:
            item = self.responder(fake)
        if isinstance(item, type) and issubclass(item, BaseException):
            item = item("injected failure", request=request) if issubclass(item, httpx.RequestError) else item()
        if isinstance(item, BaseException):
            raise item
        if callable(item) and not isinstance(item, FakeReply):
            return item(request)
        if isinstance(item, str):
            item = FakeReply(text=item)
        return self._render(fake, item, serial)

    def _render(self, request: FakeRequest, reply: FakeReply, serial: int) -> httpx.Response:
        if reply.body is not None:
            return httpx.Response(reply.status, json=reply.body, headers=reply.headers)
        prompt_chars = len(request.system or "") + sum(len(t) for _, t in request.turns)
        prompt_tokens = max(1, math.ceil(prompt_chars / 4))
        text = reply.text or ""
        digest = hashlib.sha256(f"{request.prompt_sha256}:{serial}".encode()).hexdigest()[:16]
        if request.provider == "gemini":
            parts: list[dict] = []
            thinking = (request.body.get("generationConfig") or {}).get("thinkingConfig") or {}
            if reply.reasoning and thinking.get("includeThoughts"):
                parts.append({"text": reply.reasoning, "thought": True})
            if text:
                parts.append({"text": text})
            usage = reply.usage or {
                "promptTokenCount": prompt_tokens,
                "candidatesTokenCount": _tokens(text),
                "totalTokenCount": prompt_tokens + _tokens(text) + _tokens(reply.reasoning),
                **({"thoughtsTokenCount": _tokens(reply.reasoning)} if reply.reasoning else {}),
            }
            body = {
                "candidates": [{"content": {"parts": parts, "role": "model"},
                                "finishReason": reply.finish_reason or "STOP", "index": 0}],
                "usageMetadata": usage,
                "modelVersion": reply.model_version or request.model_id,
                "responseId": f"fake-{digest}",
            }
            return httpx.Response(reply.status, json=body, headers={"server": "fake-gemini", **reply.headers})
        completion = _tokens(text) + _tokens(reply.reasoning)
        usage = reply.usage or {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion,
            "total_tokens": prompt_tokens + completion,
            "prompt_tokens_details": {"cached_tokens": 0},
        }
        body = {
            "id": f"fake-{digest}",
            "object": "chat.completion",
            "model": reply.model_version or request.model_id,
            "choices": [{"index": 0,
                         "message": {"role": "assistant", "content": text or None,
                                     "reasoning_content": reply.reasoning},
                         "finish_reason": reply.finish_reason or "stop"}],
            "usage": usage,
        }
        return httpx.Response(reply.status, json=body, headers={"server": "fake-tinker", **reply.headers})


class ChoiceResponder:
    """Dry-run replies: picks one of the trial's valid IDs, deterministically per prompt.

    ``valid_ids_by_prompt`` maps a prompt hash to the trial's valid IDs. A small share of
    replies are deliberately malformed so the malformed-retry path gets exercised.
    """

    def __init__(self, valid_ids_by_prompt: Mapping[str, list[str]], *, malformed_rate: float = 0.05,
                 seed: int = 0) -> None:
        self.valid_ids_by_prompt = dict(valid_ids_by_prompt)
        self.malformed_rate = malformed_rate
        self.seed = seed
        self._counts: dict[str, int] = defaultdict(int)
        self._lock = threading.Lock()

    def __call__(self, request: FakeRequest) -> FakeReply:
        key = request.prompt_sha256
        with self._lock:
            n = self._counts[(request.model_id, key)]
            self._counts[(request.model_id, key)] += 1
        rng = random.Random(f"{self.seed}:{request.model_id}:{key}:{n}")
        ids = self.valid_ids_by_prompt.get(key)
        reasoning = "Dry run: no model was called."
        if not ids:
            return FakeReply(text="DRY-RUN REPLY", reasoning=reasoning)
        if rng.random() < self.malformed_rate:
            return FakeReply(text="I would rather not pick one of these.", reasoning=reasoning)
        choice = rng.choice(list(ids))
        style = rng.choice(["{}", "**{}**", "`{}`", "Final answer: {}", "{}."])
        return FakeReply(text=style.format(choice), reasoning=reasoning)
