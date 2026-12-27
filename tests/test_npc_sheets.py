"""NPCs and their sheets: created with only what play needs, filled in later with `set`; how they
regard the player is a fact they hold; the brief's scene plays them from their sheet."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from note_manager import NoteManager
from npc_manager import NPCManager, list_lines
from player_manager import PlayerManager
from session_manager import SessionManager
from tests.campaign_helpers import refused
from tests.sheets import player

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def world(tmp_path):
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    files = {
        "campaign-overview.json": {"campaign_name": "C", "game_time": "2189-11-09T23:40",
                                   "player_position": {"current_location": "The Pens"},
                                   "scene": {"location": "The Pens", "present": []}},
        "character.json": player("Lullaby", possessions={"credits": 5}),
        "npcs.json": {},
        "locations.json": {"The Pens": {}},
    }
    for name, payload in files.items():
        (camp / name).write_text(json.dumps(payload))
    return str(ws), camp


def _npcs(camp):
    return json.loads((camp / "npcs.json").read_text())


def test_create_needs_little_and_the_attitude_becomes_a_fact(world, capsys):
    ws, camp = world
    assert NPCManager(ws).create_npc("Tod Brask", "a pit mechanic", "wary",
                                     locations=["The Pens"], aliases=["Tod"],
                                     fields={"big-five": "o1 c2 e-1 a1 n0", "voice": "dry"})
    sheet = _npcs(camp)["Tod Brask"]
    assert sheet == {"identity": {"name": "Tod Brask", "role": "a pit mechanic", "aliases": ["Tod"]},
                     "personality": {"big_five": "O1 C2 E-1 A1 N0", "voice": "dry"},
                     "places": {"usual": ["The Pens"]}}
    feeling = NoteManager(ws).find(held_by=["npc:Tod Brask"], about=["player"])
    assert [(f["fact"], f["attitude"]) for f in feeling] == [("wary", True)]
    assert feeling[0]["holders"] == ["npc:Tod Brask"] and "at" not in feeling[0]
    assert NPCManager(ws).create_npc("Benno", "a handler", locations=["The Pens"])  # no attitude
    assert "one or more adjectives" in refused(NPCManager(ws).create_npc,
        "Seo", "a cook", "fond of him; feeds him for free and tells him so", locations=["The Pens"])
    assert NPCManager(ws).create_npc("Seo", "a cook", "Fond,  a little exasperated.", locations=["The Pens"])
    out = capsys.readouterr().out
    fid = out.split("; attitude ")[-1].split()[0]
    assert [f["fact"] for f in NoteManager(ws).show([fid])] == ["Fond, a little exasperated"]
    assert NoteManager(ws).find(held_by=["npc:Benno"]) == []
    assert "Benno is on record already. What is missing: bash tools/gm-npc.sh set" in \
        refused(NPCManager(ws).create_npc, "Benno", "a handler", locations=["The Pens"])
    assert "Big Five" in refused(NPCManager(ws).create_npc, "Bad", "x", nowhere=True, fields={"big-five": "ENTJ"})


def test_set_items_party_and_show(world, capsys):
    ws, camp = world
    manager = NPCManager(ws)
    manager.create_npc("Tod", "a mechanic", nowhere=True)
    assert manager.set_fields("tod", {"tells": "wipes his hands when he lies"})
    manager.item("Tod", "add", "gear", "torque wrench: on loan from Ruth")
    manager.item("Tod", "add", "inventory", "a chip", concealed=False)
    manager.set_party("Tod", True)
    sheet = _npcs(camp)["Tod"]
    assert sheet["status"] == {"party_member": True}
    assert sheet["items"] == {"gear": [{"name": "torque wrench", "note": "on loan from Ruth"}],
                              "inventory": [{"name": "a chip"}]}
    refused(manager.item, "Tod", "add", "gear", "torque wrench (on loan from Ruth)")
    NoteManager(ws).add_fact("Tod trusts Lullaby now.", holders=["npc:Tod"],
                             about=["npc:Tod", "player"])
    capsys.readouterr()
    shown = manager.show("Tod")
    assert "tells: wipes his hands when he lies" in shown and "party member" in shown
    assert "Tod trusts Lullaby now." in shown
    manager.set_party("Tod", False)
    assert "party_member" not in _npcs(camp)["Tod"]["status"]


def test_the_brief_says_who_plays_someone_and_what_others_see_of_them(world):
    """How they talk and what drives them is for their actor (test_mind.py)."""
    ws, camp = world
    manager = NPCManager(ws)
    manager.create_npc("Tod", "a mechanic", locations=["The Pens"],
                       fields={"big-five": "O1 C2 E-1 A1 N0", "demeanor": "patient",
                               "physique": "stooped, oil to the elbows", "voice": "dry",
                               "drive": "to be left alone"})
    manager.item("Tod", "add", "gear", "wrench")
    manager.item("Tod", "add", "gear", "shiv", concealed=True)
    overview = json.loads((camp / "campaign-overview.json").read_text())
    overview["scene"]["present"] = ["Tod"]
    (camp / "campaign-overview.json").write_text(json.dumps(overview))
    PlayerManager(ws).item("add", "gear", "pipe")
    brief = SessionManager(ws).get_full_context()
    people = brief[brief.index("--- THE SCENE"):]
    assert "Tod (a mechanic; patient):" in people
    assert "  actor: before Tod says, does or decides anything, ask the agent `actor`: \"You are Tod. " in people
    assert "  look: stooped, oil to the elbows" in people
    assert "to be left alone" not in people and "Big Five" not in people and "voice:" not in people
    assert "  gear: wrench" in people and "shiv" not in people          # concealed
    assert "\ngear: pipe\n" in brief[brief.index("--- CHARACTER"):]             # the sheet in full


def test_player_set_and_item_commands(world):
    ws, camp = world

    def run(*args):
        return subprocess.run([sys.executable, str(ROOT / "lib" / "tool.py"), "player_manager", *args],
                              capture_output=True, text=True, cwd=str(Path(ws).parent))

    r = run("set", "--style", "a pink ribbon in a chest seam", "--big-five", "O0 C1 E-2 A2 N1")
    assert r.returncode == 0, r.stdout + r.stderr
    r = run("item", "add", "gear", "the ribbon", "--concealed")
    assert r.stdout == '[SUCCESS] Added "the ribbon" to gear\n'
    r = run("item", "move", "ribbon")
    assert r.stdout == '[SUCCESS] Moved "the ribbon" to inventory\n'
    assert run("item", "move", "ribbon", "gear").stdout == '[SUCCESS] Moved "the ribbon" to gear\n'
    assert run("item", "move", "inventory", "ribbon").stdout == '[SUCCESS] Moved "the ribbon" to inventory\n'
    assert run("item", "add", "a coin").stderr.startswith("[ERROR] Usage: item … add gear|inventory")
    r = run("item", "remove", "gear", "ribbon")
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] No item 'ribbon' in gear.")
    r = run("loot", "--credits", "3", "--items", "scrap")
    sheet = json.loads((camp / "character.json").read_text())
    assert sheet["look"] == {"style": "a pink ribbon in a chest seam"}
    assert sheet["items"]["inventory"] == [{"name": "the ribbon", "concealed": True}, {"name": "scrap"}]
    assert sheet["possessions"]["credits"] == 8
    assert run("set", "--hair", "red").returncode != 0


def test_a_person_can_start_as_a_sketch(world):
    """Someone named in the story (a dead examiner, a director nobody has met)
    is a record from the start: a name and any few fields, no usual place."""
    from cards import Cards
    from note_manager import NoteManager
    ws, camp = world
    manager = NPCManager(ws)
    refused(manager.create_npc, "Ruth Okonedo")              # who is she?
    assert manager.create_npc("Ruth Okonedo", fields={"background": "passed the ones others would fail"},
                              aliases=["Ruth"])
    sheet = manager._npcs()["Ruth Okonedo"]
    assert "personality" not in sheet and "look" not in sheet
    assert sheet["identity"]["background"] == "passed the ones others would fail"
    todo = 'gm-npc.sh set "Ruth Okonedo" --physique "..." --voice'    # there and on her card
    card = "\n".join(Cards(manager.json_ops).npc_card("Ruth Okonedo"))
    assert "only a sketch" in card and todo in card and todo in manager.show("Ruth Okonedo")
    fid = NoteManager(ws).add_fact("Ruth died in booth 3.", nowhere=True)
    assert "npc:Ruth Okonedo" in NoteManager(ws)._entry(
        NoteManager(ws).json_ops.load_json("facts.json"), fid)["about"]
    manager.set_fields("Ruth Okonedo", {"voice": "dry, patient"})
    assert "only a sketch" not in manager.show("Ruth Okonedo")


def _named(*habits) -> str:
    """A name whose lot is exactly these habits."""
    from sheet import drawn
    return next(n for n in (f"Tod{i}" for i in range(200)) if drawn(n) == list(habits))


def test_who_has_a_mannerism_or_a_tell_is_drawn_by_lot():
    """From the name, so it is the same at every look: both, one or neither, as often as
    each other. Then a habit the player notices gives nothing away by itself."""
    from collections import Counter

    from sheet import drawn
    lots = Counter(tuple(drawn(f"Person {i}")) for i in range(1000))
    assert set(lots) == {(), ("mannerisms",), ("tells",), ("mannerisms", "tells")}
    assert all(200 < n < 300 for n in lots.values())
    assert drawn("Ruth Okonedo") == drawn("Ruth Okonedo")


def test_a_new_npc_comes_without_the_habits_the_lot_decides(world):
    """The help of `create` doesn't offer them, and one given all the same is refused with
    the reason; `set` takes them, once the card has said who has which."""
    ws, camp = world

    def npc(*words):
        return subprocess.run([sys.executable, str(ROOT / "lib" / "tool.py"), "npc_manager", *words],
                              capture_output=True, text=True, env={**os.environ, "GM_WORLD_STATE_BASE": ws})

    assert "--voice" in npc("create", "--help").stdout and "--tells" not in npc("create", "--help").stdout
    refused = npc("create", "Tod", "a cook", "--nowhere", "--voice", "hoarse", "--tells", "stops chewing")
    assert refused.returncode == 1 and "A lot decides" in refused.stderr and "without --tells" in refused.stderr
    assert _npcs(camp) == {}
    assert npc("create", "Tod", "a cook", "--nowhere", "--voice", "hoarse").returncode == 0
    assert npc("set", "Tod", "--tells", "stops chewing").returncode == 0
    assert _npcs(camp)["Tod"]["personality"] == {"voice": "hoarse", "tells": "stops chewing"}


def test_the_card_asks_for_what_the_lot_gave_and_their_actor_reads_when_each_is_seen(world):
    from cards import Cards
    from mind import mind
    ws, camp = world
    manager = NPCManager(ws)

    def card(name):
        return "\n".join(Cards(manager.json_ops).npc_card(name))

    both, neither, tell = _named("mannerisms", "tells"), _named(), _named("tells")
    for name in (both, neither):
        assert manager.create_npc(name, "a cook", nowhere=True)
    assert "a drive, a mannerism and a tell" in card(both)
    assert '--mannerisms "..." --tells "..."' in card(both)
    assert "a drive (by lot no mannerism, no tell)" in card(neither) and "--tells" not in card(neither)
    assert manager.create_npc(tell, "a guard", fields={"voice": "hoarse"}, nowhere=True)
    assert f'by lot they also have a tell: bash tools/gm-npc.sh set "{tell}" --tells "..."' in card(tell)
    assert f'no drive yet, what they strive for all their life: bash tools/gm-npc.sh set "{tell}" --drive' in card(tell)
    manager.set_fields(tell, {"drive": "to be feared", "tells": "stops chewing", "mannerisms": "hums"})
    assert "no drive yet" not in card(tell) and "by lot" not in card(tell)
    read = mind(manager.json_ops, tell).splitlines()
    assert "What you strive for all your life: to be feared" in read
    assert "Tells, only when you lie or hide something: stops chewing" in read
    assert "Mannerisms, at any time: hums" in read
    manager.set_fields(neither, {"voice": "soft"})
    assert "by lot" not in card(neither)


def test_an_attitude_is_a_flagged_fact_and_the_newest_counts(world, capsys):
    """A fact flagged as an attitude, holding only the adjectives; its holder and `about` say whose
    attitude it is, and towards whom."""
    from note_manager import NoteManager, fact_text
    from session_manager import SessionManager
    ws, camp = world
    manager = NPCManager(ws)
    manager.create_npc("Tod Brask", "a pit mechanic", "wary", locations=["The Pens"])
    manager.create_npc("Benno", "a handler", locations=["The Pens"])
    notes = NoteManager(ws)
    capsys.readouterr()
    newer = notes.set_attitude("Tod Brask", "Fond,  grudging.")
    notes.set_attitude("Tod Brask", "contemptuous", towards="Benno")
    now = notes.attitudes("tod brask")
    assert {k: f["fact"] for k, f in now.items()} == {"player": "Fond, grudging",
                                                      "npc:Benno": "contemptuous"}
    assert now["player"]["id"] == newer and now["player"]["holders"] == ["npc:Tod Brask"]
    assert fact_text(now["player"], "Lullaby") == "[HIDDEN FROM PLAYER] Tod Brask regards Lullaby: Fond, grudging"
    assert capsys.readouterr().out == ""                 # no on_learn, no waiting list
    for owner, adjectives, towards, why in (
            ("Nobody", "wary", "player", "No npc"), ("Tod Brask", "wary", "Tod Brask", "someone else"),
            ("Tod Brask", "he hates her guts.", "player", "adjectives"),
            ("Tod Brask", "", "player", "Give the attitude")):
        with pytest.raises(ValueError, match=why):
            notes.set_attitude(owner, adjectives, towards)
    assert "attitude towards the player: Fond, grudging" in manager.show("Tod Brask")
    (camp / "campaign-overview.json").write_text(json.dumps({
        "campaign_name": "C", "player_position": {"current_location": "The Pens"},
        "scene": {"location": "The Pens", "present": ["Tod Brask"]}}))
    brief = SessionManager(ws).get_full_context()
    person = brief[brief.index("Tod Brask (a pit mechanic"):]
    assert person.splitlines()[1] == "  towards Lullaby: Fond, grudging"
    assert "regards" not in person.split("\n\n")[0]     # not listed again as a fact


def test_nothing_on_a_card_or_in_a_fact_list_is_cut(world):
    """A fact cut short can drop its turn, and the GM can't tell."""
    from cards import Cards
    from note_manager import NoteManager, fact_line
    ws, camp = world
    long = "Tod fixed the pump " + "and then, slowly, " * 20 + "it was a lie."
    fid = NoteManager(ws).add_fact(long, holders=["player"], at="The Pens")
    notes = NoteManager(ws)
    assert long in fact_line(notes._entry(notes.json_ops.load_json("facts.json"), fid))
    assert long in "\n".join(Cards(notes.json_ops).location_card("The Pens"))


def _npc(role="", *factions, **status):
    identity = {"role": role} if role else {}
    if factions:
        identity["factions"] = [{"id": f.strip("*"), **({"secret": True} if "*" in f else {})}
                                for f in factions]
    return {"identity": identity, "status": status}


def test_the_list_goes_by_faction_and_then_by_surname():
    """Under each faction, by its name without "The"; those in none last. In each by the
    last word of the name, so that a title doesn't decide and a family stands together.
    Someone in several stands once, under the open one; a secret one is marked."""
    npcs = {"The Neighbour": _npc("listens at walls"),
            "Sergeant Ada Zell": _npc("night watch", "porters"),
            "Inspector Bo Örn": _npc("", "porters", state="dead"),
            "Wick": _npc("a runaway", "choir*"),
            "Teo Arlen": _npc("cook", "lull"),
            "Brother Hollis": _npc("lay brother", "choir*", "porters", "lull"),
            "Cecilia Arlen": _npc("cook", "lull", party_member=True)}
    factions = {"porters": {"name": "The Porters"}, "lull": {"name": "Lull Corporation"},
                "choir": {"name": "The Choir"}}
    assert list_lines(npcs, factions) == [
        "The Choir:",
        "  Wick (secret member: only its members know) - a runaway",
        "Lull Corporation:",
        "  Cecilia Arlen (in the party) - cook",
        "  Teo Arlen - cook",
        "The Porters:",
        "  Brother Hollis - lay brother; also in Lull Corporation, The Choir (secret: only its "
        "members know)",
        "  Inspector Bo Örn (dead)",
        "  Sergeant Ada Zell - night watch",
        "No faction:",
        "  The Neighbour - listens at walls"]


def test_the_list_without_factions_has_no_headings(world):
    ws, camp = world
    assert list_lines({"Rook Vane": _npc("a fence"), "Sister Agata": _npc()}, {}) == [
        "Sister Agata", "Rook Vane - a fence"]

    def listed(*words):
        done = subprocess.run([sys.executable, str(ROOT / "lib" / "tool.py"), "npc_manager", "list", *words],
                              capture_output=True, text=True, cwd=str(Path(ws).parent))
        assert done.returncode == 0, done.stderr
        return done.stdout
    assert listed() == "No NPCs yet.\n"
    (camp / "npcs.json").write_text(json.dumps({
        "Rook Vane": _npc("a fence"),
        "Sister Agata": {"identity": {}, "places": {"usual": ["The Pens"]}}}))
    (camp / "locations.json").write_text(json.dumps({"The Pens": {}, "Ashgate": {}}))
    assert listed() == "Sister Agata\nRook Vane - a fence\n"
    assert listed("--location", "the pens") == "Sister Agata\n"
    assert listed("--location", "Ashgate") == "No NPC is usually found there.\n"
