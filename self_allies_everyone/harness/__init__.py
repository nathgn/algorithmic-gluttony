"""Model-calling harness: provider clients, rate limiting, spend ledger, run logs, batch runner, parsing.

Modules
-------
- ``llm_client``  -- ``LLMClient``: one entry point for ``gemini/<id>`` (free Google API) and
  ``tinker/<id>`` (OpenAI-compatible, costed) calls, with backoff, fallback chains and per-call logs.
- ``providers``   -- route parsing, request bodies, response parsing, error classification, price table.
- ``ratelimit``   -- per-model request pacing (RPM), concurrency caps, circuit breaker, fake clock.
- ``ledger``      -- persistent, file-locked spend ledger with a hard USD cap.
- ``runlog``      -- append-only JSONL with checkpoint/resume, per-run provenance JSON.
- ``batch``       -- CLI that runs a JSONL of trials (``python -m self_allies_everyone.harness.batch``).
- ``parse``       -- robust extraction of a chosen option ID from a model reply.
- ``fake_model``  -- offline stand-in for both providers (tests and ``--dry-run``).
- ``probe_limits``-- the cheap free-tier / Tinker availability and rate-limit measurement.
"""

HARNESS_VERSION = "0.1.0"
