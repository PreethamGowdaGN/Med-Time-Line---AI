"""Document text extraction: PDF (PyMuPDF, with Tesseract OCR for scanned pages), DOCX, TXT."""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass

from app.config import get_settings
from app.nlp.preprocessing import clean_text

logger = logging.getLogger("medtimeline.extract")

ALLOWED_TYPES = {"pdf", "docx", "txt"}
MAGIC = {"pdf": b"%PDF", "docx": b"PK\x03\x04"}


class ExtractionError(Exception):
    pass


@dataclass
class PageText:
    page_number: int
    text: str
    ocr_used: bool = False


def detect_type(filename: str, data: bytes) -> str:
    """Validate the declared extension against the file's actual signature."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_TYPES:
        raise ExtractionError(f"Unsupported file type '.{ext}'. Allowed: PDF, DOCX, TXT.")
    if ext in MAGIC and not data.startswith(MAGIC[ext]):
        raise ExtractionError(f"File content does not match the .{ext} extension.")
    if ext == "txt":
        if b"\x00" in data[:4096]:
            raise ExtractionError("TXT file appears to be binary.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            try:
                data.decode("latin-1")
            except UnicodeDecodeError as exc:  # pragma: no cover
                raise ExtractionError("TXT file is not valid text.") from exc
    return ext


def _ocr_page(page) -> str:
    import pytesseract
    from PIL import Image

    pix = page.get_pixmap(dpi=300)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(img, lang=get_settings().ocr_language)


def extract_pdf(data: bytes) -> list[PageText]:
    import pymupdf as fitz

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ExtractionError(f"Could not open PDF: {exc}") from exc
    if doc.needs_pass:
        raise ExtractionError("Password-protected PDFs are not supported.")
    min_chars = get_settings().ocr_min_chars_per_page
    pages = []
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text")
        ocr = False
        if len(text.strip()) < min_chars and page.get_images(full=True):
            try:
                text = _ocr_page(page)
                ocr = True
            except Exception as exc:
                raise ExtractionError(f"OCR failed on page {i}: {exc}. Is Tesseract installed?") from exc
        pages.append(PageText(i, clean_text(text), ocr))
    return pages


def extract_docx(data: bytes) -> list[PageText]:
    import docx

    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ExtractionError(f"Could not open DOCX: {exc}") from exc
    parts = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    # DOCX has no fixed pagination; the whole document is page 1.
    return [PageText(1, clean_text("\n".join(parts)))]


def extract_txt(data: bytes) -> list[PageText]:
    try:
        raw = data.decode("utf-8")
    except UnicodeDecodeError:
        raw = data.decode("latin-1")
    chunks = raw.split("\f") if "\f" in raw else [raw]  # form-feed = page break
    return [PageText(i, clean_text(c)) for i, c in enumerate(chunks, start=1)]


def extract_text(file_type: str, data: bytes) -> list[PageText]:
    pages = {"pdf": extract_pdf, "docx": extract_docx, "txt": extract_txt}[file_type](data)
    if not any(p.text.strip() for p in pages):
        raise ExtractionError("No text could be extracted from this document.")
    return pages
