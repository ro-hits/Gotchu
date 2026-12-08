from gotchu.api.rate_limit import RateLimiter
from gotchu.core.models import UsageLimits

LIMITS = UsageLimits()


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_eleventh_message_in_a_minute_is_refused() -> None:
    limiter = RateLimiter(clock=FakeClock())
    assert [limiter.allow("demo:1.1.1.1", LIMITS) for _ in range(10)] == [True] * 10
    assert limiter.allow("demo:1.1.1.1", LIMITS) is False


def test_allowed_again_after_a_minute() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock=clock)
    for _ in range(11):
        limiter.allow("demo:1.1.1.1", LIMITS)
    clock.now += 61
    assert limiter.allow("demo:1.1.1.1", LIMITS) is True


def test_daily_limit() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock=clock)
    limits = UsageLimits(messages_per_minute=1000)
    assert all(limiter.allow("demo:1.1.1.1", limits) for _ in range(100))
    assert limiter.allow("demo:1.1.1.1", limits) is False
    clock.now += 86_401
    assert limiter.allow("demo:1.1.1.1", limits) is True


def test_keys_are_separate() -> None:
    limiter = RateLimiter(clock=FakeClock())
    for _ in range(10):
        limiter.allow("demo:1.1.1.1", LIMITS)
    assert limiter.allow("demo:1.1.1.1", LIMITS) is False
    assert limiter.allow("demo:2.2.2.2", LIMITS) is True
    assert limiter.allow("other:1.1.1.1", LIMITS) is True


def test_stale_keys_are_cleared() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock=clock, max_keys=2)
    for key in ("a", "b", "c"):
        limiter.allow(key, LIMITS)
    clock.now += 86_401
    limiter.allow("d", LIMITS)
    assert len(limiter) <= 2
