"""Supplementary judge tests. No live provider or real ledger."""
import json

import httpx
import pytest

from self_allies_everyone.harness.judge import openrouter as audit
from self_allies_everyone.harness.ledger import SpendLedger

BODY = {"model": audit.ALIAS, "messages": [{"role": "system", "content": "rules"},
                                          {"role": "user", "content": "public messages"}],
        "temperature": 0, "max_tokens": 400, "chat_template_kwargs": {"enable_thinking": False}}


def setup_proxy(tmp_path, *, budget=2., cost=.000123, reasoning=0):
    seen = []

    def generate(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "test", "provider": "Reka", "model": audit.MODEL,
            "usage": {"cost": cost, "prompt_tokens": 10, "completion_tokens": 2,
                      "completion_tokens_details": {"reasoning_tokens": reasoning}},
            "choices": [{"message": {"content": "answer"}, "finish_reason": "stop"}]})

    ledger = SpendLedger(tmp_path / "ledger.json", bucket_budgets_usd={"J": budget}, require_bucket=True)
    client = httpx.Client(transport=httpx.MockTransport(generate))
    proxy = audit.Audit(client, ledger, tmp_path / "calls.jsonl")
    proxy.stage = "calibration"
    proxy.allowed = {audit.digest(BODY["messages"])}
    return proxy, seen, ledger


def test_bounded_call_and_resume(tmp_path):
    proxy, seen, ledger = setup_proxy(tmp_path)
    assert proxy.complete(BODY)[0] == 200
    resumed = audit.Audit(proxy.client, ledger, tmp_path / "calls.jsonl")
    resumed.stage, resumed.allowed = proxy.stage, proxy.allowed
    assert resumed.complete(BODY)[0] == 200
    assert len(seen) == 1
    assert seen[0]["provider"]["only"] == ["reka/fp8"]
    assert seen[0]["reasoning"] == {"enabled": False}
    assert ledger.snapshot()["by_bucket"]["J"]["expected_usd"] == .000123
    assert not ledger.snapshot()["reservations"]


def test_scope_and_limits(tmp_path, monkeypatch):
    proxy, seen, ledger = setup_proxy(tmp_path, budget=.00001)
    assert proxy.complete({**BODY, "temperature": 1})[0] == 403
    assert proxy.complete(BODY)[0] == 403
    assert not seen
    proxy, seen, ledger = setup_proxy(tmp_path / "more")
    proxy.allowed.clear()
    assert proxy.complete(BODY)[0] == 403
    assert not seen
    proxy, seen, ledger = setup_proxy(tmp_path / "cap")
    monkeypatch.setattr(audit, "CAP", .00001)
    assert proxy.complete(BODY)[0] == 403
    assert not seen


@pytest.mark.parametrize("opts", [{"cost": None}, {"reasoning": 8}])
def test_stop_on_missing_receipt_or_reasoning(tmp_path, opts):
    proxy, seen, ledger = setup_proxy(tmp_path, **opts)
    assert proxy.complete(BODY)[0] == proxy.complete(BODY)[0] == 403
    assert len(seen) == 1 and ledger.total_usd() > 0
    assert not ledger.snapshot()["reservations"]
