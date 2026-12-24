"""Shared pytest fixtures.

The campaign under tests/fixtures/world-state is the read-only golden fixture: Tithonus,
a trimmed copy of a played campaign, stopped in the middle of a fight. Noor Halvorsen, the
character, is in the Tank Hall of the Helix Wards with Inspector Solt, her companion, on
23 June 2189 at 00:41. Each test gets a throwaway copy in a tmp dir so the managers (which
can write) never touch the checked-in fixture or any live campaign. Semantic recall runs in
every test, with a stand-in for the language model.
"""

import json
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
def tithonus_fight(tmp_path, embedded_fixture):
    """The path to a hermetic, writable copy of the campaign's world-state, as it was
    played: a fight is on, Dr. Varo is in the scene and Bram listens to it.

    Point managers at it via their `world_state_dir` arg. active-campaign.txt selects
    the campaign inside it.
    """
    dest = tmp_path / "world-state"
    shutil.copytree(embedded_fixture, dest)
    return str(dest)


@pytest.fixture
def tithonus(tithonus_fight):
    """The same at a quiet moment: no fight, and nobody there but the party."""
    campaign = Path(tithonus_fight) / "campaigns" / "tithonus"
    (campaign / "combat_state.json").unlink()
    overview = json.loads((campaign / "campaign-overview.json").read_text(encoding="utf-8"))
    del overview["scene"]
    (campaign / "campaign-overview.json").write_text(json.dumps(overview), encoding="utf-8")
    return tithonus_fight
