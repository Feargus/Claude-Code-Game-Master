"""Items changing hands (gm-item.sh give): from the character, an NPC or a place to
another, moved whole so each exists once. A person gets it in the inventory unless
--into gear or --concealed (on them, hidden); a place keeps it in sight unless
--concealed. A place holds only what the story left or hid there, and its card
lists it. Its name is short and stays; its note says the rest, and goes where it
goes; where in a place it lies is the place's, and ends when it is taken."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.cards import Cards
from lib.items import ItemError, add_to_place, describe, give, remove_from_place, rename
from lib.json_ops import JsonOperations

CAMPAIGN = "dungeon-crawler-carl"
HERE = "Warehouse Street Level"                      # the fixture's current place
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def ops(dcc_world):
    return JsonOperations(str(Path(dcc_world) / "campaigns" / CAMPAIGN))


def _player_items(ops):
    return ops.load_json("character.json")["items"]


def _npc_items(ops, name):
    return ops.load_json("npcs.json")[name].get("items") or {}


def _names(entries):
    return [e["name"] for e in entries or []]


def test_a_person_gets_it_in_the_inventory_unless_told_otherwise(ops):
    assert give(ops, "Maul", "player", "Mordecai") == \
        '[SUCCESS] "Maul" from Tandy to Mordecai\'s inventory'
    assert "Maul" not in _names(_player_items(ops)["gear"])
    assert _npc_items(ops, "Mordecai")["inventory"] == [{"name": "Maul"}]
    give(ops, "Staff", "player", "npc:Mordecai", into="gear")
    give(ops, "Hunting Trap", "player", "Mordecai", concealed=True)
    gear = _npc_items(ops, "Mordecai")["gear"]
    assert gear == [{"name": "Staff"}, {"name": "Hunting Trap", "concealed": True}]


def test_from_one_npc_to_another_and_back_to_the_player(ops):
    give(ops, "Maul", "player", "Mordecai", into="gear")
    give(ops, "maul", "Mordecai", "Carl")                    # the name, in any case
    assert "items" not in ops.load_json("npcs.json")["Mordecai"] or \
        not _names(_npc_items(ops, "Mordecai").get("gear"))
    assert _names(_npc_items(ops, "Carl")["inventory"]) == ["Maul"]
    out = give(ops, "Maul", "Carl", "player", into="gear")
    assert out == '[SUCCESS] "Maul" from Carl to Tandy\'s gear'
    assert _names(_player_items(ops)["gear"]).count("Maul") == 1


def test_left_or_hidden_at_a_place_and_on_its_card(ops):
    assert give(ops, "Explorer's Pack", "player", "here", where="by the door") == \
        f"[SUCCESS] \"Explorer's Pack\" from Tandy to {HERE} (left there, by the door)"
    describe(ops, "Second Chance Coin", "turns one roll, then it is spent")
    give(ops, "Second Chance Coin", "player", HERE, concealed=True, where="under a loose brick")
    place = ops.load_json("locations.json")[HERE]
    coin = {"name": "Second Chance Coin", "note": "turns one roll, then it is spent"}
    assert place["items"] == [{"name": "Explorer's Pack", "where": "by the door"},
                              {**coin, "concealed": True, "where": "under a loose brick"}]
    card = "\n".join(Cards(ops).location_card(HERE, plots=False))
    assert "Left here: Explorer's Pack, by the door" in card
    assert ("Hidden here, found only by looking: Second Chance Coin "
            "(turns one roll, then it is spent), under a loose brick") in card
    give(ops, "Second Chance Coin", "here", "player")         # found: into the inventory, note and all
    assert _player_items(ops)["inventory"] == [coin]
    assert _names(ops.load_json("locations.json")[HERE]["items"]) == ["Explorer's Pack"]


def test_a_place_without_a_hand_over(ops):
    assert add_to_place(ops, "Bone Garden", "a rusted key: opens the crypt", concealed=True,
                        where="in the skull") == \
        '[SUCCESS] "a rusted key" is hidden at Bone Garden, in the skull'
    assert ops.load_json("locations.json")["Bone Garden"]["items"] == [
        {"name": "a rusted key", "note": "opens the crypt", "concealed": True, "where": "in the skull"}]
    assert remove_from_place(ops, "Bone Garden", "key") == \
        '[SUCCESS] Removed "a rusted key" from Bone Garden'
    with pytest.raises(ItemError, match="No item 'key' at Bone Garden. Left there: nothing"):
        remove_from_place(ops, "Bone Garden", "key")


@pytest.mark.parametrize("args, message", [
    (("Unicorn", "player", "Carl"), "No item 'Unicorn'. Carried: Maul"),
    (("Maul", "player", "player"), "someone or somewhere else"),
    (("Maul", "player", "Bone Garden", "gear"), "A place has no gear or inventory"),
    (("Maul", "player", "Carl", "inventory", True), "The inventory is hidden anyway"),
    (("Maul", "player", "Carl", None, False, "in his boot"), "--where is for a place"),
    (("Maul", "player", "Nobody At All"), "player, an NPC or a place"),
])
def test_refusals_change_nothing(ops, args, message):
    before = (ops.load_json("character.json"), ops.load_json("npcs.json"))
    with pytest.raises(ItemError, match=message):
        give(ops, *args)
    assert (ops.load_json("character.json"), ops.load_json("npcs.json")) == before


def test_the_commands(dcc_world, ops):
    env = dict(os.environ, GM_WORLD_STATE_BASE=dcc_world)

    def run(tool, *words):
        return subprocess.run(["bash", str(ROOT / "tools" / tool), *words],
                              capture_output=True, text=True, env=env)
    r = run("gm-item.sh", "give", "Maul", "player", "Mordecai", "--concealed")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == '[SUCCESS] "Maul" from Tandy to Mordecai\'s gear (concealed)'
    r = run("gm-item.sh", "give", "Maul", "player", "Carl")
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] No item 'Maul'")
    r = run("gm-location.sh", "item", "add", "Bone Garden", "a rusted key", "--concealed")
    assert r.returncode == 0 and "is hidden at Bone Garden" in r.stdout
    assert json.loads(json.dumps(ops.load_json("locations.json")["Bone Garden"]["items"])) == \
        [{"name": "a rusted key", "concealed": True}]


def test_a_new_name_leaves_the_rest_of_the_item_as_it_is(ops):
    """Renamed, not removed and added again, so it stays the one item where it was, hidden
    as it was, with its note."""
    give(ops, "Hunting Trap", "player", "Mordecai", concealed=True)
    assert rename(ops, "hunting trap", "Bear trap") == \
        '[SUCCESS] "Hunting Trap" is now "Bear trap" (Mordecai\'s gear)'
    assert _npc_items(ops, "Mordecai")["gear"] == [{"name": "Bear trap", "concealed": True}]
    add_to_place(ops, "Bone Garden", "a rusted key: opens the crypt", concealed=True, where="under a skull")
    assert rename(ops, "a rusted key", "the crypt key").endswith("(at Bone Garden)")
    assert ops.load_json("locations.json")["Bone Garden"]["items"] == \
        [{"name": "the crypt key", "note": "opens the crypt", "concealed": True, "where": "under a skull"}]


@pytest.mark.parametrize("name", [
    "Arc wrench (heavy, can stun)", "Override key, new and active",
    "strip of sealant tape holding amber gel", "Riot shells [Saito-Vance issue]"])
def test_a_name_that_says_more_than_what_it_is_is_refused(ops, name):
    """What it does, its state, where it came from: the note's. Nothing is changed."""
    stores = ("character.json", "npcs.json", "locations.json")
    before = [ops.load_json(f) for f in stores]
    for change in (lambda: rename(ops, "Maul", name), lambda: add_to_place(ops, HERE, name)):
        with pytest.raises(ItemError, match="name is short.*are its note"):
            change()
    assert [ops.load_json(f) for f in stores] == before


def test_an_item_with_a_long_old_name_still_changes_hands(ops):
    """Only a new name is checked: what is on record moves as it is."""
    char = ops.load_json("character.json")
    char["items"]["gear"].append({"name": "Provenance rig: a battered slate (+2 Netrunning)"})
    ops.save_json("character.json", char)
    give(ops, "Provenance rig", "player", "Mordecai")
    assert _names(_npc_items(ops, "Mordecai")["inventory"]) == ["Provenance rig: a battered slate (+2 Netrunning)"]


def test_a_rename_is_refused_when_unclear_and_changes_nothing(ops):
    give(ops, "Maul", "player", "Mordecai")
    add_to_place(ops, "Bone Garden", "Maul")
    stores = ("character.json", "npcs.json", "locations.json")
    before = [ops.load_json(f) for f in stores]
    for args, message in ((("Maul", "Old Maul"), "More than one has an item called 'Maul': "
                           "Mordecai's inventory, at Bone Garden. Say whose: --with"),
                          (("Lantern", "Lamp"), "No item 'Lantern':"),
                          (("Maul", "Old Maul", "Carl"), "No item 'Maul' with Carl"),
                          (("Maul", "  "), "An item needs a name"),
                          (("Maul", "Maul", "Mordecai"), "called 'Maul' already")):
        with pytest.raises(ItemError, match=message):
            rename(ops, *args)
    assert [ops.load_json(f) for f in stores] == before
    assert rename(ops, "Maul", "Old Maul", "Bone Garden").endswith("(at Bone Garden)")
    assert _names(_npc_items(ops, "Mordecai")["inventory"]) == ["Maul"]


def test_the_rename_command(dcc_world, ops):
    r = subprocess.run(["bash", str(ROOT / "tools" / "gm-item.sh"), "rename", "Maul",
                        "Old Maul", "--with", "player"], capture_output=True, text=True,
                       env=dict(os.environ, GM_WORLD_STATE_BASE=dcc_world))
    assert r.returncode == 0, r.stderr
    assert r.stdout == '[SUCCESS] "Maul" is now "Old Maul" (Tandy\'s gear)\n'


def test_an_items_note_is_changed_where_it_is(ops):
    """Its state, or where in a place it lies, changed in place; "" takes it off."""
    add_to_place(ops, "Bone Garden", "a rusted key: opens the crypt", concealed=True, where="under a skull")
    assert describe(ops, "a rusted key", "broken off in the lock") == (
        '[SUCCESS] "a rusted key" (at Bone Garden): broken off in the lock (was: opens the crypt)')
    assert describe(ops, "a rusted key", where="in the moss by the gate") == (
        '[SUCCESS] "a rusted key" (at Bone Garden): in the moss by the gate (was: under a skull)')
    assert ops.load_json("locations.json")["Bone Garden"]["items"] == [
        {"name": "a rusted key", "note": "broken off in the lock", "concealed": True,
         "where": "in the moss by the gate"}]
    give(ops, "Maul", "player", "Mordecai")
    assert describe(ops, "Maul", "cracked down the haft").endswith("(was: no note)")
    assert describe(ops, "Maul", "").endswith(": no note (was: cracked down the haft)")
    assert _npc_items(ops, "Mordecai")["inventory"] == [{"name": "Maul"}]
    with pytest.raises(ItemError, match="nothing was changed"):
        describe(ops, "Maul", "")
    with pytest.raises(ItemError, match="--where is for a place"):
        describe(ops, "Maul", where="in his boot")
    with pytest.raises(ItemError, match="A new note, or --where"):
        describe(ops, "Maul")
