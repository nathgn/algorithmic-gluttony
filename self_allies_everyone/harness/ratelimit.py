"""Per-model request pacing, concurrency caps and circuit breaking.

Quotas on both providers are enforced per model, so every model route gets its own
``ModelGate``:

* a GCRA ("virtual scheduling") limiter that spaces request starts ``60 / rpm`` seconds
  apart. With the default burst of 1, no 60-second window ever holds more than ``rpm``
  starts. ``penalize()`` pushes every later start back after a 429, so one rate-limited
  worker slows the whole pool instead of each worker discovering the limit separately;
* a bounded semaphore that caps requests in flight. The pacing slot is reserved while
  the semaphore is held, so a queue of blocked workers cannot burst when a slot frees;
* a circuit breaker the client trips when a model is persistently unavailable, so later
  calls go straight to the next model of a fallback chain until the cooldown ends.

All waiting goes through a ``Clock`` so tests can use ``FakeClock`` and never sleep.
"""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Iterator


class Clock:
    """Real time."""

    def monotonic(self) -> float:
        return time.monotonic()

    def wall_time(self) -> float:
        """Calendar quotas expire even while the host is suspended."""
        return time.time()

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


class FakeClock(Clock):
    """Deterministic clock for tests: ``sleep`` advances time instantly and is recorded."""

    def __init__(self, start: float = 1_000.0) -> None:
        self._now = float(start)
        self._lock = threading.Lock()
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        with self._lock:
            return self._now

    def wall_time(self) -> float:
        return self.monotonic()

    def sleep(self, seconds: float) -> None:
        with self._lock:
            self.sleeps.append(float(seconds))
            if seconds > 0:
                self._now += float(seconds)

    def advance(self, seconds: float) -> None:
        with self._lock:
            self._now += float(seconds)


@dataclass(frozen=True)
class ModelLimits:
    """Client-side limits for one model route.

    ``rpm`` is request starts per minute (``None`` means unpaced; 429 penalties still
    apply). ``max_concurrency`` caps requests in flight. ``burst`` > 1 lets that many
    requests start back to back before pacing applies.
    """

    rpm: float | None
    max_concurrency: int
    burst: int = 1

    def __post_init__(self) -> None:
        if self.rpm is not None and self.rpm <= 0:
            raise ValueError("rpm must be positive or None")
        if self.max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1")
        if self.burst < 1:
            raise ValueError("burst must be at least 1")

    def to_dict(self) -> dict:
        return asdict(self)


# Conservative defaults; the first rule whose pattern is a substring of the lower-cased
# route wins. Measured limits are in coord/coder_log.md; override with --rpm/--concurrency.
DEFAULT_LIMIT_RULES: tuple[tuple[str, ModelLimits], ...] = (
    (":free", ModelLimits(rpm=20, max_concurrency=4)),  # free Tinker variants are rate-limited
    ("tinker/", ModelLimits(rpm=60, max_concurrency=8)),
    ("flash-lite", ModelLimits(rpm=15, max_concurrency=4)),
    # measured 2026-12-23: GenerateRequestsPerMinutePerProjectPerModel-FreeTier = 5 (model gemini-3-flash)
    ("3-flash-preview", ModelLimits(rpm=5, max_concurrency=2)),
    ("gemma", ModelLimits(rpm=5, max_concurrency=3)),
    ("flash", ModelLimits(rpm=10, max_concurrency=4)),
    ("pro", ModelLimits(rpm=2, max_concurrency=1)),
)
FALLBACK_LIMITS = ModelLimits(rpm=5, max_concurrency=2)


def default_limits_for(route_name: str) -> ModelLimits:
    lowered = route_name.lower()
    for pattern, limits in DEFAULT_LIMIT_RULES:
        if pattern in lowered:
            return limits
    return FALLBACK_LIMITS


class RateLimiter:
    """GCRA pacing with blocking acquire. Thread-safe; reservations are FIFO."""

    def __init__(self, rpm: float | None, *, burst: int = 1, clock: Clock | None = None) -> None:
        if rpm is not None and rpm <= 0:
            raise ValueError("rpm must be positive or None")
        self.rpm = rpm
        self.interval = 60.0 / rpm if rpm else 0.0
        self.tolerance = max(0, burst - 1) * self.interval
        self._clock = clock or Clock()
        self._tat: float | None = None  # theoretical arrival time of the next request
        self._lock = threading.Lock()
        self.total_wait_s = 0.0
        self.acquisitions = 0

    def reserve(self) -> float:
        """Reserve the next start slot and return how long to wait before using it."""
        with self._lock:
            now = self._clock.monotonic()
            tat = now if self._tat is None else max(self._tat, now)
            start = max(now, tat - self.tolerance)
            self._tat = tat + self.interval
            wait = start - now
            self.total_wait_s += wait
            self.acquisitions += 1
            return wait

    def acquire(self) -> float:
        wait = self.reserve()
        if wait > 0:
            self._clock.sleep(wait)
        return wait

    def penalize(self, delay_s: float) -> None:
        """Make every later start wait at least ``delay_s`` from now (after a 429)."""
        if delay_s <= 0:
            return
        with self._lock:
            until = self._clock.monotonic() + delay_s + self.tolerance
            self._tat = until if self._tat is None else max(self._tat, until)


class ModelGate:
    """Limiter + concurrency cap + circuit breaker for one model route."""

    def __init__(self, route_name: str, limits: ModelLimits, clock: Clock | None = None) -> None:
        self.route_name = route_name
        self.limits = limits
        self._clock = clock or Clock()
        self.limiter = RateLimiter(limits.rpm, burst=limits.burst, clock=self._clock)
        self._semaphore = threading.BoundedSemaphore(limits.max_concurrency)
        self._lock = threading.Lock()
        self.in_flight = 0
        self.max_in_flight = 0
        self.requests = 0
        self.open_until = 0.0
        self.open_reason: str | None = None
        self.trips = 0

    @contextmanager
    def slot(self) -> Iterator[float]:
        """Hold a concurrency slot, then wait for a pacing slot; yields the pacing wait."""
        self._semaphore.acquire()
        try:
            with self._lock:
                self.in_flight += 1
                self.requests += 1
                self.max_in_flight = max(self.max_in_flight, self.in_flight)
            try:
                yield self.limiter.acquire()
            finally:
                with self._lock:
                    self.in_flight -= 1
        finally:
            self._semaphore.release()

    def is_open(self) -> bool:
        return self.remaining_s() > 0

    def _now(self, reason: str | None) -> float:
        return self._clock.wall_time() if reason == "quota_daily" else self._clock.monotonic()

    def remaining_s(self) -> float:
        """Seconds until a tripped circuit closes again (0 when closed)."""
        with self._lock:
            return max(0.0, self.open_until - self._now(self.open_reason))

    def trip(self, cooldown_s: float, reason: str) -> None:
        with self._lock:
            # Never compare absolute timestamps from different clocks.
            if self.open_until - self._now(self.open_reason) <= cooldown_s:
                self.open_until = self._now(reason) + cooldown_s
                self.open_reason = reason
            self.trips += 1

    def reset(self) -> None:
        with self._lock:
            self.open_until = 0.0
            self.open_reason = None

    def stats(self) -> dict:
        return {
            "route": self.route_name,
            "limits": self.limits.to_dict(),
            "requests": self.requests,
            "max_in_flight": self.max_in_flight,
            "pacing_wait_s": round(self.limiter.total_wait_s, 3),
            "circuit_trips": self.trips,
            "circuit_open": self.is_open(),
            "open_reason": self.open_reason,
            "open_for_s": round(self.remaining_s(), 3),
        }
