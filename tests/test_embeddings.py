"""Semantic recall's groundwork: the embedder and the store kept up to date.
The fake embedder stands in for the model; one test uses the real one when it is
installed."""

import fcntl
from pathlib import Path

import numpy as np
import pytest

from lib import embedder as embedder_mod
from lib.embedding_store import LOCK, STORE, EmbeddingStore, job, texts
from lib.note_manager import NoteManager
from lib.plot_manager import PlotManager

CAMP = ("campaigns", "tithonus")


def _camp(world) -> Path:
    return Path(world, *CAMP)


def test_the_fake_embedder_points_shared_words_the_same_way():
    fake = embedder_mod.FakeEmbedder()
    a, b, c = (fake.document(t) for t in ("the red door", "a red door opens", "seven blue fish"))
    assert np.allclose(a, fake.document("the red door"))          # the same every run
    assert float(a @ b) > float(a @ c) and abs(float(np.linalg.norm(a)) - 1) < 1e-6


def test_new_and_changed_texts_get_vectors(tithonus):
    notes = NoteManager(tithonus)
    fid = notes.add_fact("The stairwell door is braced open.", holders=["player"])
    store = EmbeddingStore(_camp(tithonus))
    assert f"fact:{fid}" in store.vectors("fake")                   # at once, as it is recorded
    job(_camp(tithonus))
    vectors = store.vectors("fake")
    assert len(vectors) == len(texts(_camp(tithonus)))
    assert store.counts("fake") == (len(vectors), 0)

    PlotManager(tithonus).add("The Descent", "Down the stairs.", stands="The timer runs.")
    job(_camp(tithonus))
    before = store.load()[1]["plot:The Descent"][0]
    PlotManager(tithonus).set_stands("The Descent", "Solt is on floor two.")
    job(_camp(tithonus))
    assert store.load()[1]["plot:The Descent"][0] != before         # embedded again

    aid = notes.set_attitude("Pell Mardi", "wary", "player")       # adjectives: on the cards, not embedded
    job(_camp(tithonus))
    assert aid and f"fact:{aid}" not in store.vectors("fake")
    assert all(k in texts(_camp(tithonus)) for k in store.vectors("fake"))


def test_a_change_of_model_embeds_everything_again(tithonus):
    store = EmbeddingStore(_camp(tithonus))
    store.update(embedder_mod.FakeEmbedder())
    total = len(texts(_camp(tithonus)))

    class Other(embedder_mod.FakeEmbedder):
        name = "other"
    assert store.pending("other")[0].keys() == texts(_camp(tithonus)).keys()
    assert store.update(Other()) == total and store.load()[0] == "other"


def test_one_job_at_a_time(tithonus):
    """A job that finds the lock taken leaves at once; the running one picks up
    what is new."""
    (_camp(tithonus) / STORE).unlink()
    with open(_camp(tithonus) / LOCK, "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert job(_camp(tithonus)) == 0
        assert not (_camp(tithonus) / STORE).exists()
    assert job(_camp(tithonus)) == 0 and (_camp(tithonus) / STORE).exists()


@pytest.mark.skipif(bool(embedder_mod.files_missing()), reason="needs the model (gm-recall.sh setup)")
def test_the_real_model_finds_the_clown():
    e = embedder_mod.Embedder()
    q = e.query("the clown")
    pagliacci = e.document("Pagliacci took off his makeup in the dark and wept.")
    convoy = e.document("Dario Vella has contracted Mirela Kostic's convoy.")
    assert float(q @ pagliacci) > float(q @ convoy)
