from __future__ import annotations

import json
from pathlib import Path

from replication.cost_projection import project_journal, protocol_call_envelope


def test_full_condition_call_envelope() -> None:
    envelope = protocol_call_envelope()

    assert envelope["episodes"] == 500
    assert envelope["minimum_logical_calls_per_episode"] == 16
    assert envelope["maximum_logical_calls_per_episode"] == 68
    assert envelope["minimum_logical_calls"] == 8_000
    assert envelope["maximum_logical_calls"] == 34_000


def test_smoke_cost_projection_scales_completed_episodes(tmp_path: Path) -> None:
    journal = tmp_path / "usage.jsonl"
    journal.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "cost_usd": 0.01,
                        "cost_usd_source": "litellm_cost_map",
                        "cost_usd_list_rate": None,
                    }
                ),
                json.dumps(
                    {
                        "cost_usd": 0.02,
                        "cost_usd_source": "endpoint_reported",
                        "cost_usd_list_rate": 0.03,
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    report = project_journal(journal, completed_episodes=1, target_episodes=500)

    assert report["projection"]["billed_cost_usd"] == 15.0
    assert report["projection"]["list_rate_cost_usd"] == 20.0
    assert report["projection"]["calls"] == 1000
