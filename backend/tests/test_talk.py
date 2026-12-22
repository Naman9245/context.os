"""F2: talk from anywhere. The orb's turns, driven by the recorded-audio harness
(talk/harness.py): a pretend shell and orb, the test ears and voice, audio from
the test tones. No real mic, speaker or key; nothing real is launched."""

import asyncio
import time

import pytest
from sqlmodel import Session, select

from contextos.agent import actions, tools
from contextos.models import ChatMessage, Event, Task
from contextos.talk import privacy
from contextos.talk.harness import Harness, pieces
from contextos.talk.prefs import TalkPrefs
from contextos.talk.turns import Timings, TurnManager
from contextos.voice import prefs as voice_prefs
from contextos.voice import vad
from contextos.voice.fake import fake_service, hush, tone
from contextos.voice.prefs import VoicePrefs
from contextos.voice.service import set_service
from contextos.voice.vad import EnergyVAD

LOCAL = "ws://127.0.0.1:8000"  # the API refuses sockets whose Host is not this laptop
ORIGIN = "http://127.0.0.1:8000"
FAST = Timings(tail_ms=20, hands_free_wait_ms=400, hold_pause_ms=300, done_ms=30, cards_ms=30,
               problem_ms=30, voice_grace_ms=0, speak_timeout_s=5)


@pytest.fixture(autouse=True)
def loudness_vad(monkeypatch):
    """A test tone is not a voice: Silero (when installed) would not call it speech."""
    monkeypatch.setattr(vad, "default_scorer", EnergyVAD)


@pytest.fixture(autouse=True)
def nothing_launches(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to launch something real")
    monkeypatch.setattr(actions, "_spawn", refuse)
    monkeypatch.setattr(actions, "_open_with_system", refuse)


@pytest.fixture
def ears(settings, engine):
    """The test ears, chosen, so the orb can hear; returns what they will hear next."""
    service = fake_service(settings)
    set_service(service)
    with Session(engine) as session:
        voice_prefs.save(session, VoicePrefs(voice="fake:en", ears="fake:ears"))
    yield service.stt["fake"]
    set_service(None)


def allowed():
    return privacy.MicAccess(True)


def manager(**kw) -> TurnManager:
    kw.setdefault("timings", FAST)
    kw.setdefault("mic_access", allowed)
    return TurnManager(**kw)


def command(ms: float = 900) -> bytes:
    """A quiet room, a 'command', a little quiet: what a hold usually records."""
    return hush(300) + tone(ms) + hush(200)


def run(coro):
    return asyncio.run(coro)


# -- one turn, start to finish ------------------------------------------------------------------

def test_hold_talk_let_go_kubo_answers_and_speaks(ears, engine):
    ears.replies = ["what time is it"]

    async def scenario():
        m = manager()
        async with Harness(m) as h:
            result = await h.say(command())
            await h.idle()
            return result, h, m

    result, h, m = run(scenario())
    assert result["phase"] == "done"
    assert result["words"] == "what time is it"
    assert result["reply"]["text"].startswith("It's ")
    # The orb opened the mic, chimed, spoke the reply and closed the mic afterwards.
    kinds = [msg["type"] for msg in h.orb.messages]
    assert {"mic", "chime", "speak"} <= set(kinds)
    assert h.orb.spoken[0]["message"]["text"] == result["reply"]["text"]
    assert h.orb.mic_open is False
    assert m.phase == "idle"
    # One conversation with the app: both messages are in the chat history.
    with Session(engine) as session:
        rows = session.exec(select(ChatMessage).order_by(ChatMessage.id)).all()
        assert [(r.role, r.text) for r in rows][0] == ("user", "what time is it")
        event = session.exec(select(Event)).one()
    assert event.source == "orb"
    names = [s["stage"] for s in event.stages]
    for stage in ("key", "listen", "ears", "rules", "voice"):
        assert stage in names, names
    key = next(s for s in event.stages if s["stage"] == "key")
    assert key["ms"] < 200  # threshold reached to listening, in the harness


def test_the_shell_hears_the_key_to_watch_and_whether_to_show_the_orb(ears):
    async def scenario():
        m = manager()
        async with Harness(m) as h:
            prefs = h.shell.last("prefs")
            m.key("arming")
            await h.settle()
            shown = h.shell.last("state")
            m.key("cancel")
            await h.settle()
            hidden = h.shell.last("state")
            return prefs, shown, hidden, h

    prefs, shown, hidden, h = run(scenario())
    assert prefs["key"] == "Space" and prefs["hold_ms"] == 2000
    assert prefs["show_ms"] == 500 and prefs["prepare_ms"] == 1700
    assert shown["visible"] is True and shown["phase"] == "arming"
    assert hidden["visible"] is False and hidden["phase"] == "idle"
    # Let go before the hold was reached: the mic, opened early, is closed again.
    assert h.orb.mic_open is False


def test_words_show_phrase_by_phrase_while_the_key_is_held(ears):
    ears.replies = ["open my DBMS notes", "and play lofi"]

    async def scenario():
        m = manager(run_chat=lambda text, **kw: _fake_reply(text))
        async with Harness(m) as h:
            await h.press()
            await h.stream(hush(300) + tone(700) + hush(500))  # a pause: the phrase ends
            await asyncio.sleep(0.05)
            mid = m.words
            await h.stream(tone(600) + hush(100))
            m.key("end")
            await h.wait()
            return mid, m.words

    mid, final = run(scenario())
    assert mid == "open my DBMS notes"
    assert final == "open my DBMS notes and play lofi"


def test_let_go_before_talking_and_kubo_waits_then_stops_at_silence(ears):
    ears.replies = ["what time is it"]

    async def scenario():
        m = manager()
        async with Harness(m) as h:
            await h.press()
            m.key("end")  # let go at once
            await h.settle()
            waiting = (m.phase, m.talk.mode)
            await h.stream(hush(200) + tone(800) + hush(600))  # talks, then a silence
            result = await h.wait()
            return waiting, result, m.words  # read now: the orb fades soon after

    waiting, result, words = run(scenario())
    assert waiting == ("listening", "hands_free")
    assert result == "done"
    assert words == "what time is it"


def test_let_go_and_say_nothing(ears):
    async def scenario():
        m = manager()
        async with Harness(m) as h:
            await h.press()
            m.key("end")
            await h.stream(hush(300))
            phase = await h.wait()
            return phase, m.problem

    phase, problem = run(scenario())
    assert phase == "failed"
    assert problem["kind"] == "nothing_heard"


def test_tap_mode_listens_until_silence(ears, engine):
    ears.replies = ["what time is it"]
    with Session(engine) as session:
        from contextos.talk import prefs as talk_prefs

        talk_prefs.save(session, TalkPrefs(mode="tap"))

    async def scenario():
        m = manager()
        async with Harness(m) as h:
            await h.press()
            assert m.talk.mode == "hands_free"
            await h.stream(hush(200) + tone(700) + hush(600))
            return await h.wait()

    assert run(scenario()) == "done"


# -- interrupting (F2.5) ------------------------------------------------------------------

def test_talking_over_kubo_stops_its_voice_and_starts_a_new_turn(ears):
    ears.replies = ["what time is it", "thanks"]

    async def scenario():
        m = manager(run_chat=lambda text, **kw: _fake_reply(text, "A long answer " * 20))
        async with Harness(m, speak_ms=5000) as h:
            await h.press()
            await h.stream(command())
            m.key("end")
            await h.wait({"speaking"})
            while not h.orb.speaking:
                await asyncio.sleep(0.002)
            await h.stream(hush(200))  # the room, while Kubo talks
            # The student starts talking: count the 20 ms pieces of their voice the orb
            # sends before Kubo's voice is told to stop, plus the time that took here.
            began, fed = time.perf_counter(), 0
            for piece in pieces(tone(400)):
                m.audio(piece)
                fed += 1
                await h.settle(2)
                if h.orb.stops:
                    break
            work_ms = (time.perf_counter() - began) * 1000
            stopped_after_ms = fed * 20 + work_ms
            new_turn = (m.phase, m.talk.mode, m.talk.stages[0])
            h.orb.speak_ms = 0  # the next answer is short
            await h.stream(tone(300) + hush(600))
            await h.wait()
            return stopped_after_ms, new_turn, h, m.words

    stopped_after_ms, (phase, mode, first_stage), h, words = run(scenario())
    assert h.orb.stops, "Kubo's voice was never stopped"
    assert stopped_after_ms < 150
    assert phase == "listening" and mode == "hands_free"
    assert first_stage["stage"] == "barge_in" and first_stage["by"] == "voice"
    assert words == "thanks"


def test_holding_the_key_while_kubo_speaks_interrupts_it(ears):
    ears.replies = ["what time is it", "thanks"]

    async def scenario():
        m = manager(run_chat=lambda text, **kw: _fake_reply(text, "A long answer"))
        async with Harness(m, speak_ms=5000) as h:
            await h.press()
            await h.stream(command())
            m.key("end")
            await h.wait({"speaking"})
            await h.settle()
            live = h.shell.last("state")["live"]
            m.key("start")  # the shell uses the short hold while a turn is live
            await h.settle()
            return live, m.phase, m.talk.stages[0], h

    live, phase, first_stage, h = run(scenario())
    assert live is True
    assert h.orb.stops
    assert phase == "listening"
    assert first_stage == {"stage": "barge_in", "by": "key", "ms": 0.0}


def test_kubos_own_voice_settling_does_not_count_as_talking(ears):
    ears.replies = ["what time is it"]
    timings = Timings(**{**FAST.__dict__, "voice_grace_ms": 10_000})

    async def scenario():
        m = manager(timings=timings, run_chat=lambda text, **kw: _fake_reply(text))
        async with Harness(m, speak_ms=300) as h:
            await h.press()
            await h.stream(command())
            m.key("end")
            await h.wait({"speaking"})
            await h.stream(hush(200) + tone(300))  # loud, but within the grace period
            return await h.wait(), h

    phase, h = run(scenario())
    assert phase == "done"
    assert h.orb.stops == []


def test_esc_stops_kubo_talking(ears):
    ears.replies = ["what time is it"]

    async def scenario():
        m = manager(run_chat=lambda text, **kw: _fake_reply(text))
        async with Harness(m, speak_ms=5000) as h:
            await h.press()
            await h.stream(command())
            m.key("end")
            await h.wait({"speaking"})
            m.esc()
            await h.settle()
            return m.phase, h

    phase, h = run(scenario())
    assert phase == "done"
    assert h.orb.stops


def test_esc_while_listening_forgets_what_was_heard(ears, engine):
    async def scenario():
        m = manager()
        async with Harness(m) as h:
            await h.press()
            await h.stream(hush(200) + tone(400))
            m.esc()
            await h.settle()
            return m.phase, h.orb.mic_open

    assert run(scenario()) == ("idle", False)
    with Session(engine) as session:
        assert session.exec(select(ChatMessage)).all() == []


# -- trust and real life (F2.8, F2.9) -----------------------------------------------------------

def test_mic_off_in_the_tray_shows_the_crossed_mic_and_never_opens_it(ears):
    async def scenario():
        m = manager()
        async with Harness(m) as h:
            m.set_mic(False)
            await h.press()
            return m.phase, m.problem, m.snapshot()["mic"], h.orb.mic_open

    phase, problem, mic, opened = run(scenario())
    assert phase == "needs_you" and problem["kind"] == "mic_off"
    assert mic == "off" and opened is False


def test_windows_blocking_the_mic_is_explained_with_the_fix(ears):
    blocked = privacy.MicAccess(False, "Windows doesn't let desktop apps use the microphone.",
                                privacy.FIX, privacy.SETTINGS_URI)

    async def scenario():
        m = manager(mic_access=lambda: blocked)
        async with Harness(m) as h:
            await h.press()
            return m.phase, m.problem

    phase, problem = run(scenario())
    assert phase == "needs_you"
    assert problem["kind"] == "mic_blocked"
    assert problem["fix"]["open"] == "ms-settings:privacy-microphone"


def test_without_laptop_ears_the_orb_says_how_to_get_them(settings, engine):
    set_service(fake_service(settings))  # the test ears exist, but Chrome's are chosen
    try:
        async def scenario():
            m = manager()
            async with Harness(m) as h:
                await h.press()
                return m.phase, m.problem
        phase, problem = run(scenario())
    finally:
        set_service(None)
    assert phase == "needs_you" and problem["kind"] == "no_ears"
    assert "Whisper base" in problem["message"]
    assert problem["fix"]["path"] == "/settings#voice"


def test_the_mic_unplugged_mid_turn(ears):
    async def scenario():
        m = manager()
        async with Harness(m) as h:
            await h.press()
            await h.stream(hush(200))
            m.mic_event("ended", {})
            await h.settle()
            return m.phase, m.problem

    phase, problem = run(scenario())
    assert phase == "needs_you" and problem["kind"] == "mic_missing"


def test_sleep_ends_a_turn_and_the_next_one_works(ears):
    ears.replies = ["what time is it"]

    async def scenario():
        m = manager()
        async with Harness(m) as h:
            await h.press()
            await h.stream(hush(200) + tone(300))
            m.power("suspend")
            m.power("resume")
            after_sleep = m.phase
            result = await h.say(command())
            return after_sleep, result

    after_sleep, result = run(scenario())
    assert after_sleep == "idle"
    assert result["phase"] == "done"


def test_the_shell_going_away_while_the_key_is_held_counts_as_letting_go(ears):
    ears.replies = ["what time is it"]

    async def scenario():
        m = manager()
        async with Harness(m) as h:
            await h.press()
            await h.stream(command())
            m.detach(h.shell.peer)
            return await h.wait()

    assert run(scenario()) == "done"


def test_no_internet_rules_commands_still_work(ears, engine):
    """With the laptop's own ears, no AI and no network, a rules command works."""
    ears.replies = ["what's due this week"]

    async def scenario():
        m = manager()
        async with Harness(m) as h:
            return await h.say(command())

    result = run(scenario())
    assert result["phase"] == "done"
    assert "due" in result["reply"]["text"].lower() or "nothing" in result["reply"]["text"].lower()


@pytest.mark.parametrize("phrase, reply, launched", [
    ("YouTube pe lofi chalao", "YouTube pe “lofi” khul raha hai. Jo pasand ho, chala lo.",
     ["https://www.youtube.com/results?search_query=lofi"]),
    ("aaj kya due hai", "Aaj kuch due nahi hai. Badhiya!", []),
    ("calculator kholo", "Calculator khul raha hai!", ["/usr/bin/calculator"]),
])
def test_f2s_own_phrases_work_from_the_orb_without_the_ai(
        ears, engine, monkeypatch, phrase, reply, launched):
    """The three commands of F2's "Done when" (docs/prd/F2-anywhere.md), as Kubo hears them."""
    log: list[str] = []
    for module in (actions, tools):
        monkeypatch.setattr(module, "installed_command", lambda app: f"/usr/bin/{app.key}")
    monkeypatch.setattr(actions, "_spawn", lambda argv: log.append(" ".join(argv)))
    monkeypatch.setattr(actions, "_open_with_system", log.append)
    ears.replies = [phrase]

    async def scenario():
        async with Harness(manager()) as h:
            return await h.say(command())

    result = run(scenario())
    assert (result["phase"], result["reply"]["text"]) == ("done", reply)
    assert log == launched
    with Session(engine) as session:
        assert session.exec(select(Task)).all() == []


def test_a_failing_turn_says_so_with_an_error_id_and_the_next_works(ears, engine):
    ears.replies = ["what time is it", "what time is it"]
    calls = []

    def flaky(text, **kw):
        calls.append(text)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return _fake_reply(text)

    async def scenario():
        m = manager(run_chat=flaky)
        async with Harness(m) as h:
            first = await h.say(command())
            await h.idle()
            second = await h.say(command())
            return first, second

    first, second = run(scenario())
    assert first["phase"] == "failed"
    assert "error" in first["problem"]["message"] and first["problem"]["error"] is True
    assert second["phase"] == "done"


def test_nothing_heard_is_kept_in_the_event_log(ears, engine):
    ears.replies = [""]

    async def scenario():
        m = manager()
        async with Harness(m) as h:
            result = await h.say(command())
            await asyncio.sleep(0.1)  # the row is written off the event loop
            return result

    assert run(scenario())["phase"] == "failed"
    with Session(engine) as session:
        event = session.exec(select(Event)).one()
    assert event.outcome == "nothing_heard" and event.source == "orb"
    assert "ears" in [s["stage"] for s in event.stages]


# -- quick type (F2.10) ------------------------------------------------------------------

def test_quick_type_answers_in_the_orb(ears):
    async def scenario():
        m = manager()
        async with Harness(m) as h:
            m.typed("what time is it")
            phase = await h.wait()
            return phase, m.words, h.orb.spoken

    phase, words, spoken = run(scenario())
    assert phase == "done" and words == "what time is it"
    assert spoken and spoken[0]["message"]["text"].startswith("It's ")


# -- the recorded-audio test: hundreds of turns in a row (quality bar) ---------------------------

def test_five_hundred_turns_in_a_row_from_recorded_audio(ears):
    """The quality bar's 500 turns, with the test ears; scripts/talk_turns.py runs the
    same against a real server and, when downloaded, the real ears."""
    texts = ["what time is it", "what's due this week", "thanks", "hello"] * 125
    ears.replies = list(texts)
    timings = Timings(**{**FAST.__dict__, "tail_ms": 0, "done_ms": 0, "cards_ms": 0})

    async def scenario():
        m = manager(timings=timings, run_chat=lambda text, **kw: _fake_reply(text))
        outcomes = []
        async with Harness(m) as h:
            for _ in texts:
                result = await h.say(command(300))
                outcomes.append(result["last"]["outcome"] if result["last"] else result["phase"])
                await h.idle()
        return outcomes, m

    outcomes, m = run(scenario())
    assert outcomes == ["ok"] * len(texts)
    assert m.mic == "closed" and m.turns == len(texts)


# -- the HTTP side ------------------------------------------------------------------

def test_settings_round_trip_and_reach_the_shell(client, ears):
    from contextos.talk.turns import set_manager

    set_manager(None)
    status = client.get("/api/talk").json()
    assert status["prefs"]["key"] == "Space" and status["prefs"]["hold_ms"] == 2000
    assert status["ears"]["id"] == "fake:ears" and status["ears"]["ready"] is True
    assert "Space" in status["keys"] and "RightCtrl" in status["keys"]

    with client.websocket_connect(LOCAL + "/api/talk/shell") as shell:
        shell.send_json({"type": "hello", "version": "test", "mic": True})
        assert shell.receive_json()["type"] == "prefs"
        assert shell.receive_json()["type"] == "state"
        saved = client.put("/api/talk/prefs", json={**status["prefs"], "key": "RightCtrl",
                                                    "hold_ms": 0}).json()
        assert saved["key"] == "RightCtrl"
        pushed = shell.receive_json()
        assert pushed == {"type": "prefs", **TalkPrefs(key="RightCtrl", hold_ms=0).for_shell()}
        assert client.post("/api/talk/shell", json={"reset_orb": True}).status_code == 202
        assert shell.receive_json() == {"type": "shell", "reset_orb": True}
    assert client.post("/api/talk/shell", json={"reset_orb": True}).status_code == 409
    set_manager(None)


def test_bad_settings_are_refused(client):
    assert client.put("/api/talk/prefs", json={"key": "Enter"}).status_code == 422
    assert client.put("/api/talk/prefs", json={"quick_key": "K"}).status_code == 422
    assert client.put("/api/talk/prefs", json={"hold_ms": 99999}).status_code == 422
    # Space at once would call Kubo with every space typed.
    assert client.put("/api/talk/prefs", json={"key": "Space", "hold_ms": 0}).status_code == 422


def test_the_sockets_refuse_other_websites(client):
    from starlette.websockets import WebSocketDisconnect

    for path in ("/api/talk/shell", "/api/talk/orb", "/api/live"):
        with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
                LOCAL + path, headers={"origin": "https://evil.example"}) as ws:
            ws.receive_json()
        assert e.value.code == 1008
        with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
                "ws://evil.example" + path) as ws:
            ws.receive_json()
        assert e.value.code == 1008


def test_the_orb_socket_carries_the_state_and_audio(client, ears):
    from contextos.talk.turns import set_manager

    set_manager(None)
    with client.websocket_connect(LOCAL + "/api/talk/orb",
                                  headers={"origin": ORIGIN}) as orb:
        state = orb.receive_json()
        assert state["type"] == "state" and state["phase"] == "idle"
        orb.send_bytes(hush(100))  # audio with no turn live is dropped, not kept
        orb.send_json({"type": "hello", "visible": False})
        orb.send_json({"type": "ping"})
        assert orb.receive_json() == {"type": "pong"}
    set_manager(None)


def test_live_tells_open_pages_the_chat_changed(client):
    with client.websocket_connect(LOCAL + "/api/live", headers={"origin": ORIGIN}) as page:
        client.post("/api/chat", json={"text": "what time is it"})
        news = page.receive_json()
        assert news["type"] == "chat" and news["source"] == "typed"
        client.delete("/api/chat")
        assert page.receive_json() == {"type": "chat", "cleared": True}


def test_mic_privacy_reads_all_three_switches():
    def read(values):
        return lambda root, path: values.get((root, path.rsplit("\\", 1)[-1]))

    assert privacy.check(read({})).ok is True
    device = privacy.check(read({("HKLM", "microphone"): "Deny"}))
    assert device.ok is False and "whole laptop" in device.problem
    user = privacy.check(read({("HKCU", "microphone"): "Deny"}))
    assert user.ok is False and "your account" in user.problem
    desktop = privacy.check(read({("HKCU", "NonPackaged"): "Deny"}))
    assert desktop.ok is False and "desktop apps" in desktop.problem
    assert desktop.open == "ms-settings:privacy-microphone"


def test_talk_prefs_for_the_shell():
    assert TalkPrefs().for_shell()["show_ms"] == 500
    quick = TalkPrefs(key="RightCtrl", hold_ms=0).for_shell()
    assert quick["modifier"] is True and quick["prepare_ms"] == 0 and quick["show_ms"] == 0
    assert TalkPrefs(quick_key="").quick_key == ""
    with pytest.raises(ValueError):
        TalkPrefs(quick_key="Ctrl+")


def _fake_reply(text: str, said: str | None = None) -> dict:
    return {"message": {"id": 1, "role": "kubo", "text": said or f"You said {text}.",
                        "tasks": [], "files": [], "actions": []},
            "event_id": None, "outcome": "ok"}

