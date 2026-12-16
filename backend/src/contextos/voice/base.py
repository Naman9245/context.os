"""What the voice and ears engines share."""

from __future__ import annotations

import importlib.util


class VoiceUnavailable(Exception):
    """This voice or these ears cannot work right now. The message is said to the
    student as is: what is missing, and what to do about it."""


INSTALL = 'Needs the voice engines: in backend/, run pip install -e ".[voice]"'


def installed(*modules: str) -> bool:
    """True when any of these modules can be imported (without importing it)."""
    return any(importlib.util.find_spec(m) is not None for m in modules)


def check_response(r, service: str) -> None:
    """Turn an online service's HTTP error into a sentence for the student."""
    if r.status_code < 400:
        return
    if r.status_code in (401, 403):
        raise VoiceUnavailable(f"{service} did not accept the API key. Check it in backend/.env.")
    if r.status_code == 429:
        raise VoiceUnavailable(f"{service} is busy or its free requests are used up for now.")
    if r.status_code >= 500:
        raise VoiceUnavailable(f"{service} is having trouble (HTTP {r.status_code}). "
                               "Try again in a minute.")
    raise VoiceUnavailable(f"{service} refused the request (HTTP {r.status_code}).")


def transport_error(service: str) -> VoiceUnavailable:
    return VoiceUnavailable(f"Couldn't reach {service}. Is the internet on?")
