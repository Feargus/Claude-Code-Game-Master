"""The book search on our own embedder and store: a book is cut into
pieces, embedded (here with the fake embedder) and searched by closeness to a
question; the indexing resumes where it stopped."""

from pathlib import Path

import pytest

pytest.importorskip("numpy")

from lib.embedder import FakeEmbedder  # noqa: E402
from lib.rag.rag_extractor import RAGExtractor  # noqa: E402
from lib.rag.vector_store import CampaignVectorStore  # noqa: E402

BOOK = """Chapter 1

The lighthouse keeper climbed the spiral stair every evening to light the great lamp.
The sea below was grey and the gulls cried over the rocks.

Chapter 2

In the village the baker woke before dawn. Bread and rolls filled the window of his shop,
and the smell of yeast drifted down the cobbled street.

Chapter 3

A hound howled on the moor at night. Nobody in the hall would cross the moor after dark,
for the hound was said to haunt the old family.
"""


@pytest.fixture
def book(tmp_path):
    path = tmp_path / "book.txt"
    path.write_text(BOOK)
    camp = tmp_path / "camp"
    camp.mkdir()
    return path, camp


def test_a_book_is_cut_embedded_and_searched(book):
    path, camp = book
    meta = RAGExtractor(str(camp), chunk_size=200, embedder=FakeEmbedder()).extract_from_document(path)
    assert meta["total_chunks"] >= 3 and meta["indexing"] == "done"
    store = CampaignVectorStore(str(camp))
    assert store.progress() == (meta["total_chunks"], meta["total_chunks"])
    found = store.query_by_text("the hound on the moor", FakeEmbedder(), n_results=2)
    assert "hound" in found["documents"][0]
    assert 0 <= found["distances"][0] < found["distances"][1] <= 2     # cosine distances


def test_a_heading_stays_with_the_text_under_it(tmp_path):
    pieces = RAGExtractor(str(tmp_path), chunk_size=200, embedder=FakeEmbedder())._split_into_chunks(BOOK)
    assert [p.split("\n")[0] for p in pieces] == ["Chapter 1", "Chapter 2", "Chapter 3"]
    assert not any(p.rstrip().endswith(("Chapter 2", "Chapter 3")) for p in pieces)


def test_indexing_resumes_where_it_stopped(book, monkeypatch):
    path, camp = book
    monkeypatch.setenv("GM_EMBEDDER", "off")               # no background job
    RAGExtractor(str(camp), chunk_size=200).extract_from_document(path)
    store = CampaignVectorStore(str(camp))
    done, total = store.progress()
    assert done == 0 and total >= 3

    class Interrupted(FakeEmbedder):
        calls = 0

        def document(self, text):
            Interrupted.calls += 1
            if Interrupted.calls > 1:
                raise KeyboardInterrupt
            return super().document(text)
    with pytest.raises(KeyboardInterrupt):
        store.index(Interrupted())
    kept = CampaignVectorStore(str(camp)).count()
    assert kept <= 1                                         # saved at most what was done
    assert CampaignVectorStore(str(camp)).index(FakeEmbedder()) == total - kept   # only the rest
    assert CampaignVectorStore(str(camp)).progress() == (total, total)


def test_a_search_before_indexing_finishes_uses_what_is_done(book, monkeypatch):
    path, camp = book
    monkeypatch.setenv("GM_EMBEDDER", "off")
    RAGExtractor(str(camp), chunk_size=200).extract_from_document(path)
    store = CampaignVectorStore(str(camp))
    rows = store.chunks()
    store._save("fake", {rows[0]["id"]: FakeEmbedder().document(rows[0]["text"])})
    found = CampaignVectorStore(str(camp)).query_by_text("lighthouse", FakeEmbedder(), n_results=5)
    assert found["ids"] == [rows[0]["id"]]


def _campaign_with(path, tmp_path, embedder=None):
    """A world whose active campaign was made from the book: (the world, the campaign)."""
    import json
    ws = tmp_path / "ws"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    for name in ("npcs.json", "locations.json", "facts.json", "campaign-overview.json"):
        (camp / name).write_text(json.dumps({}))
    RAGExtractor(str(camp), chunk_size=200, embedder=embedder).extract_from_document(path)
    (camp / "source").mkdir()
    (camp / "source" / "current-document.txt").write_text(BOOK)
    return ws, camp


@pytest.fixture
def installed(monkeypatch):
    """As if the model's files were there; the fake embedder answers."""
    import importlib
    monkeypatch.setenv("GM_EMBEDDER", "fake")
    for module in ("lib.rag.vector_store", "rag.vector_store"):
        monkeypatch.setattr(importlib.import_module(module).CampaignVectorStore, "is_available",
                            staticmethod(lambda: True))


def test_passages_come_clean_and_closest_first(book, tmp_path, installed):
    from lib.book_search import _clean, excerpt, passages
    _, camp = _campaign_with(book[0], tmp_path, FakeEmbedder())
    [first] = passages(camp, "bread from the baker", 1)
    assert "baker" in first["text"]
    assert _clean("--- Page 12 ---\nThe sea.\n\n\n\nOceanofPDF.com The end.") == "The sea.\n\nThe end."
    assert excerpt("one\ntwo  three", 7) == "one two..." and excerpt("short") == "short"


def test_what_the_book_says_of_a_person_and_a_place(book, tmp_path, installed, monkeypatch):
    """At the end of a person's sheet; of a place, in the brief the passages closest to it,
    and on the first visit its chapter too."""
    from lib.loremaster import scene_lines
    from lib.npc_manager import NPCManager, book_lines
    ws, camp = _campaign_with(book[0], tmp_path, FakeEmbedder())
    manager = NPCManager(str(ws))
    said = book_lines(manager, "the baker of the village")
    assert said[1] == "What the book says of them:" and any("baker" in line for line in said[2:])
    monkeypatch.setenv("GM_WORLD_STATE_BASE", str(ws))
    first = "\n".join(scene_lines(camp, "The village bakery", arriving=True))
    assert "The book's chapter on The village bakery, found by" in first
    assert 'The whole chapter: bash tools/gm-lore.sh "The village bakery" --full' in first
    assert "The book on The village bakery:" in first
    assert scene_lines(camp, "The village bakery", arriving=True) == []           # a later visit
    brief = "\n".join(scene_lines(camp, "The village bakery"))
    assert "chapter on" not in brief and "The book on The village bakery:" in brief
    assert scene_lines(tmp_path, "The village bakery") == []             # no book


def _search(world, *words):
    import os
    import subprocess
    tool = Path(__file__).resolve().parent.parent / "tools" / "gm-search.sh"
    return subprocess.run(["bash", str(tool), *words], capture_output=True, text=True,
                          env=dict(os.environ, GM_WORLD_STATE_BASE=str(world), GM_EMBEDDER="fake"))


def test_the_command_searches_only_a_book(dcc_world):
    """gm-search.sh is the book's search: a campaign without one is sent to the facts."""
    r = _search(dcc_world, "the ferry")
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] This campaign has no book to search")
    assert 'gm-note.sh find --like "the ferry"' in r.stderr
    r = _search(dcc_world, "the", "ferry")
    assert r.returncode == 1 and "unrecognized arguments: ferry. A name of several words" in r.stderr


@pytest.mark.skipif(not CampaignVectorStore.is_available(), reason="needs the model files")
def test_the_command_finds_a_passage_in_the_book(book, tmp_path):
    ws, _ = _campaign_with(book[0], tmp_path, FakeEmbedder())
    r = _search(ws, "bread from the baker", "-n", "1")
    assert r.returncode == 0, r.stderr
    assert "baker" in r.stdout


# ---------- a book is indexed once, and only a finished index is used ----------

def test_a_second_campaign_from_the_same_book_copies_the_index(book, tmp_path, monkeypatch):
    from lib.rag import vector_store
    path, camp = book
    monkeypatch.setenv("GM_WORLD_STATE_BASE", str(tmp_path / "ws"))
    RAGExtractor(str(camp), chunk_size=200, embedder=FakeEmbedder()).extract_from_document(path)
    store = CampaignVectorStore(str(camp))
    shared = vector_store.shared_dir(store.source_key())
    assert (shared / "book.npz").exists()
    # the shared copy is checked against the model: make it look like the real one's
    model, vectors = store._vectors()
    from lib.embedder import MODEL_NAME
    store._save(MODEL_NAME, vectors)
    store.share()
    second = tmp_path / "second"
    second.mkdir()
    meta = RAGExtractor(str(second), chunk_size=200).extract_from_document(path)
    assert meta["indexing"] == "done (from an earlier campaign)"
    assert CampaignVectorStore(str(second)).complete()


def test_a_half_indexed_book_is_refused_with_what_to_do(book, monkeypatch):
    path, camp = book
    monkeypatch.setenv("GM_EMBEDDER", "off")
    RAGExtractor(str(camp), chunk_size=200).extract_from_document(path)
    message = CampaignVectorStore(str(camp)).not_ready()
    assert "still being indexed (0 of" in message and "gm-extract.sh wait" in message


def test_wait_says_done_or_to_call_again(book, monkeypatch):
    from lib.rag import vector_store
    path, camp = book
    monkeypatch.setenv("GM_EMBEDDER", "off")
    RAGExtractor(str(camp), chunk_size=200).extract_from_document(path)
    monkeypatch.setattr(vector_store.CampaignVectorStore, "is_available", staticmethod(lambda: True))
    monkeypatch.setattr(vector_store, "start_index_job", lambda d: False)
    assert vector_store.wait(str(camp), minutes=0) == 2               # still indexing
    CampaignVectorStore(str(camp)).index(FakeEmbedder())
    assert vector_store.wait(str(camp), minutes=0) == 0               # done


def test_the_loremaster_finds_the_chapter_by_meaning(book, monkeypatch):
    from lib.rag.coarse_index import CoarseIndex
    path, camp = book
    RAGExtractor(str(camp), chunk_size=200, embedder=FakeEmbedder()).extract_from_document(path)
    monkeypatch.setenv("GM_EMBEDDER", "fake")
    index = CoarseIndex(embedder="meaning", store=CampaignVectorStore(str(camp)))
    index.build(Path(path).read_text())
    pointers = index.query("bread from the baker before dawn")
    assert index.method == "meaning"
    assert "baker" in index.load_chapter(pointers[0]["index"])["text"]
    monkeypatch.setenv("GM_EMBEDDER", "off")                          # no model: keywords
    assert index.query("baker bread") and index.method == "keyword"


def test_a_half_indexed_book_is_refused_everywhere(book, tmp_path, installed, monkeypatch):
    from lib.loremaster import Loremaster, scene_lines
    from lib.npc_manager import NPCManager, book_lines
    monkeypatch.setenv("GM_EMBEDDER", "off")                          # nothing gets indexed
    ws, camp = _campaign_with(book[0], tmp_path)
    monkeypatch.setenv("GM_EMBEDDER", "fake")
    monkeypatch.setenv("GM_WORLD_STATE_BASE", str(ws))
    with pytest.raises(ValueError, match="gm-extract.sh wait"):
        Loremaster(str(ws), book_text=BOOK)
    for lines in (scene_lines(camp, "The moor", arriving=True), book_lines(NPCManager(str(ws)), "the keeper")):
        assert "can't be looked up: The book is still being indexed" in lines[1]
