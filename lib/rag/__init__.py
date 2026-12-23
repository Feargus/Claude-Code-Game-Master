"""
Book search: a campaign's source book, searchable by meaning.

It uses the model of the facts' semantic recall (lib/embedder.py) and stores its pieces and
vectors in the campaign's vectors/ folder (vector_store.py).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib.rag.rag_extractor import RAGExtractor  # noqa: E402
from lib.rag.vector_store import CampaignVectorStore  # noqa: E402

__all__ = ["RAGExtractor", "CampaignVectorStore"]
