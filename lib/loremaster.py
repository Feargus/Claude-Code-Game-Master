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

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from entity_manager import EntityManager
from rag.coarse_index import CoarseIndex


class LoremasterError(RuntimeError):
    """The brief can't be made yet. The message says what to do."""


class Loremaster(EntityManager):
    def __init__(self, world_state_dir: str = None, book_text: str | None = None):
        super().__init__(world_state_dir)
        self.cache_file = "loremaster-cache.json"
        self.index = CoarseIndex(**self._by_meaning())
        text = book_text if book_text is not None else self._load_book_text()
        if text:
            self.index.build(text)

    def _by_meaning(self) -> dict[str, Any]:
        """CoarseIndex's settings: by meaning when the book is indexed and semantic
        recall installed; keywords when the book has no index or recall is off.
        Raises LoremasterError for a book whose indexing isn't finished."""
        if self.campaign_dir is None:
            return {}
        from rag.vector_store import CampaignVectorStore
        store = CampaignVectorStore(str(self.campaign_dir))
        if not store.chunks() or not CampaignVectorStore.is_available():
            return {}
        if not store.complete():
            raise LoremasterError(store.not_ready())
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


def scene_lines(campaign_dir, place: str, arriving: bool = False) -> list[str]:
    """What the source book says of the place the party is at: passages close to it, and,
    `arriving` there for the first time, its chapter. [] in a campaign made without a book."""
    import json
    folder = Path(campaign_dir)
    lines: list[str] = []
    if arriving and (folder / "source" / "current-document.txt").exists():
        cache = folder / "loremaster-cache.json"
        if not cache.exists() or place not in json.loads(cache.read_text(encoding="utf-8") or "{}"):
            try:
                brief = Loremaster().brief_for(place)
                lines += ["", f"The first visit, from the book (the whole chapter: bash tools/gm-lore.sh "
                              f"\"{place}\" --full):", json.dumps(brief, indent=2)]
            except LoremasterError:              # not indexed yet: the passages below say so
                pass
    if place and (folder / "vectors").is_dir():
        from entity_enhancer import EntityEnhancer
        passages = EntityEnhancer().scene_lines(place)
        lines += ["", *passages] if passages else []
    return lines


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-lore.sh", "What the source book says of a place: its chapter, and an excerpt. For a campaign "
                      "made from a book (/import). Kept for each place, so asking again costs nothing.")
    parser.add_argument("location", nargs="+", metavar="place", help="a place, or what to look for")
    parser.add_argument("--full", action="store_true", help="the whole chapter as well")
    parser.add_argument("--important", action="store_true", help="read afresh, for a big moment")
    return parser


def main():
    import json
    args = build_parser().parse_args()

    try:
        brief = Loremaster().brief_for(" ".join(args.location),
                                       important=args.important, full=args.full)
    except LoremasterError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        sys.exit(1)
    if args.full and brief.get("chapter_text"):
        meta = {k: v for k, v in brief.items() if k != "chapter_text"}
        print(json.dumps(meta, indent=2))
        print("\n--- FULL CHAPTER SPAN (ground the scene in this) ---")
        print(brief["chapter_text"])
    else:
        print(json.dumps(brief, indent=2))


if __name__ == "__main__":
    main()
