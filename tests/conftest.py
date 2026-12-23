"""Shared pytest fixtures.

The DCC campaign under tests/fixtures/world-state is the read-only golden
fixture. Each test gets a throwaway copy in a tmp dir so the managers (which can
write) never touch the checked-in fixture or any live campaign. Semantic recall runs
in every test, with a stand-in for the language model.
"""

import shutil
from pathlib import Path

import pytest

FIXTURE_WORLD_STATE = Path(__file__).parent / "fixtures" / "world-state"


@pytest.fixture(autouse=True)
def stand_in_for_the_model(monkeypatch):
    """Vectors from the words' hashes (embedder.FakeEmbedder), made at once: texts that
    share words count as close."""
    monkeypatch.setenv("GM_EMBEDDER", "fake")


@pytest.fixture(autouse=True)
def own_world_state(tmp_path, monkeypatch):
    """Tools and managers that are told of no world-state use the test's own, never the
    live one."""
    monkeypatch.setenv("GM_WORLD_STATE_BASE", str(tmp_path / "world-state"))


@pytest.fixture(autouse=True)
def no_claude_session(monkeypatch):
    """Tests run the same inside a Claude Code session as outside: the session
    id (campaign_manager._session_file) only where a test sets it."""
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)


@pytest.fixture
def isolated_world_state(tmp_path):
    """The test's own world-state (own_world_state), without any campaign yet."""
    base = tmp_path / "world-state"
    (base / "campaigns").mkdir(parents=True)
    return base


@pytest.fixture(scope="session")
def embedded_fixture(tmp_path_factory):
    """The golden fixture with its texts embedded, once for all tests."""
    from lib.embedder import FakeEmbedder
    from lib.embedding_store import EmbeddingStore
    world = tmp_path_factory.mktemp("fixture") / "world-state"
    shutil.copytree(FIXTURE_WORLD_STATE, world)
    for campaign in (world / "campaigns").iterdir():
        EmbeddingStore(campaign).update(FakeEmbedder())
    return world


@pytest.fixture
def dcc_world(tmp_path, embedded_fixture):
    """Return a path to a hermetic, writable copy of the DCC world-state.

    Point managers at this via their `world_state_dir` arg. active-campaign.txt
    selects the dungeon-crawler-carl campaign inside it.
    """
    dest = tmp_path / "world-state"
    shutil.copytree(embedded_fixture, dest)
    return str(dest)
