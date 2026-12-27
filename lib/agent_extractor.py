"""Preparing a book for play (gm-extract.sh): a campaign with the book's whole text
(source/current-document.txt), the index that gm-search.sh and gm-lore.sh read (vectors/), and
the same pieces as files for the agents that list what is in the book (chunks/; /import → 4).

No records are made from the book here: they are made when play walks toward someone, with
gm-npc.sh create.
"""

import os
import shutil
from pathlib import Path

from campaign_manager import CampaignManager


class AgentExtractor:
    """A campaign made from a book."""

    def __init__(self, world_state_dir, campaign_name: str):
        self.campaign_manager = CampaignManager(world_state_dir)
        # The one slug rule, as for a campaign made by hand, or the two would land in two folders.
        self.extraction_dir = Path(world_state_dir) / "campaigns" / CampaignManager._slugify(campaign_name)

    def prepare_for_agents(self, name: str, text: str) -> tuple[int, bool]:
        """Everything the book becomes. What the campaign has already stays, but for an earlier
        book. Returns (how many pieces the book has, whether they are indexed already)."""
        from rag import RAGExtractor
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
    p = sub.add_parser("prepare", run=_cmd_prepare, help="make a book searchable, in a campaign of its own", description=(
        "Make a book searchable: a campaign, which is active from now on, the book's text, its pieces, and their "
        "index, which is made in the background (a book indexed for an earlier campaign is copied in seconds)."))
    p.add_argument("file", help="the book: a PDF, DOCX, Markdown or text file")
    p.add_argument("campaign", nargs="?", metavar="campaign name", help="without it: named after the file")
    p = sub.add_parser("wait", run=_cmd_wait, takes_turns=False, help="wait until the book is indexed", description=(
        "Wait until the book is indexed, up to 9 minutes: run it again while it says so. Nothing that "
        "searches the book runs before."))
    p.add_argument("campaign", nargs="?", help="the campaign, if not the active one")
    return parser


def _cmd_prepare(args) -> None:
    """A relative path is one from where the command was typed (CALLER_PWD, tools/common.sh)."""
    from cli_output import require_model
    from content_extractor import BookFileError, extract_content
    require_model()
    document = Path(os.environ.get("CALLER_PWD") or ".") / args.file
    if not document.is_file():
        raise BookFileError(f"File not found: {document}")
    try:
        text = extract_content(document)
    except BookFileError as error:
        raise BookFileError(f"{error} Nothing was imported.") from error
    book = AgentExtractor(CampaignManager().world_state_dir, args.campaign or document.stem)
    pieces, indexed = book.prepare_for_agents(document.stem, text)
    name = book.campaign_manager.set_active(book.extraction_dir.name)
    print(f"[SUCCESS] {document.stem} is in campaign {name}, the active one now: {len(text):,} characters, "
          f"in {pieces} pieces")
    print("  It is indexed already, from an earlier campaign." if indexed else
          f"  It is indexed in the background, about {max(1, round(pieces * 4 / 60))} min. Nothing that searches "
          f"the book runs before that is done: bash tools/gm-extract.sh wait")


def _cmd_wait(args) -> int:
    from cli_output import require_campaign, require_model
    from rag.vector_store import wait
    if args.campaign is None:
        require_campaign()
    require_model()
    folder = CampaignManager().get_campaign_path(args.campaign)
    if folder is None:
        raise ValueError(f"No campaign '{args.campaign}': bash tools/gm-campaign.sh list")
    return wait(folder)
