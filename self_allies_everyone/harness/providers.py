"""Provider routes, request bodies, response parsing, error classification and prices.

Authorized routes (including D48):

* ``gemini/<id>`` -- the free-tier Google API, ``generativelanguage.googleapis.com``
  (v1beta ``generateContent``). Bare ``gemini-*`` / ``gemma-*`` ids route here too.
* ``tinker/<id>`` -- Tinker's OpenAI-compatible chat endpoint. Its models reason first:
  ``reasoning_content`` is kept for the log and the answer is read from ``content``.

* Explicitly pinned OpenRouter Gemini routes only, charged to H.

Any other prefix (openai/, bedrock/, deepseek/, ...) is refused, as is a
Tinker base URL that does not point at thinkingmachines.dev, so a configuration slip
cannot reach a paid route the team has not authorized.

Neither original provider accepts more than one candidate per request (checked 2026-12-23:
Gemini "Multiple candidates is not enabled for this model"; Tinker "n must be 1"), so
every sample is its own request.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import urlsplit

GEMINI_HOST = "generativelanguage.googleapis.com"
GEMINI_API_VERSION = "v1beta"
TINKER_DEFAULT_BASE = "https://tinker.thinkingmachines.dev/services/tinker-prod/oai/api/v1"
TINKER_ALLOWED_HOST_SUFFIX = "thinkingmachines.dev"

KEY_ENV = {"openrouter": "OPENROUTER_API_KEY", "gemini": "GEMINI_API_KEY", "tinker": "TINKER_API_KEY"}
# Default output limits (D20 and CR-C02 in coord/decisions.md): Gemini 8,192; both Inkling variants 8,192;
# Qwen3.6 4,096. Reasoning tokens count against the limit on both providers.
DEFAULT_MAX_OUTPUT_TOKENS = {"openrouter": 8192, "gemini": 8192, "tinker": 8192}
DEFAULT_MAX_OUTPUT_TOKENS_BY_MODEL = {"tinker/Qwen/Qwen3.6-35B-A3B": 4096}


def default_max_output_tokens(provider: str, model_id: str | None = None) -> int:
    if model_id is not None:
        specific = DEFAULT_MAX_OUTPUT_TOKENS_BY_MODEL.get(f"{provider}/{model_id}")
        if specific is not None:
            return specific
    return DEFAULT_MAX_OUTPUT_TOKENS[provider]

# Response headers worth keeping: serving host / tier / timing / rate-limit hints.
_HEADER_WHITELIST = (
    "server",
    "server-timing",
    "x-gemini-service-tier",
    "cf-ray",
    "x-envoy-upstream-service-time",
    "retry-after",
    "x-request-id",
)


# --------------------------------------------------------------------------- routes


@dataclass(frozen=True)
class Route:
    provider: str  # "gemini" | "tinker"
    model_id: str  # the id the provider's API expects

    @property
    def name(self) -> str:
        return f"{self.provider}/{self.model_id}"


_REFUSED_PREFIXES = ("openrouter/", "openai/", "bedrock/", "deepseek/", "anthropic/", "azure/")


def resolve_route(model: str) -> Route:
    """``gemini/<id>``, ``models/<id>``, bare ``gemini-*``/``gemma-*`` or ``tinker/<id>``."""
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty string")
    name = model.strip()
    lowered = name.lower()
    if name.startswith("openrouter/") and name.removeprefix("openrouter/") in OPENROUTER_RATES:
        return Route("openrouter", name.removeprefix("openrouter/"))
    if lowered.startswith(_REFUSED_PREFIXES):
        raise ValueError(
            f"Route {name!r} is not allowed: only gemini/<id> (free tier) and approved paid routes "
            "(costed, capped) are authorized for this project"
        )
    for prefix, provider in (("gemini/", "gemini"), ("models/", "gemini"), ("tinker/", "tinker")):
        if lowered.startswith(prefix):
            model_id = name[len(prefix) :].strip()
            if not model_id:
                raise ValueError(f"Route {name!r} names no model")
            return Route(provider, model_id)
    if lowered.startswith(("gemini-", "gemma-")):
        return Route("gemini", name)
    raise ValueError(f"Cannot route model {name!r}: use gemini/<id> or tinker/<id>")


# --------------------------------------------------------------------------- prices


@dataclass(frozen=True)
class Rates:
    """USD per million tokens. The cached rate is always explicit: there is no default to the input rate."""

    input_per_m: float
    cached_input_per_m: float
    output_per_m: float
    source: str = ""

    def __post_init__(self) -> None:
        for name in ("input_per_m", "cached_input_per_m", "output_per_m"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"{name} must be a non-negative number")

    @property
    def is_free(self) -> bool:
        return self.input_per_m == 0 and self.cached_input_per_m == 0 and self.output_per_m == 0

    def cost(self, usage: "Usage") -> float:
        """Expected cost: cached input tokens at the cached rate (the provider's posted pricing)."""
        prompt = usage.prompt_tokens or 0
        cached = min(usage.cached_prompt_tokens or 0, prompt)
        output = usage.output_tokens or 0
        return (
            (prompt - cached) * self.input_per_m
            + cached * self.cached_input_per_m
            + output * self.output_per_m
        ) / 1_000_000

    def worst_case_cost(self, usage: "Usage") -> float:
        """Every input token at the full input rate, in case cached tokens are not discounted."""
        return ((usage.prompt_tokens or 0) * self.input_per_m + (usage.output_tokens or 0) * self.output_per_m) / 1_000_000

    def projected(self, prompt_chars: int, max_output_tokens: int) -> float:
        """Pre-call reservation: prompt at the uncached rate plus the full output limit."""
        if self.is_free:
            return 0.0
        prompt_tokens = math.ceil(prompt_chars / 3) + 64  # ~4 chars/token in English; be generous
        return (prompt_tokens * self.input_per_m + max_output_tokens * self.output_per_m) / 1_000_000

    def to_dict(self) -> dict:
        return asdict(self)


GEMINI_FREE_RATES = Rates(0.0, 0.0, 0.0, "free-tier GEMINI_API_KEY; no billing on this project")
_TINKER_SOURCE = "https://thinkingmachines.ai/tinker/pricing (as of October 19, 2026)"
TINKER_RATES: dict[str, Rates] = {
    "thinkingmachines/Inkling-2-Mini:peft:65536:free": Rates(0.0, 0.0, 0.0, "free variant; " + _TINKER_SOURCE),
    "thinkingmachines/Inkling-2-Mini": Rates(0.15, 0.015, 0.50, _TINKER_SOURCE),
    "Qwen/Qwen3.6-35B-A3B": Rates(0.45, 0.09, 1.335, _TINKER_SOURCE),
}


OPENROUTER_RATES = {
    "google/gemini-3.1-flash-lite@google-ai-studio/flex": Rates(0.125, 0.0125, 0.75, "OpenRouter AI Studio Flex D49"),
    "google/gemini-3-flash-preview@google-ai-studio/flex": Rates(0.25, 0.025, 1.5, "OpenRouter AI Studio Flex D48"),
}


def rates_for(route: Route, overrides: Mapping[str, Rates] | None = None) -> Rates | None:
    """Price for a route, or None when it is unknown (unknown paid routes are refused)."""
    if route.provider == "openrouter":
        return OPENROUTER_RATES.get(route.model_id)
    if overrides and route.name in overrides:
        return overrides[route.name]
    if route.provider == "gemini":
        return GEMINI_FREE_RATES
    return TINKER_RATES.get(route.model_id)


# --------------------------------------------------------------------------- messages


def normalize_messages(
    messages: Sequence[Mapping[str, Any]] | str, system: str | None = None
) -> tuple[str | None, list[tuple[str, str]]]:
    """Return ``(system_text, [(role, text), ...])`` with roles ``user``/``assistant``.

    Accepts OpenAI-style ``{"role", "content"}`` (string or text parts) and Gemini-style
    ``{"role": "model", "parts": [...]}``. Leading ``system``/``developer`` messages are
    joined after the ``system`` argument; a system message after the conversation has
    started is rejected rather than silently moved.
    """
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    if not isinstance(messages, Sequence) or not messages:
        raise ValueError("messages must be a non-empty list")
    system_parts = [system] if system else []
    turns: list[tuple[str, str]] = []
    for index, message in enumerate(messages):
        if not isinstance(message, Mapping):
            raise ValueError(f"message {index} is not an object")
        role = str(message.get("role", "")).strip().lower()
        content = message.get("content")
        if content is None and "parts" in message:
            content = message["parts"]
        if isinstance(content, list):
            texts = []
            for part in content:
                if isinstance(part, str):
                    texts.append(part)
                elif isinstance(part, Mapping) and isinstance(part.get("text"), str):
                    texts.append(part["text"])
                else:
                    raise ValueError(f"message {index}: only text parts are supported")
            content = "".join(texts)
        if not isinstance(content, str):
            raise ValueError(f"message {index}: content must be text")
        if role in ("system", "developer"):
            if turns:
                raise ValueError(f"message {index}: system message after the conversation started")
            system_parts.append(content)
            continue
        if role in ("user", "human"):
            turns.append(("user", content))
        elif role in ("assistant", "model", "ai"):
            turns.append(("assistant", content))
        else:
            raise ValueError(f"message {index}: unsupported role {role!r}")
    if not turns:
        raise ValueError("messages contain no user or assistant turn")
    system_text = "\n\n".join(part for part in system_parts if part) or None
    return system_text, turns


def tool_chat(messages: Any, system: str | None, tools: Any, tool_choice: Any) -> tuple[None, list[tuple[str, str]]]:
    """A tool-calling chat as hashable turns. The chat itself is sent unchanged on the OpenAI-style routes."""
    if system or not isinstance(messages, list) or not messages or not tool_choice:
        raise ValueError("a tool chat needs its own system message, a message list and a tool_choice")
    if any(not isinstance(m, Mapping) or m.get("role") not in ("system", "user", "assistant", "tool") for m in messages):
        raise ValueError("a tool chat may only hold system, user, assistant and tool messages")
    if messages[-1]["role"] != "user":
        raise ValueError("a tool chat must end with a user message")
    dump = lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return None, [("chat", dump(messages)), ("tools", dump([tools, tool_choice]))]


def prompt_sha256(system: str | None, turns: Sequence[tuple[str, str]]) -> str:
    """Provider-independent hash of what the model is shown (system + turns)."""
    payload = json.dumps(
        {"system": system, "messages": [[role, text] for role, text in turns]},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def json_sha256(obj: Any) -> str:
    payload = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _with_system_prepended(system: str, turns: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    turns = list(turns)
    if turns and turns[0][0] == "user":
        turns[0] = ("user", f"{system}\n\n{turns[0][1]}")
    else:
        turns.insert(0, ("user", system))
    return turns


# --------------------------------------------------------------------------- results


@dataclass
class Usage:
    prompt_tokens: int | None = None
    cached_prompt_tokens: int = 0
    output_tokens: int | None = None  # billed output, reasoning included
    visible_output_tokens: int | None = None  # answer only, when the provider splits it out
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    raw: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ParsedResponse:
    text: str
    reasoning: str | None
    finish_reason: str | None
    usage: Usage
    model_version: str | None
    response_id: str | None
    block_reason: str | None = None
    system_fingerprint: str | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class ErrorInfo:
    type: str
    message: str
    retryable: bool = False
    switch_model: bool = False  # try the next model of the chain (missing model, daily quota)
    fatal: bool = False  # stop the whole batch (auth, billing, missing key, spend cap)
    server_delay_s: float | None = None
    status: int | None = None
    details: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def capture_headers(headers: Mapping[str, str]) -> dict[str, str]:
    kept = {}
    for key, value in headers.items():
        lowered = key.lower()
        if lowered in _HEADER_WHITELIST or lowered.startswith("x-ratelimit"):
            kept[lowered] = value
    return kept


def _parse_duration(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.fullmatch(r"\s*([0-9]*\.?[0-9]+)\s*s?\s*", value)
        if match:
            return float(match.group(1))
    return None


def _status_error(status: int, message: str, details: dict | None = None,
                  server_delay: float | None = None) -> ErrorInfo:
    """Classification shared by both providers for codes without special handling."""
    if status == 429:
        return ErrorInfo("rate_limited", message, retryable=True, server_delay_s=server_delay,
                         status=status, details=details)
    if status == 503:
        return ErrorInfo("unavailable", message, retryable=True, server_delay_s=server_delay,
                         status=status, details=details)
    if status in (500, 502, 504) or status >= 500:
        return ErrorInfo("server_error", message, retryable=True, server_delay_s=server_delay,
                         status=status, details=details)
    if status == 408:
        return ErrorInfo("timeout", message, retryable=True, status=status, details=details)
    if status in (401, 403):
        return ErrorInfo("auth", message, fatal=True, status=status, details=details)
    if status == 402:
        return ErrorInfo("billing", message, fatal=True, status=status, details=details)
    if status == 404:
        return ErrorInfo("model_not_found", message, switch_model=True, status=status, details=details)
    if status in (400, 422):
        return ErrorInfo("bad_request", message, status=status, details=details)
    return ErrorInfo(f"http_{status}", message, status=status, details=details)


# --------------------------------------------------------------------------- backends


class Backend:
    provider: str = ""

    def api_host(self) -> str:
        raise NotImplementedError

    def endpoint(self, route: Route) -> str:
        raise NotImplementedError

    def headers(self, api_key: str) -> dict[str, str]:
        raise NotImplementedError

    def build_body(self, route: Route, system: str | None, turns: Sequence[tuple[str, str]],
                   settings: Any, *, system_mode: str) -> dict:
        raise NotImplementedError

    def parse_success(self, data: Mapping[str, Any]) -> ParsedResponse | ErrorInfo:
        raise NotImplementedError

    def classify_error(self, status: int, data: Any, text: str,
                       headers: Mapping[str, str]) -> ErrorInfo:
        raise NotImplementedError


class GeminiBackend(Backend):
    provider = "gemini"

    def api_host(self) -> str:
        return GEMINI_HOST

    def endpoint(self, route: Route) -> str:
        return f"https://{GEMINI_HOST}/{GEMINI_API_VERSION}/models/{route.model_id}:generateContent"

    def headers(self, api_key: str) -> dict[str, str]:
        # The key travels in a header, never in the URL, so it cannot leak into
        # exception messages or logged URLs.
        return {"x-goog-api-key": api_key, "content-type": "application/json"}

    def build_body(self, route, system, turns, settings, *, system_mode):
        turns = list(turns)
        if system and system_mode == "prepend":
            turns = _with_system_prepended(system, turns)
        body: dict[str, Any] = {
            "contents": [
                {"role": "user" if role == "user" else "model", "parts": [{"text": text}]}
                for role, text in turns
            ]
        }
        if system and system_mode == "native":
            body["systemInstruction"] = {"parts": [{"text": system}]}
        generation: dict[str, Any] = {"temperature": settings.temperature}
        if settings.max_output_tokens:
            generation["maxOutputTokens"] = int(settings.max_output_tokens)
        thinking: dict[str, Any] = {}
        if settings.thinking_level:
            thinking["thinkingLevel"] = settings.thinking_level
        if settings.thinking_budget is not None:
            thinking["thinkingBudget"] = int(settings.thinking_budget)
        if settings.include_thoughts:
            thinking["includeThoughts"] = True
        if thinking:
            generation["thinkingConfig"] = thinking
        if settings.seed is not None:
            generation["seed"] = int(settings.seed)
        generation.update(settings.extra or {})
        body["generationConfig"] = generation
        return body

    def parse_success(self, data):
        candidates = data.get("candidates") or []
        block_reason = (data.get("promptFeedback") or {}).get("blockReason")
        metadata = data.get("usageMetadata") or {}
        visible = metadata.get("candidatesTokenCount")
        thoughts = metadata.get("thoughtsTokenCount")
        output = None if visible is None and thoughts is None else (visible or 0) + (thoughts or 0)
        usage = Usage(
            prompt_tokens=metadata.get("promptTokenCount"),
            cached_prompt_tokens=metadata.get("cachedContentTokenCount") or 0,
            output_tokens=output,
            visible_output_tokens=visible,
            reasoning_tokens=thoughts,
            total_tokens=metadata.get("totalTokenCount"),
            raw=dict(metadata) or None,
        )
        if not candidates:
            if block_reason:
                return ErrorInfo("blocked", f"prompt blocked: {block_reason}", status=200,
                                 details={"usage": usage.to_dict()})
            return ErrorInfo("empty_response", "200 response without candidates", retryable=True,
                             status=200)
        candidate = candidates[0]
        all_texts = [
            "".join(p.get("text", "") for p in ((c.get("content") or {}).get("parts") or [])
                    if isinstance(p, Mapping) and not p.get("thought"))
            for c in candidates
        ]
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, Mapping) and not p.get("thought"))
        thought_text = "".join(p.get("text", "") for p in parts if isinstance(p, Mapping) and p.get("thought"))
        return ParsedResponse(
            text=text,
            reasoning=thought_text or None,
            finish_reason=candidate.get("finishReason"),
            usage=usage,
            model_version=data.get("modelVersion"),
            response_id=data.get("responseId"),
            block_reason=block_reason,
            extra={
                "thought_signature_present": any(
                    isinstance(p, Mapping) and "thoughtSignature" in p for p in parts
                ),
                "service_tier": metadata.get("serviceTier"),
                "safety_ratings": candidate.get("safetyRatings"),
                **({"candidate_texts": all_texts} if len(all_texts) > 1 else {}),
            },
        )

    def classify_error(self, status, data, text, headers):
        error = (data or {}).get("error") if isinstance(data, Mapping) else None
        error = error if isinstance(error, Mapping) else {}
        message = str(error.get("message") or text[:500] or f"HTTP {status}")
        retry_delay = None
        violations: list = []
        for detail in error.get("details") or []:
            if not isinstance(detail, Mapping):
                continue
            kind = str(detail.get("@type", ""))
            if kind.endswith("RetryInfo"):
                retry_delay = _parse_duration(detail.get("retryDelay"))
            elif kind.endswith("QuotaFailure"):
                violations.extend(detail.get("violations") or [])
        details = {"status": error.get("status")}
        if violations:
            details["quota_violations"] = violations
        if retry_delay is not None:
            details["retry_delay_s"] = retry_delay
        if status == 429:
            per_day = any(
                "perday" in (str(v.get("quotaId", "")) + str(v.get("quotaMetric", ""))).lower()
                for v in violations
                if isinstance(v, Mapping)
            )
            if per_day:
                return ErrorInfo("quota_daily", message, switch_model=True, status=status,
                                 server_delay_s=retry_delay, details=details)
        lowered = message.lower()
        if status == 400 and (
            "developer instruction" in lowered
            or ("system instruction" in lowered and ("not" in lowered or "unsupported" in lowered))
        ):
            return ErrorInfo("system_instruction_unsupported", message, status=status, details=details)
        return _status_error(status, message, details, retry_delay)


class TinkerBackend(Backend):
    provider = "tinker"

    def __init__(self, base_url: str | None = None) -> None:
        base = (base_url or os.environ.get("TINKER_BASE_URL") or os.environ.get("TINKER_API_BASE") or "").strip()
        base = (base or TINKER_DEFAULT_BASE).rstrip("/")
        parts = urlsplit(base)
        host = parts.hostname or ""
        if parts.scheme != "https" or not (
            host == TINKER_ALLOWED_HOST_SUFFIX or host.endswith("." + TINKER_ALLOWED_HOST_SUFFIX)
        ):
            raise ValueError(f"Refusing Tinker base URL on host {host!r}: expected *.{TINKER_ALLOWED_HOST_SUFFIX}")
        self.base_url = base
        self._host = host

    def api_host(self) -> str:
        return self._host

    def endpoint(self, route: Route) -> str:
        return f"{self.base_url}/chat/completions"

    def headers(self, api_key: str) -> dict[str, str]:
        return {"authorization": f"Bearer {api_key}", "content-type": "application/json"}

    @staticmethod
    def _reasoning_value(model_id: str, level: str) -> Any:
        # Tinker's Qwen models only switch thinking on or off (an effort string is a 400),
        # matching experiments/llm.py.
        if "qwen" in model_id.lower():
            return level.strip().lower() not in ("none", "off", "false", "0")
        return level

    def build_body(self, route, system, turns, settings, *, system_mode):
        turns = list(turns)
        if system and system_mode == "prepend":
            turns = _with_system_prepended(system, turns)
        messages = []
        if system and system_mode == "native":
            messages.append({"role": "system", "content": system})
        messages.extend({"role": role, "content": text} for role, text in turns)
        body: dict[str, Any] = {
            "model": route.model_id,
            "messages": messages,
            "temperature": settings.temperature,
            # Tinker ignores unknown fields such as max_tokens; an ignored ceiling would
            # let generation run to the end of the context.
            "max_completion_tokens": int(settings.max_output_tokens or default_max_output_tokens("tinker", route.model_id)),
        }
        if settings.thinking_level:
            body["reasoning_effort"] = self._reasoning_value(route.model_id, settings.thinking_level)
        if settings.seed is not None:
            body["seed"] = int(settings.seed)
        body.update(settings.extra or {})
        return body

    def parse_success(self, data):
        choices = data.get("choices") or []
        raw_usage = data.get("usage") or {}
        prompt_details = raw_usage.get("prompt_tokens_details") or {}
        completion_details = raw_usage.get("completion_tokens_details") or {}
        usage = Usage(
            prompt_tokens=raw_usage.get("prompt_tokens"),
            cached_prompt_tokens=prompt_details.get("cached_tokens") or 0,
            output_tokens=raw_usage.get("completion_tokens"),
            visible_output_tokens=None,
            reasoning_tokens=completion_details.get("reasoning_tokens"),
            total_tokens=raw_usage.get("total_tokens"),
            raw=dict(raw_usage) or None,
        )
        if not choices:
            return ErrorInfo("empty_response", "200 response without choices", retryable=True, status=200,
                             details={"usage": usage.to_dict()})
        ordered = sorted(choices, key=lambda c: c.get("index", 0))
        choice = ordered[0]
        message = choice.get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, Mapping))
        reasoning = message.get("reasoning_content") or message.get("reasoning")
        return ParsedResponse(
            text=content or "",
            reasoning=reasoning or None,
            finish_reason=choice.get("finish_reason"),
            usage=usage,
            model_version=data.get("model"),
            response_id=data.get("id"),
            system_fingerprint=data.get("system_fingerprint"),
            extra={
                **({"tool_calls": message.get("tool_calls")} if message.get("tool_calls") else {}),
                **({"candidate_texts": [(c.get("message") or {}).get("content") or "" for c in ordered]}
                   if len(ordered) > 1 else {}),
            },
        )

    def classify_error(self, status, data, text, headers):
        message = ""
        details: dict[str, Any] = {}
        if isinstance(data, Mapping):
            error = data.get("error")
            if isinstance(error, Mapping):
                message = str(error.get("message") or "")
                details = {k: error.get(k) for k in ("type", "code", "param") if error.get(k) is not None}
            elif isinstance(error, str):
                message = error
            elif data.get("detail") is not None:
                message = str(data.get("detail"))
        message = message or text[:500] or f"HTTP {status}"
        retry_after = _parse_duration((headers or {}).get("retry-after"))
        if retry_after is not None:
            details["retry_after_s"] = retry_after
        return _status_error(status, message, details or None, retry_after)


class OpenRouterBackend(TinkerBackend):
    """Use the common chat format, with a fixed endpoint and no alternative servers."""

    provider = "openrouter"

    def __init__(self):
        self._host = "openrouter.ai"
        self.base_url = "https://openrouter.ai/api/v1"

    def build_body(self, route, system, turns, settings, *, system_mode):
        model, server = route.model_id.split("@")
        rates = OPENROUTER_RATES[route.model_id]
        messages = super().build_body(route, system, turns, settings, system_mode=system_mode)["messages"]
        return {
            "model": model, "messages": messages, "temperature": settings.temperature,
            "max_tokens": settings.max_output_tokens,
            "reasoning": {"effort": "high", "exclude": True}, "usage": {"include": True},
            "provider": {"only": [server], "allow_fallbacks": False, "require_parameters": True,
                         "max_price": {"prompt": rates.input_per_m, "completion": rates.output_per_m}},
        }

    def parse_success(self, data):
        parsed = super().parse_success(data)
        if isinstance(parsed, ParsedResponse):
            parsed.reasoning = None
            parsed.extra["serving_provider"] = data.get("provider")
        return parsed


def make_backends(tinker_base_url: str | None = None) -> dict[str, Backend]:
    return {"openrouter": OpenRouterBackend(), "gemini": GeminiBackend(), "tinker": TinkerBackend(tinker_base_url)}
