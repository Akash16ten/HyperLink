"""Decide whether a destination URL may be shortened.

The server never fetches destinations, so the goal is to stop links being used to disguise
an attack: hiding credentials, reaching into a visitor's own network, or looping back here.
"""

from ipaddress import IPv4Address, IPv6Address, ip_address

from pydantic import HttpUrl

INTERNAL_SUFFIXES = (".internal", ".local", ".localhost")


class UnsafeURLError(ValueError):
    pass


def check_url(url: HttpUrl, *, own_host: str | None, blocked_domains: frozenset[str]) -> None:
    """Raise UnsafeURLError if the URL must not be shortened."""
    if url.username or url.password:
        raise UnsafeURLError("URLs containing credentials are not allowed")

    host = (url.host or "").lower().rstrip(".")
    if host == own_host:
        raise UnsafeURLError("URL already points to this service")
    if _is_internal(host):
        raise UnsafeURLError("URLs pointing to a private network are not allowed")
    if any(host == domain or host.endswith(f".{domain}") for domain in blocked_domains):
        raise UnsafeURLError("This domain is blocked")


def _is_internal(host: str) -> bool:
    ip = _parse_ip(host)
    if ip is not None:
        return not ip.is_global or ip.is_multicast
    # A name without a dot, such as "localhost" or "intranet", only resolves on a local network.
    return "." not in host or host.endswith(INTERNAL_SUFFIXES)


def _parse_ip(host: str) -> IPv4Address | IPv6Address | None:
    try:
        ip = ip_address(host.strip("[]"))
    except ValueError:
        return None
    # ::ffff:127.0.0.1 is really 127.0.0.1.
    return getattr(ip, "ipv4_mapped", None) or ip
