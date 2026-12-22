"""Reading scanned PDFs and photos (OCR), with whatever this computer has.

- Tesseract, when it is installed. It is a system package, not a pip one. On
  Windows its installer puts it in Program Files without adding it to PATH, so
  it is looked for there too; TESSERACT_CMD overrides the search.
- Else, on Windows, the reader that is part of Windows (winocr.py): nothing to
  install, and quick.
- Else nothing: the caller records `ocr_unavailable` so the UI can say why,
  with the right install command for the system (`install_hint`).
"""

from __future__ import annotations

import io
import os
import platform
import shutil
import sys
import time
from pathlib import Path

from contextos.ingest import winocr

# Windows' reader refuses pictures wider or taller than 2600 on some versions.
MAX_SIDE = 2400

INSTALL = {
    "Windows": "winget install UB-Mannheim.TesseractOCR",
    "Darwin": "brew install tesseract",
}
INSTALL_LINUX = "sudo apt install tesseract-ocr"


def _windows_places() -> list[Path]:
    bases = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        bases.append(str(Path(local) / "Programs"))
    return [Path(b) / "Tesseract-OCR" / "tesseract.exe" for b in bases if b]


def tesseract_cmd(configured: str | None = None, *, windows: bool | None = None) -> str | None:
    """Where tesseract is: TESSERACT_CMD, else PATH, else (Windows) Program Files."""
    if configured is None:
        from contextos.config import get_settings

        configured = get_settings().tesseract_cmd
    if configured:
        path = Path(configured).expanduser()
        return str(path) if path.is_file() else None
    found = shutil.which("tesseract")
    if found:
        return found
    on_windows = sys.platform == "win32" if windows is None else windows
    if on_windows:
        for candidate in _windows_places():
            if candidate.is_file():
                return str(candidate)
    return None


_found: tuple[float, bool] | None = None
RECHECK_SECONDS = 60.0


def ocr_engine() -> str | None:
    """What reads scans here: "tesseract", "windows" or None. Searching PATH takes ~30 ms
    on Windows and /api/health asks often, so whether Tesseract is there is kept for a
    minute (an install is noticed soon after)."""
    global _found
    now = time.monotonic()
    if _found is None or now - _found[0] > RECHECK_SECONDS:
        _found = (now, tesseract_cmd() is not None)
    if _found[1]:
        return "tesseract"
    return "windows" if winocr.reader.available() else None


def ocr_available() -> bool:
    return ocr_engine() is not None


def install_hint(system: str | None = None) -> str:
    """The command that installs Tesseract on this kind of computer."""
    return INSTALL.get(system or platform.system(), INSTALL_LINUX)


def _pytesseract():
    import pytesseract

    cmd = tesseract_cmd()
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd
    return pytesseract


def _read(img) -> str:
    """The text in a grey PIL picture."""
    if ocr_engine() == "tesseract":
        return _pytesseract().image_to_string(img)
    img.thumbnail((MAX_SIDE, MAX_SIDE))  # only ever makes it smaller
    png = io.BytesIO()
    img.save(png, "PNG", compress_level=1)
    return winocr.reader.read(png.getvalue())


def ocr_pdf(path: Path, max_pages: int = 2, dpi: int = 200) -> str:
    import pymupdf
    from PIL import Image

    parts = []
    with pymupdf.open(path) as doc:
        for page in doc.pages(0, min(max_pages, doc.page_count)):
            pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
            parts.append(_read(Image.frombytes("L", (pix.width, pix.height), pix.samples)))
    return "\n".join(parts)


def ocr_image(path: Path) -> str:
    from PIL import Image, ImageOps

    with Image.open(path) as img:
        # Phones store a sideways photo upright with a note to turn it.
        return _read(ImageOps.exif_transpose(img).convert("L"))
