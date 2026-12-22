#!/usr/bin/env python3
"""
Preparing a book for play (gm-extract.sh): the campaign folder, the
document's text kept in source/, the RAG index (vectors/) that gm-search.sh and
gm-enhance.sh read, and chunk files the extractor agents read for the World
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
from lib.json_ops import JsonOperations

# RAG imports - required, no fallback
from lib.rag import get_missing_deps

ROOT = Path(__file__).resolve().parent.parent


class AgentExtractor:
    """Coordinates concurrent agent extraction of story content"""

    def __init__(self, world_state_dir, campaign_name: str):
        self.world_state_dir = Path(world_state_dir)
        self.campaign_name = campaign_name
        self.extraction_dir = self.world_state_dir / "campaigns" / self._sanitize_name(campaign_name)

        # Initialize managers
        self.json_ops = JsonOperations(world_state_dir)
        self.campaign_manager = CampaignManager(world_state_dir)

        # RAG extractor initialized lazily in prepare_for_agents
        self._rag_extractor = None

        # Backup of existing campaign data (preserved before extraction)
        self._existing_backup = {}

        # Ensure extraction directory exists
        self.extraction_dir.mkdir(parents=True, exist_ok=True)
        (self.extraction_dir / "chunks").mkdir(exist_ok=True)
        (self.extraction_dir / "extracted").mkdir(exist_ok=True)

    def _backup_existing_data(self) -> dict[str, Any]:
        """Backup existing campaign data before extraction.

        This preserves NPCs, locations, facts, items, and plots that were
        created manually or from previous imports so they aren't lost.
        """
        backup = {}
        files_to_backup = ['npcs.json', 'locations.json', 'facts.json', 'plots.json', 'consequences.json']

        for filename in files_to_backup:
            filepath = self.extraction_dir / filename
            if filepath.exists():
                try:
                    with open(filepath, encoding='utf-8') as f:
                        data = json.load(f)
                    # Only backup if there's actual content
                    if data and (isinstance(data, dict) and len(data) > 0) or (isinstance(data, list) and len(data) > 0):
                        backup[filename] = data
                        print(f"  Backed up existing {filename} ({len(data) if isinstance(data, dict) else 'list'} entries)")
                except (OSError, json.JSONDecodeError) as e:
                    print(f"  Warning: Could not backup {filename}: {e}")

        return backup

    def prepare_for_agents(self, filepath: str) -> dict[str, Any]:
        """
        Extract text and vectorize document for agent extraction and /enhance.

        Returns dict with:
        - document_name: Source document
        - campaign_folder: Where content is being extracted
        - total_chunks: Number of chunks created
        - metadata: Additional info
        """
        from lib.rag import RAGExtractor

        print(f"Campaign folder: {self.extraction_dir}")
        sanitized_name = self._sanitize_name(self.campaign_name)

        # BACKUP existing data BEFORE initializing (prevents data loss on re-import)
        self._existing_backup = self._backup_existing_data()
        if self._existing_backup:
            print(f"  Preserved {len(self._existing_backup)} existing data files for merge")

        # Initialize full campaign structure with preserve_existing=True
        # This ensures we don't overwrite existing files
        display_name = sanitized_name.replace('-', ' ').title()
        self.campaign_manager.init_campaign_files(
            self.extraction_dir,
            f"{display_name} Campaign",
            preserve_existing=True
        )

        # Clear previous extraction temp files (chunks, extracted) but not world state
        self._clear_extraction_temp()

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
            "chunk_size": rag_metadata.get("chunk_size", 3000),
            "rag_stats": self._rag_extractor.get_stats()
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
        chunk_dir.mkdir(exist_ok=True)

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

    def _clear_extraction_temp(self):
        """Clear the extraction temp directory (before extraction)"""
        for subdir in ['chunks', 'extracted']:
            dir_path = self.extraction_dir / subdir
            if dir_path.exists():
                shutil.rmtree(dir_path)
            dir_path.mkdir(exist_ok=True)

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
    """A relative path is one from where the command was typed (CALLER_PWD, tools/common.sh),
    or, as a tool prints it, from the project's folder."""
    from cli_output import emit_error
    places = list(dict.fromkeys(Path(base) / name for base in (os.environ.get("CALLER_PWD") or ".", ROOT)))
    document = next((p for p in places if p.is_file()), None)
    if document is None:
        return emit_error("\n".join([f"File not found: {name}", *(f"  Looked in: {p}" for p in places)]))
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
