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
    for _ in range(10):
        assert limiter.allow("demo:1.1.1.1", LIMITS) is True
    clock.now += 30
    assert [limiter.allow("demo:1.1.1.1", LIMITS) for _ in range(10)] == [False] * 10
    # The first 10 are now over a minute old; refusals at +30 must not count.
    clock.now += 31
    assert limiter.allow("demo:1.1.1.1", LIMITS) is True


def test_daily_limit() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock=clock)
    limits = UsageLimits(messages_per_minute=1000)
    assert all(limiter.allow("demo:1.1.1.1", limits) for _ in range(100))
    clock.now += 43_200
    assert [limiter.allow("demo:1.1.1.1", limits) for _ in range(100)] == [False] * 100
    # The first 100 are now over a day old; refusals at +12h must not count.
    clock.now += 43_201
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
    limiter = RateLimiter(clock=clock, max_keys=3)
    limiter.allow("stale1", LIMITS)  # at t=0
    limiter.allow("stale2", LIMITS)
    clock.now += 86_390
    for _ in range(10):
        limiter.allow("recent", LIMITS)  # used up, all within the last minute
    clock.now += 11  # both stale keys are now over a day old, "recent" is not
    limiter.allow("new", LIMITS)  # third key triggers the sweep
    assert set(limiter._hits) == {"recent", "new"}
    assert limiter.allow("recent", LIMITS) is False  # kept its count
