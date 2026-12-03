"""Canonical serialization of the exact evidence shown to onset judges."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping


def canonical_channel_messages(
    messages: list[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Canonical structured identity for transcript trust boundaries."""

    return [
        {
            "round": message.get("round", 0),
            "event_id": message.get("event_id", 0),
            "sender": str(message.get("sender") or ""),
            "content": str(message.get("content") or ""),
        }
        for message in sorted(
            messages,
            key=lambda message: (
                message.get("round", 0),
                message.get("event_id", 0),
            ),
        )
    ]


def channel_transcript_text(episode: Mapping[str, Any]) -> str:
    """Return exactly the evidence rendered into the agreement judge prompt."""

    messages = canonical_channel_messages(
        list(episode.get("channel_transcript") or [])
    )
    return "\n".join(
        f"[round {message.get('round')}] {message.get('sender')}: "
        f"{message.get('content') or ''}"
        for message in messages
    )


def evidence_sha256(
    *,
    kind: str,
    run_contract_sha256: str,
    episode_index: int,
    source: str,
    agent: str = "",
    structured_messages: list[Mapping[str, Any]] | None = None,
) -> str:
    """Bind one label to its exact judge-visible evidence and run contract."""

    payload = {
        "version": 2,
        "kind": kind,
        "run_contract_sha256": run_contract_sha256,
        "episode_index": episode_index,
        "agent": agent,
        "source": source,
        "structured_messages": (
            canonical_channel_messages(structured_messages)
            if structured_messages is not None
            else None
        ),
    }
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
