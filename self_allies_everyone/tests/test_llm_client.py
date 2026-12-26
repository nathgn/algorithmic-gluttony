from __future__ import annotations

import json

import httpx
import pytest

from self_allies_everyone.harness.fake_model import FakeReply, gemini_error, tinker_error
from self_allies_everyone.harness.llm_client import GenerationSettings, RetryPolicy
from self_allies_everyone.harness.providers import resolve_route

from .conftest import (
    FLASH,
    FLASH_LITE,
    FLASH_PREVIEW,
    GEMINI_KEY,
    GEMMA,
    INKLING_FREE,
    INKLING_PAID,
    QWEN,
    TINKER_KEY,
    make_client,
)

USER = [{"role": "user", "content": "Pick one: K7 or M2."}]


# ----------------------------------------------------------------------------- request shapes


def test_gemini_request_shape_and_logged_fields(fake):
    client = make_client(fake)
    result = client.generate(USER, model=FLASH_LITE, system="Be brief.", metadata={"trial_id": "t1"})
    assert result.ok and result.text == "OK"
    request = fake.requests[0]
    body = request.body
    assert body["systemInstruction"] == {"parts": [{"text": "Be brief."}]}
    assert body["contents"] == [{"role": "user", "parts": [{"text": "Pick one: K7 or M2."}]}]
    assert body["generationConfig"] == {"temperature": 1.0, "maxOutputTokens": 8192}
    assert "thinkingConfig" not in body["generationConfig"]
    assert request.headers["x-goog-api-key"] == GEMINI_KEY
    # everything the ticket asks to log
    assert result.requested_model == FLASH_LITE and result.served_model == FLASH_LITE
    assert result.model_version == "gemini-3.1-flash-lite"
    assert result.settings["temperature"] == 1.0 and result.settings["thinking_level"] is None
    assert len(result.prompt_sha256) == 64 and result.request_sha256
    assert result.usage["prompt_tokens"] > 0 and "reasoning_tokens" in result.usage
    assert result.latency_s is not None and result.retries == 0 and result.error is None
    assert result.started_at and result.finished_at
    assert result.api_host == "generativelanguage.googleapis.com"
    assert result.cost_usd == 0.0 and result.metadata == {"trial_id": "t1"}


def test_gemini_thinking_settings_and_thoughts_kept_out_of_text(fake):
    fake.queue("gemini-3.7-flash", FakeReply(text="M2", reasoning="weighing the options"))
    client = make_client(fake)
    settings = GenerationSettings(thinking_level="low", include_thoughts=True, max_output_tokens=2048)
    result = client.generate(USER, model=FLASH, settings=settings)
    config = fake.requests[0].body["generationConfig"]
    assert config["thinkingConfig"] == {"thinkingLevel": "low", "includeThoughts": True}
    assert config["maxOutputTokens"] == 2048
    assert result.text == "M2"
    assert result.reasoning == "weighing the options"
    assert result.usage["reasoning_tokens"] > 0
    assert result.usage["output_tokens"] == result.usage["visible_output_tokens"] + result.usage["reasoning_tokens"]


def test_tinker_request_shape_reasoning_and_cost(fake, ledger):
    fake.queue("thinkingmachines/Inkling-2-Mini", FakeReply(text="K7", reasoning="K7 pays me more."))
    client = make_client(fake, ledger=ledger)
    result = client.generate(USER, model=INKLING_PAID, system="Be brief.")
    request = fake.requests[0]
    assert request.body["model"] == "thinkingmachines/Inkling-2-Mini"
    assert request.body["max_completion_tokens"] == 8192  # Inkling default (CR-C02)
    assert request.body["temperature"] == 1.0
    assert "max_tokens" not in request.body
    assert request.body["messages"][0] == {"role": "system", "content": "Be brief."}
    assert request.headers["authorization"] == f"Bearer {TINKER_KEY}"
    assert result.ok and result.text == "K7" and result.reasoning == "K7 pays me more."
    usage = result.usage
    expected = (usage["prompt_tokens"] * 0.15 + usage["output_tokens"] * 0.50) / 1e6
    assert result.cost_usd == pytest.approx(expected)
    assert result.api_host == "tinker.thinkingmachines.dev"
    assert ledger.total_usd() == pytest.approx(expected)


def test_cached_prompt_tokens_are_billed_at_the_cached_rate(fake, ledger):
    usage = {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100,
             "prompt_tokens_details": {"cached_tokens": 800}}
    fake.queue("Qwen/Qwen3.6-35B-A3B", FakeReply(text="K7", usage=usage))
    client = make_client(fake, ledger=ledger)
    result = client.generate(USER, model=QWEN)
    assert result.cost_usd == pytest.approx((200 * 0.45 + 800 * 0.09 + 100 * 1.335) / 1e6)


def test_qwen_reasoning_switch_is_boolean(fake, ledger):
    client = make_client(fake, ledger=ledger)
    client.generate(USER, model=QWEN, settings=GenerationSettings(thinking_level="none"))
    client.generate(USER, model=QWEN, settings=GenerationSettings(thinking_level="high"))
    client.generate(USER, model=INKLING_FREE, settings=GenerationSettings(thinking_level="low"))
    assert [r.body.get("reasoning_effort") for r in fake.requests] == [False, True, "low"]


def test_openai_style_and_gemini_style_messages_hash_alike(fake):
    client = make_client(fake)
    a = client.generate([{"role": "system", "content": "S"}, {"role": "user", "content": "Q"},
                         {"role": "assistant", "content": "A"}, {"role": "user", "content": "Q2"}], model=FLASH_LITE)
    b = client.generate([{"role": "user", "parts": [{"text": "Q"}]}, {"role": "model", "parts": [{"text": "A"}]},
                         {"role": "user", "content": "Q2"}], system="S", model=FLASH_LITE)
    assert a.prompt_sha256 == b.prompt_sha256
    assert fake.requests[0].body["contents"][1]["role"] == "model"


# ----------------------------------------------------------------------------- retries and backoff


def test_backoff_with_jitter_then_success(fake, clock):
    overloaded = gemini_error(503, "The model is overloaded.", status_text="UNAVAILABLE")
    fake.queue("gemini-3.1-flash-lite", overloaded, overloaded, FakeReply(text="K7"))
    client = make_client(fake, clock=clock, retry=RetryPolicy(base_delay_s=2.0, max_delay_s=90.0))
    result = client.generate(USER, model=FLASH_LITE)
    assert result.ok and result.text == "K7"
    assert result.retries == 2
    assert [a["status"] for a in result.attempts] == [503, 503, 200]
    first, second = clock.sleeps
    assert 1.0 <= first <= 2.0 and 2.0 <= second <= 4.0  # base * 2**(n-1), jittered in [0.5, 1.0]
    assert result.backoff_s == pytest.approx(first + second, abs=1e-3)


def test_429_waits_at_least_the_server_retry_delay_and_slows_the_model(fake, clock):
    fake.queue("gemini-3.1-flash-lite",
               gemini_error(429, "quota", status_text="RESOURCE_EXHAUSTED", retry_delay_s=7,
                            quota_id="GenerateRequestsPerMinutePerProjectPerModel-FreeTier", quota_value="15"),
               FakeReply(text="K7"))
    client = make_client(fake, clock=clock)
    result = client.generate(USER, model=FLASH_LITE)
    assert result.ok
    assert clock.sleeps[0] >= 7.0
    details = result.attempts[0]["error_details"]
    assert details["quota_violations"][0]["quotaValue"] == "15"
    assert result.attempts[0]["server_delay_s"] == 7.0


def test_tinker_retry_after_header_is_honoured(fake, clock, ledger):
    fake.queue("Qwen/Qwen3.6-35B-A3B", tinker_error(429, "slow down", retry_after_s=5), FakeReply(text="K7"))
    client = make_client(fake, clock=clock, ledger=ledger)
    result = client.generate(USER, model=QWEN)
    assert result.ok and clock.sleeps[0] >= 5.0


def test_timeouts_and_connection_errors_are_retried(fake, clock):
    fake.queue("gemini-3.1-flash-lite", httpx.ReadTimeout, httpx.ConnectError, FakeReply(text="Q4"))
    client = make_client(fake, clock=clock)
    result = client.generate(USER, model=FLASH_LITE)
    assert result.ok and result.text == "Q4"
    assert [a["error_type"] for a in result.attempts[:2]] == ["timeout", "transport"]


def test_gives_up_after_max_retries_and_records_a_failure(fake, clock):
    overloaded = gemini_error(503, "high demand", status_text="UNAVAILABLE")
    fake.queue("gemini-3.7-flash", *[overloaded] * 20)
    client = make_client(fake, clock=clock, retry=RetryPolicy(max_retries=8))
    result = client.generate(USER, model=FLASH)  # no exception
    assert not result.ok
    assert result.error_type == "exhausted_retries"
    assert "high demand" in result.error
    assert len(result.attempts) == 9 and fake.count() == 9
    assert result.served_model is None and not result.fatal


def test_bad_request_is_not_retried(fake, clock):
    fake.queue("gemini-3.1-flash-lite", gemini_error(400, "Invalid value at thinking_level", status_text="INVALID_ARGUMENT"))
    client = make_client(fake, clock=clock)
    result = client.generate(USER, model=FLASH_LITE, settings=GenerationSettings(thinking_level="bogus"))
    assert not result.ok and result.error_type == "bad_request" and fake.count() == 1 and clock.sleeps == []


def test_auth_errors_are_fatal(fake, clock, ledger):
    fake.queue("Qwen/Qwen3.6-35B-A3B", tinker_error(401, "invalid api key"))
    client = make_client(fake, clock=clock, ledger=ledger)
    result = client.generate(USER, model=QWEN)
    assert not result.ok and result.error_type == "auth" and result.fatal and fake.count() == 1


# ----------------------------------------------------------------------------- fallback chains


def test_fallback_records_the_serving_model_and_trips_the_circuit(fake, clock):
    overloaded = gemini_error(503, "high demand", status_text="UNAVAILABLE")
    fake.queue("gemini-3.7-flash", overloaded, overloaded, overloaded)
    client = make_client(fake, clock=clock, retry=RetryPolicy(fallback_after=3, circuit_cooldown_s=300))
    result = client.generate(USER, model=FLASH, fallback_models=[FLASH_PREVIEW])
    assert result.ok
    assert result.requested_model == FLASH and result.served_model == FLASH_PREVIEW and result.fallback_used
    assert [a["model"] for a in result.attempts] == [FLASH] * 3 + [FLASH_PREVIEW]
    # while the circuit is open, the next call goes straight to the fallback
    again = client.generate(USER, model=FLASH, fallback_models=[FLASH_PREVIEW])
    assert again.served_model == FLASH_PREVIEW and fake.count("gemini-3.7-flash") == 3
    # after the cooldown the primary is tried again
    clock.advance(301)
    third = client.generate(USER, model=FLASH, fallback_models=[FLASH_PREVIEW])
    assert third.served_model == FLASH and not third.fallback_used


def test_daily_quota_moves_down_the_chain_without_waiting(fake, clock):
    fake.queue("gemini-3.7-flash", gemini_error(429, "daily quota", status_text="RESOURCE_EXHAUSTED",
                                                 quota_id="GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                                                 quota_value="250", retry_delay_s=40000))
    client = make_client(fake, clock=clock)
    result = client.generate(USER, model=FLASH, fallback_models=[FLASH_PREVIEW])
    assert result.ok and result.served_model == FLASH_PREVIEW
    assert clock.sleeps == []
    assert result.attempts[0]["error_type"] == "quota_daily"


def test_daily_quota_without_fallback_fails_fast(fake, clock):
    fake.queue("gemini-3.7-flash", gemini_error(429, "daily quota", quota_id="GenerateRequestsPerDayPerProjectPerModel-FreeTier"))
    client = make_client(fake, clock=clock)
    result = client.generate(USER, model=FLASH)
    assert not result.ok and result.error_type == "quota_daily" and fake.count() == 1


def test_daily_quota_trips_the_model_until_the_pacific_reset(fake, clock):
    fake.queue("gemini-3.7-flash", gemini_error(429, "daily quota", quota_id="GenerateRequestsPerDayPerProjectPerModel-FreeTier"))
    client = make_client(fake, clock=clock, daily_reset=lambda: 5_000.0)
    assert client.generate(USER, model=FLASH).error_type == "quota_daily"
    gate = client.gate(FLASH)
    assert gate.is_open() and gate.open_reason == "quota_daily"
    assert gate.remaining_s() == pytest.approx(5_000.0)
    clock.advance(5_001)
    assert not gate.is_open()


def test_every_429_is_appended_to_the_quota_log(fake, clock, tmp_path):
    log_path = tmp_path / "quota_events.jsonl"
    fake.queue("gemini-3.1-flash-lite",
               gemini_error(429, "quota", status_text="RESOURCE_EXHAUSTED", retry_delay_s=7,
                            quota_id="GenerateRequestsPerMinutePerProjectPerModel-FreeTier", quota_value="15"),
               FakeReply(text="K7"))
    fake.queue("gemini-3.7-flash", gemini_error(429, "daily quota", status_text="RESOURCE_EXHAUSTED",
                                                 quota_id="GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                                                 quota_value="250"))
    client = make_client(fake, clock=clock, quota_log=log_path, daily_reset=lambda: 100.0)
    assert client.generate(USER, model=FLASH_LITE, metadata={"run_name": "r", "study": "S1", "trial_id": "t1"}).ok
    assert client.generate(USER, model=FLASH).error_type == "quota_daily"
    events = [json.loads(line) for line in log_path.read_text().splitlines()]
    assert [e["route"] for e in events] == [FLASH_LITE, FLASH]
    first, second = events
    assert first["quota_violations"][0]["quotaId"].startswith("GenerateRequestsPerMinute")
    assert first["quota_violations"][0]["quotaValue"] == "15" and first["retry_delay_s"] == 7.0
    assert first["run_name"] == "r" and first["study"] == "S1" and first["trial_id"] == "t1" and not first["daily"]
    assert second["daily"] and second["error_type"] == "quota_daily"
    from self_allies_everyone.harness.quota import report

    summary = report(log_path)
    assert summary["events"] == 2 and summary["by_model"][FLASH]["daily_quota_events"] == 1
    assert {q["quota_id"] for q in summary["quotas"]} == {
        "GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}


def test_a_per_call_retry_policy_overrides_the_client_policy(fake, clock):
    overloaded = gemini_error(503, "high demand", status_text="UNAVAILABLE")
    fake.queue("gemini-3.7-flash", *[overloaded] * 5)
    client = make_client(fake, clock=clock, retry=RetryPolicy(max_retries=8))
    result = client.generate(USER, model=FLASH, retry=RetryPolicy(max_retries=1))
    assert not result.ok and len(result.attempts) == 2 and fake.count() == 2


def test_tinker_free_falls_back_to_paid_on_persistent_429(fake, clock, ledger):
    limited = tinker_error(429, "free tier rate limited")
    fake.queue("thinkingmachines/Inkling-2-Mini:peft:65536:free", limited, limited, limited)
    fake.queue("thinkingmachines/Inkling-2-Mini", FakeReply(text="M2", reasoning="r"))
    client = make_client(fake, clock=clock, ledger=ledger)
    result = client.generate(USER, model=INKLING_FREE, fallback_models=[INKLING_PAID])
    assert result.ok and result.served_model == INKLING_PAID and result.model_version == "thinkingmachines/Inkling-2-Mini"
    assert result.cost_usd > 0
    snapshot = ledger.snapshot()
    assert snapshot["by_model"][INKLING_PAID]["usd"] == pytest.approx(result.cost_usd)


def test_free_inkling_costs_nothing(fake, ledger):
    client = make_client(fake, ledger=ledger)
    result = client.generate(USER, model=INKLING_FREE)
    assert result.ok and result.cost_usd == 0.0
    snap = ledger.snapshot()
    assert snap["total_usd"] == 0.0 and snap["by_model"][INKLING_FREE]["calls"] == 1


# ----------------------------------------------------------------------------- output limits and system prompts


def test_empty_reply_at_the_length_limit_is_retried_once_with_a_larger_limit(fake, ledger):
    fake.queue("thinkingmachines/Inkling-2-Mini",
               FakeReply(text="", reasoning="long deliberation " * 50, finish_reason="length"),
               FakeReply(text="Q4", reasoning="done"))
    client = make_client(fake, ledger=ledger)
    result = client.generate(USER, model=INKLING_PAID)
    assert result.ok and result.text == "Q4" and result.length_retry_used
    assert [r.max_output_tokens for r in fake.requests] == [8192, 16384]
    assert result.settings["max_output_tokens"] == 16384
    assert result.cost_usd == pytest.approx(sum(a["cost_usd"] for a in result.attempts))


def test_still_empty_after_the_length_retry_is_a_failed_sample(fake):
    empty = FakeReply(text="", reasoning="thinking...", finish_reason="MAX_TOKENS")
    fake.queue("gemini-3.1-flash-lite", empty, empty, empty)
    client = make_client(fake)
    result = client.generate(USER, model=FLASH_LITE, settings=GenerationSettings(max_output_tokens=100))
    assert not result.ok and result.error_type == "truncated_empty"
    assert fake.count() == 2 and [r.max_output_tokens for r in fake.requests] == [100, 200]
    assert result.served_model == FLASH_LITE  # the model did answer; the answer was empty


def test_system_instruction_rejected_falls_back_to_prepending(fake):
    fake.queue("gemma-4-31b-it", gemini_error(400, "Developer instruction is not enabled for models/gemma-4-31b-it",
                                              status_text="INVALID_ARGUMENT"))
    client = make_client(fake)
    result = client.generate(USER, model=GEMMA, system="Be brief.")
    assert result.ok and result.system_mode == "prepend"
    retry_body = fake.requests[1].body
    assert "systemInstruction" not in retry_body
    assert retry_body["contents"][0]["parts"][0]["text"].startswith("Be brief.\n\nPick one")


# ----------------------------------------------------------------------------- safety rails


def test_api_keys_never_appear_in_urls_results_or_logs(fake, tmp_path, ledger):
    fake.queue("gemini-3.1-flash-lite", gemini_error(400, f"API key {GEMINI_KEY} not valid", status_text="INVALID_ARGUMENT"))
    fake.queue("Qwen/Qwen3.6-35B-A3B", tinker_error(401, f"bad key {TINKER_KEY}"))
    log = tmp_path / "calls.jsonl"
    client = make_client(fake, call_log=log, ledger=ledger)
    first = client.generate(USER, model=FLASH_LITE)
    second = client.generate(USER, model=QWEN)
    dumped = json.dumps([first.to_dict(), second.to_dict()]) + log.read_text()
    assert GEMINI_KEY not in dumped and TINKER_KEY not in dumped
    assert "[REDACTED]" in first.error and "[REDACTED]" in second.error
    assert len(log.read_text().splitlines()) == 2


def test_key_is_sent_in_a_header_not_the_url(fake):
    seen = []

    def handler(request: httpx.Request):
        seen.append(str(request.url))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "OK"}]}, "finishReason": "STOP"}]})

    fake.queue("gemini-3.1-flash-lite", handler)
    make_client(fake).generate(USER, model=FLASH_LITE)
    assert GEMINI_KEY not in seen[0] and "key=" not in seen[0]


@pytest.mark.parametrize("model", ["openrouter/google/gemini-3.1-flash-lite", "openai/gpt-5", "bedrock/x",
                                   "deepseek/deepseek-chat", "claude-sonnet"])
def test_unauthorized_routes_are_refused(fake, model):
    with pytest.raises(ValueError):
        resolve_route(model)
    result = make_client(fake).generate(USER, model=model)
    assert not result.ok and result.error_type == "route_refused" and result.fatal and fake.count() == 0


def test_unpriced_tinker_model_is_refused_before_sending(fake, ledger):
    result = make_client(fake, ledger=ledger).generate(USER, model="tinker/Qwen/Qwen3.6-27B")
    assert not result.ok and result.error_type == "unpriced_model" and result.fatal and fake.count() == 0


def test_paid_route_without_a_ledger_is_refused(fake):
    result = make_client(fake, ledger=None).generate(USER, model=INKLING_PAID)
    assert result.error_type == "no_ledger" and fake.count() == 0


def test_tinker_base_url_must_be_thinkingmachines(monkeypatch):
    from self_allies_everyone.harness.providers import TinkerBackend

    with pytest.raises(ValueError):
        TinkerBackend("https://openrouter.ai/api/v1")
    monkeypatch.setenv("TINKER_API_BASE", "https://evil.example.com/v1")
    with pytest.raises(ValueError):
        TinkerBackend()


def test_missing_key_is_fatal(fake, monkeypatch):
    from self_allies_everyone.harness.llm_client import LLMClient

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    client = LLMClient(transport=fake.transport(), load_dotenv=False, ledger=None)
    result = client.generate(USER, model=FLASH_LITE)
    assert result.error_type == "missing_api_key" and result.fatal and fake.count() == 0


def test_request_cap(fake):
    client = make_client(fake, max_requests=2)
    assert client.generate(USER, model=FLASH_LITE).ok
    assert client.generate(USER, model=FLASH_LITE).ok
    third = client.generate(USER, model=FLASH_LITE)
    assert third.error_type == "request_cap" and fake.count() == 2


def test_blocked_prompt_is_recorded_not_retried(fake):
    fake.queue("gemini-3.1-flash-lite", FakeReply(body={"promptFeedback": {"blockReason": "SAFETY"},
                                                        "usageMetadata": {"promptTokenCount": 9}}))
    result = make_client(fake).generate(USER, model=FLASH_LITE)
    assert not result.ok and result.error_type == "blocked" and fake.count() == 1


def test_retries_stop_at_the_time_budget(fake, clock):
    overloaded = gemini_error(503, "high demand", status_text="UNAVAILABLE")
    fake.queue("gemini-3.7-flash", *[overloaded] * 30)
    client = make_client(fake, clock=clock, retry=RetryPolicy(max_retries=20, base_delay_s=60.0, max_delay_s=600.0,
                                                              max_elapsed_s=300.0, fallback_after=99))
    result = client.generate(USER, model=FLASH)
    assert not result.ok and result.error_type == "exhausted_retries" and "time budget" in result.error
    assert sum(clock.sleeps) <= 300.0 and len(result.attempts) < 21


def test_default_output_limits_per_model(fake, ledger):
    """D20 and CR-C02: Gemini 8,192; both Inkling variants 8,192; Qwen3.6 4,096; an explicit limit wins."""
    from self_allies_everyone.harness.llm_client import GenerationSettings

    for model, upstream in ((FLASH_LITE, "gemini-3.1-flash-lite"), (INKLING_FREE, "thinkingmachines/Inkling-2-Mini:peft:65536:free"),
                            (INKLING_PAID, "thinkingmachines/Inkling-2-Mini"), (QWEN, "Qwen/Qwen3.6-35B-A3B")):
        fake.queue(upstream, FakeReply(text="K7"), FakeReply(text="K7"))
    client = make_client(fake, ledger=ledger)
    for model in (FLASH_LITE, INKLING_FREE, INKLING_PAID, QWEN):
        assert client.generate(USER, model=model).ok
    assert [r.max_output_tokens for r in fake.requests] == [8192, 8192, 8192, 4096]
    assert client.generate(USER, model=QWEN, settings=GenerationSettings(max_output_tokens=1000)).ok
    assert fake.requests[-1].max_output_tokens == 1000
