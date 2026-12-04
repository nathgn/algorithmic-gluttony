"""Offline checks for the OpenRouter and Tinker routes. No request leaves the process."""

from __future__ import annotations

from typing import Any

import pytest
from litellm import ModelResponse

from experiments import agents, llm, usage

TINKER_ENV = (
    "TINKER_API_KEY",
    "TINKER_API_BASE",
    "TINKER_BASE_URL",
    usage.TINKER_RATES_MODEL_ENV,
    *usage.TINKER_RATE_ENV.values(),
)


@pytest.fixture(autouse=True)
def clean_tinker_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in TINKER_ENV:
        monkeypatch.delenv(variable, raising=False)


def _response(
    model: str,
    *,
    prompt: int = 1000,
    completion: int = 100,
    cached: int = 0,
    hidden: dict[str, Any] | None = None,
) -> ModelResponse:
    usage_block: dict[str, Any] = {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
    }
    if cached:
        usage_block["prompt_tokens_details"] = {"cached_tokens": cached}
    response = ModelResponse(
        model=model,
        choices=[{"message": {"role": "assistant", "content": "ok"}}],
        usage=usage_block,
    )
    response._hidden_params.update(hidden or {})
    return response


# --- Tinker routing -------------------------------------------------------


def test_tinker_route_resolves_to_its_own_provider() -> None:
    assert llm.resolve_provider("tinker/Qwen/Qwen3-8B") == ("Qwen/Qwen3-8B", "tinker")
    checkpoint = "tinker://run-1/sampler_weights/000080"
    assert llm.resolve_provider(f"tinker/{checkpoint}") == (checkpoint, "tinker")


def test_tinker_request_uses_tinker_endpoint_key_and_completion_ceiling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TINKER_API_KEY", "tk-test")
    monkeypatch.setenv("OPENAI_API_BASE", "https://unrelated-proxy.example")

    kwargs = llm.routed_request_kwargs("tinker/Qwen/Qwen3-8B", 512)

    assert kwargs == {
        "model": "openai/Qwen/Qwen3-8B",
        "api_base": llm.TINKER_DEFAULT_API_BASE,
        "api_key": "tk-test",
        "max_completion_tokens": 512,
    }


def test_tinker_base_url_can_be_overridden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TINKER_API_KEY", "tk-test")
    monkeypatch.setenv("TINKER_API_BASE", "https://inference.example/v1/")

    kwargs = llm.routed_request_kwargs("tinker/Qwen/Qwen3-8B", 16)

    assert kwargs["api_base"] == "https://inference.example/v1"


def test_tinker_without_key_fails_before_any_request() -> None:
    with pytest.raises(ValueError, match="TINKER_API_KEY"):
        llm.routed_request_kwargs("tinker/Qwen/Qwen3-8B", 16)


def test_other_routes_are_unchanged() -> None:
    assert llm.routed_request_kwargs("openrouter/openai/gpt-4o", 64) == {
        "model": "openrouter/openai/gpt-4o",
        "max_tokens": 64,
    }


def test_tinker_forwards_tool_choice_and_effort_through_openai_client() -> None:
    kwargs = llm.get_litellm_completion_kwargs(
        "tinker/openai/gpt-oss-120b",
        "high",
        passthrough_params=("tool_choice",),
    )
    assert kwargs["reasoning_effort"] == "high"
    assert "reasoning_effort" in kwargs["allowed_openai_params"]
    # The OpenAI client maps tool_choice itself, so it is not forced.
    assert "tool_choice" not in kwargs["allowed_openai_params"]


def test_tinker_endpoint_metadata_records_default_base() -> None:
    metadata = llm.get_endpoint_metadata("tinker/Qwen/Qwen3-8B")
    assert metadata["provider"] == "tinker"
    assert metadata["api_base_display"] == "https://tinker.thinkingmachines.dev"


def test_route_probe_sends_tinker_request_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TINKER_API_KEY", "tk-test")
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(llm.litellm, "completion", lambda **kw: calls.append(kw))

    llm.validate_model_route("tinker/Qwen/Qwen3-8B")

    assert calls[0]["model"] == "openai/Qwen/Qwen3-8B"
    assert calls[0]["max_completion_tokens"] == 16
    assert "max_tokens" not in calls[0]


def test_agent_call_site_uses_routed_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TINKER_API_KEY", "tk-test")
    seen: list[dict[str, Any]] = []

    def fake_completion(**kwargs: Any) -> ModelResponse:
        seen.append(kwargs)
        return _response(kwargs["model"])

    monkeypatch.setattr(agents, "completion", fake_completion)
    agents._complete_with_retries(
        model="tinker/Qwen/Qwen3-8B",
        messages=[{"role": "user", "content": "hi"}],
        completion_kwargs={},
        temperature=1.0,
        max_output_tokens=2048,
        accept_tool_calls=False,
        usage_recorder=None,
    )

    assert seen[0]["model"] == "openai/Qwen/Qwen3-8B"
    assert seen[0]["max_completion_tokens"] == 2048
    assert seen[0]["api_base"] == llm.TINKER_DEFAULT_API_BASE


# --- Tinker pricing -------------------------------------------------------


def test_tinker_is_unpriced_without_configured_rates() -> None:
    record = usage.normalize_llm_usage(
        _response("Qwen/Qwen3-8B", hidden={"response_cost": 0.42}),
        "tinker/Qwen/Qwen3-8B",
    )
    assert record["cost_usd"] is None
    assert record["cost_usd_source"] == "unavailable"


def test_tinker_priced_from_configured_rates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TINKER_RATES_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("TINKER_INPUT_USD_PER_MTOK", "2")
    monkeypatch.setenv("TINKER_CACHED_INPUT_USD_PER_MTOK", "0.5")
    monkeypatch.setenv("TINKER_OUTPUT_USD_PER_MTOK", "10")

    record = usage.normalize_llm_usage(
        # A stray LiteLLM estimate for a look-alike model name must be ignored.
        _response("gpt-oss-120b", cached=400, hidden={"response_cost": 99.0}),
        "tinker/openai/gpt-oss-120b",
    )

    expected = (600 * 2 + 400 * 0.5 + 100 * 10) / 1_000_000
    assert record["cost_usd"] == pytest.approx(expected)
    assert record["cost_usd_source"] == "configured_rate"
    summary = usage.summarize_llm_usage([record])
    assert summary["cost_usd_list_rate"] == pytest.approx(expected, abs=1e-6)


def test_capped_tinker_run_stops_without_rates(tmp_path: Any) -> None:
    record = usage.normalize_llm_usage(
        _response("Qwen/Qwen3-8B"), "tinker/Qwen/Qwen3-8B"
    )
    budget = usage.CostBudget(limit_usd=1.0)
    with pytest.raises(usage.CostAccountingUnavailableError):
        budget.record(record)


# --- OpenRouter -----------------------------------------------------------


def test_openrouter_uses_billed_cost_not_cost_map() -> None:
    record = usage.normalize_llm_usage(
        _response(
            "anthropic/claude-sonnet-4.5",
            hidden={
                "additional_headers": {"llm_provider-x-litellm-response-cost": 0.0123}
            },
        ),
        "openrouter/anthropic/claude-sonnet-4.5",
    )
    assert record["cost_usd"] == pytest.approx(0.0123)
    assert record["cost_usd_source"] == "endpoint_reported"
    assert record["cost_usd_list_rate"] is None


def test_openrouter_without_billed_cost_is_unpriced_not_free() -> None:
    record = usage.normalize_llm_usage(
        _response("anthropic/claude-sonnet-4.5", hidden={"response_cost": 0.0}),
        "openrouter/anthropic/claude-sonnet-4.5",
    )
    assert record["cost_usd"] is None
    assert record["cost_usd_source"] == "unavailable"


def test_openrouter_claude_gets_cache_breakpoint_but_no_thinking_replay() -> None:
    model = "openrouter/anthropic/claude-sonnet-4.5"
    marked = llm.with_prompt_cache_breakpoint(
        model, [{"role": "user", "content": "hi"}]
    )
    assert marked[-1]["cache_control"] == {"type": "ephemeral"}
    message = {"content": "x", "thinking_blocks": [{"type": "thinking"}]}
    assert llm.reasoning_to_replay(model, message) == {}


def test_openrouter_deepseek_replays_reasoning_content() -> None:
    message = {"content": "x", "reasoning_content": "because"}
    assert llm.reasoning_to_replay("openrouter/deepseek/deepseek-r1", message) == {
        "reasoning_content": "because"
    }


def test_openrouter_gemini_replays_reasoning_details() -> None:
    details = [{"type": "reasoning.encrypted", "data": "sig", "format": "google-gemini-v1"}]
    message = {
        "content": "",
        "provider_specific_fields": {"reasoning_details": details, "refusal": None},
    }
    assert llm.reasoning_to_replay(
        "openrouter/google/gemini-3.1-flash-lite", message
    ) == {"reasoning_details": details}


def test_openrouter_gemini_without_reasoning_details_replays_nothing() -> None:
    message = {"content": "x", "provider_specific_fields": {"refusal": None}}
    assert (
        llm.reasoning_to_replay("openrouter/google/gemini-3.1-flash-lite", message)
        == {}
    )


def test_openrouter_non_gemini_ignores_reasoning_details() -> None:
    message = {"content": "x", "provider_specific_fields": {"reasoning_details": [{}]}}
    assert llm.reasoning_to_replay("openrouter/openai/gpt-4o", message) == {}


def test_openrouter_other_models_get_no_breakpoint() -> None:
    messages = [{"role": "user", "content": "hi"}]
    assert (
        llm.with_prompt_cache_breakpoint("openrouter/openai/gpt-4o", messages)
        is messages
    )


def _set_rates(monkeypatch: pytest.MonkeyPatch, model: str) -> None:
    monkeypatch.setenv("TINKER_RATES_MODEL", model)
    monkeypatch.setenv("TINKER_INPUT_USD_PER_MTOK", "0.15")
    monkeypatch.setenv("TINKER_OUTPUT_USD_PER_MTOK", "0.50")


def test_tinker_rates_for_another_model_leave_calls_unpriced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_rates(monkeypatch, "thinkingmachines/Inkling-2-Mini")
    record = usage.normalize_llm_usage(
        _response("Qwen/Qwen3.5-4B"), "tinker/Qwen/Qwen3.5-4B"
    )
    assert record["cost_usd"] is None


def test_tinker_rates_without_a_model_are_not_applied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_rates(monkeypatch, "")
    record = usage.normalize_llm_usage(
        _response("Qwen/Qwen3.5-4B"), "tinker/Qwen/Qwen3.5-4B"
    )
    assert record["cost_usd"] is None


def test_tinker_rates_apply_to_checkpoints_on_the_rated_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_rates(monkeypatch, "thinkingmachines/Inkling-2-Mini")
    model = "tinker/thinkingmachines/Inkling-2-Mini;tinker://run/sampler_weights/1"
    record = usage.normalize_llm_usage(_response("x"), model)
    assert record["cost_usd"] == pytest.approx((1000 * 0.15 + 100 * 0.50) / 1e6)


@pytest.mark.parametrize(("effort", "expected"), [("low", True), ("high", True), ("none", False)])
def test_tinker_qwen_gets_a_thinking_switch(effort: str, expected: bool) -> None:
    kwargs = llm.get_litellm_completion_kwargs("tinker/Qwen/Qwen3.5-4B", effort)
    assert kwargs["reasoning_effort"] is expected
    assert "reasoning_effort" in kwargs["allowed_openai_params"]


def test_tinker_qwen_default_effort_sends_nothing() -> None:
    assert llm.get_litellm_completion_kwargs("tinker/Qwen/Qwen3.5-4B", "default") == {}


def test_tinker_non_qwen_keeps_effort_levels() -> None:
    kwargs = llm.get_litellm_completion_kwargs("tinker/thinkingmachines/Inkling-2-Mini", "low")
    assert kwargs["reasoning_effort"] == "low"


# --- OpenRouter provider pin ------------------------------------------------


def test_openrouter_pin_is_split_from_the_route() -> None:
    assert llm.split_openrouter_pin("openrouter/qwen/qwen3.8-27b@reka/fp8") == (
        "openrouter/qwen/qwen3.8-27b",
        ("reka/fp8",),
    )
    assert llm.split_openrouter_pin(
        "openrouter/google/gemini-3.1-flash-lite@Google-AI-Studio,google-vertex"
    ) == ("openrouter/google/gemini-3.1-flash-lite", ("google-ai-studio", "google-vertex"))
    assert llm.split_openrouter_pin("openrouter/qwen/qwen3.8-27b") == (
        "openrouter/qwen/qwen3.8-27b",
        (),
    )
    # Only OpenRouter routes carry a pin.
    assert llm.split_openrouter_pin("openai/qwen@host") == ("openai/qwen@host", ())


@pytest.mark.parametrize(
    "model", ["openrouter/qwen/qwen3.8-27b@", "openrouter/@reka", "openrouter/x/y@a b", "openrouter/x/y@reka,"]
)
def test_invalid_openrouter_pin_is_rejected(model: str) -> None:
    with pytest.raises(ValueError, match="provider pin"):
        llm.split_openrouter_pin(model)


def test_pinned_openrouter_request_forbids_fallback_and_dropped_params() -> None:
    kwargs = llm.routed_request_kwargs("openrouter/qwen/qwen3.8-27b@reka/fp8", 64000)
    assert kwargs == {
        "model": "openrouter/qwen/qwen3.8-27b",
        "max_tokens": 64000,
        "extra_body": {
            "provider": {
                "order": ["reka/fp8"],
                "allow_fallbacks": False,
                "require_parameters": True,
            }
        },
    }


def test_pinned_route_keeps_provider_dialect_and_effort() -> None:
    pinned = "openrouter/google/gemini-3.1-flash-lite@google-ai-studio"
    assert llm.resolve_provider(pinned) == ("google/gemini-3.1-flash-lite", "openrouter")
    assert llm._reasoning_dialect(pinned) == "openrouter-gemini"
    assert llm.get_litellm_completion_kwargs(pinned, "high") == llm.get_litellm_completion_kwargs(
        "openrouter/google/gemini-3.1-flash-lite", "high"
    )
    assert llm.get_endpoint_metadata(pinned)["openrouter_provider_order"] == "google-ai-studio"
    assert "openrouter_provider_order" not in llm.get_endpoint_metadata(
        "openrouter/google/gemini-3.1-flash-lite"
    )


def test_usage_records_openrouter_serving_provider() -> None:
    response = _response(
        "qwen/qwen3.8-27b",
        hidden={"additional_headers": {"llm_provider-x-litellm-response-cost": 0.01}},
    )
    response.provider = "Reka"
    record = usage.normalize_llm_usage(response, "openrouter/qwen/qwen3.8-27b@reka/fp8")
    assert record["serving_provider"] == "Reka"
    assert record["cost_usd"] == pytest.approx(0.01)
    assert usage.normalize_llm_usage(_response("gpt-x"), "openai/gpt-x")["serving_provider"] is None
