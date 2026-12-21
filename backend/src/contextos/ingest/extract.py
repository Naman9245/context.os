"""Read the first few pages of a file as plain text.

Classification only needs the opening of a document - the title block, the
"Assignment 2, due 12 Oct" line, the question paper header - so we never
read whole files. That keeps scans of big lecture PDFs fast.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from contextos.ingest import ocr
from contextos.ingest.names import says_little
from contextos.ingest.words import legible

MAX_PAGES = 3
MAX_CHARS = 6000
# Below this much text, a PDF is treated as a scan and OCR'd.
MIN_TEXT_CHARS = 50


@dataclass
class Extracted:
    text: str
    # pdf | ocr | ocr_unavailable | docx | pptx | image | none
    method: str
    # Document title from file metadata, when the author set a real one.
    meta_title: str | None = None
    error: str | None = None
    # The biggest line of a PDF's first page, for a file whose name says nothing.
    heading: str | None = None


def _clean(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()[:MAX_CHARS]


def extract(path: Path) -> Extracted:
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            return _pdf(path)
        if suffix == ".docx":
            return _docx(path)
        if suffix == ".pptx":
            return _pptx(path)
        if suffix in {".jpg", ".jpeg", ".png"}:
            if not ocr.ocr_available():
                return Extracted("", "ocr_unavailable")
            return Extracted(_if_read(ocr.ocr_image(path)), "image")
    except Exception as e:  # a corrupt file must not stop the whole scan
        return Extracted("", "none", error=f"could not read file: {e}")
    return Extracted("", "none")


def _pdf(path: Path) -> Extracted:
    import pymupdf

    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            return Extracted("", "none", error="PDF is password-protected")
        meta_title = (doc.metadata or {}).get("title") or None
        pages = doc.pages(0, min(MAX_PAGES, doc.page_count))
        text = _clean("\n".join(page.get_text() for page in pages))
        heading = _heading(doc[0]) if says_little(path.name) and len(text) >= MIN_TEXT_CHARS \
            else None

    if _only_a_mark(text):
        text = ""
    if len(text) >= MIN_TEXT_CHARS:
        return Extracted(text, "pdf", meta_title, heading=heading)
    if not ocr.ocr_available():
        return Extracted(text, "ocr_unavailable", meta_title)
    read = _if_read(ocr.ocr_pdf(path))
    if not read and not ocr.ocr_available():  # it had no language to read
        return Extracted(text, "ocr_unavailable", meta_title)
    return Extracted(read or text, "ocr", meta_title)


def _if_read(text: str) -> str:
    """What the reader made of a scan, or nothing when it couldn't read the handwriting:
    guessing from "cdLlnJ 4QL" would be worse than saying nothing."""
    text = _clean(text)
    return text if legible(text) else ""


def read_pages(path: Path, most: int = 250) -> list[str]:
    """The text of every page, for the one kind of file worth reading whole: a syllabus.
    A Word file comes as one page. Scans are not read: 80 pages of OCR takes too long."""
    if path.suffix.lower() == ".docx":
        import docx

        d = docx.Document(str(path))
        cells = [c.text for t in d.tables for row in t.rows for c in row.cells]
        return ["\n".join([p.text for p in d.paragraphs] + cells)]
    if path.suffix.lower() != ".pdf":
        return []
    import pymupdf

    with pymupdf.open(path) as doc:
        return [page.get_text() for page in doc.pages(0, min(most, doc.page_count))]


_MARK = re.compile(r"scanned (?:by|with|using)|camscanner|adobe scan|www\.|https?:|"
                   r"\.(?:com|in|org)\b", re.I)


def _only_a_mark(text: str) -> bool:
    """"Scanned by CamScanner" on every page is a scan too, and so is a website's name
    printed across pictures of notes."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines or len(text) >= 400:
        return False
    return len(set(lines)) <= len(lines) // 2 or all(_MARK.search(ln) for ln in lines)


def _heading(page) -> str | None:
    """The biggest line or lines on a page, when they stand out: a paper's title."""
    sizes: dict[float, list[str]] = {}
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", ()):
            text = "".join(s["text"] for s in line["spans"]).strip()
            if text:
                size = round(max(s["size"] for s in line["spans"]), 1)
                sizes.setdefault(size, []).append(text)
    if len(sizes) < 2:
        return None
    for size in sorted(sizes, reverse=True)[:2]:
        title = re.sub(r"\s+", " ", " ".join(sizes[size][:4])).strip(" .:-*")
        if 3 <= len(title.split()) <= 25 and sum(c.isalpha() for c in title) > 0.6 * len(title):
            return title[:100].rsplit(" ", 1)[0] if len(title) > 100 else title
    return None


def _docx(path: Path) -> Extracted:
    import docx

    d = docx.Document(str(path))
    lines = [p.text for p in d.paragraphs if p.text.strip()]
    for table in d.tables[:3]:
        for row in table.rows:
            lines.append(" | ".join(cell.text for cell in row.cells))
    return Extracted(_clean("\n".join(lines)), "docx", d.core_properties.title or None)


def _pptx(path: Path) -> Extracted:
    import pptx

    deck = pptx.Presentation(str(path))
    lines = []
    for slide in list(deck.slides)[:8]:
        for shape in slide.shapes:
            if shape.has_text_frame:
                lines.append(shape.text_frame.text)
    return Extracted(_clean("\n".join(lines)), "pptx", deck.core_properties.title or None)
