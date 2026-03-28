from app.rate_limit import SlidingWindowLimiter


def test_sliding_window_allows_under_cap() -> None:
    lim = SlidingWindowLimiter(3, window_seconds=60)
    assert lim.allow("a") is True
    assert lim.allow("a") is True
    assert lim.allow("a") is True


def test_sliding_window_blocks_over_cap() -> None:
    lim = SlidingWindowLimiter(2, window_seconds=60)
    assert lim.allow("ip") is True
    assert lim.allow("ip") is True
    assert lim.allow("ip") is False
