"""Rough User-Agent classification: enough for a traffic breakdown, not for detection."""

import re

_BOT = re.compile(r"bot|crawl|spider|slurp|preview|facebookexternalhit|curl|wget|python", re.I)
_TABLET = re.compile(r"ipad|tablet|android(?!.*mobile)", re.I)
_MOBILE = re.compile(r"mobi|iphone|ipod", re.I)

# Order matters: Edge, Opera and Samsung Internet also claim to be Chrome, and Chrome to be Safari.
_BROWSERS = (
    ("Edge", re.compile(r"\bEdg(e|A|iOS)?/")),
    ("Opera", re.compile(r"\bOPR/")),
    ("Samsung Internet", re.compile(r"\bSamsungBrowser/")),
    ("Firefox", re.compile(r"\b(Firefox|FxiOS)/")),
    ("Chrome", re.compile(r"\b(Chrome|CriOS)/")),
    ("Safari", re.compile(r"\bSafari/")),
)


def classify(user_agent: str) -> tuple[str, str]:
    """Return the (device, browser) for a User-Agent header."""
    return _device(user_agent), _browser(user_agent)


def _device(user_agent: str) -> str:
    if not user_agent:
        return "unknown"
    if _BOT.search(user_agent):
        return "bot"
    if _TABLET.search(user_agent):
        return "tablet"
    return "mobile" if _MOBILE.search(user_agent) else "desktop"


def _browser(user_agent: str) -> str:
    for name, pattern in _BROWSERS:
        if pattern.search(user_agent):
            return name
    return "other"
