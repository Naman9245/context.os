"""Whether Windows lets desktop apps use the microphone (F2.8).

Windows 10 and 11 have three switches, all in the registry under
CapabilityAccessManager\\ConsentStore\\microphone: one for the whole device (set
by an administrator), "Microphone access" for this user, and "Let desktop apps
access your microphone" (the NonPackaged key). Kubo's orb is a desktop app, so
any of the three set to "Deny" means the mic gives silence or an error. Kubo
checks at start and before each turn, and explains the fix. A missing key means
the switch was never touched: allowed.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
SETTINGS_URI = "ms-settings:privacy-microphone"


@dataclass(frozen=True)
class MicAccess:
    ok: bool | None  # None: not Windows, nothing to check
    problem: str | None = None
    fix: str | None = None
    open: str | None = None  # what the shell opens for the fix

    def out(self) -> dict:
        return {"ok": self.ok, "problem": self.problem, "fix": self.fix, "open": self.open}


FIX = ("Open Windows Settings, then Privacy & security, then Microphone, and turn on "
       "\"Microphone access\" and \"Let desktop apps access your microphone\".")


def _value(root, path: str) -> str | None:
    import winreg

    try:
        with winreg.OpenKey(root, path) as key:
            value, _ = winreg.QueryValueEx(key, "Value")
            return str(value)
    except OSError:
        return None


def check(read=None) -> MicAccess:
    """`read(root_name, path)` gives a switch's value; tests pass their own."""
    if read is None:
        if sys.platform != "win32":
            return MicAccess(ok=None)
        import winreg

        roots = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}

        def read(root: str, path: str) -> str | None:
            return _value(roots[root], path)

    mic = CONSENT + r"\microphone"
    if read("HKLM", mic) == "Deny":
        return MicAccess(False, "The microphone is turned off for this whole laptop.",
                         FIX + " The first switch may need an administrator.", SETTINGS_URI)
    if read("HKCU", mic) == "Deny":
        return MicAccess(False, "Windows has the microphone turned off for your account.",
                         FIX, SETTINGS_URI)
    if read("HKCU", mic + r"\NonPackaged") == "Deny":
        return MicAccess(False, "Windows doesn't let desktop apps use the microphone, and "
                                "Kubo's orb is a desktop app.", FIX, SETTINGS_URI)
    return MicAccess(True)
