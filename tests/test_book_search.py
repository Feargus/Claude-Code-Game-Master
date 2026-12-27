"""A campaign's source book, found by meaning: cut into pieces and indexed at import (lib/rag/),
searched (gm-search.sh, lib/book_search.py), and read by chapter for a place (gm-lore.sh,
lib/loremaster.py)."""

import subprocess
from pathlib import Path

import pytest

import loremaster
from book_search import _clean, excerpt, passages
from embedder import FakeEmbedder
from loremaster import Loremaster, brief_lines, scene_lines
from npc_manager import NPCManager, book_lines
from rag import rag_extractor, vector_store
from rag.rag_extractor import RAGExtractor
from rag.vector_store import CampaignVectorStore

TOOLS = Path(__file__).resolve().parent.parent / "tools"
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
def camp(isolated_world_state):
    """The folder of an active campaign."""
    folder = isolated_world_state / "campaigns" / "c"
    folder.mkdir()
    (isolated_world_state / "active-campaign.txt").write_text("c")
    for name in ("npcs.json", "locations.json", "campaign-overview.json"):
        (folder / name).write_text("{}")
    return folder


def _import(folder) -> CampaignVectorStore:
    """The book, as gm-extract.sh prepare leaves it in a campaign, but in small pieces."""
    (folder / "source").mkdir()
    (folder / "source" / "current-document.txt").write_text(BOOK)
    RAGExtractor(str(folder), chunk_size=200).index_book("The Moor", BOOK)
    return CampaignVectorStore(str(folder))


@pytest.fixture
def unindexed(camp, monkeypatch):
    """The book's pieces are stored, and the job that indexes them hasn't run."""
    monkeypatch.setattr(rag_extractor, "start_index_job", lambda campaign_dir: None)
    return _import(camp)


def _run(tool, *words):
    return subprocess.run(["bash", str(TOOLS / tool), *words], capture_output=True, text=True)


# ---------- the pieces and their index ----------

def test_a_book_is_cut_indexed_and_searched(camp):
    store = _import(camp)
    done, total = store.progress()
    assert done == total >= 3
    found = store.query_by_text("the hound on the moor", FakeEmbedder(), n_results=2)
    assert "hound" in found["documents"][0]
    assert 0 <= found["distances"][0] < found["distances"][1] <= 2     # cosine distances


def test_a_heading_stays_with_the_text_under_it(camp):
    pieces = RAGExtractor(str(camp), chunk_size=200)._split_into_chunks(BOOK)
    assert [p.split("\n")[0] for p in pieces] == ["Chapter 1", "Chapter 2", "Chapter 3"]
    assert not any(p.rstrip().endswith(("Chapter 2", "Chapter 3")) for p in pieces)


def test_no_piece_is_longer_than_the_model_reads(camp):
    """A PDF's page has lines but no empty ones between them, and a paragraph can be as long as
    a chapter: they are cut between lines and sentences then. Nothing is lost."""
    words = "The keeper lit the lamp. "
    for text in ("\n\n".join([words * 4] * 40), "\n".join([words * 4] * 40), words * 160):
        pieces = RAGExtractor(str(camp))._split_into_chunks(text)
        assert len(pieces) > 1 and max(map(len, pieces)) <= RAGExtractor.DEFAULT_CHUNK_SIZE
        assert " ".join(pieces).split() == text.split()


def test_indexing_resumes_where_it_stopped(camp, unindexed):
    done, total = unindexed.progress()
    assert done == 0 and total >= 3

    class Interrupted(FakeEmbedder):
        calls = 0

        def document(self, text):
            Interrupted.calls += 1
            if Interrupted.calls > 1:
                raise KeyboardInterrupt
            return super().document(text)
    with pytest.raises(KeyboardInterrupt):
        unindexed.index(Interrupted())
    kept = CampaignVectorStore(str(camp)).count()
    assert kept <= 1                                         # saved at most what was done
    assert CampaignVectorStore(str(camp)).index(FakeEmbedder()) == total - kept   # only the rest
    assert CampaignVectorStore(str(camp)).progress() == (total, total)


def test_a_second_campaign_from_the_same_book_copies_the_index(camp, monkeypatch):
    store = _import(camp)
    assert (vector_store.shared_dir(store.source_key()) / "book.npz").exists()
    second = camp.with_name("second")
    second.mkdir()
    monkeypatch.setattr(rag_extractor, "start_index_job", lambda campaign_dir: pytest.fail("indexed again"))
    assert _import(second).complete()


def test_wait_says_done_or_to_call_again(camp, unindexed, monkeypatch):
    monkeypatch.setattr(vector_store, "start_index_job", lambda campaign_dir: None)
    assert vector_store.wait(str(camp), minutes=0) == 2               # still indexing
    unindexed.index(FakeEmbedder())
    assert vector_store.wait(str(camp), minutes=0) == 0               # done


def test_a_half_indexed_book_is_refused_everywhere(camp, unindexed):
    """What isn't indexed yet would quietly be missing."""
    assert "still being indexed (0 of" in unindexed.not_ready()
    for look in (Loremaster, lambda: passages(camp, "the moor")):
        with pytest.raises(ValueError, match="gm-extract.sh wait"):
            look()
    for lines in (scene_lines(camp, "The moor", arriving=True), book_lines(NPCManager(), "the keeper")):
        assert "can't be looked up: The book is still being indexed" in lines[1]


# ---------- what is found in it ----------

def test_passages_come_clean_and_closest_first(camp):
    _import(camp)
    [first] = passages(camp, "bread from the baker", 1)
    assert "baker" in first["text"]
    assert _clean("--- Page 12 ---\nThe sea.\n\n\n\nOceanofPDF.com The end.") == "The sea.\n\nThe end."
    assert excerpt("one\ntwo  three", 7) == "one two..." and excerpt("short") == "short"


def test_the_chapter_of_a_place_is_looked_up_once(camp, monkeypatch):
    """The whole chapter comes on request and isn't kept; an important scene reads afresh."""
    _import(camp)
    brief = Loremaster().brief_for("The village bakery")
    assert brief["chapters"][0]["title"] == "Chapter 2" and "the baker woke" in brief["beginning"]
    assert brief_lines(brief)[0].startswith("The book's chapter on The village bakery: Chapter 2")
    looked = []
    monkeypatch.setattr(Loremaster, "_closest", lambda self, question: looked.append(question) or [])
    assert Loremaster().brief_for("The village bakery") == brief and not looked
    full = Loremaster().brief_for("The village bakery", full=True)
    assert full["chapter_text"].startswith("Chapter 2") and "cobbled street" in full["chapter_text"]
    assert "chapter_text" not in (camp / loremaster.CACHE).read_text()
    assert Loremaster().brief_for("The village bakery", important=True)["chapters"] == [] and looked


def test_what_the_book_says_of_a_person_and_a_place(camp):
    """At the end of a person's sheet; of a place, in the brief the passages closest to it,
    and on the first visit its chapter too."""
    assert scene_lines(camp, "The village bakery") == []                 # no book
    _import(camp)
    said = book_lines(NPCManager(), "the baker of the village")
    assert said[1] == "What the book says of them:" and any("baker" in line for line in said[2:])
    first = "\n".join(scene_lines(camp, "The village bakery", arriving=True))
    assert "The book's chapter on The village bakery: Chapter 2" in first
    assert 'The whole chapter: bash tools/gm-lore.sh "The village bakery" --full' in first
    assert "The book on The village bakery, for your eyes only:" in first
    assert scene_lines(camp, "The village bakery", arriving=True) == []           # a later visit
    brief = "\n".join(scene_lines(camp, "The village bakery"))
    assert "chapter on" not in brief and "The book on The village bakery, for your eyes only:" in brief


# ---------- the commands ----------

def test_the_commands_read_the_book(camp):
    _import(camp)
    found = _run("gm-search.sh", "bread from the baker", "-n", "1")
    assert found.returncode == 0 and "the baker woke" in found.stdout, found.stderr
    lore = _run("gm-lore.sh", "The village bakery", "--full")
    assert lore.returncode == 0 and lore.stdout.rstrip().endswith("cobbled street."), lore.stderr


def test_a_campaign_without_a_book_is_sent_to_the_facts(tithonus):
    r = _run("gm-search.sh", "the ferry")
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] This campaign has no book to search")
    assert 'gm-note.sh find --like "the ferry"' in r.stderr
    r = _run("gm-search.sh", "the", "ferry")
    assert r.returncode == 1 and "unrecognized arguments: ferry. A name of several words" in r.stderr
    r = _run("gm-lore.sh", "The ferry")
    assert r.returncode == 1 and r.stderr == "[ERROR] This campaign has no book (a campaign made from one: /import).\n"
