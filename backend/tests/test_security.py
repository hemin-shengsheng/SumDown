import pytest

from app.security import URLNotAllowedError, validate_public_http_url


def test_accepts_https_public() -> None:
    u = validate_public_http_url("https://example.com/watch?v=1", None)
    assert u.startswith("https://example.com")


def test_rejects_non_http() -> None:
    with pytest.raises(URLNotAllowedError):
        validate_public_http_url("ftp://example.com/x", None)


def test_rejects_localhost() -> None:
    with pytest.raises(URLNotAllowedError):
        validate_public_http_url("http://localhost:8000/secret", None)


def test_allowed_hosts_filter() -> None:
    allowed = frozenset({"example.com"})
    validate_public_http_url("https://example.com/a", allowed)
    with pytest.raises(URLNotAllowedError):
        validate_public_http_url("https://evil.com/a", allowed)
