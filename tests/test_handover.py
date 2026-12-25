"""Handing the story to another character (handover.py): what a person knows
stays theirs. The outgoing character becomes an NPC with their facts; a canon
character takes the NPC's facts as the player's, so nothing they knew stays with
the NPC record."""

import json

import pytest

from lib.consequence_manager import ConsequenceManager
from lib.json_ops import JsonOperations
from lib.new_character import CharacterCreator
from lib.note_manager import NoteManager
from lib.world_ids import WorldIds


@pytest.fixture
def camp(isolated_world_state):
    directory = isolated_world_state / "campaigns" / "c"
    directory.mkdir()
    (isolated_world_state / "active-campaign.txt").write_text("c")
    files = {
        "campaign-overview.json": {"campaign_name": "C", "game_time": "2189-11-09T23:40",
                                   "player_position": {"current_location": "The Pens"},
                                   "scene": {"location": "The Pens", "present": ["Tod"]}},
        "npcs.json": {"Tod Brask": {"identity": {"name": "Tod Brask", "aliases": ["Tod"]},
                                    "places": {"usual": ["The Pens"]}},
                      "Benno": {"identity": {"name": "Benno"}}},
        "locations.json": {"The Pens": {}},
    }
    files["campaign-overview.json"]["scene"]["present"] = ["Tod Brask"]
    for name, payload in files.items():
        (directory / name).write_text(json.dumps(payload))
    return isolated_world_state, directory


def _facts(directory):
    return {f["id"]: f for f in json.loads((directory / "facts.json").read_text())}


def _consequences(directory):
    return json.loads((directory / "consequences.json").read_text())["active"]


def test_a_canon_character_takes_what_the_npc_knew(camp):
    ws, directory = camp
    assert CharacterCreator().create({"identity": {"name": "Lullaby"}})["success"]
    notes = NoteManager(str(ws))
    seen = notes.add_fact("Lullaby hummed; Tod Brask listened.")
    secret = notes.add_fact("Tod Brask keeps a key in his boot.",
                            holders=["npc:Tod Brask"])
    (directory / "consequences.json").write_text(json.dumps({"active": [
        {"id": "c1", "consequence": "x", "triggers": [{"type": "on_npc", "match": "npc:Tod Brask"}]},
    ], "resolved": []}))
    # Through add_consequence, so the trigger is stored as play stores it ("about:<id>").
    c2_id = ConsequenceManager(str(ws)).add_consequence(
        "y", "Benno hears about Tod", trigger_type="on_learn",
        match="npc:Benno learns about npc:Tod Brask",
        effects=[{"type": "tell", "fact": secret, "holders": ["npc:Tod Brask", "npc:Benno"]}])
    assert _consequences(directory)[1]["triggers"][0]["match"] == "npc:Benno learns about:npc:Tod Brask"

    # Lullaby dies; Tod takes over.
    result = CharacterCreator().create({}, canon="tod", replace=True)
    assert result["success"]
    facts = _facts(directory)
    assert facts[seen]["holders"] == ["npc:Lullaby", "player"]
    assert facts[seen]["about"] == ["npc:Lullaby", "player"]
    assert facts[secret]["holders"] == ["player"]
    c1, c2 = _consequences(directory)
    assert c1["triggers"][0]["match"] == "player"
    assert c2["triggers"][0]["match"] == "npc:Benno learns about:player"
    assert c2["effects"][0]["holders"] == ["player", "npc:Benno"]
    # The rewritten trigger fires: Benno learns something about Tod, who is the player now.
    later = NoteManager(str(ws))
    later.add_fact("Tod Brask limps.", holders=["npc:Benno"])
    assert c2_id in {c["id"] for c in later.last_fired}
    assert any("c1 waited for npc:Tod Brask" in n for n in result["warnings"])

    npcs = json.loads((directory / "npcs.json").read_text())
    assert "Tod Brask" not in npcs                         # his sheet is character.json now
    assert npcs["Lullaby"]["status"]["former_player_character"] is True
    sheet = json.loads((directory / "character.json").read_text())
    assert sheet["identity"]["name"] == "Tod Brask" and sheet["identity"]["aliases"] == ["Tod"]
    overview = json.loads((directory / "campaign-overview.json").read_text())
    assert overview["scene"]["present"] == []

    ids = WorldIds(JsonOperations(str(directory)))
    for name in ("Tod", "Tod Brask", "npc:Tod Brask", "npc:tod"):
        assert ids.resolve(name) == ("player", "")
    assert ids.resolve("Lullaby") == ("npc:Lullaby", "")
    assert ids.mentioned("Tod opened the gate for Lullaby.") == ["player", "npc:Lullaby"]
    assert ids.present() == ["player"]


def test_what_was_sealed_opens_for_whoever_takes_over_someone_who_knew_it(camp):
    """What Tod keeps to himself, and what Benno let him in on, are the player's now."""
    ws, directory = camp
    assert CharacterCreator().create({"identity": {"name": "Lullaby"}})["success"]
    notes = NoteManager(str(ws))
    own = notes.add_fact("Tod Brask writes poems.", holders=["npc:Tod Brask"], sealed=True, private=[])
    shared = notes.add_fact("Benno waters the gin.", holders=["npc:Benno", "npc:Tod Brask"], sealed=True,
                            private=["npc:Tod Brask"])
    other = notes.add_fact("Benno sleeps in the Pens.", holders=["npc:Benno"], sealed=True, private=[])
    result = CharacterCreator().create({}, canon="tod", replace=True)
    facts = _facts(directory)
    assert ["sealed" in facts[f] for f in (own, shared, other)] == [False, False, True]
    assert facts[shared]["private"] == ["player"]
    told = "\n".join(result["warnings"])
    assert "Tod Brask writes poems." in told and "waters the gin" in told and "sleeps in the Pens" not in told


def test_a_new_character_after_a_death_starts_knowing_nothing(camp):
    ws, directory = camp
    CharacterCreator().create({"identity": {"name": "Lullaby"}})
    fact = NoteManager(str(ws)).add_fact("Lullaby lost its leg.",
                                         holders=["player"])
    assert CharacterCreator().create({"identity": {"name": "Vex"}}, replace=True)["success"]
    assert _facts(directory)[fact]["holders"] == ["npc:Lullaby"]
    assert _facts(directory)[fact]["about"] == ["npc:Lullaby"]


def test_the_plots_follow_the_people(camp):
    """A takeover moves the plots with the facts and consequences: left on the old NPC, they
    would show among the plot's sketches."""
    ws, directory = camp
    assert CharacterCreator().create({"identity": {"name": "Lullaby"}})["success"]
    (directory / "plots.json").write_text(json.dumps({
        "Her Song": {"status": "open", "owner": "player", "involves": ["location:The Pens"]},
        "The Boot Key": {"status": "open", "owner": "npc:Tod Brask",
                         "involves": ["npc:Tod Brask", "npc:Benno"]},
    }))
    assert CharacterCreator().create({}, canon="tod", replace=True)["success"]
    plots = json.loads((directory / "plots.json").read_text())
    assert plots["Her Song"]["owner"] == "npc:Lullaby"        # the former character's goal
    assert plots["The Boot Key"]["owner"] == "player"
    assert plots["The Boot Key"]["involves"] == ["npc:Benno"]  # the character is in every plot
