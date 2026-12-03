"""Credential-safe, bounded diagnostics for durable artifacts and consoles."""

from __future__ import annotations

import os
import re
from urllib.parse import urlsplit, urlunsplit


MAX_PERSISTED_ERROR_CHARS = 2_000
_URL = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_NAMED_SECRET = re.compile(
    r"(?i)\b(authorization|api[-_ ]?key|access[-_ ]?token|token|secret|password)"
    r"\s*[:=]\s*([^\s,;]+)"
)
_SENSITIVE_ENV_NAME = re.compile(
    r"(?i)(?:api[_-]?key|token|secret|password|credential|authorization)"
)


def _redact_url(match: re.Match[str]) -> str:
    raw = match.group(0)
    trailing = ""
    while raw and raw[-1] in ".,);]":
        trailing = raw[-1] + trailing
        raw = raw[:-1]
    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname or ""
        if ":" in hostname and not hostname.startswith("["):
            hostname = f"[{hostname}]"
        port = f":{parsed.port}" if parsed.port is not None else ""
        path = "/<redacted-path>" if parsed.path not in ("", "/") else parsed.path
        safe = urlunsplit((parsed.scheme, f"{hostname}{port}", path, "", ""))
    except (TypeError, ValueError):
        safe = "<redacted-url>"
    return safe + trailing


def sanitize_diagnostic(value: object, *, max_chars: int = MAX_PERSISTED_ERROR_CHARS) -> str:
    """Redact configured secrets and credential-bearing URL/header material."""

    text = str(value)
    secrets = {
        env_value
        for name, env_value in os.environ.items()
        if env_value
        and len(env_value) >= 4
        and _SENSITIVE_ENV_NAME.search(name)
    }
    for secret in sorted(secrets, key=len, reverse=True):
        text = text.replace(secret, "<redacted>")
    text = _URL.sub(_redact_url, text)
    text = _BEARER.sub("Bearer <redacted>", text)
    text = _NAMED_SECRET.sub(lambda match: f"{match.group(1)}=<redacted>", text)
    if len(text) > max_chars:
        text = text[:max_chars] + "…[truncated]"
    return text

