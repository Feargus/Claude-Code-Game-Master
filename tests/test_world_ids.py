"""Ids for what a fact can be about or held by (lib/world_ids.py).

One resolver for player, npc:, location:, street and public. Input is
forgiving, the stored id is the exact key, and anything unknown is refused
with close matches.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.items import give
from lib.json_ops import JsonOperations
from lib.note_manager import NoteManager
from lib.npc_manager import NPCManager
from lib.world_ids import WorldIds
from tests.campaign_helpers import still

CAMPAIGN = "tithonus"


@pytest.fixture
def ids(tithonus):
    return WorldIds(JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN)))


@pytest.mark.parametrize("raw, expected", [
    ("player", "player"),
    ("Noor Halvorsen", "player"),                       # the player character's name
    ("npc:Inspector Maren Solt", "npc:Inspector Maren Solt"),
    ("npc:inspector maren solt", "npc:Inspector Maren Solt"),                  # case
    ("npc:Oduya", "npc:Mother Oduya"),              # an alias
    ("npc:Captain Pell Mardi", "npc:Pell Mardi"),   # a title in front
    ("Pell Mardi", "npc:Pell Mardi"),              # bare name
    ("location:the-orrery", "location:The Orrery"),
    ("The Well", "location:The Well"),
    ("street", "street"),
    ("PUBLIC", "public"),
])
def test_resolves_to_the_exact_key(ids, raw, expected):
    assert ids.resolve(raw) == (expected, "")


def test_unknown_is_refused_with_close_matches(ids):
    cid, error = ids.resolve("npc:Pell Mardy")
    assert cid == "" and "did you mean: npc:Pell Mardi" in error
    cid, error = ids.resolve("The Orery")
    assert cid == "" and "location:The Orrery" in error
    cid, error = ids.resolve("npc:Céleste")             # part of a name
    assert cid == "" and "did you mean: npc:Dr. Céleste Varo?" in error
    cid, error = ids.resolve("Zzyzx")
    assert cid == "" and "did you mean" not in error


def test_unknown_and_later_kinds_say_so(ids):
    assert "No faction 'Meridian'" in ids.resolve("faction:Meridian")[1]
    assert "items" in ids.resolve("item:chip")[1]
    assert "unknown kind" in ids.resolve("god:Odin")[1]


def test_a_bare_name_that_fits_two_kinds_is_refused(ids, tithonus):
    locs = Path(tithonus) / "campaigns" / CAMPAIGN / "locations.json"
    data = json.loads(locs.read_text(encoding="utf-8"))
    data["Pell Mardi"] = {}
    locs.write_text(json.dumps(data))
    cid, error = ids.resolve("Pell Mardi")
    assert cid == "" and "npc:Pell Mardi" in error and "location:Pell Mardi" in error
    assert ids.resolve("npc:Pell Mardi") == ("npc:Pell Mardi", "")


def test_resolve_all_collapses_duplicates_and_collects_errors(ids):
    got, errors = ids.resolve_all(["Inspector Maren Solt", "npc:inspector maren solt", "player", "Zzyzx", "Noor Halvorsen"])
    assert got == ["npc:Inspector Maren Solt", "player"]
    assert len(errors) == 1


def test_all_ids_lists_everything(ids):
    every = ids.all_ids()
    assert every[0] == "player" and {"street", "public", "faction:tenured"} <= set(every)
    assert "npc:Inspector Maren Solt" in every and "location:The Orrery" in every


def test_a_clock_resolves_only_where_a_clock_is_asked_for(ids, tithonus):
    """clock:<key> goes through the same resolver, but a fact is never about or
    held by a clock, so the general lookups refuse it."""
    from lib.threat_clocks import ThreatClockManager
    still(Path(tithonus) / "campaigns" / CAMPAIGN)
    assert "no clocks yet" in ids.resolve_as("Tracker", ("clock",))[1]
    tcm = ThreatClockManager(tithonus)
    tcm.add_clock("Tracker", 3, advance_on="event", text="The tracker closes in")
    tcm.add_clock("Slow scrub", 4, advance_on="event")
    for raw in ("Tracker", "tracker", "clock:TRACKER", "the tracker closes in"):
        assert ids.resolve_as(raw, ("clock",)) == ("clock:Tracker", "")
    assert ids.resolve_as("Trakcer", ("clock",)) == ("", "No clock 'Trakcer'; did you mean: Tracker?")
    assert ids.resolve_as("scrub", ("clock",))[1] == "No clock 'scrub'; did you mean: Slow scrub?"
    assert ids.resolve_as("Doom", ("clock",))[1] == "No clock 'Doom'. Clocks: Tracker, Slow scrub."
    assert ids.resolve("clock:Tracker")[0] == ""
    assert ids.resolve("Tracker")[0] == ""
    assert ids.resolve_holder("clock:Tracker")[0] == ""
    assert "clock:Tracker" in ids.all_ids()


# ---------- every command takes the same names ----------

def test_here_is_the_place_the_character_is_at(ids, tithonus):
    assert ids.resolve("here") == ("location:The Helix Wards#Tank Hall", "")
    assert ids.resolve_as("Here", ("location",)) == ("location:The Helix Wards#Tank Hall", "")
    assert ids.resolve_as("here", ("npc",))[1] == "'here' is location:The Helix Wards#Tank Hall, not an NPC."
    assert "'here' is a word ids use" in ids.check_alias("here", "location:The Crown")
    overview = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    overview.save_json("campaign-overview.json", {})
    assert "nowhere yet" in ids.resolve("here")[1]


@pytest.mark.parametrize("words", [
    ("gm-npc.sh", "show"), ("gm-npc.sh", "set", "--drive", "to be left alone"), ("gm-npc.sh", "stats", "--wounds", "3"),
    ("gm-npc.sh", "kill", "--cause", "shot"), ("gm-scene.sh", "enter")])
def test_a_person_by_any_name_and_the_character_is_no_npc(tithonus, words):
    def run(name):
        return subprocess.run(["bash", str(Path(__file__).resolve().parent.parent / "tools" / words[0]), words[1], name, *words[2:]],
                              capture_output=True, text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus)))
    assert run("npc:Pell Mardi").returncode == 0
    for name in ("player", "Noor Halvorsen"):
        done = run(name)
        assert done.returncode == 1 and done.stderr.startswith(f"[ERROR] '{name}' is the player's character, not an NPC")


def test_who_is_usually_somewhere_by_any_name_of_the_place(tithonus):
    """A name that isn't on record is refused: "nobody" would be wrong."""
    npcs = NPCManager(tithonus)
    by_name = list(npcs.list_npcs("The Keel#Deck Five Shift Hall"))
    assert by_name == ["Dov Achterberg"]
    for name in ("Shift Hall", "Deck Five Shift Hall", "location:The Keel#Deck Five Shift Hall"):
        assert list(npcs.list_npcs(name)) == by_name
    assert set(by_name) < set(npcs.list_npcs("The Keel"))                      # a site: in its locations too
    with pytest.raises(ValueError, match="No location 'The Kell'; did you mean: .*location:The Keel"):
        npcs.list_npcs("The Kell")


def test_the_character_gives_and_gets_by_name(ids, tithonus):
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    assert give(ops, "Arc wrench", "Noor Halvorsen", "here").endswith("to The Helix Wards#Tank Hall (left there)")
    assert give(ops, "Arc wrench", "here", "Noor Halvorsen").endswith("to Noor Halvorsen's inventory")


def test_what_is_about_a_site_is_about_its_locations_too(tithonus):
    notes = NoteManager(tithonus)
    room, site = (notes.add_fact(text, check=False, holders=["player"], nowhere=True, about=[about]) for text, about in (
        ("The lockers were painted green.", "Shift Hall"), ("It hums at night.", "The Keel")))
    found = [f["id"] for f in notes.find(about=["The Keel"])]
    assert {room, site} <= set(found)
    assert room in [f["id"] for f in notes.find(about=["Shift Hall"])] and site not in [f["id"] for f in notes.find(about=["Shift Hall"])]
