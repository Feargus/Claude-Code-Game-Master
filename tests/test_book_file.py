"""The text of a book's file, for /import (lib/content_extractor.py), and the files that give none."""

import subprocess
from pathlib import Path

import docx
import pdfplumber
import pytest

from lib.content_extractor import extract_content

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def _pdf(path, *pages):
    """A small PDF with one line of text on each page."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, text in enumerate(pages):
        line = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {5 + 2 * i} 0 R "
                    f"/Resources << /Font << /F1 3 0 R >> >> >>",
                    f"<< /Length {len(line)} >>\nstream\n{line}\nendstream"]
    body, offsets = "%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{content}\nendobj\n"
    table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    path.write_text(f"{body}xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{table}trailer\n"
                    f"<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{len(body)}\n%%EOF\n")
    return path


def test_a_pdf_is_read_page_by_page(tmp_path, monkeypatch):
    """By pdfplumber, and a file it can't open by pypdf."""
    book = _pdf(tmp_path / "lamp.pdf", "The keeper climbed the stair.", "", "The lamp went out.")
    text = ("--- Page 1 ---\nThe keeper climbed the stair.\n\n"
            "--- Page 3 ---\nThe lamp went out.\n\n")
    assert extract_content(book) == text

    def broken(_path):
        raise ValueError("odd file")
    monkeypatch.setattr(pdfplumber, "open", broken)
    assert extract_content(book) == text


def test_a_word_files_paragraphs_stay_apart(tmp_path):
    """So that a long chapter can be cut between them. Its tables come last."""
    book = docx.Document()
    for paragraph in ("Chapter 1", "The keeper climbed the stair.", "  ", "The lamp went out."):
        book.add_paragraph(paragraph)
    table = book.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Oil", "2 casks"
    book.save(tmp_path / "lamp.docx")
    assert extract_content(tmp_path / "lamp.docx") == (
        "Chapter 1\n\nThe keeper climbed the stair.\n\nThe lamp went out.\n\n--- Table ---\nOil | 2 casks")


def test_a_text_file_is_read_however_it_was_written(tmp_path):
    lamp = "The keeper\u2019s lamp \u2013 lit"
    for encoding in ("utf-8", "utf-8-sig", "cp1252"):
        (tmp_path / "lamp.txt").write_bytes(lamp.encode(encoding))
        assert extract_content(tmp_path / "lamp.txt") == lamp, encoding


@pytest.mark.parametrize("name, content, why", [
    ("lamp.docx", b"not Word", "can't be read as a Word document. Save it again as .docx, or as a PDF."),
    ("lamp.doc", b"\xd0\xcf\x11\xe0", "is in Word's old format. Save it as .docx, or as a PDF."),
    ("lamp.pdf", b"not a PDF", "can't be read as a PDF ("),
    ("lamp.epub", b"x", "is no kind of file a book is read from: PDF, Word (.docx), Markdown (.md) or text (.txt)."),
    ("lamp.txt", b" \n", "has no text in it. If its pages are pictures (a scan), it needs text recognition (OCR) first."),
])
def test_a_file_without_a_book_is_refused_before_anything_is_made(isolated_world_state, tmp_path, name,
                                                                  content, why):
    (tmp_path / name).write_bytes(content)
    done = subprocess.run(["bash", str(TOOLS / "gm-extract.sh"), "prepare", name, "The Lamp"],
                          cwd=str(tmp_path), capture_output=True, text=True)
    assert (done.returncode, done.stdout) == (1, "")
    assert done.stderr.startswith(f"[ERROR] {name} {why}") and done.stderr.endswith(" Nothing was imported.\n")
    assert not list((isolated_world_state / "campaigns").iterdir())
