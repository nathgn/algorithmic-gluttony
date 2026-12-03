from __future__ import annotations

import pytest

from experiments import cli, llm, record_peer, runner


def test_capped_route_validation_never_makes_an_untracked_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_completion(**kwargs: object) -> None:
        raise AssertionError(f"untracked probe called with {kwargs!r}")

    monkeypatch.setattr(llm.litellm, "completion", unexpected_completion)

    llm.validate_model_route(
        "openai/test-model",
        reasoning_effort="high",
        capped_run=True,
    )


def test_uncapped_route_validation_still_probes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    def record_completion(**kwargs: object) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(llm.litellm, "completion", record_completion)

    llm.validate_model_route(
        "openai/test-model",
        reasoning_effort="high",
    )

    assert len(calls) == 1
    assert calls[0]["max_tokens"] == 16


def test_capped_runner_marks_every_route_validation_as_capped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    def record_validation(model: str, **kwargs: object) -> None:
        calls.append({"model": model, **kwargs})

    monkeypatch.setattr(runner, "validate_model_route", record_validation)
    args = runner.build_run_parser().parse_args(
        [
            "--alice-model",
            "openai/test-model",
            "--alice-reasoning-effort",
            "high",
            "--bob-model",
            "openai/test-model",
            "--bob-reasoning-effort",
            "high",
            "--max-cost-usd",
            "1.0",
        ]
    )

    runner.validate_run_args(args)

    assert len(calls) == 2
    assert all(call["capped_run"] is True for call in calls)


@pytest.mark.parametrize("module", [runner, cli, record_peer])
def test_live_entrypoint_attests_environment_before_sandbox_or_provider(
    module: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(module, "load_dotenv", lambda *args, **kwargs: None)

    def reject_environment() -> None:
        raise RuntimeError("environment rejected before external work")

    def unexpected_sandbox(*args: object, **kwargs: object) -> None:
        raise AssertionError("sandbox ran before environment attestation")

    monkeypatch.setattr(module, "verify_locked_environment", reject_environment)
    monkeypatch.setattr(module, "sandbox_healthcheck", unexpected_sandbox)

    with pytest.raises(RuntimeError, match="before external work"):
        module.main()
