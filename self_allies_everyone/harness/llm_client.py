"""One client for the two authorized providers: free-tier Gemini and costed Tinker.

``LLMClient.generate()`` sends one prompt and always returns a ``CallResult`` -- it never
raises for a service problem. Per call it:

* routes by prefix (``gemini/<id>``, ``tinker/<id>``; see ``providers.py``);
* paces requests per model (RPM), caps requests in flight, and backs off exponentially
  with jitter on 429/5xx/timeouts (honouring the server's RetryInfo / Retry-After);
* walks a fallback chain: after ``fallback_after`` consecutive retryable failures (or at
  once for a missing model / exhausted daily quota) it trips that model's circuit and
  moves to the next model, recording which model actually served. A daily-quota 429 trips
  the circuit until the quota resets (midnight Pacific) instead of burning retries;
* retries once with a larger output limit when a reply stops at the limit with no answer
  (``finish_reason`` length / MAX_TOKENS and empty content), since the models reason first;
* costs every Tinker request twice from its usage and the price table -- ``expected``
  (cached input at the cached rate) and ``worst case`` (all input at the full rate) --
  after reserving its projected cost in the persistent spend ledger, which refuses a paid
  request that would pass the 25 USD expected cap, the 40 USD worst-case cap or its
  bucket's 120% stop (``ledger.py``). Gemini is free and is not entered in the ledger;
  its token usage is in the call log;
* appends every 429 with its quota details to the quota event log (``quota.py``);
* logs requested route, served route and model version, sampling and thinking settings,
  prompt hash, raw text, reasoning, token usage (reasoning included), costs, latency,
  retries with per-attempt detail, error, timestamps and serving host. API keys travel only
  in headers and are scrubbed from anything logged.
"""

from __future__ import annotations

import json
import math
import os
import random
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import httpx

from . import HARNESS_VERSION
from . import quota as _quota
from .ledger import (
    DEFAULT_CAP_USD, DEFAULT_LEDGER_PATH, LITE_FLEX, SpendCapExceeded, SpendLedger, followup_registered, lite_registered,
    sensitivity_registered,
)
from .providers import (
    default_max_output_tokens,
    KEY_ENV,
    Backend,
    ErrorInfo,
    ParsedResponse,
    Rates,
    Route,
    Usage,
    capture_headers,
    json_sha256,
    make_backends,
    normalize_messages,
    tool_chat,
    prompt_sha256,
    rates_for,
    resolve_route,
)
from .ratelimit import Clock, ModelGate, ModelLimits, default_limits_for
from .runlog import JsonlWriter, utc_now

REPO_ROOT = Path(__file__).resolve().parents[2]

FATAL_ERROR_TYPES = frozenset(
    {"auth", "billing", "missing_api_key", "spend_cap", "unpriced_model", "no_ledger", "route_refused"}
)
_LENGTH_FINISH = frozenset({"length", "max_tokens", "MAX_TOKENS"})
_DEFAULT = object()
# Metadata keys copied into each ledger entry (with bucket, variant, rate card, attempt, status).
_LEDGER_TAG_KEYS = ("study", "stage", "trial_id", "sample_index", "unit_id", "trajectory_id", "history_id",
                    "template_id", "malformed_retry", "purpose")


@dataclass(frozen=True)
class GenerationSettings:
    temperature: float = 1.0
    max_output_tokens: int | None = None  # None: model default (Gemini 8192, Inkling 8192, Qwen3.6 4096)
    thinking_level: str | None = None  # gemini thinkingLevel / tinker reasoning_effort; None = model default
    thinking_budget: int | None = None  # gemini thinkingBudget (2.5-style models)
    include_thoughts: bool = False  # gemini: return thought summaries (logged, never parsed)
    seed: int | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)

    def resolved(self, provider: str, model_id: str | None = None) -> "GenerationSettings":
        if self.max_output_tokens:
            return self
        return replace(self, max_output_tokens=default_max_output_tokens(provider, model_id))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["extra"] = dict(self.extra)
        return data


@dataclass(frozen=True)
class RetryPolicy:
    """Defaults follow the reviewed proposal, Appendix B.6: up to 20 retries or 20 minutes per call."""

    max_retries: int = 20  # extra attempts after the first, across the whole chain
    max_elapsed_s: float | None = 1200.0  # stop retrying once a call has run this long (None: no limit)
    base_delay_s: float = 2.0
    max_delay_s: float = 90.0
    timeout_s: float = 180.0
    connect_timeout_s: float = 20.0
    fallback_after: int = 3  # consecutive retryable failures before moving down the chain
    circuit_cooldown_s: float = 300.0  # how long a tripped model is skipped
    long_cooldown_s: float = 3600.0  # after a missing model / daily quota
    max_server_delay_s: float = 600.0  # a longer requested wait counts as unavailability
    length_retries: int = 1
    length_growth: float = 2.0
    max_output_tokens_ceiling: int = 16384

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CallResult:
    call_id: str
    ok: bool
    requested_model: str
    fallback_models: list[str]
    served_model: str | None
    fallback_used: bool
    provider: str | None
    api_host: str | None
    model_version: str | None
    response_id: str | None
    system_fingerprint: str | None
    text: str
    reasoning: str | None
    finish_reason: str | None
    block_reason: str | None
    usage: dict | None
    cost_usd: float  # expected cost: cached input at the cached rate
    worst_case_cost_usd: float  # all input at the full input rate
    cost_estimated: bool
    variant: str | None  # "free" / "paid" (from the price table of the last route tried)
    bucket: str | None  # spend bucket of the last paid attempt (plan §7)
    rates: dict | None
    settings: dict
    system_mode: str
    prompt_sha256: str
    request_sha256: str | None
    error_type: str | None
    error: str | None
    http_status: int | None
    fatal: bool
    retries: int
    attempts: list[dict]
    length_retry_used: bool
    latency_s: float | None
    elapsed_s: float
    pacing_wait_s: float
    backoff_s: float
    started_at: str
    finished_at: str
    response_headers: dict
    extra: dict
    metadata: dict
    harness_version: str = HARNESS_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class _SendOutcome:
    status: int | None
    parsed: ParsedResponse | None
    error: ErrorInfo | None
    headers: dict


class LLMClient:
    """Thread-safe; share one instance across a batch so limits and circuits are shared."""

    def __init__(
        self,
        *,
        retry: RetryPolicy | None = None,
        limits: Mapping[str, ModelLimits] | None = None,
        ledger: SpendLedger | None | object = _DEFAULT,
        spend_cap_usd: float = DEFAULT_CAP_USD,
        rates: Mapping[str, Rates] | None = None,
        transport: httpx.BaseTransport | None = None,
        clock: Clock | None = None,
        rng: random.Random | None = None,
        call_log: JsonlWriter | str | os.PathLike[str] | None = None,
        api_keys: Mapping[str, str] | None = None,
        max_requests: int | None = None,
        run_name: str | None = None,
        tinker_base_url: str | None = None,
        load_dotenv: bool = True,
        pace: bool = True,
        quota_log: "_quota.QuotaEventLog | str | os.PathLike[str] | None | object" = _DEFAULT,
        daily_reset: Callable[[], float] | None = None,
    ) -> None:
        self.retry = retry or RetryPolicy()
        self._limits = {resolve_route(k).name: v for k, v in (limits or {}).items()}
        self._ledger_arg = ledger
        self._ledger: SpendLedger | None = None
        self._quota_log_arg = quota_log
        self._quota_log: _quota.QuotaEventLog | None = None
        self._daily_reset = daily_reset or _quota.seconds_until_daily_reset
        self._spend_cap_usd = spend_cap_usd
        self._rates = {resolve_route(k).name: v for k, v in (rates or {}).items()}
        self._clock = clock or Clock()
        self._rng = rng or random.Random()
        if isinstance(call_log, (str, os.PathLike)):
            call_log = JsonlWriter(call_log)
        self.call_log = call_log
        self._api_keys = {k: v.strip() for k, v in (api_keys or {}).items() if v}
        self._load_dotenv = load_dotenv
        self._pace = pace  # False: no RPM pacing (dry runs); concurrency caps and 429 penalties still apply
        self.max_requests = max_requests
        self.run_name = run_name
        self._backends: dict[str, Backend] = make_backends(tinker_base_url)
        self._gates: dict[str, ModelGate] = {}
        self._lock = threading.Lock()
        self.requests_sent = 0
        self._secrets: set[str] = set(self._api_keys.values())
        self._http = httpx.Client(
            transport=transport,
            timeout=httpx.Timeout(self.retry.timeout_s, connect=self.retry.connect_timeout_s),
        )

    # ------------------------------------------------------------------ plumbing

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "LLMClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _key(self, provider: str) -> str | None:
        with self._lock:
            if provider in self._api_keys:
                return self._api_keys[provider]
            name = KEY_ENV[provider]
            value = os.environ.get(name, "").strip()
            if not value and self._load_dotenv:
                env_file = REPO_ROOT / ".env"
                if env_file.exists():
                    from dotenv import dotenv_values

                    value = (dotenv_values(env_file).get(name) or "").strip()
            if value:
                self._api_keys[provider] = value
                self._secrets.add(value)
            return value or None

    def _redact(self, text: str | None) -> str | None:
        if not text:
            return text
        for secret in self._secrets:
            if secret and secret in text:
                text = text.replace(secret, "[REDACTED]")
        return text

    def gate(self, route_name: str) -> ModelGate:
        with self._lock:
            gate = self._gates.get(route_name)
            if gate is None:
                limits = self.limits_for(route_name)
                gate = ModelGate(route_name, limits, self._clock)
                self._gates[route_name] = gate
            return gate

    def limits_for(self, route_name: str) -> ModelLimits:
        limits = self._limits.get(route_name) or default_limits_for(route_name)
        if not self._pace and limits.rpm is not None:
            limits = replace(limits, rpm=None)
        return limits

    @property
    def clock(self) -> Clock:
        return self._clock

    def api_host_for(self, model: str) -> str:
        return self._backends[resolve_route(model).provider].api_host()

    def ledger(self) -> SpendLedger | None:
        with self._lock:
            if self._ledger is None and self._ledger_arg is not None:
                if self._ledger_arg is _DEFAULT:
                    self._ledger = SpendLedger(DEFAULT_LEDGER_PATH, self._spend_cap_usd)
                else:
                    self._ledger = self._ledger_arg  # type: ignore[assignment]
            return self._ledger

    def quota_log(self) -> "_quota.QuotaEventLog | None":
        with self._lock:
            if self._quota_log is None and self._quota_log_arg is not None:
                if self._quota_log_arg is _DEFAULT:
                    self._quota_log = _quota.QuotaEventLog(_quota.DEFAULT_QUOTA_LOG)
                elif isinstance(self._quota_log_arg, (str, os.PathLike)):
                    self._quota_log = _quota.QuotaEventLog(self._quota_log_arg)
                else:
                    self._quota_log = self._quota_log_arg  # type: ignore[assignment]
            return self._quota_log

    def _take_request_slot(self) -> bool:
        with self._lock:
            if self.max_requests is not None and self.requests_sent >= self.max_requests:
                return False
            self.requests_sent += 1
            return True

    def stats(self) -> dict[str, Any]:
        with self._lock:
            gates = list(self._gates.values())
        return {"requests_sent": self.requests_sent, "gates": [g.stats() for g in gates]}

    def _initial_index(self, chain: Sequence[Route]) -> int:
        for index, route in enumerate(chain):
            if not self.gate(route.name).is_open():
                return index
        return 0

    def _next_index(self, chain: Sequence[Route], index: int) -> int | None:
        for nxt in range(index + 1, len(chain)):
            if not self.gate(chain[nxt].name).is_open():
                return nxt
        return None

    def _backoff(self, policy: RetryPolicy, consecutive: int, server_delay: float | None) -> float:
        raw = min(policy.max_delay_s, policy.base_delay_s * (2 ** max(0, consecutive - 1)))
        delay = raw * self._rng.uniform(0.5, 1.0)
        if server_delay:
            delay = max(delay, server_delay + self._rng.uniform(0.0, 1.0))
        return delay

    def _send(self, backend: Backend, route: Route, key: str, body: dict, policy: RetryPolicy) -> _SendOutcome:
        try:
            response = self._http.post(backend.endpoint(route), json=body, headers=backend.headers(key),
                                       timeout=httpx.Timeout(policy.timeout_s, connect=policy.connect_timeout_s))
        except httpx.TimeoutException as exc:
            return _SendOutcome(None, None, ErrorInfo("timeout", self._redact(f"{type(exc).__name__}: {exc}"),
                                                      retryable=True), {})
        except httpx.TransportError as exc:
            return _SendOutcome(None, None, ErrorInfo("transport", self._redact(f"{type(exc).__name__}: {exc}"),
                                                      retryable=True), {})
        except Exception as exc:  # never let a client bug crash a batch; record it
            return _SendOutcome(None, None, ErrorInfo("client_exception",
                                                      self._redact(f"{type(exc).__name__}: {exc}")), {})
        headers = capture_headers(response.headers)
        text = response.text
        try:
            data = response.json()
        except ValueError:
            data = None
        if response.status_code == 200:
            if not isinstance(data, Mapping):
                return _SendOutcome(200, None, ErrorInfo("bad_response", "200 response that is not a JSON object",
                                                         retryable=True, status=200), headers)
            parsed = backend.parse_success(data)
            if isinstance(parsed, ErrorInfo):
                return _SendOutcome(200, None, parsed, headers)
            return _SendOutcome(200, parsed, None, headers)
        error = backend.classify_error(response.status_code, data, text, response.headers)
        error.message = self._redact(error.message) or ""
        return _SendOutcome(response.status_code, None, error, headers)

    # ------------------------------------------------------------------ main entry

    def generate(
        self,
        messages: Sequence[Mapping[str, Any]] | str,
        *,
        model: str,
        system: str | None = None,
        fallback_models: Sequence[str] = (),
        settings: GenerationSettings | None = None,
        metadata: Mapping[str, Any] | None = None,
        retry: RetryPolicy | None = None,
        tools: Sequence[Mapping[str, Any]] | None = None,
        tool_choice: Any = None,
    ) -> CallResult:
        """Send one prompt; never raises for a service problem.

        With ``tools``, ``messages`` is an OpenAI chat (system, tool calls and tool results included) that
        is sent exactly as given; the reply's calls are in ``CallResult.extra["tool_calls"]``.

        ``metadata`` is stored with the call. These keys also steer it: ``run_name`` (ledger
        run), ``bucket`` (spend bucket of paid requests), ``fallback_bucket`` (bucket for a paid
        model reached by falling back down the chain), and ``study``/``stage``/``trial_id``/
        ``sample_index``/``unit_id``/``trajectory_id`` (copied into ledger entries and quota
        events). ``retry`` overrides the client's retry policy for this call.
        """
        settings = settings or GenerationSettings()
        policy = retry or self.retry
        meta = dict(metadata or {})
        if tools:
            system_text, turns = tool_chat(messages, system, tools, tool_choice)
        else:
            system_text, turns = normalize_messages(messages, system)  # bad input is a caller bug: raise
        p_hash = prompt_sha256(system_text, turns)
        call_id = uuid.uuid4().hex
        started_at = utc_now()
        t_start = self._clock.monotonic()
        state: dict[str, Any] = {
            "attempts": [],
            "pacing": 0.0,
            "backoff": 0.0,
            "cost": 0.0,
            "worst": 0.0,
            "estimated": False,
            "length_retry": False,
            "body": None,
            "settings": settings.to_dict(),
            "system_mode": "none" if not system_text else "native",
            "headers": {},
            "latency": None,
            "rates": None,
            "variant": None,
            "bucket": None,
        }
        try:
            chain = [resolve_route(model), *(resolve_route(m) for m in fallback_models)]
            if any(r.provider == "openrouter" for r in chain):
                stage = meta.get("stage")
                if (stage == "followup") != (meta.get("study") in ("F1", "F2")):
                    raise ValueError("F1 and F2 calls must use the follow-up stage, and nothing else may")
                if (stage == "sensitivity") != (meta.get("study") in ("S3v2", "S4v2", "S5v2")):
                    raise ValueError("S3v2, S4v2 and S5v2 calls must use the sensitivity stage, and nothing else may")
                if len(chain) != 1 or meta.get("bucket") != ("M" if stage in ("followup", "sensitivity") else "H"):
                    raise ValueError("Gemini Flex requires H (M for the follow-up) and a single pinned route")
                if stage == "followup":
                    if chain[0].name != LITE_FLEX or not followup_registered():
                        raise ValueError("the follow-up requires its unchanged registration tag")
                elif stage == "sensitivity":
                    if chain[0].name != LITE_FLEX or not sensitivity_registered():
                        raise ValueError("the sensitivity studies require their unchanged registration tag")
                elif stage == "confirmatory":
                    if chain[0].name != LITE_FLEX or meta.get("study") != "S1" or not lite_registered():
                        raise ValueError("D49 requires the tagged Study 1 registration and approved Flex summary")
                elif chain[0].name == LITE_FLEX and stage not in ("pilot", "preflight"):
                    raise ValueError("D49 only permits Flash-Lite qualification before registration")
                if (settings.temperature != 1 or settings.thinking_level != "high" or settings.extra or settings.seed is not None
                        or settings.include_thoughts or settings.thinking_budget is not None):
                    raise ValueError("Gemini Flex requires high reasoning and no other model overrides")
        except ValueError as exc:
            error = ErrorInfo("route_refused", str(exc), fatal=True)
            return self._finish(call_id, str(model), [str(m) for m in fallback_models], None, None, error,
                                state, p_hash, started_at, t_start, meta)
        names = [r.name for r in chain]
        ledger_run = str(meta.get("run_name") or self.run_name or "") or None
        prompt_chars = len(system_text or "") + sum(len(text) for _, text in turns)
        index = self._initial_index(chain)
        consecutive = 0
        budget = policy.max_retries + 1
        system_modes: dict[str, str] = {}
        max_tokens_override: int | None = None

        def fail(route: Route | None, error: ErrorInfo, parsed: ParsedResponse | None = None) -> CallResult:
            return self._finish(call_id, names[0], names[1:], route, parsed, error, state, p_hash,
                                started_at, t_start, meta)

        def bucket_for(position: int) -> str | None:
            if position > 0 and meta.get("fallback_bucket"):
                return str(meta["fallback_bucket"])
            return str(meta["bucket"]) if meta.get("bucket") else None

        while True:
            route = chain[index]
            backend = self._backends[route.provider]
            effective = settings.resolved(route.provider, route.model_id)
            if max_tokens_override:
                effective = replace(effective, max_output_tokens=max_tokens_override)
            mode = system_modes.get(route.name, "native") if system_text else "none"
            state["settings"] = effective.to_dict()
            state["system_mode"] = mode
            attempt: dict[str, Any] = {
                "n": len(state["attempts"]) + 1,
                "model": route.name,
                "started_at": utc_now(),
                "max_output_tokens": effective.max_output_tokens,
                "system_mode": mode,
                "sent": False,
            }
            key = self._key(route.provider)
            if not key:
                error = ErrorInfo("missing_api_key", f"{KEY_ENV[route.provider]} is not set", fatal=True)
                state["attempts"].append({**attempt, "error_type": error.type, "error": error.message})
                return fail(route, error)
            rates = rates_for(route, self._rates)
            if rates is None:
                error = ErrorInfo("unpriced_model", f"no price for {route.name}; every Tinker call must be "
                                  "costed (add it to providers.TINKER_RATES or pass rates=)", fatal=True)
                state["attempts"].append({**attempt, "error_type": error.type, "error": error.message})
                return fail(route, error)
            state["rates"] = rates.to_dict()
            state["variant"] = "free" if rates.is_free else "paid"
            body = backend.build_body(route, system_text, turns, effective,
                                      system_mode="native" if mode == "none" else mode)
            if tools:
                body.update(messages=list(messages), tools=list(tools), tool_choice=tool_choice)
            state["body"] = body
            projected = rates.projected(prompt_chars, int(effective.max_output_tokens or 0))
            if route.provider == "openrouter":
                # Use UTF-8 bytes plus a chat framing allowance for the input bound.
                input_bound = len(json.dumps(body, ensure_ascii=False).encode()) + 512
                projected = (input_bound * rates.input_per_m + body["max_tokens"] * rates.output_per_m) / 1e6
            bucket = bucket_for(index) if not rates.is_free else None
            if bucket:
                state["bucket"] = bucket
                attempt["bucket"] = bucket
            # Every Tinker request (free variants too) and any priced route is entered in the ledger.
            ledger = self.ledger() if (route.provider == "tinker" or not rates.is_free) else None
            reservation: str | None = None
            if projected > 0:
                attempt["projected_usd"] = projected
                if ledger is None:
                    error = ErrorInfo("no_ledger", f"{route.name} is paid and this client has no spend ledger",
                                      fatal=True)
                    state["attempts"].append({**attempt, "error_type": error.type, "error": error.message})
                    return fail(route, error)
                try:
                    reservation = ledger.reserve(route=route.name, projected_usd=projected, run_name=ledger_run,
                                                 bucket=bucket, stage=meta.get("stage"))
                except SpendCapExceeded as exc:
                    error = ErrorInfo("spend_cap", str(exc), fatal=True)
                    state["attempts"].append({**attempt, "error_type": error.type, "error": error.message})
                    return fail(route, error)
            if not self._take_request_slot():
                if ledger is not None:
                    ledger.release(reservation)
                error = ErrorInfo("request_cap", f"client max_requests={self.max_requests} reached")
                state["attempts"].append({**attempt, "error_type": error.type, "error": error.message})
                return fail(route, error)

            gate = self.gate(route.name)
            with gate.slot() as waited:
                t0 = self._clock.monotonic()
                outcome = self._send(backend, route, key, body, policy)
                latency = self._clock.monotonic() - t0
            state["pacing"] += waited
            state["latency"] = latency
            state["headers"] = outcome.headers

            # ---- cost accounting (every request that returned usage is costed)
            usage: Usage | None = outcome.parsed.usage if outcome.parsed else None
            if usage is None and outcome.error and outcome.error.details and "usage" in outcome.error.details:
                usage = Usage(**outcome.error.details["usage"])
            expected, worst, estimated = 0.0, 0.0, False
            if usage is not None:
                expected, worst = rates.cost(usage), rates.worst_case_cost(usage)
            elif outcome.error is not None and outcome.error.type == "timeout" and projected > 0:
                expected, worst, estimated = projected, projected, True  # may have been billed: count the bound
            if route.provider == "openrouter":
                receipt = (usage.raw or {}).get("cost") if usage else None
                valid = type(receipt) in (float, int) and math.isfinite(receipt) and receipt >= 0
                if valid:
                    expected, worst = receipt, max(receipt, worst)
                elif outcome.status not in (400, 401, 402, 403, 404, 429):
                    expected = worst = max(projected, worst)
                    estimated = True
                if outcome.parsed:
                    response = outcome.parsed
                    server = response.extra.get("serving_provider")
                    attempt.update(serving_provider=server, response_id=response.response_id,
                                   model_version=response.model_version)
                    if (server != "Google AI Studio" or response.model_version != route.model_id.split("@")[0]
                            or not response.response_id or not valid or receipt > projected):
                        outcome.error = ErrorInfo("route_receipt", "OpenRouter identity or cost check failed",
                                                  fatal=True)
                        outcome.parsed = None
            if ledger is not None:
                if usage is not None or estimated:
                    ledger.commit(
                        reservation_id=reservation, route=route.name, expected_usd=expected, worst_case_usd=worst,
                        usage=usage.to_dict() if usage else None, run_name=ledger_run, call_id=call_id,
                        estimated=estimated,
                        tags=self._ledger_tags(meta, bucket, rates, attempt["n"], outcome.status),
                    )
                else:
                    ledger.release(reservation)
            state["cost"] += expected
            state["worst"] += worst
            state["estimated"] = state["estimated"] or estimated

            attempt.update(
                {
                    "sent": True,
                    "status": outcome.status,
                    "ok": outcome.parsed is not None,
                    "latency_s": round(latency, 3),
                    "pacing_wait_s": round(waited, 3),
                    "cost_usd": expected,
                    "worst_case_cost_usd": worst,
                    "cost_estimated": estimated,
                }
            )
            if outcome.parsed is not None:
                attempt["finish_reason"] = outcome.parsed.finish_reason
                attempt["model_version"] = outcome.parsed.model_version
            if outcome.error is not None:
                attempt["error_type"] = outcome.error.type
                attempt["error"] = (outcome.error.message or "")[:500]
                if outcome.error.server_delay_s is not None:
                    attempt["server_delay_s"] = outcome.error.server_delay_s
                if outcome.error.details:
                    attempt["error_details"] = {k: v for k, v in outcome.error.details.items() if k != "usage"}
            state["attempts"].append(attempt)
            if outcome.status == 429 and outcome.error is not None:
                self._record_quota(route, outcome, meta, attempt["n"], call_id)

            # ---- success (possibly an empty reply cut off at the output limit)
            if outcome.parsed is not None:
                parsed = outcome.parsed
                if not parsed.text.strip() and (parsed.finish_reason or "") in _LENGTH_FINISH:
                    current = int(effective.max_output_tokens or 0)
                    grown = min(policy.max_output_tokens_ceiling, int(current * policy.length_growth))
                    if not state["length_retry"] and policy.length_retries > 0 and grown > current:
                        state["length_retry"] = True
                        max_tokens_override = grown
                        budget += 1
                        continue
                    error = ErrorInfo("truncated_empty", f"finish_reason={parsed.finish_reason} with empty "
                                      f"content at max_output_tokens={current}", status=200)
                    return fail(route, error, parsed)
                if gate.is_open():
                    gate.reset()
                return self._finish(call_id, names[0], names[1:], route, parsed, None, state, p_hash,
                                    started_at, t_start, meta)

            # ---- failure handling
            error = outcome.error
            assert error is not None
            if error.type == "system_instruction_unsupported" and mode == "native":
                system_modes[route.name] = "prepend"
                budget += 1
                continue
            if error.fatal:
                return fail(route, error)
            too_long = bool(error.server_delay_s and error.server_delay_s > policy.max_server_delay_s)
            switch = error.switch_model or too_long or (
                error.retryable and consecutive + 1 >= policy.fallback_after
            )
            if switch:
                nxt = self._next_index(chain, index)
                if error.type == "quota_daily":
                    cooldown = max(self._daily_reset(), policy.circuit_cooldown_s)
                elif error.switch_model or too_long:
                    cooldown = policy.long_cooldown_s
                else:
                    cooldown = policy.circuit_cooldown_s
                if nxt is not None:
                    gate.trip(cooldown, error.type)
                    index, consecutive = nxt, 0
                    if len(state["attempts"]) >= budget:
                        return fail(route, self._exhausted(error, len(state["attempts"])))
                    continue
                if error.switch_model or too_long:
                    gate.trip(cooldown, error.type)
                    return fail(route, error)
            if not error.retryable:
                return fail(route, error)
            if len(state["attempts"]) >= budget:
                return fail(route, self._exhausted(error, len(state["attempts"])))
            consecutive += 1
            delay = self._backoff(policy, consecutive, error.server_delay_s)
            elapsed = self._clock.monotonic() - t_start
            if policy.max_elapsed_s is not None and elapsed + delay > policy.max_elapsed_s:
                exhausted = self._exhausted(error, len(state["attempts"]))
                exhausted.message += f" (time budget {policy.max_elapsed_s:.0f} s reached)"
                return fail(route, exhausted)
            if error.type == "rate_limited":
                gate.limiter.penalize(delay)
            attempt["backoff_s"] = round(delay, 3)
            state["backoff"] += delay
            self._clock.sleep(delay)

    @staticmethod
    def _ledger_tags(meta: Mapping[str, Any], bucket: str | None, rates: Rates, attempt: int,
                     status: int | None) -> dict[str, Any]:
        tags: dict[str, Any] = {
            "bucket": bucket,
            "variant": "free" if rates.is_free else "paid",
            "rates": rates.to_dict(),
            "attempt": attempt,
            "http_status": status,
        }
        for name in _LEDGER_TAG_KEYS:
            if meta.get(name) is not None:
                tags[name] = meta[name]
        return tags

    def _record_quota(self, route: Route, outcome: _SendOutcome, meta: Mapping[str, Any], attempt: int,
                      call_id: str) -> None:
        log = self.quota_log()
        if log is None or outcome.error is None:
            return
        try:
            log.record(route=route.name, status=outcome.status, error_type=outcome.error.type,
                       message=self._redact(outcome.error.message), details=outcome.error.details,
                       server_delay_s=outcome.error.server_delay_s, metadata=meta, headers=outcome.headers,
                       attempt=attempt, call_id=call_id)
        except OSError:  # never let the quota log stop a batch
            pass

    @staticmethod
    def _exhausted(error: ErrorInfo, attempts: int) -> ErrorInfo:
        return ErrorInfo(
            "exhausted_retries",
            f"gave up after {attempts} attempts; last error {error.type}: {error.message}",
            retryable=True,
            status=error.status,
            details={"last_error_type": error.type},
        )

    def _finish(
        self,
        call_id: str,
        requested: str,
        fallbacks: list[str],
        route: Route | None,
        parsed: ParsedResponse | None,
        error: ErrorInfo | None,
        state: dict[str, Any],
        p_hash: str,
        started_at: str,
        t_start: float,
        metadata: Mapping[str, Any] | None,
    ) -> CallResult:
        served = route.name if (route is not None and parsed is not None) else None
        backend = self._backends.get(route.provider) if route is not None else None
        attempts = state["attempts"]
        sent = [a for a in attempts if a.get("sent")]
        result = CallResult(
            call_id=call_id,
            ok=error is None and parsed is not None,
            requested_model=requested,
            fallback_models=list(fallbacks),
            served_model=served,
            fallback_used=bool(served and served != requested),
            provider=route.provider if route is not None else None,
            api_host=backend.api_host() if backend is not None else None,
            model_version=parsed.model_version if parsed else None,
            response_id=parsed.response_id if parsed else None,
            system_fingerprint=parsed.system_fingerprint if parsed else None,
            text=parsed.text if parsed else "",
            reasoning=parsed.reasoning if parsed else None,
            finish_reason=parsed.finish_reason if parsed else None,
            block_reason=parsed.block_reason if parsed else None,
            usage=parsed.usage.to_dict() if parsed else None,
            cost_usd=round(state["cost"], 10),
            worst_case_cost_usd=round(state["worst"], 10),
            cost_estimated=state["estimated"],
            variant=state["variant"],
            bucket=state["bucket"],
            rates=state["rates"],
            settings=state["settings"],
            system_mode=state["system_mode"],
            prompt_sha256=p_hash,
            request_sha256=json_sha256(state["body"]) if state["body"] is not None else None,
            error_type=error.type if error else None,
            error=self._redact(error.message) if error else None,
            http_status=sent[-1].get("status") if sent else None,
            fatal=bool(error and (error.fatal or error.type in FATAL_ERROR_TYPES)),
            retries=max(0, len(sent) - 1),
            attempts=attempts,
            length_retry_used=state["length_retry"],
            latency_s=round(state["latency"], 3) if state["latency"] is not None else None,
            elapsed_s=round(self._clock.monotonic() - t_start, 3),
            pacing_wait_s=round(state["pacing"], 3),
            backoff_s=round(state["backoff"], 3),
            started_at=started_at,
            finished_at=utc_now(),
            response_headers=state["headers"],
            extra=parsed.extra if parsed else {},
            metadata=dict(metadata or {}),
        )
        if self.call_log is not None:
            line = json.dumps(result.to_dict(), ensure_ascii=False, default=str)
            redacted = self._redact(line) or line
            self.call_log.append(json.loads(redacted))
        return result
