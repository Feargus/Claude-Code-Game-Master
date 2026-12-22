#!/usr/bin/env python3
"""An imported book's text: its chapters, and whether a passage is in it word for word.

/import keeps the whole text (source/current-document.txt). Its chapters are what the
coarse index and the loremaster read (rag/coarse_index.py, loremaster.py); the samples of
its author's voice in the world bible must be in it word for word (world_bible.py).
"""

import re
import sys
from typing import Any

_CHAPTER_RE = re.compile(r'^\s*(chapter\s+\w+|part\s+\w+|\d+\.\s)', re.IGNORECASE | re.MULTILINE)


def segment_into_chapters(text: str, max_chars: int = 20000) -> list[dict[str, Any]]:
    """Split book text into large spans for long-context reading.

    Prefers real chapter markers; falls back to size-based windows so a span is
    never an arbitrary 3000-char chunk. Returns [{index, title, text}].
    """
    if not text:
        return []
    marks = [m.start() for m in _CHAPTER_RE.finditer(text)]
    spans: list[str] = []
    if len(marks) >= 2:
        bounds = marks + [len(text)]
        for i in range(len(marks)):
            spans.append(text[bounds[i]:bounds[i + 1]])
    else:
        spans = [text]

    # Further split any span that exceeds max_chars (keep spans large, not tiny).
    chapters: list[dict[str, Any]] = []
    idx = 0
    for span in spans:
        span = span.strip()
        if not span:
            continue
        if len(span) <= max_chars:
            pieces = [span]
        else:
            pieces = [span[i:i + max_chars] for i in range(0, len(span), max_chars)]
        for piece in pieces:
            first_line = piece.strip().splitlines()[0][:60] if piece.strip() else f"Span {idx + 1}"
            chapters.append({"index": idx, "title": first_line, "text": piece})
            idx += 1
    return chapters


def verbatim(passages: list[str], source: str) -> list[str]:
    """The passages that are in the book's text word for word, without the space around
    them. An imported book is told in its author's own prose, so a paraphrase or an
    invented passage is no sample of it."""
    return [p.strip() for p in passages if p.strip() and p.strip() in source]


def log_token_estimate(text: str, label: str = "import") -> int:
    """Observable (never a cap) token estimate, emitted to stderr."""
    approx = len(text or "") // 4
    print(f"[{label}] ~{approx} tokens ({len(text or '')} chars)", file=sys.stderr)
    return approx
