"""
Book search: a campaign's source book, searchable by meaning.

It uses the model of the facts' semantic recall (lib/embedder.py) and stores its pieces and
vectors in the campaign's vectors/ folder (vector_store.py).
"""

from rag.rag_extractor import RAGExtractor
from rag.vector_store import CampaignVectorStore

__all__ = ["RAGExtractor", "CampaignVectorStore"]
