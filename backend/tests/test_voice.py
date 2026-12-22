"""F1: the voice service, its API, the voice lab and knowing when you stopped.

Test engines only (contextos.voice.fake): no model, no microphone, no network.
"""

import dataclasses
import hashlib
import json
import threading

import httpx
import pytest
from sqlmodel import select

from contextos.models import Subject, VoiceClip, VoiceResult
from contextos.voice import hints, lab, setup, vad
from contextos.voice import prefs as voice_prefs
from contextos.voice.audio import EARS_RATE, read_wav, wav_bytes
from contextos.voice.catalog import MODELS, ModelFile, ModelInfo
from contextos.voice.downloads import Downloads
from contextos.voice.fake import fake_service, hush, tone
from contextos.voice.prefs import VoicePrefs
from contextos.voice.service import _Said, set_service
from contextos.voice.stt import EARS
from contextos.voice.tts import VOICES
from contextos.voice.vad import Endpointer, EnergyVAD, speech_bounds, tune


@pytest.fixture(autouse=True)
def loudness_vad(monkeypatch):
    """A test tone is not a voice: Silero (when installed) would not call it speech."""
    monkeypatch.setattr(vad, "default_scorer", EnergyVAD)


@pytest.fixture
def voice(settings):
    service = fake_service(settings)
    set_service(service)
    yield service
    lab.bakeoff.wait()
    set_service(None)


LISTEN = "ws://127.0.0.1:8000/api/voice/listen"


def command(ms: float = 1000) -> bytes:
    """Half a second of a quiet room, a 'command', then a second of quiet."""
    return hush(500) + tone(ms) + hush(1000)


# -- knowing when you stopped (F1.5) -----------------------------------------------------

def test_one_command_is_one_utterance_noticed_soon_after_it_ends():
    ep = Endpointer(EnergyVAD(), silence_ms=400)
    done = ep.feed(command(1000))
    assert len(done) == 1
    u = done[0]
    assert 1400 <= u.end_ms <= 1600
    assert 350 <= u.noticed_ms - u.end_ms <= 480
    assert u.start_ms <= 500
    assert len(u.audio) > 2 * EARS_RATE  # the speech and a little either side


def test_audio_can_arrive_in_any_size_of_piece():
    ep = Endpointer(EnergyVAD(), silence_ms=400)
    audio = command(800)
    done = []
    for i in range(0, len(audio), 1234):  # odd sizes, not whole frames
        done += ep.feed(audio[i:i + 1234])
    assert len(done) == 1


def test_a_click_is_not_a_command():
    assert Endpointer(EnergyVAD()).feed(hush(500) + tone(60) + hush(1000)) == []


def test_stop_ends_what_was_being_said():
    ep = Endpointer(EnergyVAD())
    assert ep.feed(hush(300) + tone(800)) == []
    assert ep.speaking
    u = ep.flush()
    assert u is not None and u.end_ms >= 1000
    assert ep.flush() is None


def test_speech_bounds_and_tuning():
    start, end = speech_bounds(command(1000), EnergyVAD())
    assert 400 <= start <= 560 and 1400 <= end <= 1600
    results = tune([command(900), command(1500)], EnergyVAD())
    best = results[0]
    assert best.cut_off == 0 and best.kept_listening == 0
    assert best.delay_ms is not None


# -- the student's words (F1.4) ----------------------------------------------------------------

def test_vocabulary_and_fixes(session):
    session.add(Subject(name="Database Management Systems", code="BCS403", aliases=["DBMS"]))
    session.commit()
    words = hints.vocabulary(session)
    n = len(hints.COMMAND_WORDS)
    assert words[:2] == ["Kubo", "what's due"]
    assert words[n:n + 2] == ["BCS403", "DBMS"] and words[-1] == "Database Management Systems"
    assert "Spotify" in words and "kholo" in words
    assert "due, kholo" in hints.prompt(words)
    assert hints.prompt(words).endswith(f". {hints.EXAMPLES}")  # last, never first
    assert hints.prompt([]) == ""
    assert hints.fix("D B M S ke notes kholo", words) == "DBMS ke notes kholo"
    assert hints.fix("bcs 403 ka assignment", words) == "BCS403 ka assignment"
    assert hints.fix("open spotifi", words) == "open Spotify"
    assert hints.fix("open my notes", words + ["Nodes"]) == "open my notes"


def test_many_subjects_never_push_the_command_words_or_apps_out(session):
    for i in range(40):
        session.add(Subject(name=f"Open Elective Number {i}", code=f"BOE{100 + i}", semester=3))
    session.add(Subject(name="Compiler Design", code="BCS601", semester=6))
    session.add(Subject(name="Yoga", semester=6))  # no code or alias: its name goes first
    session.commit()
    p = hints.prompt(hints.vocabulary(session))
    assert "lab, Yoga, BCS601, BOE139" in p  # the newest semester first
    assert all(app in p for app in ("Calculator", "VS Code", "WhatsApp", "Classroom"))
    assert len(p) <= 600
    assert p.startswith("Kubo, what's due, due, kholo")
    assert p.endswith(hints.EXAMPLES)


def test_prefs_round_trip(session):
    assert voice_prefs.load(session) == VoicePrefs()
    saved = voice_prefs.save(session, VoicePrefs(voice="fake:en", speed=1.2,
                                                 pronunciations={" Kubo ": "Koobo"}))
    assert voice_prefs.load(session) == saved
    assert saved.pronunciations == {"Kubo": "Koobo"}


# -- the voice service and API (F1.9) ---------------------------------------------------------

def test_status_lists_voices_ears_and_models(client, voice):
    body = client.get("/api/voice").json()
    assert body["prefs"]["voice"] == "browser"
    voices = {v["id"]: v for v in body["voices"]}
    assert voices["fake:en"]["ready"] and voices["browser"]["ready"]
    assert voices["kokoro:af_heart"]["ready"] is False
    assert {m["id"] for m in body["models"]} >= {"whisper-base", "kokoro-small"}
    whisper = next(m for m in body["models"] if m["id"] == "whisper-base")
    assert whisper["state"] == "absent" and whisper["size"] > 100_000_000
    assert whisper["licence"] == "MIT" and whisper["source"].startswith("https://")


def test_choosing_a_voice(client, voice):
    assert client.put("/api/voice/prefs", json={"voice": "nobody"}).status_code == 422
    r = client.put("/api/voice/prefs", json={"voice": "fake:en", "ears": "fake:ears",
                                             "speed": 1.1})
    assert r.status_code == 200
    assert client.get("/api/voice").json()["prefs"]["voice"] == "fake:en"
    assert client.put("/api/voice/prefs", json={"speed": 9}).status_code == 422


def test_the_browser_voice_gets_the_same_words(client, voice):
    r = client.post("/api/voice/say-text", json={"text": "BCS403 is due in 5 days, 23:59."})
    assert r.json()["text"] == "B C S four zero three is due in five days, by the end of the day."


def test_speak_streams_pcm(client, voice):
    client.put("/api/voice/prefs", json={"voice": "fake:en"})
    r = client.post("/api/voice/speak", json={"text": "Done. Opened your DBMS notes."})
    assert r.status_code == 200
    assert r.headers["x-sample-rate"] == "24000"
    assert len(r.content) > 1000 and len(r.content) % 2 == 0
    said = [text for _, text in voice.tts["fake"].calls]
    assert said == ["Done.", "Opened your D B M S notes."]


def test_speak_says_why_a_voice_cannot_speak(client, voice):
    r = client.post("/api/voice/speak", json={"text": "Hi", "voice": "kokoro:af_heart"})
    assert r.status_code == 503
    assert "Kokoro Heart" in r.json()["detail"]
    r = client.post("/api/voice/speak", json={"text": "Hi", "voice": "browser"})
    assert r.status_code == 503


def test_hinglish_sentences_go_to_the_hindi_voice(client, voice):
    client.put("/api/voice/prefs", json={"voice": "fake:en", "hindi_voice": "fake:hi"})
    client.post("/api/voice/speak", json={"text": "I opened all of your notes. Haan, ho gaya!"})
    assert voice.tts["fake"].calls == [("fake:en", "I opened all of your notes."),
                                       ("fake:hi", "हाँ, हो गया!")]


@pytest.mark.parametrize("reply, said", [
    # "Hey!" used to be in one voice and the rest in another.
    ("Hey! Kya haal hai?", ["Hey!", "क्या हाल है?"]),
    ("Good morning! Aaj ka kya plan hai?", ["Good morning!", "आज का क्या plan है?"]),
    ("DBMS ke notes khol diye. Anything else?", ["D B M S के notes खोल दिए.", "Anything else?"]),
    # It starts in Hinglish, and the cards read after it are English.
    ("Aaj 1 cheez due hai. DBMS Assignment 2, due today. It is from your teacher.",
     ["आज 1 चीज़ due है.", "D B M S Assignment two, due today.", "It is from your teacher."]),
])
def test_a_hinglish_reply_keeps_one_voice(client, voice, reply, said):
    client.put("/api/voice/prefs", json={"voice": "fake:en", "hindi_voice": "fake:hi"})
    client.post("/api/voice/speak", json={"text": reply})
    assert voice.tts["fake"].calls == [("fake:hi", s) for s in said]


def test_what_kubo_said_lately_is_not_made_again(client, voice):
    client.put("/api/voice/prefs", json={"voice": "fake:en"})
    audio = [client.post("/api/voice/speak", json={"text": "Hey! What's up?"}).content
             for _ in range(2)]
    assert audio[0] == audio[1] and len(voice.tts["fake"].calls) == 2  # two sentences, once
    client.put("/api/voice/prefs", json={"voice": "fake:en", "speed": 1.5})
    client.post("/api/voice/speak", json={"text": "Hey! What's up?"})
    assert len(voice.tts["fake"].calls) == 4  # at another speed it is another sound
    voice.downloads.on_removed("any-model")
    assert voice.said.size == 0


def test_only_the_latest_speech_is_kept():
    said = _Said(limit=10)
    said.put("a", b"1234")
    said.put("b", b"1234")
    assert said.get("a") == b"1234"  # used again, so "b" is now the oldest
    said.put("c", b"1234")
    assert said.get("b") is None and said.get("a") and said.get("c")
    assert said.size == 8


def test_a_slow_voice_gets_a_long_sentence_in_phrases(client, voice):
    voice.tts["fake"].slow = True
    client.put("/api/voice/prefs", json={"voice": "fake:en", "hindi_voice": "fake:hi"})
    client.post("/api/voice/speak", json={"text": "Arre, koi baat nahi! Sabse chhota chapter "
                                          "uthao aur bas wahi khatam karo, baaki halka lagega."})
    assert [text for _, text in voice.tts["fake"].calls] == [
        "अरे, कोई बात नहीं!", "सबसे छोटा chapter उठाओ और बस वही ख़त्म करो,", "बाकी हल्का लगेगा."]


def test_transcribe_corrects_names(client, voice, session):
    session.add(Subject(name="Operating Systems", aliases=["OS"]))
    session.commit()
    voice.stt["fake"].replies = ["open spotifi"]
    client.put("/api/voice/prefs", json={"ears": "fake:ears"})
    r = client.post("/api/voice/transcribe", content=wav_bytes(command(), EARS_RATE))
    body = r.json()
    assert r.status_code == 200, body
    assert body["text"] == "open Spotify" and body["heard"] == "open spotifi"
    sent = voice.stt["fake"].calls[0]
    assert "Operating Systems" in sent["hints"] and sent["lang"] == "en"
    assert client.post("/api/voice/transcribe", content=b"not audio").status_code == 400
    r = client.post("/api/voice/transcribe?ears=chrome", content=wav_bytes(command(),
                                                                          EARS_RATE))
    assert r.status_code == 503


def test_listening_live(client, voice):
    voice.stt["fake"].replies = ["kal kya due hai"]
    audio = command(900)
    with client.websocket_connect(LISTEN, headers={"origin": "http://127.0.0.1:8000"}) as ws:
        ws.send_json({"type": "start", "rate": EARS_RATE, "ears": "fake:ears"})
        assert ws.receive_json()["type"] == "ready"
        for i in range(0, len(audio), 3200):  # 100 ms at a time, like the app
            ws.send_bytes(audio[i:i + 3200])
        seen = [ws.receive_json(), ws.receive_json()]
        assert [m["type"] for m in seen] == ["speech", "text"]
        assert seen[1]["text"] == "kal kya due hai"
        assert 300 <= seen[1]["noticed_ms"] <= 500
        ws.send_text(json.dumps({"type": "stop"}))
        assert ws.receive_json()["type"] == "done"


def test_listening_refuses_other_sites_and_unready_ears(client, voice):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(LISTEN, headers={"origin": "https://evil.example"}) as ws:
            ws.receive_json()
    with client.websocket_connect(LISTEN) as ws:
        ws.send_json({"type": "start", "ears": "whisper:base"})
        msg = ws.receive_json()
        assert msg["type"] == "error" and "isn't available" in msg["message"]


def test_downloads_need_consent(client, voice):
    r = client.post("/api/voice/models/whisper-base/download", json={})
    assert r.status_code == 400 and "agree" in r.json()["detail"]
    assert client.post("/api/voice/models/nothing/download",
                       json={"agree": True}).status_code == 404


# -- the natural voice in one step ----------------------------------------------------------------

@pytest.fixture
def natural(client, settings, tmp_path):
    """A service whose three set-up models are a few bytes each, from a pretend server."""
    gate = threading.Event()
    gate.set()

    def handler(request):
        gate.wait(5)
        return httpx.Response(200, content=request.url.path.encode())

    def tiny(model_id: str) -> ModelInfo:
        name = f"/{model_id}.bin"
        return dataclasses.replace(MODELS[model_id], files=(ModelFile(
            f"https://models.test{name}", "model.bin", len(name),
            sha256=hashlib.sha256(name.encode()).hexdigest()),))

    downloads = Downloads(tmp_path / "natural", catalog={m: tiny(m) for m in setup.MODELS},
                          client_factory=lambda: httpx.Client(
                              transport=httpx.MockTransport(handler)))
    service = fake_service(settings, downloads=downloads)
    service.gate = gate
    set_service(service)
    yield service
    gate.set()
    set_service(None)


def _settled(service) -> None:
    for model in setup.MODELS:
        service.downloads.wait(model)
    for thread in threading.enumerate():  # the last one to arrive also switches
        if thread.name.startswith("download-"):
            thread.join(5)


def test_the_natural_voice_downloads_after_one_yes_and_kubo_switches(client, natural):
    r = client.post("/api/voice/setup", json={})
    assert r.status_code == 400 and "agree" in r.json()["detail"]
    assert client.get("/api/voice").json()["models"][0]["state"] == "absent"

    client.put("/api/voice/prefs", json={"speed": 1.2, "pronunciations": {"Iyer": "Eye-er"}})
    assert client.post("/api/voice/setup", json={"agree": True}).status_code == 200
    _settled(natural)
    status = client.get("/api/voice").json()
    assert {m["state"] for m in status["models"]} == {"ready"}
    assert status["setup"]["waiting"] is False
    chosen = {k: status["prefs"][k] for k in ("voice", "hindi_voice", "ears")}
    assert chosen == setup.CHOICE
    # What else the student chose is kept.
    assert status["prefs"]["speed"] == 1.2 and status["prefs"]["pronunciations"]


def test_a_voice_chosen_during_the_download_stays(client, natural):
    natural.gate.clear()
    client.post("/api/voice/setup", json={"agree": True})
    assert client.get("/api/voice").json()["setup"]["waiting"] is True
    client.put("/api/voice/prefs", json={"speed": 1.1})  # not another voice: still switching
    assert natural.setup.waiting
    client.put("/api/voice/prefs", json={"voice": "fake:en"})
    natural.gate.set()
    _settled(natural)
    assert client.get("/api/voice").json()["prefs"]["voice"] == "fake:en"


def test_the_set_up_can_be_paused_and_carried_on(client, natural):
    natural.gate.clear()
    client.post("/api/voice/setup", json={"agree": True})
    threading.Timer(0.2, natural.gate.set).start()
    assert client.post("/api/voice/setup/pause").json()["waiting"] is False
    _settled(natural)
    assert client.get("/api/voice").json()["prefs"]["voice"] == "browser"
    client.post("/api/voice/setup", json={"agree": True})
    _settled(natural)
    assert client.get("/api/voice").json()["prefs"]["voice"] == setup.CHOICE["voice"]


def test_the_set_up_names_real_voices_and_models():
    voices = {v.id: v for v in VOICES}
    assert set(setup.MODELS) <= set(MODELS)
    for key in ("voice", "hindi_voice"):
        assert set(voices[setup.CHOICE[key]].models) & set(setup.MODELS)
    ears = next(e for e in EARS if e.id == setup.CHOICE["ears"])
    assert set(ears.models) & set(setup.MODELS)


# -- the voice lab (F1.1, F1.2) -------------------------------------------------------------------

def test_scoring_words():
    assert lab.words("BCS403 ka D B M S, done!") == ["bcs", "403", "ka", "dbms", "done"]
    assert lab.to_latin("हाँ, हो गया") == "haan, ho gaya"
    assert lab.word_error_rate("open spotify", "Open Spotify.") == 0
    assert lab.word_error_rate("open spotify", "open") == 0.5


def test_understood_allows_translation_but_not_wrong_names():
    clip = VoiceClip(said="DBMS ke notes kholo", meant="open my DBMS notes")
    words = ["DBMS", "Spotify"]
    assert lab.understood(clip, "DBMS ke notes kholo", words)
    assert lab.understood(clip, "Open my DBMS notes.", words)
    assert not lab.understood(clip, "open my notes", words)
    spotify = VoiceClip(said="open Spotify", meant="open Spotify")
    assert not lab.understood(spotify, "open Spotty", words)


def _record(client, ms=900) -> dict:
    r = client.post("/api/voice/lab/clips", content=wav_bytes(command(ms), EARS_RATE))
    assert r.status_code == 201, r.text
    return r.json()


def test_recording_labelling_and_deleting(client, voice, settings, session):
    clip = _record(client)
    assert 2000 <= clip["duration_ms"] <= 2500
    assert 1300 <= clip["speech_end_ms"] <= 1500
    r = client.patch(f"/api/voice/lab/clips/{clip['id']}", json={
        "said": " DBMS ke notes kholo ", "meant": "open my DBMS notes", "noisy": True,
        "chrome_text": "DBMS ke notes kholo", "chrome_final_ms": clip["speech_end_ms"] + 700})
    edited = r.json()
    assert edited["said"] == "DBMS ke notes kholo" and edited["noisy"] is True
    assert round(edited["chrome_ms"]) == 700
    audio = client.get(f"/api/voice/lab/clips/{clip['id']}/audio")
    assert audio.headers["content-type"] == "audio/wav"
    assert read_wav(audio.content)[1] == EARS_RATE
    state = client.get("/api/voice/lab").json()
    assert len(state["clips"]) == 1 and len(state["commands"]) == 40
    assert len(state["lines"]) == 5
    chrome = state["table"]["ears"][0]
    assert chrome["id"] == "chrome" and chrome["understood"] == 1.0 and chrome["ms"] == 700
    assert client.delete("/api/voice/lab/clips").json() == {"deleted": 1}
    assert not list(lab.clips_dir(settings).glob("*.wav"))
    assert session.exec(select(VoiceClip)).all() == []


def test_too_short_or_not_a_recording(client, voice):
    r = client.post("/api/voice/lab/clips", content=wav_bytes(tone(100), EARS_RATE))
    assert r.status_code == 422 and "too short" in r.json()["detail"]
    assert client.post("/api/voice/lab/clips", content=b"RIFFnope").status_code == 400


def test_bake_off_fills_the_table(client, voice, session):
    session.add(Subject(name="Database Management Systems", aliases=["DBMS"]))
    session.commit()
    for said in ("DBMS ke notes kholo", "open Spotify"):
        clip = _record(client)
        client.patch(f"/api/voice/lab/clips/{clip['id']}", json={"said": said, "meant": said})
    voice.stt["fake"].replies = ["", "DBMS ke notes kholo", "open spotify"]  # first: warm-up
    for voice_id, kind, rating in (("fake:en", "english", 4), ("fake:en", "hinglish", 2)):
        assert client.post("/api/voice/lab/ratings", json={
            "voice_id": voice_id, "kind": kind, "rating": rating}).status_code == 204
    r = client.post("/api/voice/lab/run", json={"ears": ["fake:ears"], "voices": ["fake:en"]})
    assert r.json()["running"] is True
    status = lab.bakeoff.wait()
    assert status["running"] is False and status["error"] is None
    assert status["done"] == status["total"] == 2 + 5
    state = client.get("/api/voice/lab").json()
    ears = next(r for r in state["table"]["ears"] if r["id"] == "fake:ears")
    assert ears["understood"] == 1.0 and ears["clips"] == 2
    voice_row = state["table"]["voices"][0]
    assert voice_row["id"] == "fake:en" and voice_row["english"] == 4
    assert voice_row["first_sound_ms"] is not None and voice_row["real_time"] is not None
    assert state["vad"]["best"]["cut_off"] == 0
    first = state["clips"][0]["id"]
    assert state["heard"][str(first)]["fake:ears"] == "DBMS ke notes kholo"
    report = client.get("/api/voice/lab/report").text
    assert "| Test ears | 100% | 100% (2 of 2)" in report
    assert "| Test voice | 4.0 | 2.0 |" in report
    # Deleting the recordings deletes what was heard in them, not the voice timings
    client.delete("/api/voice/lab/clips")
    kinds = {r.kind for r in session.exec(select(VoiceResult)).all()}
    assert kinds == {"voice"}


def test_bake_off_refuses_engines_that_are_not_ready(client, voice):
    r = client.post("/api/voice/lab/run", json={"ears": ["whisper:base"]})
    assert r.status_code == 422 and "Whisper base" in r.json()["detail"]
    assert client.post("/api/voice/lab/run", json={}).status_code == 400
