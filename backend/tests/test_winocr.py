"""Windows' own scan reader: how Kubo talks to it, and (on Windows) that it really reads."""

from __future__ import annotations

import io
import json
import sys

import pytest

from contextos.ingest import extract as extract_mod
from contextos.ingest import ocr, winocr
from contextos.ingest.extract import extract
from tests.makefiles import make_scanned_pdf


class FakeProcess:
    """A PowerShell that answers each picture with the next line of `answers`."""

    def __init__(self, answers: list[str]):
        self.stdin, self.stdout = io.StringIO(), iter(answers)
        self.stopped = False

    def poll(self):
        return 0 if self.stopped else None

    def wait(self, timeout=None):
        self.stopped = True

    def kill(self):
        self.stopped = True


@pytest.fixture
def started(monkeypatch):
    """Start pretend readers, and say how often that happened."""
    runs: list[FakeProcess] = []
    scripts: list[list[str]] = []

    def popen(args, **kw):
        runs.append(FakeProcess(scripts.pop(0)))
        return runs[-1]

    monkeypatch.setattr(winocr.subprocess, "Popen", popen)
    return runs, scripts


def test_one_reader_reads_picture_after_picture(started):
    runs, scripts = started
    scripts.append(['{"ready":true}\n', '{"text":"Page one"}\n', '{"text":"Page two"}\n'])
    reader = winocr.WindowsReader()
    assert reader.read(b"png") == "Page one"
    assert len(runs) == 1 and runs[0].stdin.getvalue() == "cG5n\n"  # the picture, and nothing else
    assert reader.read(b"png") == "Page two"
    reader.close()
    assert runs[0].stopped


def test_a_picture_it_cannot_read_is_no_text(started):
    _, scripts = started
    scripts.append(['{"ready":true}\n', json.dumps({"error": "bad picture"}) + "\n"])
    reader = winocr.WindowsReader()
    assert reader.read(b"x") == ""
    reader.close()


def test_a_reader_that_dies_is_started_again(started):
    runs, scripts = started
    scripts += [['{"ready":true}\n'], ['{"ready":true}\n', '{"text":"Hello"}\n']]
    reader = winocr.WindowsReader()
    assert reader.read(b"x") == ""
    assert reader.read(b"x") == "Hello" and len(runs) == 2
    reader.close()


def test_no_language_to_read_is_remembered(started, monkeypatch):
    runs, scripts = started
    scripts.append(['{"error":"no language"}\n'])
    monkeypatch.undo()
    monkeypatch.setattr(winocr.sys, "platform", "win32")
    monkeypatch.setattr(winocr.shutil, "which", lambda name: "powershell.exe")
    monkeypatch.setattr(winocr.subprocess, "Popen",
                        lambda args, **kw: FakeProcess(['{"error":"no language"}\n']))
    reader = winocr.WindowsReader()
    assert reader.available()
    assert reader.read(b"x") == "" and not reader.available()
    reader.close()


def test_tesseract_comes_first_and_nothing_is_fine_too(monkeypatch):
    monkeypatch.setattr(ocr, "_found", None)
    monkeypatch.setattr(ocr, "tesseract_cmd", lambda *a, **k: "tesseract")
    monkeypatch.setattr(winocr.reader, "available", lambda: True)
    assert ocr.ocr_engine() == "tesseract"
    monkeypatch.setattr(ocr, "_found", None)
    monkeypatch.setattr(ocr, "tesseract_cmd", lambda *a, **k: None)
    assert ocr.ocr_engine() == "windows"
    monkeypatch.setattr(winocr.reader, "available", lambda: False)
    assert ocr.ocr_engine() is None and not ocr.ocr_available()
    monkeypatch.setattr(ocr, "_found", None)


def test_handwriting_nobody_can_read_is_not_guessed_from(tmp_path, monkeypatch):
    monkeypatch.setattr(extract_mod.ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(extract_mod.ocr, "ocr_pdf",
                        lambda path: "Lvaud)on P71vtuplg cdLlnJ 4QL ueqt CD rnfo tPu]a xz9 kLm")
    out = extract(make_scanned_pdf(tmp_path / "scan.pdf", "x"))
    assert (out.text, out.method) == ("", "ocr")


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows has this reader")
def test_windows_reads_a_scan(tmp_path, monkeypatch):
    reader = winocr.WindowsReader()
    if not reader.available():
        pytest.skip("no PowerShell here")
    monkeypatch.setattr(winocr, "reader", reader)
    monkeypatch.setattr(ocr, "ocr_engine", lambda: "windows")
    out = extract(make_scanned_pdf(tmp_path / "IMG_20261014_scan.pdf",
                                   "Operating Systems (BCS303)\nLab Record - Experiment 4"))
    reader.close()
    if not reader.available():
        pytest.skip("Windows has no language pack to read with")
    assert out.method == "ocr"
    assert "Lab Record" in out.text and "BCS303" in out.text
