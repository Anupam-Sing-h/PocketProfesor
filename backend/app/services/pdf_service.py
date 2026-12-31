import asyncio
from concurrent.futures import ThreadPoolExecutor

import fitz

from app.errors import PublicError
from app.limits import PDF_MAX_PAGES

_pdf_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mupdf")


async def validate_pdf(file_bytes: bytes, filename: str) -> None:
    await asyncio.get_running_loop().run_in_executor(_pdf_executor, _validate_pdf, file_bytes, filename)


def _validate_pdf(file_bytes: bytes, filename: str) -> None:
    """Validate the PDF format and page count before scheduling extraction."""
    if not filename.lower().endswith(".pdf"):
        raise PublicError(400, "Only PDF files are accepted.")

    try:
        with fitz.open(stream=file_bytes, filetype="pdf") as document:
            page_count = len(document)
    except (RuntimeError, ValueError):
        raise PublicError(400, "Corrupted or invalid PDF file.") from None
    if page_count > PDF_MAX_PAGES:
        raise PublicError(413, "PDF exceeds 200 pages.", code="pdf_too_large")


async def extract_pdf_text(file_bytes: bytes, filename: str) -> dict:
    """Extract the text and page locations from an uploaded PDF."""
    return await asyncio.get_running_loop().run_in_executor(_pdf_executor, _extract_pdf_text, file_bytes, filename)


def _extract_pdf_text(file_bytes: bytes, filename: str) -> dict:
    pages = []
    with fitz.open(stream=file_bytes, filetype="pdf") as document:
        page_count = len(document)
        for page_num, page in enumerate(document, 1):
            text = page.get_text("text")
            if text.strip():
                pages.append({"page_num": page_num, "text": text})

    if not pages:
        raise PublicError(400, "PDF contains no extractable text.")

    return {
        "title": filename.rsplit(".", 1)[0],
        "full_text": "\n\n".join(page["text"] for page in pages),
        "page_count": page_count,
        "pages": pages,
    }
