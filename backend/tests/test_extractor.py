"""Unit tests for PDF/image extraction and chunking."""

from io import BytesIO

import pytest
from PIL import Image

from app.services.extractor import PageText, chunk_pages, extract_pages


def test_chunk_pages_preserves_page_numbers_and_overlap():
    pages = [
        PageText(page_number=1, text="A" * 100 + "\n\n" + "B" * 100),
        PageText(page_number=2, text="C" * 80),
    ]
    chunks = chunk_pages(pages, chunk_size=120, chunk_overlap=20)

    assert len(chunks) >= 3
    assert chunks[0].page_number == 1
    assert chunks[-1].page_number == 2
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_chunk_pages_rejects_invalid_overlap():
    with pytest.raises(ValueError, match="chunk_overlap"):
        chunk_pages([PageText(page_number=1, text="hello")], chunk_size=100, chunk_overlap=100)


def test_extract_pages_rejects_unsupported_extension():
    with pytest.raises(ValueError, match="Unsupported file type"):
        extract_pages("notes.txt", b"hello")


def test_extract_pages_image_ocr_gracefully_handles_blank_image(monkeypatch):
    buf = BytesIO()
    Image.new("RGB", (50, 50), color="white").save(buf, format="PNG")
    monkeypatch.setattr("app.services.extractor.pytesseract.image_to_string", lambda _img: "  ")
    pages, total = extract_pages("scan.png", buf.getvalue())
    assert pages == []
    assert total == 1
