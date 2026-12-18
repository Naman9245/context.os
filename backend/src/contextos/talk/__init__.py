"""Talk from anywhere (F2): the backend half of the orb.

The desktop shell (desktop/) watches the talk key in every app and draws the
orb; the orb's page records the mic and plays Kubo's voice. Everything in
between lives here, on the server's event loop: knowing when you stopped
talking, the ears, the chat, and the one copy of what the orb shows
(turns.TurnManager).
"""
