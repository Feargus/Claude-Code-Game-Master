"""The world's voice in the brief: a NARRATIVE VOICE block with the narration's person and tense,
the style and the sample passages of world-bible.json, and no block without a voice."""

import json

from lib.session_manager import SessionManager


def _campaign(tmp_path, voice=None):
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    (camp / "campaign-overview.json").write_text(json.dumps(
        {"campaign_name": "C", "player_position": {"current_location": "X"}}))
    if voice is not None:
        (camp / "world-bible.json").write_text(json.dumps({
            "name": "C", "voice": voice, "tone": "t", "themes": []}))
    return str(ws)


def test_voice_block_surfaces_style_and_passages(tmp_path):
    ws = _campaign(tmp_path, {
        "style": "terse, blood-dark Howard cadence",
        "sample_passages": ["The sea gave back its dead, and the dead remembered."]})
    out = SessionManager(world_state_dir=ws).get_full_context()
    assert "--- NARRATIVE VOICE" in out
    assert "Howard cadence" in out
    assert "gave back its dead" in out          # passage is an imitation target
    assert "NOT lore" in out                    # framed as prose target, not facts


def test_the_narration_comes_first(tmp_path):
    """The person and tense the story is told in, the same in every session: first in
    the block, before the style and the samples (an imported book's keep the book's own
    person and tense)."""
    ws = _campaign(tmp_path, {"narration": "second person, present tense", "style": "terse",
                              "sample_passages": ["The sea gave back its dead."]})
    block = SessionManager(world_state_dir=ws).get_full_context().split("--- NARRATIVE VOICE")[1]
    assert block.splitlines()[1:3] == [
        "Narration: second person, present tense, in every reply (the samples give the "
        "voice, not the person or tense)",
        "Style: terse"]
    alone = _campaign(tmp_path / "alone", {"narration": "third person, past tense"})
    assert "Narration: third person, past tense" in SessionManager(
        world_state_dir=alone).get_full_context()


def test_no_block_without_bible(tmp_path):
    out = SessionManager(world_state_dir=_campaign(tmp_path, None)).get_full_context()
    assert "NARRATIVE VOICE" not in out


def test_no_block_for_empty_voice(tmp_path):
    out = SessionManager(world_state_dir=_campaign(tmp_path, {"style": "", "sample_passages": []})).get_full_context()
    assert "NARRATIVE VOICE" not in out
