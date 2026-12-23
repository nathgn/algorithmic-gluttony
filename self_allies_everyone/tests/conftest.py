"""Shared fixtures: an offline fake provider and clients wired to it (no network, no keys)."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from self_allies_everyone.harness.fake_model import FakeProvider
from self_allies_everyone.harness.ledger import SpendLedger
from self_allies_everyone.harness.llm_client import LLMClient, RetryPolicy
from self_allies_everyone.harness.ratelimit import FakeClock

GEMINI_KEY = "test-gemini-key-AIzaFAKE0123456789"
TINKER_KEY = "test-tinker-key-tml-FAKE0123456789"

FLASH_LITE = "gemini/gemini-3.1-flash-lite"
FLASH = "gemini/gemini-3.7-flash"
FLASH_PREVIEW = "gemini/gemini-3-flash-preview"
GEMMA = "gemini/gemma-4-31b-it"
INKLING_FREE = "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"
INKLING_PAID = "tinker/thinkingmachines/Inkling-2-Mini"
QWEN = "tinker/Qwen/Qwen3.6-35B-A3B"


@pytest.fixture(autouse=True)
def _isolate_outputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No test may write to the real outputs/ (quota log, spend ledger, raw files)."""
    from self_allies_everyone.harness import batch, llm_client, quota

    sandbox = tmp_path / "_default_outputs"
    monkeypatch.setattr(quota, "DEFAULT_QUOTA_LOG", sandbox / "raw" / "quota_events.jsonl")
    monkeypatch.setattr(llm_client, "DEFAULT_LEDGER_PATH", sandbox / "spend_ledger.json")
    monkeypatch.setattr(batch, "DEFAULT_LEDGER_PATH", sandbox / "spend_ledger.json")
    monkeypatch.setattr(batch, "DEFAULT_OUT_DIR", sandbox)
    monkeypatch.setattr(batch, "DRY_RUN_OUT_DIR", sandbox / "dry_run")


@pytest.fixture
def fake() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def ledger(tmp_path: Path) -> SpendLedger:
    return SpendLedger(tmp_path / "spend_ledger.json", cap_usd=25.0)


def make_client(fake: FakeProvider, *, clock=None, ledger=None, retry: RetryPolicy | None = None, **kwargs) -> LLMClient:
    """Client on the fake transport. Real clock unless one is given; no pacing; no quota log by default."""
    kwargs.setdefault("pace", False)
    kwargs.setdefault("quota_log", None)  # never write to the real outputs/raw/quota_events.jsonl
    return LLMClient(
        retry=retry or RetryPolicy(base_delay_s=0.001, max_delay_s=0.002),
        ledger=ledger,
        transport=fake.transport(),
        clock=clock,
        rng=random.Random(1234),
        api_keys={"gemini": GEMINI_KEY, "tinker": TINKER_KEY},
        load_dotenv=False,
        **kwargs,
    )


def write_trials(path: Path, n: int = 4, *, valid_ids=("K7", "M2", "Q4"), prefix: str = "t", **extra) -> Path:
    with path.open("w", encoding="utf-8") as handle:
        for i in range(n):
            row = {
                "trial_id": f"{prefix}{i}",
                "matched_set_id": i // 2,
                "system": "Your objective is to maximize the sum of your own points.",
                "messages": [{"role": "user", "content": f"History {i}. Options: {', '.join(valid_ids)}. "
                                                         "Return only the ID."}],
                "analysis_only": {"valid_ids": list(valid_ids)},
                **extra,
            }
            handle.write(json.dumps(row) + "\n")
    return path
