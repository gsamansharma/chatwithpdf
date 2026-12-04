"""PDF and image text extraction with page-aware chunking."""

import os
import shutil
from dataclasses import dataclass
from io import BytesIO

import httpx
import pytesseract
from PIL import Image
from pypdf import PdfReader

from app.core.config import get_settings

SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}
SUPPORTED_EXTENSIONS = {".pdf"} | SUPPORTED_IMAGE_EXTENSIONS
OCR_SPACE_ENDPOINT = "https://api.ocr.space/parse/image"
OCR_SPACE_MAX_BYTES = 950 * 1024


def _prepare_ocr_payload(image: Image.Image) -> tuple[str, bytes, str]:
    """Encode image under OCR.space's 1 MB free-tier limit."""
    buf = BytesIO()
    rgb = image.convert("RGB")
    rgb.save(buf, format="PNG")
    if buf.tell() <= OCR_SPACE_MAX_BYTES:
        return "upload.png", buf.getvalue(), "image/png"

    quality = 85
    while quality >= 40:
        buf = BytesIO()
        rgb.save(buf, format="JPEG", quality=quality, optimize=True)
        if buf.tell() <= OCR_SPACE_MAX_BYTES:
            return "upload.jpg", buf.getvalue(), "image/jpeg"
        quality -= 15

    rgb.thumbnail((1600, 1600))
    buf = BytesIO()
    rgb.save(buf, format="JPEG", quality=75, optimize=True)
    return "upload.jpg", buf.getvalue(), "image/jpeg"


def _ocr_with_ocr_space(image: Image.Image) -> str:
    """Extract text from an image using OCR.space free API."""
    api_key = get_settings().ocr_space_api_key
    if not api_key:
        raise ValueError("Image OCR is unavailable (OCR_SPACE_API_KEY is not configured).")

    fname, payload, mime = _prepare_ocr_payload(image)
    response = httpx.post(
        OCR_SPACE_ENDPOINT,
        headers={"apikey": api_key},
        data={"language": "eng", "OCREngine": "2", "scale": "true"},
        files={"file": (fname, payload, mime)},
        timeout=30.0,
    )
    response.raise_for_status()
    body = response.json()
    if body.get("IsErroredOnProcessing"):
        errors = body.get("ErrorMessage") or ["OCR processing failed."]
        msg = errors[0] if isinstance(errors, list) else str(errors)
        raise ValueError(f"OCR error: {msg}")

    results = body.get("ParsedResults") or []
    return "\n".join(r.get("ParsedText", "").strip() for r in results).strip()


def _ocr_image(image: Image.Image) -> str:
    """Extract text using local tesseract if installed, else OCR.space API."""
    if shutil.which("tesseract"):
        return pytesseract.image_to_string(image).strip()
    return _ocr_with_ocr_space(image)


@dataclass(slots=True)
class PageText:
    """Extracted text for a single document page."""

    page_number: int
    text: str


@dataclass(slots=True)
class TextChunk:
    """Chunked text segment with source page metadata."""

    chunk_index: int
    page_number: int
    content: str


def extract_pages(filename: str, data: bytes) -> tuple[list[PageText], int]:
    """Extract text per page from a PDF or via OCR from an image.

    Returns (pages_with_text, total_page_count).
    """
    ext = os.path.splitext(filename)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {ext}")

    if ext == ".pdf":
        reader = PdfReader(BytesIO(data))
        pages: list[PageText] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(PageText(page_number=idx, text=text))
        return pages, len(reader.pages)

    # Image OCR path
    image = Image.open(BytesIO(data))
    text = _ocr_image(image)
    pages = [PageText(page_number=1, text=text)] if text else []
    return pages, 1


def _split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split text into overlapping chunks, preferring paragraph/line/space boundaries."""
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    step_floor = max(1, chunk_size - chunk_overlap)

    while start < len(text):
        end = min(len(text), start + chunk_size)
        if end < len(text):
            # Prefer splitting on paragraph, newline, or space near the end of the window
            window = text[start:end]
            split_at = -1
            for sep in ("\n\n", "\n", ". ", " "):
                pos = window.rfind(sep, len(window) // 2)
                if pos != -1:
                    split_at = start + pos + len(sep)
                    break
            if split_at > start:
                end = split_at

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= len(text):
            break
        start = max(start + 1, end - chunk_overlap)
        if start < step_floor and len(chunks) == 1:
            start = max(start, end - chunk_overlap)

    return chunks


def chunk_pages(
    pages: list[PageText],
    chunk_size: int = 1500,
    chunk_overlap: int = 200,
) -> list[TextChunk]:
    """Split extracted pages into overlapping TextChunks preserving page numbers."""
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")

    result: list[TextChunk] = []
    chunk_idx = 0
    for page in pages:
        for piece in _split_text(page.text, chunk_size=chunk_size, chunk_overlap=chunk_overlap):
            result.append(
                TextChunk(
                    chunk_index=chunk_idx,
                    page_number=page.page_number,
                    content=piece,
                )
            )
            chunk_idx += 1
    return result
