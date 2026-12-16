"""The models Kubo can download for its voice and ears (F1.10).

Each file is pinned to a fixed revision with its size and hash, so a download
is the exact file named here or it is refused. Nothing downloads until the
student has seen the name, size, source and licence and agreed (api/voice.py).

Checked on 16 December 2026: sizes, hashes and licences from Hugging Face
(Systran/faster-whisper-*, rhasspy/piper-voices) and the kokoro-onnx releases
on GitHub. The engines themselves come from pip, in the `voice` extra:
faster-whisper (MIT, bundles Silero VAD), piper-tts (GPL-3.0) and kokoro-onnx
(MIT; its phonemizer and espeak-ng are GPL-3.0). Using them is fine; an
installer that bundles the GPL ones must follow the GPL (F7).
"""

from __future__ import annotations

from dataclasses import dataclass

_HF = "https://huggingface.co"
_KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
_PIPER_REV = "58a8b9408e89ae616f72cdef2df05ebce43aa58d"


@dataclass(frozen=True)
class ModelFile:
    url: str
    name: str  # where it is saved inside the model's folder
    size: int
    sha256: str | None = None
    md5: str | None = None
    git_sha1: str | None = None  # Hugging Face's id for small files: sha1 of "blob <size>\0..."


@dataclass(frozen=True)
class ModelInfo:
    id: str
    title: str
    kind: str  # "ears" | "voice"
    engine: str  # whisper | kokoro | piper
    package: str  # the pip package that runs it
    module: str  # what that package is imported as
    licence: str
    licence_url: str
    source: str  # the page a student can check
    note: str
    files: tuple[ModelFile, ...]

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files)


_WHISPER_TOKENIZER = ModelFile("", "tokenizer.json", 2203239,
                               git_sha1="7818adb6de9fa3064d3ff81226fdd675be1f6344")
_WHISPER_VOCAB = ModelFile("", "vocabulary.txt", 459861,
                           git_sha1="c9074644d9d1205686f16d411564729461324b75")


def _whisper(size: str, rev: str, config: tuple[int, str], model: tuple[int, str],
             title: str, note: str) -> ModelInfo:
    base = f"{_HF}/Systran/faster-whisper-{size}/resolve/{rev}"
    files = (
        ModelFile(f"{base}/config.json", "config.json", config[0], git_sha1=config[1]),
        ModelFile(f"{base}/model.bin", "model.bin", model[0], sha256=model[1]),
        ModelFile(f"{base}/tokenizer.json", "tokenizer.json", _WHISPER_TOKENIZER.size,
                  git_sha1=_WHISPER_TOKENIZER.git_sha1),
        ModelFile(f"{base}/vocabulary.txt", "vocabulary.txt", _WHISPER_VOCAB.size,
                  git_sha1=_WHISPER_VOCAB.git_sha1),
    )
    return ModelInfo(
        id=f"whisper-{size}", title=title, kind="ears", engine="whisper",
        package="faster-whisper", module="faster_whisper", licence="MIT",
        licence_url=f"{_HF}/Systran/faster-whisper-{size}",
        source=f"{_HF}/Systran/faster-whisper-{size}", note=note, files=files)


def _kokoro(model_file: str, size: int, sha256: str, id_: str, title: str,
            note: str) -> ModelInfo:
    return ModelInfo(
        id=id_, title=title, kind="voice", engine="kokoro", package="kokoro-onnx",
        module="kokoro_onnx", licence="Apache-2.0",
        licence_url=f"{_HF}/hexgrad/Kokoro-82M",
        source="https://github.com/thewh1teagle/kokoro-onnx", note=note,
        files=(
            ModelFile(f"{_KOKORO}/{model_file}", "model.onnx", size, sha256=sha256),
            ModelFile(f"{_KOKORO}/voices-v1.0.bin", "voices.bin", 28214398,
                      sha256="bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
        ))


def _piper(key: str, onnx: tuple[int, str], config: tuple[int, str], title: str,
           licence: str, licence_url: str, note: str) -> ModelInfo:
    lang, rest = key.split("-", 1)
    name, quality = rest.rsplit("-", 1)
    path = f"{lang.split('_')[0]}/{lang}/{name}/{quality}/{key}"
    base = f"{_HF}/rhasspy/piper-voices/resolve/{_PIPER_REV}/{path}"
    return ModelInfo(
        id=f"piper-{key}", title=title, kind="voice", engine="piper", package="piper-tts",
        module="piper_tts", licence=licence, licence_url=licence_url,
        source=f"{_HF}/rhasspy/piper-voices/tree/main/{path.rsplit('/', 1)[0]}", note=note,
        files=(
            ModelFile(f"{base}.onnx", "voice.onnx", onnx[0], md5=onnx[1]),
            ModelFile(f"{base}.onnx.json", "voice.onnx.json", config[0], md5=config[1]),
        ))


MODELS: dict[str, ModelInfo] = {m.id: m for m in (
    _whisper("tiny", "d90ca5fe260221311c53c58e660288d3deb8d356",
             (2249, "3baa18e2b321a2f489614607852a729fcd516480"),
             (75538270, "dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1"),
             "Whisper tiny (ears)", "The fastest ears, and the least accurate."),
    _whisper("base", "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
             (2309, "867cf1a0fece1394e01d55e287ba2f09a577c046"),
             (145217532, "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9"),
             "Whisper base (ears)", "A good balance on an ordinary laptop."),
    _whisper("small", "536b0662742c02347bc0e980a01041f333bce120",
             (2370, "e5047537059bd8f182d9ca64c470201585015187"),
             (483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
             "Whisper small (ears)", "The most accurate here; may be slow on a 4-core laptop."),
    _kokoro("kokoro-v1.0.int8.onnx", 114119327,
            "ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c",
            "kokoro-small", "Kokoro voices, small",
            "Natural English and Hindi voices in a smaller file. It can be much slower "
            "than the full size: ONNX Runtime runs its compressed layers slowly on many "
            "laptops."),
    _kokoro("kokoro-v1.0.onnx", 325505369,
            "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
            "kokoro-full", "Kokoro voices, full size",
            "The same voices at full quality, in a bigger file. Kubo uses it when both "
            "are downloaded."),
    _piper("en_GB-alba-medium", (63221984, "b802b4229cf62bb98d53a617dfd8fd4c"),
           (6295, "10d5edf2d4fea5090f54f6822f6d3087"), "Piper Alba (English voice)",
           "CC BY 4.0 (voice data)", "https://datashare.ed.ac.uk/handle/10283/3270",
           "A Scottish English woman's voice. Very fast."),
    _piper("en_GB-cori-medium", (63221984, "82937b3877db782440eecfe0b8cb204c"),
           (6354, "01fe92fbeb956e4dec8c996e213cb085"), "Piper Cori (English voice)",
           "CC BY 4.0 (voice data)", "https://www.openslr.org/109/",
           "A British English woman's voice. Very fast."),
    _piper("hi_IN-rohan-medium", (63221984, "39f76bf6bf4d9e5de47a79564c516096"),
           (6357, "bf5ca3199e730bba3a19de2b46844cb6"), "Piper Rohan (Hindi voice)",
           "IndicTTS licence (voice data)",
           "https://www.iitm.ac.in/donlab/indictts/downloads/license.pdf",
           "A Hindi man's voice, for Hinglish replies."),
    _piper("hi_IN-priyamvada-medium", (63516050, "7d5e20c2d1e72de8ed772f222e679626"),
           (4973, "599ca4dc5d421a9c66692433f618e080"), "Piper Priyamvada (Hindi voice)",
           "CC BY-NC-SA 4.0 (voice data)", "https://creativecommons.org/licenses/by-nc-sa/4.0/",
           "A Hindi woman's voice, for Hinglish replies. Personal, non-commercial use "
           "only: never shipped with Kubo."),
)}
