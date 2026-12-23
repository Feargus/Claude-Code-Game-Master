"""A book's text cut into its chapters (lib/book_bible.py): at its chapter headings, or into windows
of a size where it has none."""


from lib import book_bible

SAMPLE = (
    "Chapter One\nThe spice must flow. Paul looked across the dunes.\n\n"
    "Chapter Two\nThe Fremen watched from the rocks, patient as stone.\n\n"
    "Chapter Three\nArrakis taught the lesson of the knife: cutting away the incomplete.\n"
)


def test_segmentation_keeps_large_spans_not_tiny_chunks():
    chapters = book_bible.segment_into_chapters(SAMPLE)
    assert len(chapters) == 3  # one per chapter marker
    assert all("text" in c and "index" in c for c in chapters)
    assert "spice must flow" in chapters[0]["text"]


def test_segmentation_falls_back_to_size_windows():
    big = "no markers here. " * 4000  # ~68k chars, no chapter marks
    chapters = book_bible.segment_into_chapters(big, max_chars=20000)
    assert len(chapters) >= 3 and all(len(c["text"]) <= 20000 for c in chapters)
