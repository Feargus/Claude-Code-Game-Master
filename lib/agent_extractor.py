#!/usr/bin/env python3
"""
Preparing a book for play (gm-extract.sh): the campaign folder, the
document's text kept in source/, the index (vectors/) that gm-search.sh and gm-lore.sh
read, and chunk files the extractor agents read for the World
Index (/import, Step 5.5).

No records are made from the book here: they are made when play walks toward
someone, with gm-npc.sh create.
"""

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from lib.campaign_manager import CampaignManager

# RAG imports - required, no fallback
from lib.rag import get_missing_deps


class AgentExtractor:
    """Coordinates concurrent agent extraction of story content"""

    def __init__(self, world_state_dir, campaign_name: str):
        self.world_state_dir = Path(world_state_dir)
        self.campaign_name = campaign_name
        self.extraction_dir = self.world_state_dir / "campaigns" / self._sanitize_name(campaign_name)

        self.campaign_manager = CampaignManager(world_state_dir)

        # RAG extractor initialized lazily in prepare_for_agents
        self._rag_extractor = None

        # Ensure extraction directory exists
        self.extraction_dir.mkdir(parents=True, exist_ok=True)

    def prepare_for_agents(self, filepath: str) -> dict[str, Any]:
        """
        Extract the text and index it, and write the chunk files the extractor agents read.

        Returns dict with:
        - document_name: Source document
        - campaign_folder: Where content is being extracted
        - total_chunks: Number of chunks created
        - metadata: Additional info
        """
        from lib.rag import RAGExtractor

        print(f"Campaign folder: {self.extraction_dir}")
        sanitized_name = self._sanitize_name(self.campaign_name)

        # The campaign's files, without overwriting those it has already
        display_name = sanitized_name.replace('-', ' ').title()
        self.campaign_manager.init_campaign_files(
            self.extraction_dir,
            f"{display_name} Campaign",
            preserve_existing=True
        )

        # Initialize RAG extractor for this campaign
        self._rag_extractor = RAGExtractor(str(self.extraction_dir))

        # Extract and vectorize document (no categorization - all chunks stored uniformly)
        rag_metadata = self._rag_extractor.extract_from_document(filepath, clear_existing=True)

        # Save the full text for reference
        from lib.content_extractor import ContentExtractor
        extractor = ContentExtractor()
        full_text = extractor.extract_text(filepath)
        source_dir = self.extraction_dir / "source"
        source_dir.mkdir(exist_ok=True)
        (source_dir / "current-document.txt").write_text(full_text)

        # Write chunks to files for extraction agents to read
        chunks = self._rag_extractor._split_into_chunks(full_text)
        self._write_chunk_files(chunks)

        # Create metadata
        metadata = {
            "source_file": filepath,
            "document_name": Path(filepath).stem,
            "extraction_date": datetime.now().isoformat(),
            "extraction_method": "rag",
            "total_chunks": rag_metadata.get("total_chunks", 0),
            "total_chars": rag_metadata.get("total_chars", 0),
            "chunk_size": rag_metadata.get("chunk_size", 3000)
        }

        # Save metadata
        (self.extraction_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2, default=str)
        )

        return {
            "document_name": metadata["document_name"],
            "campaign_folder": str(self.extraction_dir),
            "total_chunks": metadata["total_chunks"],
            "metadata": metadata
        }

    def _write_chunk_files(self, chunks: list) -> dict:
        """Write chunks to files for extraction agents to read."""
        chunk_dir = self.extraction_dir / "chunks"
        shutil.rmtree(chunk_dir, ignore_errors=True)              # an earlier import's
        chunk_dir.mkdir()

        chunk_files = []
        for idx, chunk_text in enumerate(chunks):
            filename = f"chunk_{idx:03d}.txt"
            filepath = chunk_dir / filename

            # Add header to chunk
            header = f"# Chunk {idx + 1} of {len(chunks)}\n"
            header += "---\n\n"

            filepath.write_text(header + chunk_text)
            chunk_files.append(str(filepath))

        print(f"  Wrote {len(chunk_files)} chunk files to {chunk_dir}")
        return {"chunk_files": chunk_files, "total_chunks": len(chunks)}

    def _sanitize_name(self, name: str) -> str:
        """Sanitize a campaign name for use as a directory name.

        Straight through to CampaignManager._slugify — the one slug rule, so
        extraction and campaign creation always agree on the directory. Do NOT
        stem here: a campaign named "Curse of Strahd v2.0" would lose its ".0"
        and land in a second directory. `prepare` stems a book's file name itself.
        """
        return CampaignManager._slugify(name)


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
    from cli_output import emit_error
    document = Path(os.environ.get("CALLER_PWD") or ".") / name
    if not document.is_file():
        return emit_error(f"File not found: {document}")
    if missing := get_missing_deps():
        return emit_error(f"The book search needs semantic recall (missing: {', '.join(missing)}): uv sync, "
                          f"then bash tools/gm-recall.sh setup (the model, 217 MB).")
    print(f"Preparing document for extraction: {document}")
    done = AgentExtractor(CampaignManager().world_state_dir, campaign or document.stem).prepare_for_agents(
        str(document))
    print(f"[SUCCESS] {done['document_name']} is in campaign {Path(done['campaign_folder']).name}, in "
          f"{done['total_chunks']} pieces")
    return 0


def _wait(campaign: str | None) -> int:
    from cli_output import emit_error, require_campaign
    from lib.rag.vector_store import wait
    if campaign is None:
        require_campaign()
    folder = CampaignManager().get_campaign_path(campaign)
    if folder is None:
        return emit_error(f"No campaign '{campaign}': bash tools/gm-campaign.sh list")
    return wait(folder)


def main() -> int:
    args = build_parser().parse_args()
    return _prepare(args.file, args.campaign) if args.action == "prepare" else _wait(args.campaign)


if __name__ == "__main__":
    sys.exit(main())
