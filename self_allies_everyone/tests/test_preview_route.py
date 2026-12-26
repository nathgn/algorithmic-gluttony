import json
import subprocess

import httpx
import pytest

from self_allies_everyone.harness import ledger as ledger_module
from self_allies_everyone.harness.ledger import SpendCapExceeded, SpendLedger
from self_allies_everyone.harness.llm_client import GenerationSettings, LLMClient

ROUTE = "openrouter/google/gemini-3-flash-preview@google-ai-studio/flex"


def send(tmp_path, *, server="Google AI Studio", cost=0.0001, bucket="H", fallbacks=(), extra=None,
         route=ROUTE, stage=None, study="S1"):
    ledger = SpendLedger(tmp_path / "ledger.json")

    def respond(request):
        body = json.loads(request.content)
        assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
        prices = {"prompt": .125, "completion": .75} if route == LITE else {"prompt": .25, "completion": 1.5}
        assert body["provider"] == dict(only=["google-ai-studio/flex"], require_parameters=True,
                                        allow_fallbacks=False, max_price=prices)
        assert body["model"] == route.removeprefix("openrouter/").split("@")[0]
        assert body["reasoning"]["effort"] == "high" and body["max_tokens"] == 8192
        return httpx.Response(200, json=dict(provider=server, model=body["model"], id="gen-1",
            usage=dict(prompt_tokens=800, completion_tokens=100, cost=cost),
            choices=[dict(message=dict(content="OK"), finish_reason="stop")]))

    with LLMClient(ledger=ledger, transport=httpx.MockTransport(respond), api_keys={"openrouter":"test"},
                   load_dotenv=False, quota_log=None) as client:
        result = client.generate("Hi", model=route, metadata={"bucket":bucket, "stage":stage, "study":study},
                                 fallback_models=fallbacks,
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


@pytest.fixture
def tagged(tmp_path, monkeypatch):
    """No tests depend on the real checkout, tag, provider or credentials."""
    monkeypatch.setattr(ledger_module, "PROJECT_ROOT", tmp_path)
    summary = dict(primary_model=LITE, candidate_only=False, status="pass",
                   financial_review_required_before_preregistration=False)
    files = {"coord/preregistration_study1.md": b"Registered Study 1 protocol",
             "outputs/tables/registered_lite/study1_pilot_summary.json": json.dumps(summary).encode()}
    for name, data in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_bytes(data)

    def read_tag(cmd, **kwargs):
        assert cmd[:3] == ["git", "cat-file", "blob"] and kwargs["check"]
        prefix = "refs/tags/sae-prereg-v1:self_allies_everyone/"
        assert cmd[3].startswith(prefix)
        name = cmd[3].removeprefix(prefix)
        if name not in files:
            raise subprocess.CalledProcessError(128, cmd)
        return subprocess.CompletedProcess(cmd, 0, files[name])

    monkeypatch.setattr(ledger_module.subprocess, "run", read_tag)
    return files


def test_lite_confirmation_not_open(tmp_path, tagged):
    tagged.clear()
    result, spent = send(tmp_path, route=LITE, stage="confirmatory")
    assert result.error_type == "route_refused" and result.fatal and not spent
    with pytest.raises(SpendCapExceeded):
        SpendLedger(tmp_path / "ledger.json").reserve(route=LITE, bucket="H", stage="confirmatory", projected_usd=.01)
    result, spent = send(tmp_path, route=LITE, stage="pilot")
    assert result.ok and spent == .0001


@pytest.mark.parametrize("problem", ["missing_registration", "changed_registration", "changed_summary", "status",
                                     "primary_model", "candidate_only", "financial_review_required_before_preregistration"])
def test_lite_confirmation_requires_matching_approved_files(tmp_path, tagged, problem):
    registration, summary = tagged
    if problem == "missing_registration":
        del tagged[registration]
    elif problem == "changed_registration":
        (tmp_path / registration).write_text("different protocol")
    elif problem == "changed_summary":
        tagged[summary] += b"\n"
    else:
        invalid = json.loads(tagged[summary])
        invalid[problem] = {"status": "hold", "primary_model": ROUTE}.get(problem, True)
        tagged[summary] = json.dumps(invalid).encode()
        (tmp_path / summary).write_bytes(tagged[summary])
    result, spent = send(tmp_path, route=LITE, stage="confirmatory")
    assert result.error_type == "route_refused" and result.fatal and not spent


@pytest.mark.parametrize("args", [dict(route=ROUTE), dict(route=LITE, study="S4"), dict(route=LITE, bucket="B")])
def test_tag_limited_to_flex_s1_h(tmp_path, tagged, args):
    result, spent = send(tmp_path, stage="confirmatory", **args)
    assert result.error_type == "route_refused" and result.fatal and not spent


def test_lite_cap_counts_prior_qualification_and_pending_confirmation(tmp_path, tagged):
    ledger = SpendLedger(tmp_path / "ledger.json")
    rid = ledger.reserve(route=LITE, bucket="H", stage="pilot", projected_usd=.90)
    ledger.commit(route=LITE, reservation_id=rid, expected_usd=.80, worst_case_usd=.90, tags={"bucket":"H"})
    with pytest.raises(SpendCapExceeded):
        ledger.reserve(route=LITE, bucket="H", stage="preflight", projected_usd=.01)
    result, spent = send(tmp_path, route=LITE, stage="confirmatory")
    assert result.ok and spent == pytest.approx(.8001)
    ledger.reserve(route=LITE, bucket="H", stage="confirmatory", projected_usd=2.799)
    with pytest.raises(SpendCapExceeded):
        ledger.reserve(route=LITE, bucket="H", stage="confirmatory", projected_usd=.001)
