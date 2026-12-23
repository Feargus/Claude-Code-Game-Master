#!/usr/bin/env python3
"""Preparing a book for play (gm-extract.sh): a campaign with the book's whole text
(source/current-document.txt), the index that gm-search.sh and gm-lore.sh read (vectors/), and
the same pieces as files for the agents that list what is in the book (chunks/; /import, Step 5.5).

No records are made from the book here: they are made when play walks toward someone, with
gm-npc.sh create.
"""

import os
import shutil
import sys
from pathlib import Path

from lib.campaign_manager import CampaignManager


class AgentExtractor:
    """A campaign made from a book."""

    def __init__(self, world_state_dir, campaign_name: str):
        self.campaign_manager = CampaignManager(world_state_dir)
        # The one slug rule, as for a campaign made by hand, or the two would land in two folders.
        self.extraction_dir = Path(world_state_dir) / "campaigns" / CampaignManager._slugify(campaign_name)

    def prepare_for_agents(self, name: str, text: str) -> tuple[int, bool]:
        """Everything the book becomes. What the campaign has already stays, but for an earlier
        book. Returns (how many pieces the book has, whether they are indexed already)."""
        from lib.rag import RAGExtractor
        folder = self.extraction_dir
        folder.mkdir(parents=True, exist_ok=True)
        title = folder.name.replace("-", " ").title()
        self.campaign_manager.init_campaign_files(folder, f"{title} Campaign", preserve_existing=True)
        source = folder / "source" / "current-document.txt"
        source.parent.mkdir(exist_ok=True)
        source.write_text(text, encoding="utf-8")
        pieces, indexed = RAGExtractor(str(folder)).index_book(name, text)
        chunks = folder / "chunks"
        shutil.rmtree(chunks, ignore_errors=True)
        chunks.mkdir()
        for i, piece in enumerate(pieces):
            (chunks / f"chunk_{i:03d}.txt").write_text(
                f"# Chunk {i + 1} of {len(pieces)}\n---\n\n{piece}", encoding="utf-8")
        return len(pieces), indexed


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-extract.sh", "a book made ready for play (/import).", needs_campaign=False,
        notes="No records are made from the book here: they are made when play walks toward someone "
              "(gm-search.sh \"<name>\", then gm-npc.sh create or gm-location.sh add). An import that "
              "failed is removed with its campaign: gm-campaign.sh delete.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("prepare", help="make a book searchable, in a campaign of its own", description=(
        "Make a book searchable: the campaign's folder, the book's text, its pieces, and their index, which "
        "is made in the background (a book indexed for an earlier campaign is copied in seconds)."))
    p.add_argument("file", help="the book: a PDF, DOCX, Markdown or text file")
    p.add_argument("campaign", nargs="?", metavar="campaign name", help="without it: named after the file")
    p = sub.add_parser("wait", takes_turns=False, help="wait until the book is indexed", description=(
        "Wait until the book is indexed, up to 9 minutes: run it again while it says so. Nothing that "
        "searches the book runs before."))
    p.add_argument("campaign", nargs="?", help="the campaign, if not the active one")
    return parser


def _prepare(name: str, campaign: str | None) -> int:
    """A relative path is one from where the command was typed (CALLER_PWD, tools/common.sh)."""
    from cli_output import emit_error, require_model
    from lib.content_extractor import BookFileError, extract_content
    require_model()
    document = Path(os.environ.get("CALLER_PWD") or ".") / name
    if not document.is_file():
        return emit_error(f"File not found: {document}")
    try:
        text = extract_content(document)
    except BookFileError as error:
        return emit_error(f"{error} Nothing was imported.")
    book = AgentExtractor(CampaignManager().world_state_dir, campaign or document.stem)
    pieces, indexed = book.prepare_for_agents(document.stem, text)
    print(f"[SUCCESS] {document.stem} is in campaign {book.extraction_dir.name}: {len(text):,} characters, "
          f"in {pieces} pieces")
    print("  It is indexed already, from an earlier campaign." if indexed else
          f"  It is indexed in the background, about {max(1, round(pieces * 4 / 60))} min. Nothing that searches "
          f"the book runs before that is done: bash tools/gm-extract.sh wait")
    return 0


def _wait(campaign: str | None) -> int:
    from cli_output import emit_error, require_campaign, require_model
    from lib.rag.vector_store import wait
    if campaign is None:
        require_campaign()
    require_model()
    folder = CampaignManager().get_campaign_path(campaign)
    if folder is None:
        return emit_error(f"No campaign '{campaign}': bash tools/gm-campaign.sh list")
    return wait(folder)


def main() -> int:
    args = build_parser().parse_args()
    return _prepare(args.file, args.campaign) if args.action == "prepare" else _wait(args.campaign)


if __name__ == "__main__":
    sys.exit(main())
