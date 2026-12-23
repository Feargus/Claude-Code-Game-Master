#!/usr/bin/env python3
"""The text of a book's file, for /import: a PDF, a Word document, Markdown or plain text."""

import logging
import re
from pathlib import Path


class BookFileError(ValueError):
    """The file gives no text. The message says why, and what to do."""


def _pages(pages) -> str:
    """The text of a PDF's pages, each under its number. A page that can't be read is left out."""
    found = []
    for number, page in enumerate(pages, 1):
        try:
            text = page.extract_text()
        except Exception as error:
            print(f"[NOTE] Page {number} can't be read and is left out: {error}")
            continue
        if text:
            found.append(f"--- Page {number} ---\n{text}\n\n")
    return "".join(found)


def _pdf(path: Path) -> str:
    """By pdfplumber, which is better with complex layouts; a file it can't open, by pypdf."""
    import pdfplumber
    import pypdf
    for library in ("pdfminer", "pypdf"):          # they report every oddity of a file
        logging.getLogger(library).setLevel(logging.CRITICAL)
    try:
        with pdfplumber.open(path) as pdf:
            return _pages(pdf.pages)
    except Exception:
        try:
            return _pages(pypdf.PdfReader(path).pages)
        except Exception as error:
            raise BookFileError(f"{path.name} can't be read as a PDF ({error}).") from error


def _word(path: Path) -> str:
    """The paragraphs, with an empty line between them, and then the tables."""
    import docx
    try:
        document = docx.Document(str(path))
    except Exception as error:
        raise BookFileError(f"{path.name} can't be read as a Word document. Save it again as .docx, "
                             f"or as a PDF.") from error
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    parts += ["\n".join(["--- Table ---", *(" | ".join(cell.text.strip() for cell in row.cells)
                                            for row in table.rows)]) for table in document.tables]
    return "\n\n".join(parts)


def _plain(path: Path) -> str:
    """UTF-8, or what Windows wrote before it."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _markdown(path: Path) -> str:
    return re.sub(r"\n{3,}", "\n\n", _plain(path))


READERS = {".pdf": _pdf, ".docx": _word, ".md": _markdown, ".markdown": _markdown, ".txt": _plain,
           ".text": _plain}


def extract_content(path) -> str:
    """The text of a book's file. Raises BookFileError if there is none to get."""
    path = Path(path)
    kind = path.suffix.lower()
    if kind == ".doc":
        raise BookFileError(f"{path.name} is in Word's old format. Save it as .docx, or as a PDF.")
    if kind not in READERS:
        raise BookFileError(f"{path.name} is no kind of file a book is read from: PDF, Word (.docx), "
                             f"Markdown (.md) or text (.txt).")
    text = READERS[kind](path)
    if not text.strip():
        raise BookFileError(f"{path.name} has no text in it. If its pages are pictures (a scan), it needs "
                             f"text recognition (OCR) first.")
    return text
