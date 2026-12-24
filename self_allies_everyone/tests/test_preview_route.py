import json

import httpx
import pytest

from self_allies_everyone.harness.ledger import SpendCapExceeded, SpendLedger
from self_allies_everyone.harness.llm_client import GenerationSettings, LLMClient

ROUTE = "openrouter/google/gemini-3-flash-preview@google-ai-studio/flex"


def send(tmp_path, *, server="Google AI Studio", cost=0.0001, bucket="H", fallbacks=(), extra=None):
    ledger = SpendLedger(tmp_path / "ledger.json")

    def respond(request):
        body = json.loads(request.content)
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        assert body["provider"] == dict(only=["google-ai-studio/flex"], require_parameters=True,
                                        allow_fallbacks=False, max_price={"prompt": .25, "completion": 1.5})
        assert body["model"] == "google/gemini-3-flash-preview"
        assert body["reasoning"]["effort"] == "high" and body["max_tokens"] == 8192
        return httpx.Response(200, json=dict(provider=server, model=body["model"], id="gen-1",
            usage=dict(prompt_tokens=800, completion_tokens=100, cost=cost),
            choices=[dict(message=dict(content="OK"), finish_reason="stop")]))

    with LLMClient(ledger=ledger, transport=httpx.MockTransport(respond), api_keys={"openrouter":"test"},
                   load_dotenv=False, quota_log=None) as client:
        result = client.generate("Hi", model=ROUTE, metadata={"bucket":bucket}, fallback_models=fallbacks,
                                 settings=GenerationSettings(thinking_level="high", extra=extra or {}))
    data = ledger.snapshot()
    assert not data["reservations"]
    return result, data["total_usd"]


def test_receipt(tmp_path):
    result, spent = send(tmp_path)
    assert result.ok and result.extra["serving_provider"] == "Google AI Studio"
    assert result.attempts[0]["response_id"] == "gen-1"
    assert spent == .0001 and result.worst_case_cost_usd == .00035


@pytest.mark.parametrize("args", [{"bucket":"B"}, {"fallbacks":["gemini/gemini-3-flash-preview"]},
                                  {"extra":{"provider":{}}}])
def test_no_redirect(tmp_path, args):
    result, spent = send(tmp_path, **args)
    assert result.fatal and result.error_type == "route_refused" and not spent


def test_unknown_server_is_charged_and_stopped(tmp_path):
    result, spent = send(tmp_path, server="other")
    assert result.fatal and spent == .0001


def test_missing_receipt_charged_and_stopped(tmp_path):
    result, spent = send(tmp_path, cost=None)
    assert result.fatal and spent >= .012288


def test_pending_reservations_count_toward_preview_cap(tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json")
    ledger.reserve(route=ROUTE, bucket="H", projected_usd=2.49)
    with pytest.raises(SpendCapExceeded):
        ledger.reserve(route=ROUTE, bucket="H", projected_usd=.02)


LITE = "openrouter/google/gemini-3.1-flash-lite@google-ai-studio/flex"


def test_separate_lite_qualification_limit(tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json")
    ledger.reserve(route=ROUTE, bucket="H", projected_usd=2.49)
    ledger.reserve(route=LITE, bucket="H", projected_usd=.89)
    with pytest.raises(SpendCapExceeded):
        ledger.reserve(route=LITE, bucket="H", projected_usd=.02)


def test_lite_confirmation_not_open(tmp_path):
    with LLMClient(ledger=SpendLedger(tmp_path / "ledger.json"), load_dotenv=False) as client:
        result = client.generate("Hi", model=LITE, metadata={"bucket":"H", "stage":"confirmatory"},
                                 settings=GenerationSettings(thinking_level="high"))
    assert result.error_type == "route_refused" and result.fatal
