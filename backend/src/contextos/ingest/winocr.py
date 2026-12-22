"""Windows' own text reader, for scans and photos when Tesseract isn't installed.

Windows 10 and 11 can read the text in a picture themselves (Windows.Media.Ocr): offline,
with nothing to install, in 0.1 to 0.3 seconds a page on the student's laptop. Python
reaches it through one hidden Windows PowerShell that reads picture after picture. Each
goes in on its standard input (base64, one line) and its text comes back as one line of
JSON, so no picture is ever written to the disk.

ocr.py is the only caller. Tests never start it (see conftest.py).
"""

from __future__ import annotations

import atexit
import base64
import contextlib
import json
import logging
import queue
import shutil
import subprocess
import sys
import threading

log = logging.getLogger(__name__)

IDLE_SECONDS = 60.0  # it closes itself soon after a scan
START_SECONDS = 20.0
PAGE_SECONDS = 30.0

# Fixed text: nothing from a file or its name ever becomes part of the script.
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8
$in = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), $utf8)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-For($operation, $type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
  $null = $task.Wait(-1)
  $task.Result
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) { [Console]::Out.WriteLine('{"error":"no language"}'); exit 1 }
[Console]::Out.WriteLine('{"ready":true}'); [Console]::Out.Flush()
while ($null -ne ($line = $in.ReadLine())) {
  try {
    $picture = New-Object System.IO.MemoryStream(, [Convert]::FromBase64String($line))
    $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($picture)
    $decoder = Wait-For ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) `
      ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Wait-For ($decoder.GetSoftwareBitmapAsync()) `
      ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Wait-For ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $out = @{ text = (($result.Lines | ForEach-Object { $_.Text }) -join "`n") }
  } catch { $out = @{ error = $_.Exception.Message } }
  [Console]::Out.WriteLine(($out | ConvertTo-Json -Compress)); [Console]::Out.Flush()
}
"""  # noqa: E501 - PowerShell needs each of those type names on one line


class WindowsReader:
    """One PowerShell, started for the first page and closed when a scan is over."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._answers: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None
        self._broken = False

    def available(self) -> bool:
        """False anywhere but Windows, and once Windows said it has no language to read."""
        return (sys.platform == "win32" and not self._broken
                and shutil.which("powershell.exe") is not None)

    def read(self, picture: bytes) -> str:
        """The text in a picture (a PNG's bytes), or "" when there is none to read."""
        with self._lock:
            try:
                answer = self._ask(base64.b64encode(picture).decode("ascii"))
            except (OSError, queue.Empty, ValueError) as e:
                log.warning("Windows couldn't read a page: %r", e)
                self._stop()
                return ""
            finally:
                self._close_later()
        if answer.get("error"):
            log.warning("Windows couldn't read a page: %s", answer["error"])
        return answer.get("text") or ""

    def _ask(self, line: str) -> dict:
        process = self._process if self._process and self._process.poll() is None else self._start()
        process.stdin.write(line + "\n")
        process.stdin.flush()
        return self._answer(PAGE_SECONDS)

    def _answer(self, seconds: float) -> dict:
        line = self._answers.get(timeout=seconds)
        if line is None:
            raise OSError("the reader stopped")
        return json.loads(line)

    def _start(self) -> subprocess.Popen:
        answers: queue.Queue[str | None] = queue.Queue()
        process = subprocess.Popen(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._process, self._answers = process, answers

        def listen() -> None:
            for line in process.stdout:
                if line.strip():
                    answers.put(line)
            answers.put(None)

        threading.Thread(target=listen, name="windows-ocr", daemon=True).start()
        if not self._answer(START_SECONDS).get("ready"):
            self._broken = True  # no language pack: asking again won't help
            raise OSError("Windows has no reader for this language")
        return process

    def _close_later(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(IDLE_SECONDS, self.close)
        self._timer.daemon = True
        self._timer.start()

    def _stop(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        with contextlib.suppress(OSError):
            process.stdin.close()  # its loop ends when there is no more to read
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            process.wait(timeout=2)
        if process.poll() is None:
            process.kill()

    def close(self) -> None:
        with self._lock:
            self._stop()


reader = WindowsReader()
atexit.register(reader.close)
