import io
import re

from pypdf import PdfReader

from .config import settings


def extract_pages(content: bytes, file_type: str) -> list[tuple[int, str]]:
    if file_type in {"txt", "md"}:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Save this text file as UTF-8 and upload it again.") from exc
        if "\x00" in text:
            raise ValueError("This file contains binary data. Upload a PDF or UTF-8 text file.")
        pages = [(1, text)]
    else:
        if not content.startswith(b"%PDF-"):
            raise ValueError("This file is not a valid PDF.")
        try:
            reader = PdfReader(io.BytesIO(content), strict=False)
            if reader.is_encrypted:
                raise ValueError("Password-protected PDFs are not supported. Upload an unlocked copy.")
            if len(reader.pages) > settings.max_pages:
                raise ValueError(f"Use a PDF with {settings.max_pages} pages or fewer.")
            pages = []
            total = 0
            for number, page in enumerate(reader.pages, 1):
                # Bound decompressed streams before pypdf's layout work.
                stream = page.get_contents()
                if stream and len(stream.get_data()) > 5_000_000:
                    raise ValueError("A PDF page is too complex. Split or simplify this PDF.")
                text = page.extract_text() or ""
                total += len(text)
                if total > settings.max_chars:
                    raise ValueError("This document contains too much text. Split it into smaller files.")
                pages.append((number, text))
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("The PDF could not be read. Try exporting a new copy.") from exc
    if sum(len(text) for _, text in pages) > settings.max_chars:
        raise ValueError("This document contains too much text. Split it into smaller files.")
    cleaned = [(number, re.sub(r"[\t ]+", " ", text).strip()) for number, text in pages]
    if not any(len(text) >= 20 for _, text in cleaned):
        raise ValueError("No readable text found. Scanned or handwritten notes need OCR, which is a later stage.")
    return cleaned


def chunk_pages(pages: list[tuple[int, str]], size: int = 350, overlap: int = 60) -> list[dict]:
    """Word windows never cross pages, so each citation has an honest page number."""
    if size <= overlap or overlap < 0:
        raise ValueError("Chunk size must exceed non-negative overlap.")
    chunks = []
    for page, text in pages:
        words = text.split()
        for start in range(0, len(words), size - overlap):
            chunks.append({"page": page, "position": start, "text": " ".join(words[start:start + size])})
            if start + size >= len(words):
                break
    return chunks
