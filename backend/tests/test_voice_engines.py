"""F1.10 downloads with consent, and each engine's adapter.

No real downloads, models or services: a fake server for downloads, a fake
transport for the online services, and stand-in modules for the laptop engines
that check Kubo calls them the way their real APIs expect (piper-tts 1.9,
kokoro-onnx 0.6, faster-whisper 1.2).
"""

import base64
import hashlib
import importlib.machinery
import json
import sys
import threading
import time
import types
from dataclasses import dataclass

import httpx
import pytest

from contextos.voice import downloads as downloads_module
from contextos.voice.audio import wav_bytes
from contextos.voice.base import INSTALL, VoiceUnavailable
from contextos.voice.catalog import MODELS, ModelFile, ModelInfo
from contextos.voice.downloads import READY, DownloadError, Downloads, file_ok
from contextos.voice.fake import tone
from contextos.voice.stt import EARS, GroqEngine, SarvamEars, WhisperEngine
from contextos.voice.tts import VOICES, GeminiEngine, KokoroEngine, PiperEngine, SarvamEngine

A = bytes(range(256)) * 1200  # 300 KB: more than one download chunk
B = b'{"config": true}'


def model(model_id: str = "test-model", a: bytes = A, b: bytes = B) -> ModelInfo:
    return ModelInfo(
        id=model_id, title="Test model", kind="voice", engine="piper", package="x",
        module="x", licence="MIT", licence_url="https://x.test", source="https://x.test",
        note="", files=(
            ModelFile("https://models.test/a.bin", "a.bin", len(a),
                      sha256=hashlib.sha256(a).hexdigest()),
            ModelFile("https://models.test/b.json", "b.json", len(b),
                      git_sha1=hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()),
        ))


class Dropped(httpx.SyncByteStream):
    def __init__(self, data: bytes):
        self.data = data

    def __iter__(self):
        yield self.data
        raise httpx.ReadError("connection lost")


class Slow(httpx.SyncByteStream):
    def __init__(self, data: bytes):
        self.data = data

    def __iter__(self):
        for i in range(0, len(self.data), 1000):
            time.sleep(0.01)
            yield self.data[i:i + 1000]


class Server:
    def __init__(self, files: dict[str, bytes]):
        self.files = files
        self.requests: list[tuple[str, str | None]] = []
        self.drop_after: int | None = None
        self.slow = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        rng = request.headers.get("range")
        self.requests.append((url, rng))
        body = self.files[url]
        start, status = 0, 200
        if rng:
            start = int(rng.split("=")[1].split("-")[0])
            if start >= len(body):
                return httpx.Response(416)
            status = 206
        data = body[start:]
        if url.endswith("a.bin") and self.drop_after is not None:
            n, self.drop_after = self.drop_after, None
            return httpx.Response(status, stream=Dropped(data[:n]))
        if url.endswith("a.bin") and self.slow:
            return httpx.Response(status, stream=Slow(data))
        return httpx.Response(status, content=data)


@pytest.fixture
def server():
    return Server({"https://models.test/a.bin": A, "https://models.test/b.json": B})


def make(tmp_path, server, info: ModelInfo | None = None) -> Downloads:
    info = info or model()
    return Downloads(tmp_path / "models", catalog={info.id: info},
                     client_factory=lambda: httpx.Client(
                         transport=httpx.MockTransport(server.handler)))


# -- downloads -----------------------------------------------------------------------------

def test_a_download_is_checked_and_marked_ready(tmp_path, server):
    d = make(tmp_path, server)
    assert d.status("test-model")["state"] == "absent"
    d.start("test-model")
    status = d.wait("test-model")
    assert status == {"state": "ready", "done": len(A) + len(B), "total": len(A) + len(B),
                      "error": None}
    folder = tmp_path / "models" / "test-model"
    assert (folder / "a.bin").read_bytes() == A and (folder / READY).is_file()
    assert d.path("test-model") == folder


def test_asking_again_changes_nothing(tmp_path, server):
    """While it downloads, and once it is there. (Both waited for ever once.)"""
    d = make(tmp_path, server)
    server.slow = True
    d.start("test-model")
    assert d.start("test-model")["state"] == "downloading"
    assert d.wait("test-model")["state"] == "ready"
    assert d.start("test-model")["state"] == "ready"
    assert len([1 for url, _ in server.requests if url.endswith("a.bin")]) == 1


def test_a_dropped_download_resumes_where_it_stopped(tmp_path, server):
    d = make(tmp_path, server)
    server.drop_after = 100_000
    d.start("test-model")
    status = d.wait("test-model")
    assert status["state"] == "failed" and "internet" in status["error"]
    assert status["done"] == 100_000
    d.start("test-model")
    assert d.wait("test-model")["state"] == "ready"
    a_requests = [rng for url, rng in server.requests if url.endswith("a.bin")]
    assert a_requests == [None, "bytes=100000-"]
    assert (tmp_path / "models" / "test-model" / "a.bin").read_bytes() == A


def test_a_damaged_file_is_thrown_away(tmp_path, server):
    server.files["https://models.test/a.bin"] = b"x" * len(A)
    d = make(tmp_path, server)
    d.start("test-model")
    status = d.wait("test-model")
    assert status["state"] == "failed" and "damaged" in status["error"]
    assert not list((tmp_path / "models" / "test-model").glob("a.bin*"))


def test_not_enough_disk_space(tmp_path, server, monkeypatch):
    monkeypatch.setattr(downloads_module.shutil, "disk_usage",
                        lambda _p: types.SimpleNamespace(free=1000))
    d = make(tmp_path, server)
    d.start("test-model")
    status = d.wait("test-model")
    assert status["state"] == "failed" and "Not enough free space" in status["error"]


def test_cancel_and_remove(tmp_path, server):
    removed = []
    server.slow = True
    d = make(tmp_path, server)
    d.on_removed = removed.append
    d.start("test-model")
    deadline = time.time() + 5
    while d.status("test-model")["done"] == 0 and time.time() < deadline:
        time.sleep(0.01)
    status = d.cancel("test-model")
    assert status["state"] == "cancelled" and 0 < status["done"] < len(A)
    d.remove("test-model")
    assert d.status("test-model")["state"] == "absent"
    assert not (tmp_path / "models" / "test-model").exists()
    assert removed == ["test-model"]


def test_unknown_models_and_hashes(tmp_path, server):
    d = make(tmp_path, server)
    with pytest.raises(DownloadError):
        d.start("nothing")
    path = tmp_path / "f.json"
    path.write_bytes(B)
    assert file_ok(path, ModelFile("", "f.json", len(B), md5=hashlib.md5(B).hexdigest()))
    assert not file_ok(path, ModelFile("", "f.json", len(B), md5="0" * 32))


def test_the_catalogue_pins_every_file():
    for m in MODELS.values():
        assert m.licence and m.source.startswith("https://") and m.note
        for f in m.files:
            assert f.url.startswith("https://") and f.size > 0
            assert f.sha256 or f.md5 or f.git_sha1, f.url
            assert "/resolve/main/" not in f.url, "pin a revision, not main"
    assert MODELS["whisper-base"].size == 145217532 + 2309 + 2203239 + 459861


# -- online engines ------------------------------------------------------------------------

def transport(reply, seen: list):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(request) if callable(reply) else reply
    return httpx.Client(transport=httpx.MockTransport(handler))


def form(request: httpx.Request) -> str:
    return request.read().decode("latin-1")


def test_groq_ears():
    seen = []
    client = transport(httpx.Response(200, json={"text": " open spotify ", "language": "en",
                                                 "segments": [{"avg_logprob": -0.1}]}), seen)
    ears = next(e for e in EARS if e.engine == "groq")
    t = GroqEngine("gsk_test", client).transcribe(tone(500), ears, lang="en",
                                                  hints="Spotify, DBMS.")
    assert t.text == "open spotify" and t.language == "en" and 0.9 < t.confidence < 0.91
    request = seen[0]
    assert str(request.url) == "https://api.groq.com/openai/v1/audio/transcriptions"
    assert request.headers["authorization"] == "Bearer gsk_test"
    body = form(request)
    for part in ('name="model"', "whisper-large-v3-turbo", 'name="prompt"', "Spotify, DBMS.",
                 'name="language"', 'name="file"; filename="command.wav"', "RIFF"):
        assert part in body
    assert GroqEngine("").problem(ears) == "Needs a Groq API key (GROQ_API_KEY in backend/.env)."


@pytest.mark.parametrize("status, words", [(401, "did not accept the API key"),
                                           (429, "busy or its free requests"),
                                           (503, "having trouble")])
def test_online_errors_are_sentences(status, words):
    ears = next(e for e in EARS if e.engine == "groq")
    with pytest.raises(VoiceUnavailable, match=words):
        GroqEngine("k", transport(httpx.Response(status), [])).transcribe(tone(100), ears)


def test_offline_is_said_plainly():
    def boom(request):
        raise httpx.ConnectError("no route")
    ears = next(e for e in EARS if e.engine == "groq")
    with pytest.raises(VoiceUnavailable, match="Is the internet on"):
        GroqEngine("k", transport(boom, [])).transcribe(tone(100), ears)


def test_sarvam_ears_in_code_mixed_mode():
    seen = []
    client = transport(httpx.Response(200, json={"transcript": "DBMS के notes खोलो",
                                                 "language_code": "hi-IN"}), seen)
    ears = next(e for e in EARS if e.engine == "sarvam")
    t = SarvamEars("sk", client).transcribe(tone(300), ears, keyterms=["DBMS", "BCS403"])
    assert t.text == "DBMS के notes खोलो" and t.language == "hi-IN"
    request = seen[0]
    assert request.headers["api-subscription-key"] == "sk"
    body = form(request)
    assert "codemix" in body and "unknown" in body and "saaras:v4" in body
    assert json.dumps(["DBMS", "BCS403"]) in body


def test_gemini_voice():
    seen = []
    pcm = tone(200, rate=24000)
    reply = {"steps": [{"type": "user_input"}, {"type": "model_output", "content": [
        {"type": "text", "text": "ok"}, {"type": "audio",
                                         "data": base64.b64encode(pcm).decode()}]}]}
    engine = GeminiEngine("AIza-test", "gemini-3.8-flash-tts",
                          transport(httpx.Response(200, json=reply), seen))
    voice = next(v for v in VOICES if v.id == "gemini:Kore")
    assert list(engine.synthesize("Hello there.", voice, 1.0)) == [(pcm, 24000)]
    request = seen[0]
    assert str(request.url).endswith("/v1beta/interactions")
    assert request.headers["x-goog-api-key"] == "AIza-test"
    body = json.loads(request.content)
    assert body["model"] == "gemini-3.8-flash-tts"
    assert body["input"][0]["content"][0]["text"] == "Hello there."
    assert body["response_format"] == {"type": "audio", "mime_type": "audio/l16",
                                       "sample_rate": 24000}
    assert body["generation_config"]["speech_config"] == [{"voice": "Kore"}]
    assert GeminiEngine("", "m").problem(voice).startswith("Needs a Gemini API key")


def test_sarvam_voice_gets_hindi_in_devanagari():
    seen = []
    pcm = tone(200, rate=24000)
    audio = base64.b64encode(wav_bytes(pcm, 24000)).decode()
    engine = SarvamEngine("sk", client=transport(httpx.Response(200, json={
        "request_id": "1", "audios": [audio]}), seen))
    voice = next(v for v in VOICES if v.id == "sarvam:priya")
    assert list(engine.synthesize("हाँ, हो गया!", voice, 1.2)) == [(pcm, 24000)]
    body = json.loads(seen[0].content)
    assert body == {"text": "हाँ, हो गया!", "language_code": "hi-IN", "speaker": "priya",
                    "model": "bulbul:v3", "pace": 1.2, "speech_sample_rate": 24000}
    list(engine.synthesize("Your notes are open.", voice, 1.0))
    assert json.loads(seen[1].content)["language_code"] == "en-IN"


# -- laptop engines, through stand-in modules ------------------------------------------------

def stub_module(monkeypatch, name: str, **attrs) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__spec__ = importlib.machinery.ModuleSpec(name, None)
    for key, value in attrs.items():
        setattr(module, key, value)
    monkeypatch.setitem(sys.modules, name, module)
    return module


def ready_downloads(tmp_path, model_id: str, names: tuple[str, ...]) -> Downloads:
    files = tuple(ModelFile(f"https://x.test/{n}", n, 4) for n in names)
    info = ModelInfo(model_id, "t", "voice", "x", "x", "x", "MIT", "https://x", "https://x",
                     "n", files)
    folder = tmp_path / "models" / model_id
    folder.mkdir(parents=True)
    for n in names:
        (folder / n).write_bytes(b"1234")
    (folder / READY).write_text("{}")
    return Downloads(tmp_path / "models", catalog={model_id: info})


def test_piper_adapter(tmp_path, monkeypatch):
    calls = {}

    @dataclass
    class SynthesisConfig:
        length_scale: float | None = None

    class Chunk:
        sample_rate = 22050
        audio_int16_bytes = b"\x01\x00" * 10

    class PiperVoice:
        @staticmethod
        def load(path, config_path=None):
            calls["load"] = (path, config_path)
            return PiperVoice()

        def synthesize(self, text, syn_config=None):
            calls["say"] = (text, syn_config.length_scale)
            yield Chunk()

    voice = next(v for v in VOICES if v.id == "piper:en_GB-alba-medium")
    assert PiperEngine(Downloads(tmp_path / "none")).problem(voice) in (INSTALL,
                                                                     "Not downloaded yet.")
    stub_module(monkeypatch, "piper_tts", PiperVoice=PiperVoice, SynthesisConfig=SynthesisConfig)
    d = ready_downloads(tmp_path, "piper-en_GB-alba-medium", ("voice.onnx", "voice.onnx.json"))
    engine = PiperEngine(d)
    assert engine.problem(voice) is None
    assert list(engine.synthesize("Hello.", voice, 1.25)) == [(b"\x01\x00" * 10, 22050)]
    folder = tmp_path / "models" / "piper-en_GB-alba-medium"
    assert calls["load"] == (folder / "voice.onnx", folder / "voice.onnx.json")
    assert calls["say"] == ("Hello.", 0.8)
    engine.unload("piper-en_GB-alba-medium")
    assert engine._loaded == {}


def test_kokoro_adapter(tmp_path, monkeypatch):
    import numpy as np

    made = []

    class Tokenizer:
        def phonemize(self, text, lang="en-us"):
            return {"notes खोलो।": "(en)nˈəʊts(hi) kʰˈoːloː.", "Hi.": "hˈaɪ."}[text]

    class Kokoro:
        def __init__(self, model_path, voices_path):
            made.append((model_path, voices_path))
            self.tokenizer = Tokenizer()

        def create(self, text, voice, speed=1.0, lang="en-us", is_phonemes=False):
            assert is_phonemes
            made.append((text, voice, speed, lang))
            return np.zeros(240, dtype=np.float32), 24000

    stub_module(monkeypatch, "kokoro_onnx", Kokoro=Kokoro)
    d = ready_downloads(tmp_path, "kokoro-small", ("model.onnx", "voices.bin"))
    engine = KokoroEngine(d)
    alpha = next(v for v in VOICES if v.id == "kokoro:hf_alpha")
    heart = next(v for v in VOICES if v.id == "kokoro:af_heart")
    assert engine.problem(alpha) is None
    pcm, rate = next(engine.synthesize("notes खोलो।", alpha, 1.0))
    next(engine.synthesize("Hi.", heart, 1.1))
    assert rate == 24000 and len(pcm) == 480
    folder = tmp_path / "models" / "kokoro-small"
    assert made[0] == (str(folder / "model.onnx"), str(folder / "voices.bin"))
    # The marks espeak puts around English words are never said ("en notes hi kholo").
    assert made[1] == ("nˈəʊts kʰˈoːloː.", "hf_alpha", 1.0, "hi")
    assert made[2] == ("hˈaɪ.", "af_heart", 1.1, "en-us")
    assert len([m for m in made if len(m) == 2]) == 1  # one model, shared by its voices


def test_whisper_adapter(tmp_path, monkeypatch):
    seen = {}

    @dataclass
    class Segment:
        text: str
        avg_logprob: float

    class WhisperModel:
        def __init__(self, path, **kw):
            seen["init"] = (path, kw)

        def transcribe(self, audio, **kw):
            seen["transcribe"] = kw
            return iter([Segment(" DBMS ke notes", -0.2), Segment(" kholo", -0.4)]), \
                types.SimpleNamespace(language="hi")

    stub_module(monkeypatch, "faster_whisper", WhisperModel=WhisperModel)
    d = ready_downloads(tmp_path, "whisper-base",
                        ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"))
    ears = next(e for e in EARS if e.id == "whisper:base")
    engine = WhisperEngine(d, threads=2)
    assert engine.problem(ears) is None
    t = engine.transcribe(tone(300), ears, lang="hi", hints="DBMS.")
    assert t.text == "DBMS ke notes kholo" and t.language == "hi"
    path, kw = seen["init"]
    assert path == str(tmp_path / "models" / "whisper-base")
    assert kw == {"device": "cpu", "compute_type": "int8", "cpu_threads": 2,
                  "local_files_only": True}
    assert seen["transcribe"]["language"] == "hi"
    assert seen["transcribe"]["initial_prompt"] == "DBMS."
    assert seen["transcribe"]["beam_size"] == 1 and seen["transcribe"]["vad_filter"] is False


def test_engines_load_once_even_when_asked_together(tmp_path, monkeypatch):
    loads = []

    class PiperVoice:
        @staticmethod
        def load(path, config_path=None):
            loads.append(path)
            time.sleep(0.05)
            return PiperVoice()

    stub_module(monkeypatch, "piper_tts", PiperVoice=PiperVoice)
    d = ready_downloads(tmp_path, "piper-en_GB-alba-medium", ("voice.onnx", "voice.onnx.json"))
    engine = PiperEngine(d)
    voice = next(v for v in VOICES if v.id == "piper:en_GB-alba-medium")
    threads = [threading.Thread(target=engine.loaded, args=(voice,)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(loads) == 1


def test_warming_loads_the_chosen_laptop_voice_once(tmp_path, monkeypatch, settings):
    from contextos.voice.prefs import VoicePrefs
    from contextos.voice.service import VoiceService

    loads = []

    class PiperVoice:
        @staticmethod
        def load(path, config_path=None):
            loads.append(path)
            return PiperVoice()

    stub_module(monkeypatch, "piper_tts", PiperVoice=PiperVoice)
    d = ready_downloads(tmp_path, "piper-en_GB-alba-medium", ("voice.onnx", "voice.onnx.json"))
    service = VoiceService(settings, downloads=d)
    service.warm(VoicePrefs(voice="piper:en_GB-alba-medium")).join(5)
    service.warm(VoicePrefs(voice="piper:en_GB-alba-medium")).join(5)
    assert len(loads) == 1
    # Removing the model forgets the loaded voice, so a new download is loaded afresh.
    d.remove("piper-en_GB-alba-medium")
    assert service.tts["piper"]._loaded == {}


def test_warming_loads_the_voice_for_hinglish_too(tmp_path, monkeypatch, settings):
    from contextos.voice.prefs import VoicePrefs
    from contextos.voice.service import VoiceService

    loads = []

    class PiperVoice:
        @staticmethod
        def load(path, config_path=None):
            loads.append("piper")
            return PiperVoice()

    class Kokoro:
        def __init__(self, model_path, voices_path):
            loads.append("kokoro")

    stub_module(monkeypatch, "piper_tts", PiperVoice=PiperVoice)
    stub_module(monkeypatch, "kokoro_onnx", Kokoro=Kokoro)
    d = ready_downloads(tmp_path, "piper-en_GB-alba-medium", ("voice.onnx", "voice.onnx.json"))
    d.catalog.update(ready_downloads(tmp_path, "kokoro-full", ("model.onnx", "voices.bin")).catalog)
    service = VoiceService(settings, downloads=d)
    # Alba can't speak Hindi, so Kokoro's Alpha says the Hinglish: both load ahead.
    service.warm(VoicePrefs(voice="piper:en_GB-alba-medium", hindi_voice="kokoro:hf_alpha")).join(5)
    assert loads == ["piper", "kokoro"]
    # A voice that speaks Hindi itself needs no second voice.
    loads.clear()
    fresh = VoiceService(settings, downloads=d)
    fresh.warm(VoicePrefs(voice="kokoro:hf_beta", hindi_voice="piper:en_GB-alba-medium")).join(5)
    assert loads == ["kokoro"]
