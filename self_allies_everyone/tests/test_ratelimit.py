from __future__ import annotations

import threading
import time

import pytest

from self_allies_everyone.harness.ratelimit import (
    Clock,
    FakeClock,
    ModelGate,
    ModelLimits,
    RateLimiter,
    default_limits_for,
)


def test_daily_gate_expires_during_host_sleep(monkeypatch):
    clock = FakeClock()
    wall = 1700000000.
    monkeypatch.setattr(clock, "wall_time", lambda: wall)
    gate = ModelGate("gemini", ModelLimits(None, 1), clock)
    gate.trip(3600, "quota_daily")
    gate.trip(5, "rate_limited")
    assert gate.open_reason == "quota_daily" and gate.remaining_s() == 3600
    wall += 3601
    assert not gate.is_open()
    gate.trip(10, "rate_limited")
    wall += 3600
    assert gate.remaining_s() == 10
    clock.advance(10)
    assert not gate.is_open()


def test_pacing_spaces_starts_evenly():
    clock = FakeClock()
    limiter = RateLimiter(60, clock=clock)  # one start per second
    waits = [limiter.acquire() for _ in range(5)]
    assert waits == [0.0, 1.0, 1.0, 1.0, 1.0]


def test_no_sixty_second_window_exceeds_rpm():
    clock = FakeClock()
    limiter = RateLimiter(10, clock=clock)
    starts = []
    for _ in range(25):
        limiter.acquire()
        starts.append(clock.monotonic())
    for start in starts:
        in_window = [s for s in starts if start <= s < start + 60]
        assert len(in_window) <= 10


def test_burst_allows_back_to_back_starts_then_paces():
    clock = FakeClock()
    limiter = RateLimiter(60, burst=3, clock=clock)
    assert [limiter.acquire() for _ in range(5)] == [0.0, 0.0, 0.0, 1.0, 1.0]


def test_penalize_delays_every_later_start():
    clock = FakeClock()
    limiter = RateLimiter(None, clock=clock)  # unpaced
    assert limiter.acquire() == 0.0
    limiter.penalize(10)
    assert limiter.acquire() == pytest.approx(10.0)
    assert limiter.acquire() == 0.0


def test_unpaced_limiter_never_waits():
    limiter = RateLimiter(None, clock=FakeClock())
    assert all(limiter.acquire() == 0.0 for _ in range(100))


def test_concurrency_cap_holds_with_real_threads():
    gate = ModelGate("gemini/gemini-3.1-flash-lite", ModelLimits(rpm=None, max_concurrency=2), Clock())
    active = 0
    peak = 0
    lock = threading.Lock()

    def work():
        nonlocal active, peak
        with gate.slot():
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.03)
            with lock:
                active -= 1

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert peak == 2 and gate.max_in_flight == 2 and gate.requests == 8 and gate.in_flight == 0


def test_rpm_pacing_with_real_threads():
    gate = ModelGate("x", ModelLimits(rpm=600, max_concurrency=3), Clock())  # 0.1 s apart
    starts = []
    lock = threading.Lock()

    def work():
        with gate.slot():
            with lock:
                starts.append(time.monotonic())

    threads = [threading.Thread(target=work) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    starts.sort()
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    assert all(gap >= 0.08 for gap in gaps), gaps
    assert starts[-1] - starts[0] >= 0.35


def test_circuit_breaker_opens_and_closes_with_time():
    clock = FakeClock()
    gate = ModelGate("gemini/gemini-3.7-flash", ModelLimits(rpm=10, max_concurrency=1), clock)
    assert not gate.is_open()
    gate.trip(300, "unavailable")
    assert gate.is_open() and gate.open_reason == "unavailable"
    clock.advance(299)
    assert gate.is_open()
    clock.advance(2)
    assert not gate.is_open()


@pytest.mark.parametrize(
    "route, rpm, concurrency",
    [
        ("gemini/gemini-3.1-flash-lite", 15, 4),
        ("gemini/gemini-3.7-flash", 10, 4),
        ("gemini/gemini-3-flash-preview", 5, 2),
        ("gemini/gemma-4-31b-it", 5, 3),
        ("tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free", 20, 4),
        ("tinker/thinkingmachines/Inkling-2-Mini", 60, 8),
        ("tinker/Qwen/Qwen3.6-35B-A3B", 60, 8),
    ],
)
def test_default_limits(route, rpm, concurrency):
    limits = default_limits_for(route)
    assert (limits.rpm, limits.max_concurrency) == (rpm, concurrency)


def test_invalid_limits_rejected():
    with pytest.raises(ValueError):
        ModelLimits(rpm=0, max_concurrency=1)
    with pytest.raises(ValueError):
        ModelLimits(rpm=5, max_concurrency=0)
