#!/usr/bin/env python3
"""The source book's passages closest in meaning to a question (gm-search.sh), in a campaign
made from a book (/import). What the world remembers is in the facts: gm-note.sh find --like."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

EXCERPT = 350         # characters of a passage shown without --full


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
    from cli_output import emit_error
    from entity_enhancer import EntityEnhancer
    args = build_parser().parse_args()
    enhancer = EntityEnhancer()
    if not (enhancer.campaign_dir / "vectors").is_dir():
        return emit_error(f"This campaign has no book to search (a campaign made from a book: /import). What "
                          f"the world remembers: bash tools/gm-note.sh find --like \"{args.question}\"")
    if reason := enhancer.unsearchable():
        return emit_error(reason)
    passages = enhancer.search_raw(args.question, args.count)
    for i, p in enumerate(passages, 1):
        text = p["text"] if args.full or len(p["text"]) <= EXCERPT else f"{p['text'][:EXCERPT]}..."
        print(f"--- Passage {i} (relevance: {1 - p['distance']:.2f}, page: {p['metadata'].get('page', '?')}) "
              f"---\n{text}\n")
    if not passages:
        print("The book has nothing close to that.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
