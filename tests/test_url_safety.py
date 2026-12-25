import pytest
from pydantic import HttpUrl

from app.url_safety import UnsafeURLError, check_url


def check(url: str) -> None:
    check_url(HttpUrl(url), own_host="hyper.link", blocked_domains=frozenset({"evil.example"}))


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://example.com:8080/path?q=1#top",
        "https://8.8.8.8/",
        "https://notevil.example/",
        "https://bücher.example/",
    ],
)
def test_public_urls_are_allowed(url: str) -> None:
    check(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://user:pass@example.com",
        "https://example.com@attacker.example",
        "https://hyper.link/abc1234",
        "https://HYPER.LINK./abc1234",
        "http://localhost:8000",
        "http://intranet/",
        "http://printer.local/",
        "http://127.0.0.1/",
        "http://2130706433/",  # 127.0.0.1 written as one integer
        "http://0x7f.1/",  # 127.0.0.1 in hexadecimal shorthand
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://224.0.0.1/",
        "https://evil.example/",
        "https://login.evil.example/",
    ],
)
def test_unsafe_urls_are_rejected(url: str) -> None:
    with pytest.raises(UnsafeURLError):
        check(url)
