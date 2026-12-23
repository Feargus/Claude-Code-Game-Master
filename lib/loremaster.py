#!/usr/bin/env python3
"""
Loremaster — grounded scene briefs from long-context reading, cached + gated.

Instead of stapling nearest-neighbor chunks, the Loremaster uses the coarse index
to FIND the relevant chapter (by meaning, from the book's indexed pieces, when the
book is indexed and semantic recall installed; else by keywords), then reads a
large span and returns a grounded brief. A half-indexed book is refused, as the
book search refuses it (gm-extract.sh wait). Briefs are cached PER LOCATION and a deep read is gated to new/important
scenes — routine revisits reuse the cache, so the expensive read never fires every
turn. (The voice-grounded synthesis of the brief is the model's job in /gm; this
module owns the find/cache/gate/observe machinery + the source excerpt.)
"""

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from book_search import BookError, excerpt, has_book, passages
from entity_manager import EntityManager
from rag.coarse_index import CoarseIndex

CACHE = "loremaster-cache.json"


class Loremaster(EntityManager):
    def __init__(self, world_state_dir: str = None, book_text: str | None = None):
        super().__init__(world_state_dir)
        self.cache_file = CACHE
        self.index = CoarseIndex(**self._by_meaning())
        text = book_text if book_text is not None else self._load_book_text()
        if text:
            self.index.build(text)

    def _by_meaning(self) -> dict[str, Any]:
        """CoarseIndex's settings: by meaning when the book is indexed and semantic
        recall installed; keywords when the book has no index or recall is off.
        Raises BookError for a book whose indexing isn't finished."""
        if self.campaign_dir is None:
            return {}
        from rag.vector_store import CampaignVectorStore
        store = CampaignVectorStore(str(self.campaign_dir))
        if not store.chunks() or not CampaignVectorStore.is_available():
            return {}
        if not store.complete():
            raise BookError(store.not_ready())
        return {"embedder": "meaning", "store": store}

    def _load_book_text(self) -> str:
        p = self.campaign_dir / "source" / "current-document.txt"
        try:
            return p.read_text(encoding="utf-8") if p.exists() else ""
        except (OSError, ValueError):
            return ""

    def _cache(self) -> dict[str, Any]:
        return self.json_ops.load_json(self.cache_file) or {}

    # Excerpt kept in the cache / default output. The FULL chapter span is
    # returned only on request (full=True) so a routine move never floods the
    # context with 20k chars.
    EXCERPT_CHARS = 1500

    def brief_for(self, location: str, important: bool = False,
                  full: bool = False) -> dict[str, Any]:
        """Grounded brief for a scene. Deep-reads only on a new or important scene.

        full=True attaches the entire chapter span as `chapter_text` — the
        long-context read the GM does when it actually narrates the place. The
        full text is never cached (the cache holds pointers + excerpt; the book
        file is the storage).
        """
        cache = self._cache()
        in_cache = location in cache

        # Routine revisit: reuse the cache, NO deep read (keeps per-turn cost flat).
        if in_cache and not important:
            cached = dict(cache[location])
            cached["cache_hit"] = True
            cached["deep_read"] = False
            if full:
                cached["chapter_text"] = self._chapter_text(cached.get("chapters", []))
            return cached

        # New or important scene: find the chapter, read a span, ground the brief.
        pointers = self.index.query(location)
        excerpt = ""
        if pointers:
            chapter = self.index.load_chapter(pointers[0]["index"])
            excerpt = chapter.get("text", "")[:self.EXCERPT_CHARS]

        brief = {
            "location": location,
            "found_by": self.index.method,
            "chapters": pointers,
            "grounded_excerpt": excerpt,
            "deep_read": True,
            "cache_hit": False,
        }
        cache[location] = brief
        self.json_ops.save_json(self.cache_file, cache)
        if full:
            brief = dict(brief)
            brief["chapter_text"] = self._chapter_text(pointers)
        return brief

    def _chapter_text(self, pointers) -> str:
        """Resolve the top chapter pointer to its full span text ("" if none)."""
        if not pointers:
            return ""
        return self.index.load_chapter(pointers[0].get("index", -1)).get("text", "")


def brief_lines(brief: dict[str, Any]) -> list[str]:
    """A brief as the GM reads it: the chapter that fits a place best, and how it begins or,
    with `chapter_text`, all of it."""
    place = brief["location"]
    if not brief["chapters"]:
        return [f"The book has no chapter that fits {place}."]
    best, *others = (c["title"] for c in brief["chapters"])
    how = "by meaning" if brief["found_by"] == "meaning" else "by its words"
    lines = [f"The book's chapter on {place}, found {how}: {best}"
             + (f" (also close: {'; '.join(others)})" if others else "")]
    if "chapter_text" in brief:
        return [*lines, "", brief["chapter_text"]]
    return [*lines, brief["grounded_excerpt"].strip(), f'The whole chapter: bash tools/gm-lore.sh "{place}" --full']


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
