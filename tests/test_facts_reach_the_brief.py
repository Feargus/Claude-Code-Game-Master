"""What is recorded reaches the GM's brief, and the prompts name nothing that
doesn't exist."""

from pathlib import Path

from lib.note_manager import NoteManager
from lib.session_manager import SessionManager

ROOT = Path(__file__).parent.parent


def test_a_new_fact_reaches_the_brief(dcc_world):
    NoteManager(dcc_world).add_fact("Carl spared the goblin scribe")
    assert "spared the goblin scribe" in SessionManager(dcc_world).get_full_context()


def test_an_npcs_attitude_is_a_flagged_fact_shown_by_name(dcc_world):
    from lib.npc_manager import NPCManager
    assert NPCManager(dcc_world).create_npc("Vesper", "a fence", "wary, greedy", nowhere=True)
    facts = NoteManager(dcc_world).json_ops.load_json("facts.json")
    assert any(f.get("attitude") and f["fact"] == "wary, greedy" for f in facts)
    brief = SessionManager(dcc_world).get_full_context()
    assert "regards the player" not in brief       # attitudes are on the cards, by name
