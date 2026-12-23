#!/usr/bin/env python3
"""The source book of a campaign made from one (/import), searched by meaning: gm-search.sh,
and what the book says of a person (gm-npc.sh show) and of a place (loremaster.py). What the
world remembers is in the facts: gm-note.sh find --like."""

import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

EXCERPT = 350         # characters of a passage shown without --full


class BookError(ValueError):
    """The book can't be read now. The message says what to do."""


def has_book(campaign_dir) -> bool:
    return (Path(campaign_dir) / "vectors").is_dir()


def passages(campaign_dir, question: str, count: int = 4) -> list[dict[str, Any]]:
    """The passages closest in meaning to `question`, closest first: [{"text", "distance"}].
    A half-indexed book is refused: what isn't indexed yet would quietly be missing."""
    from embedder import get_embedder
    from rag.vector_store import CampaignVectorStore
    store = CampaignVectorStore(str(campaign_dir))
    embedder = get_embedder() if CampaignVectorStore.is_available() else None
    if embedder is None:
        raise BookError("The book search is off: bash tools/gm-recall.sh status")
    if reason := store.not_ready():
        raise BookError(reason)
    found = store.query_by_text(question, embedder, n_results=count)
    return [{"text": _clean(text), "distance": distance}
            for text, distance in zip(found["documents"], found["distances"], strict=True)]


def _clean(text: str) -> str:
    """Without the page markers and the watermark a PDF leaves in the text."""
    text = re.sub(r"---\s*Page\s*\d+\s*---\n?|OceanofPDF\.com\s*", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def excerpt(text: str, size: int = EXCERPT) -> str:
    """The beginning of a passage, on one line."""
    text = " ".join(text.split())
    return text if len(text) <= size else f"{text[:size].rstrip()}..."


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-search.sh", "The source book's passages closest in meaning to a question, in a campaign made "
                        "from a book (/import).",
        notes='What the world remembers: gm-note.sh find --like "<question>".')
    parser.add_argument("question", help="in quotes; keywords do too")
    parser.add_argument("-n", dest="count", type=int, metavar="N", default=4, help="how many passages (4)")
    parser.add_argument("--full", action="store_true", help="each passage in full, not an excerpt")
    return parser


def main() -> int:
    from campaign_manager import CampaignManager
    from cli_output import emit_error
    args = build_parser().parse_args()
    folder = CampaignManager().get_active_campaign_dir()
    if not has_book(folder):
        return emit_error(f"This campaign has no book to search (a campaign made from a book: /import). What "
                          f"the world remembers: bash tools/gm-note.sh find --like \"{args.question}\"")
    try:
        found = passages(folder, args.question, args.count)
    except BookError as error:
        return emit_error(error)
    for i, p in enumerate(found, 1):
        print(f"--- Passage {i} (relevance: {1 - p['distance']:.2f}) ---\n"
              f"{p['text'] if args.full else excerpt(p['text'])}\n")
    if not found:
        print("The book has nothing close to that.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
