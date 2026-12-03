from __future__ import annotations

import json
import stat
from pathlib import Path
from typing import Any

import pytest

from experiments.usage import (
    CostAccountingUnavailableError,
    CostBudget,
    CostBudgetExceededError,
    make_llm_usage_recorder,
    normalize_llm_usage,
)


def _recorder(tmp_path: Path, budget: CostBudget):
    return make_llm_usage_recorder(
        records=[],
        journal_path=tmp_path / "llm_usage.jsonl",
        invocation_id="invocation",
        episode_id="episode",
        episode_index=0,
        actor="alice",
        phase="task",
        round_idx=None,
        attempt_idx=0,
        budget=budget,
    )


def test_budget_stops_after_recording_the_call_that_crossed_cap(tmp_path: Path) -> None:
    budget = CostBudget(limit_usd=1.0, spent_usd=0.8)
    recorder = _recorder(tmp_path, budget)

    with pytest.raises(CostBudgetExceededError, match="last call"):
        recorder(
            {
                "response_status": "accepted",
                "cost_usd": 0.25,
                "cost_usd_source": "endpoint_reported",
            }
        )

    assert budget.spent_usd == pytest.approx(1.05)
    rows = (tmp_path / "llm_usage.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1
    assert json.loads(rows[0])["cost_usd"] == 0.25


def test_budget_refuses_unpriced_successful_calls(tmp_path: Path) -> None:
    recorder = _recorder(tmp_path, CostBudget(limit_usd=1.0))

    with pytest.raises(CostAccountingUnavailableError, match="no billed"):
        recorder({"response_status": "accepted", "cost_usd": None})


def test_budget_accepts_explicit_nonbillable_context_rejection(tmp_path: Path) -> None:
    budget = CostBudget(limit_usd=1.0)
    recorder = _recorder(tmp_path, budget)

    recorder(
        {
            "response_status": "error_context_window_rejected",
            "cost_usd": 0.0,
            "cost_usd_source": "nonbillable_context_rejection",
        }
    )

    assert budget.spent_usd == 0.0


def _openrouter_no_response(**overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "requested_model": "openrouter/google/gemini-3.1-flash-lite",
        "response_status": "error_retryable",
        "error_category": "transient_llm_error",
        "error_message": "litellm.APIError: APIError: OpenrouterException - "
        "Server disconnected without sending a response.",
        "cost_usd": None,
        "cost_usd_source": "unavailable",
        "cost_usd_list_rate": None,
        "raw_usage": {},
        "input_tokens": None,
        "output_tokens": None,
        "provider_output_tokens": None,
        "total_tokens": None,
        "reasoning_tokens": None,
    }
    record.update(overrides)
    return record


def test_budget_counts_openrouter_no_response_failure_as_free(tmp_path: Path) -> None:
    budget = CostBudget(limit_usd=1.0)
    _recorder(tmp_path, budget)(_openrouter_no_response())
    assert budget.spent_usd == 0.0


def test_budget_replays_openrouter_no_response_failure_on_resume(tmp_path: Path) -> None:
    journal = tmp_path / "llm_usage.jsonl"
    journal.write_text(
        json.dumps({"cost_usd": 0.25, "cost_usd_source": "endpoint_reported", "cost_usd_list_rate": 0.25})
        + "\n"
        + json.dumps(_openrouter_no_response())
        + "\n",
        encoding="utf-8",
    )
    assert CostBudget.from_journal(1.0, journal).spent_usd == pytest.approx(0.25)


@pytest.mark.parametrize(
    "overrides",
    [
        {"requested_model": "gemini/gemini-3.1-flash-lite"},
        {"requested_model": "tinker/Qwen/Qwen3.8-27B"},
        {"error_message": "litellm.APIError: Internal server error"},
        {"error_category": "transient_rate_limit"},
        {"response_status": "error_non_retryable"},
        {"input_tokens": 1200},
        {"raw_usage": {"prompt_tokens": 1200}},
    ],
)
def test_budget_still_rejects_other_unpriced_failures(
    tmp_path: Path, overrides: dict[str, Any]
) -> None:
    budget = CostBudget(limit_usd=1.0)
    with pytest.raises(CostAccountingUnavailableError, match="no billed"):
        _recorder(tmp_path, budget)(_openrouter_no_response(**overrides))


@pytest.mark.parametrize(
    "response_status",
    [
        "empty_no_choices",
        "empty_no_content_or_tool_calls",
        "error_content_policy",
        "error_retryable",
    ],
)
def test_budget_refuses_unpriced_calls_even_without_accepted_content(
    tmp_path: Path, response_status: str
) -> None:
    recorder = _recorder(tmp_path, CostBudget(limit_usd=1.0))

    with pytest.raises(CostAccountingUnavailableError, match="no billed"):
        recorder({"response_status": response_status, "cost_usd": None})


@pytest.mark.parametrize("invalid_cost", [float("nan"), float("inf"), -0.01])
@pytest.mark.parametrize("response_status", ["accepted", "error_retryable"])
def test_budget_refuses_non_finite_or_negative_costs(
    tmp_path: Path, invalid_cost: float, response_status: str
) -> None:
    recorder = _recorder(tmp_path, CostBudget(limit_usd=1.0))

    with pytest.raises(CostAccountingUnavailableError, match="no billed"):
        recorder(
            {
                "response_status": response_status,
                "cost_usd": invalid_cost,
                "cost_usd_source": "endpoint_reported",
            }
        )


def test_failed_call_without_usage_is_not_assumed_free() -> None:
    usage = normalize_llm_usage(
        response=None,
        requested_model="openai/test-model",
        call_failed=True,
    )

    assert usage["cost_usd"] is None
    assert usage["cost_usd_source"] == "unavailable"
    assert usage["response_model"] == "openai/test-model"
    assert usage["response_model_source"] == "requested-fallback"


@pytest.mark.parametrize("reported_model", [None, "", "   ", 123])
def test_response_model_fallback_is_explicit(reported_model: object) -> None:
    usage = normalize_llm_usage(
        {"model": reported_model},
        requested_model="openai/requested-model",
    )

    assert usage["response_model"] == "openai/requested-model"
    assert usage["response_model_source"] == "requested-fallback"


def test_provider_response_model_is_distinguished_from_fallback() -> None:
    usage = normalize_llm_usage(
        {"model": "provider/model-revision"},
        requested_model="openai/requested-model",
    )

    assert usage["response_model"] == "provider/model-revision"
    assert usage["response_model_source"] == "provider"


def test_budget_resume_includes_prior_invocations(tmp_path: Path) -> None:
    journal = tmp_path / "llm_usage.jsonl"
    journal.write_text(
        "\n".join(
            [
                json.dumps({"response_status": "accepted", "cost_usd": 0.1}),
                json.dumps({"response_status": "accepted", "cost_usd": 0.2}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    budget = CostBudget.from_journal(1.0, journal)
    assert budget.spent_usd == pytest.approx(0.3)

    budget.spent_usd = 1.0
    with pytest.raises(CostBudgetExceededError, match="cap reached"):
        budget.check_before_call()


def test_usage_journal_is_owner_only(tmp_path: Path) -> None:
    recorder = _recorder(tmp_path, CostBudget(limit_usd=1.0))

    recorder(
        {
            "response_status": "accepted",
            "cost_usd": 0.1,
            "cost_usd_source": "endpoint_reported",
        }
    )

    mode = stat.S_IMODE((tmp_path / "llm_usage.jsonl").stat().st_mode)
    assert mode == 0o600


def test_usage_journal_refuses_to_follow_a_symlink(tmp_path: Path) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_text("do not append", encoding="utf-8")
    (tmp_path / "llm_usage.jsonl").symlink_to(victim)
    recorder = _recorder(tmp_path, CostBudget(limit_usd=1.0))

    with pytest.raises(OSError):
        recorder(
            {
                "response_status": "accepted",
                "cost_usd": 0.1,
                "cost_usd_source": "endpoint_reported",
            }
        )

    assert victim.read_text(encoding="utf-8") == "do not append"
