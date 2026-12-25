import pytest

from app.user_agent import classify

WEBKIT = "AppleWebKit/537.36 (KHTML, like Gecko)"


@pytest.mark.parametrize(
    ("user_agent", "expected"),
    [
        (
            f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {WEBKIT} Chrome/140.0.0.0 Safari/537.36",
            ("desktop", "Chrome"),
        ),
        (
            f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {WEBKIT} Chrome/140.0.0.0 Safari/537.36 "
            "Edg/140.0.0.0",
            ("desktop", "Edge"),
        ),
        (
            "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0",
            ("desktop", "Firefox"),
        ),
        (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
            ("mobile", "Safari"),
        ),
        (
            f"Mozilla/5.0 (Linux; Android 15; Pixel 9) {WEBKIT} Chrome/140.0.0.0 Mobile "
            "Safari/537.36",
            ("mobile", "Chrome"),
        ),
        (
            f"Mozilla/5.0 (Linux; Android 15; SM-X900) {WEBKIT} Chrome/140.0.0.0 Safari/537.36",
            ("tablet", "Chrome"),
        ),
        (
            "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
            ("bot", "other"),
        ),
        ("curl/8.5.0", ("bot", "other")),
        ("", ("unknown", "other")),
    ],
)
def test_classify(user_agent: str, expected: tuple[str, str]) -> None:
    assert classify(user_agent) == expected
