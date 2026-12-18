"""Who may talk to ContextOS: pages and the extension on this laptop, nobody else."""

from __future__ import annotations

from urllib.parse import urlsplit

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def hostname(value: str) -> str:
    """The host in a Host or Origin header, lower-cased, without port or brackets."""
    return (urlsplit(value if "//" in value else f"//{value}").hostname or "").lower()


def local_socket(headers) -> bool:
    """WebSockets skip the HTTP middleware, so each socket route checks for itself:
    the Host must be this laptop, and an Origin, when a page sends one, too."""
    origin = headers.get("origin")
    return hostname(headers.get("host", "")) in LOCAL_HOSTS and \
        (origin is None or hostname(origin) in LOCAL_HOSTS)
