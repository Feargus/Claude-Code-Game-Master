#!/usr/bin/env python3
"""Book indexing: a campaign's source book cut into pieces, made searchable by meaning.

A piece has about 1,500 characters at most: the model reads no more than 512 tokens of a text,
so the end of a longer one would never be found. The pieces are stored at once
(vectors/chunks.json), and a background job embeds them with the facts' model
(vector_store.index_job): about 15 to 30 minutes for a novel on a Raspberry Pi 4. Nothing that
searches the book runs before it is done (gm-extract.sh wait). A book indexed for one campaign
is copied for the next, in seconds (vector_store.from_shared).
"""

import re

from lib.rag.vector_store import CampaignVectorStore, book_key, start_index_job

HEADING = re.compile(r"(?=^(?:#{1,3}\s+.+|[A-Z][A-Z\s]+:|Chapter \d+|PART [IVX]+))", re.MULTILINE)
CUTS = (r"(?<=\n\n)", r"(?<=\n)", r"(?<=[.!?] )")          # between paragraphs, lines, sentences


class RAGExtractor:
    """Book indexing for semantic search."""

    DEFAULT_CHUNK_SIZE = 1500

    def __init__(self, campaign_dir: str, chunk_size: int = None):
        self.campaign_dir = campaign_dir
        self.chunk_size = chunk_size or self.DEFAULT_CHUNK_SIZE
        self.vector_store = CampaignVectorStore(campaign_dir)

    def index_book(self, name: str, text: str) -> tuple[list[str], bool]:
        """Cut the book into pieces and store them; their vectors are copied from an earlier
        campaign with the same book, or made in the background. Replaces an earlier book.
        Returns (the pieces, whether they were copied)."""
        pieces = self._split_into_chunks(text)
        key = book_key(text, self.chunk_size)
        copied = self.vector_store.from_shared(key)
        if not copied:
            self.vector_store.set_chunks(pieces)
        self.vector_store.set_source(key, name)
        if not copied:
            start_index_job(self.campaign_dir)
        return pieces, copied

    def _split_into_chunks(self, text: str) -> list[str]:
        """The text in pieces of at most chunk_size characters. A section goes whole into the
        last piece if there is room, else it begins one of its own with its heading."""
        pieces = [""]
        for section in HEADING.split(text):
            if len(pieces[-1]) + len(section) > self.chunk_size:
                pieces.append("")
            for part in self._parts(section, CUTS):
                if len(pieces[-1]) + len(part) > self.chunk_size:
                    pieces.append("")
                pieces[-1] += part
        return [p.strip() for p in pieces if p.strip()]

    def _parts(self, text: str, cuts) -> list[str]:
        """The text whole if it fits into a piece, else cut at the first of `cuts`, and what is
        still too long at the next. Nothing is lost: the parts join to the text."""
        if len(text) <= self.chunk_size or not cuts:
            return [text]
        return [part for piece in re.split(cuts[0], text) for part in self._parts(piece, cuts[1:])]
