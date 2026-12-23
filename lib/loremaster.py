#!/usr/bin/env python3
"""The Loremaster: the chapter of the source book that fits a place (gm-lore.sh), in a campaign
made from a book (/import).

A chapter is found by meaning: each of the book's indexed pieces closest to the place
(rag/vector_store.py) votes for the chapter it comes from. So the chapters need no index of
their own, and one longer than the model reads is no problem. What was found is kept for each
place, and a later visit costs nothing. A book that isn't indexed yet is refused, as the book
search refuses it (gm-extract.sh wait).
"""

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from book_bible import segment_into_chapters
from book_search import BookError, excerpt, has_book, passages
from entity_manager import EntityManager

CACHE = "loremaster-cache.json"
PIECES = 12                 # the closest pieces, which vote for their chapters
BEGINNING = 1500            # characters of a chapter kept in the cache and shown at first


class Loremaster(EntityManager):
    def __init__(self, world_state_dir: str = None):
        """Raises BookError in a campaign without a book, or whose book isn't indexed yet."""
        super().__init__(world_state_dir)
        from rag.vector_store import CampaignVectorStore
        self.store = CampaignVectorStore(str(self.campaign_dir))
        if reason := self.store.not_ready():
            raise BookError(reason)
        book = self.campaign_dir / "source" / "current-document.txt"
        self.chapters = segment_into_chapters(book.read_text(encoding="utf-8"))

    def _closest(self, question: str, count: int = 3) -> list[dict[str, Any]]:
        """The chapters that fit a question best, [{"index", "title", "score"}], best first:
        each of the PIECES closest to it adds its similarity to the chapter it lies in."""
        from embedder import get_embedder
        found = self.store.query_by_text(question, get_embedder(), n_results=PIECES)
        votes: dict[int, float] = {}
        for text, distance in zip(found["documents"], found["distances"], strict=True):
            head = text.strip()[:120]
            chapter = next((c["index"] for c in self.chapters if head and head in c["text"]), None)
            if chapter is not None:
                votes[chapter] = votes.get(chapter, 0.0) + (1.0 - distance)
        ranked = sorted(votes.items(), key=lambda kv: -kv[1])[:count]
        return [{"index": i, "title": self.chapters[i]["title"], "score": round(s, 3)} for i, s in ranked]

    def brief_for(self, location: str, important: bool = False, full: bool = False) -> dict[str, Any]:
        """{"location", "chapters": those that fit it best, "beginning": how the first of them
        begins} and, with `full`, "chapter_text": all of it, which is never kept. Looked up once
        for a place, and again when it is `important`."""
        cache = self.json_ops.load_json(CACHE)
        brief = cache.get(location)
        if brief is None or important:
            chapters = self._closest(location)
            brief = {"location": location, "chapters": chapters,
                     "beginning": self._text(chapters)[:BEGINNING]}
            self.json_ops.save_json(CACHE, {**cache, location: brief})
        return dict(brief, chapter_text=self._text(brief["chapters"])) if full else brief

    def _text(self, chapters: list[dict[str, Any]]) -> str:
        """The text of the first of these chapters."""
        return self.chapters[chapters[0]["index"]]["text"] if chapters else ""


def brief_lines(brief: dict[str, Any]) -> list[str]:
    """A brief as the GM reads it: the chapter that fits a place best, and how it begins or,
    with `chapter_text`, all of it."""
    place = brief["location"]
    if not brief["chapters"]:
        return [f"The book has no chapter that fits {place}."]
    best, *others = (c["title"] for c in brief["chapters"])
    lines = [f"The book's chapter on {place}: {best}"
             + (f" (also close: {'; '.join(others)})" if others else "")]
    if "chapter_text" in brief:
        return [*lines, "", brief["chapter_text"]]
    return [*lines, brief["beginning"].strip(), f'The whole chapter: bash tools/gm-lore.sh "{place}" --full']


def _looked_up(campaign_dir, place: str) -> bool:
    """Whether the place has a brief already, without cutting the book into chapters."""
    path = Path(campaign_dir) / CACHE
    return path.exists() and place in json.loads(path.read_text(encoding="utf-8") or "{}")


def scene_lines(campaign_dir, place: str, arriving: bool = False) -> list[str]:
    """What the source book says of the place the party is at: the passages closest to it
    and, when the party is `arriving`, its chapter; then only on the first visit, since the
    GM has read them after that. [] in a campaign made without a book."""
    if not place or not has_book(campaign_dir) or (arriving and _looked_up(campaign_dir, place)):
        return []
    lines: list[str] = []
    try:
        if arriving:
            lines += ["", *brief_lines(Loremaster().brief_for(place))]
        found = passages(campaign_dir, f"{place.replace('#', ', ')} atmosphere inhabitants features", 3)
    except BookError as error:
        return [*lines, "", f"What the book says of {place} can't be looked up: {error}"]
    return [*lines, "", f"The book on {place}:", *(f"  | {excerpt(p['text'])}" for p in found)]


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-lore.sh", "What the source book says of a place: the chapter that fits it, and how it begins. For "
                      "a campaign made from a book (/import). Kept for each place, so asking again costs nothing.")
    parser.add_argument("location", nargs="+", metavar="place", help="a place, or what to look for")
    parser.add_argument("--full", action="store_true", help="the whole chapter")
    parser.add_argument("--important", action="store_true", help="read afresh, for a big moment")
    return parser


def main() -> int:
    from cli_output import emit_error
    args = build_parser().parse_args()
    try:
        brief = Loremaster().brief_for(" ".join(args.location), important=args.important, full=args.full)
    except BookError as error:
        return emit_error(error)
    print("\n".join(brief_lines(brief)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
