"""Items changing hands (gm-item.sh give): from the character, an NPC or a place to
another, moved whole so each exists once, armor that is worn too. A person gets it in the inventory unless
--into gear or --concealed (on them, hidden); a place keeps it in sight unless
--concealed. A place holds only what the story left or hid there, and its card
lists it. Its name is short and stays; its note says the rest, and goes where it
goes; where in a place it lies is the place's, and ends when it is taken."""

import json
import os
import subprocess
from pathlib import Path

import pytest

import body
import sheet
from cards import Cards
from items import ItemError, add_to_place, card_lines, describe, give, remove_from_place, rename
from json_ops import JsonOperations

CAMPAIGN = "tithonus"
HERE = "The Helix Wards#Tank Hall"                      # where the test campaign is
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def ops(tithonus):
    """The character carries these things, none with a note yet."""
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN))
    sheet = ops.load_json("character.json")
    sheet["items"] = {"gear": [{"name": n} for n in ("Pry bar", "Hull lamp", "Snap hook", "Tool roll",
                                                     "Worn coin")], "inventory": []}
    ops.save_json("character.json", sheet)
    return ops


def _player_items(ops):
    return ops.load_json("character.json")["items"]


def _npc_items(ops, name):
    return ops.load_json("npcs.json")[name].get("items") or {}


def _names(entries):
    return [e["name"] for e in entries or []]


def test_a_person_gets_it_in_the_inventory_unless_told_otherwise(ops):
    assert give(ops, "Pry bar", "player", "Pell Mardi") == \
        '[SUCCESS] "Pry bar" from Noor Halvorsen to Pell Mardi\'s inventory'
    assert "Pry bar" not in _names(_player_items(ops)["gear"])
    assert _npc_items(ops, "Pell Mardi")["inventory"] == [{"name": "Pry bar"}]
    give(ops, "Hull lamp", "player", "npc:Pell Mardi", into="gear")
    give(ops, "Snap hook", "player", "Pell Mardi", concealed=True)
    gear = _npc_items(ops, "Pell Mardi")["gear"]
    assert gear == [{"name": "Hull lamp"}, {"name": "Snap hook", "concealed": True}]


def test_where_on_them_somebody_has_it(ops):
    """Until it goes to somebody else."""
    assert give(ops, "Pry bar", "player", "Pell Mardi", concealed=True, where="in his boot") == \
        '[SUCCESS] "Pry bar" from Noor Halvorsen to Pell Mardi\'s gear (concealed, in his boot)'
    assert any("Pry bar (concealed, in his boot)" in line for line in sheet.describe(ops.load_json("npcs.json")["Pell Mardi"]))
    describe(ops, "Pry bar", where="up his sleeve")
    assert _npc_items(ops, "Pell Mardi")["gear"] == [{"name": "Pry bar", "concealed": True, "where": "up his sleeve"}]
    give(ops, "Pry bar", "Pell Mardi", "player")
    assert _player_items(ops)["inventory"][-1] == {"name": "Pry bar"}


@pytest.fixture
def coat(ops):
    """The character wears a coat that has taken a hit, under a vest."""
    noor = ops.load_json("character.json")
    noor["body"]["armor"] = []
    body.add_armor(noor, "Lined coat", ["chest:2", "left_arm:1"], 1)
    noor["body"]["armor"][0]["zones"]["chest"]["damage"] = 1
    body.add_armor(noor, "Vest", ["chest:1"])
    ops.save_json("character.json", noor)
    return {"dr": 1, "zones": {"chest": {"boxes": 2, "damage": 1}, "left_arm": {"boxes": 1, "damage": 0}}}


def _worn(ops):
    return ops.load_json("character.json")["body"]["armor"]


def test_armor_changes_hands_with_its_boxes_and_is_worn_again(ops, coat):
    assert give(ops, "coat", "player", "Pell Mardi") == '[SUCCESS] "Lined coat" from Noor Halvorsen to Pell Mardi\'s inventory'
    assert _names(_worn(ops)) == ["Vest"]
    assert _npc_items(ops, "Pell Mardi")["inventory"] == [{"name": "Lined coat", "armor": coat}]
    assert any("Lined coat (armor: chest 1/2, left_arm 1/1, DR 1)" in line for line in sheet.describe(ops.load_json("npcs.json")["Pell Mardi"]))
    assert give(ops, "Lined coat", "Pell Mardi", "player") == '[SUCCESS] "Lined coat" from Pell Mardi to Noor Halvorsen, who wears it'
    assert _worn(ops)[0] == {"name": "Lined coat", **coat} and _names(_worn(ops)) == ["Lined coat", "Vest"]
    assert "Lined coat" not in str(ops.load_json("npcs.json")["Pell Mardi"].get("items"))


def test_armor_can_lie_somewhere_and_be_only_carried(ops, coat):
    give(ops, "Lined coat", "player", "here", where="over a pipe")
    assert card_lines(ops.load_json("locations.json")[HERE], "") == [
        "Left here: Lined coat (armor: chest 1/2, left_arm 1/1, DR 1), over a pipe"]
    give(ops, "Lined coat", "here", "player", into="gear")
    assert _names(_worn(ops)) == ["Vest"] and _player_items(ops)["gear"][-1] == {"name": "Lined coat", "armor": coat}
    noor = ops.load_json("character.json")
    assert body.repair(noor, "Lined coat") and noor["items"]["gear"][-1]["armor"]["zones"]["chest"]["damage"] == 0
    assert body.wear(noor, "Lined coat") == ["Lined coat worn on the chest, left_arm"]
    assert _names(noor["body"]["armor"]) == ["Lined coat", "Vest"] and "Lined coat" not in _names(noor["items"]["gear"])
    assert body.remove(noor, "Lined coat") == ["Lined coat taken off, and in the inventory"]
    assert noor["items"]["inventory"][-1]["name"] == "Lined coat"
    with pytest.raises(body.BodyError, match="New armor takes its zones"):
        body.wear(noor, "Cuirass")


def test_what_isnt_there_is_refused_and_the_armor_is_named(ops, coat):
    with pytest.raises(ItemError, match="Worn: Vest, Lined coat"):
        give(ops, "Parasol", "player", "Pell Mardi")
    assert _names(_worn(ops)) == ["Vest", "Lined coat"]


def test_from_one_npc_to_another_and_back_to_the_player(ops):
    give(ops, "Pry bar", "player", "Pell Mardi", into="gear")
    give(ops, "pry bar", "Pell Mardi", "Inspector Maren Solt")                    # the name, in any case
    assert "items" not in ops.load_json("npcs.json")["Pell Mardi"] or \
        not _names(_npc_items(ops, "Pell Mardi").get("gear"))
    assert _names(_npc_items(ops, "Inspector Maren Solt")["inventory"])[-1] == "Pry bar"
    out = give(ops, "Pry bar", "Inspector Maren Solt", "player", into="gear")
    assert out == '[SUCCESS] "Pry bar" from Inspector Maren Solt to Noor Halvorsen\'s gear'
    assert _names(_player_items(ops)["gear"]).count("Pry bar") == 1


def test_left_or_hidden_at_a_place_and_on_its_card(ops):
    assert give(ops, "Tool roll", "player", "here", where="by the door") == \
        f"[SUCCESS] \"Tool roll\" from Noor Halvorsen to {HERE} (left there, by the door)"
    describe(ops, "Worn coin", "brought up from the well, a head on both sides")
    give(ops, "Worn coin", "player", HERE, concealed=True, where="under a loose tile")
    place = ops.load_json("locations.json")[HERE]
    coin = {"name": "Worn coin", "note": "brought up from the well, a head on both sides"}
    assert place["items"] == [{"name": "Tool roll", "where": "by the door"},
                              {**coin, "concealed": True, "where": "under a loose tile"}]
    card = "\n".join(Cards(ops).location_card(HERE, plots=False))
    assert "Left here: Tool roll, by the door" in card
    assert ("Hidden here, found only by looking: Worn coin "
            "(brought up from the well, a head on both sides), under a loose tile") in card
    give(ops, "Worn coin", "here", "player")         # found: into the inventory, note and all
    assert _player_items(ops)["inventory"] == [coin]
    assert _names(ops.load_json("locations.json")[HERE]["items"]) == ["Tool roll"]


def test_a_place_without_a_hand_over(ops):
    assert add_to_place(ops, "The Orrery", "a rusted key: opens the gallery", concealed=True,
                        where="behind the brass sun") == \
        '[SUCCESS] "a rusted key" is hidden at The Orrery, behind the brass sun'
    assert ops.load_json("locations.json")["The Orrery"]["items"] == [
        {"name": "a rusted key", "note": "opens the gallery", "concealed": True, "where": "behind the brass sun"}]
    assert remove_from_place(ops, "The Orrery", "key") == \
        '[SUCCESS] Removed "a rusted key" from The Orrery'
    with pytest.raises(ItemError, match="No item 'key' at The Orrery. Left there: nothing"):
        remove_from_place(ops, "The Orrery", "key")


@pytest.mark.parametrize("args, message", [
    (("Unicorn", "player", "Inspector Maren Solt"), "No item 'Unicorn'. Carried: Pry bar"),
    (("Pry bar", "player", "player"), "someone or somewhere else"),
    (("Pry bar", "player", "The Orrery", "gear"), "A place has no gear or inventory"),
    (("Pry bar", "player", "Inspector Maren Solt", "inventory", True), "The inventory is hidden anyway"),
    (("Pry bar", "player", "Nobody At All"), "player, an NPC or a place"),
])
def test_refusals_change_nothing(ops, args, message):
    before = (ops.load_json("character.json"), ops.load_json("npcs.json"))
    with pytest.raises(ItemError, match=message):
        give(ops, *args)
    assert (ops.load_json("character.json"), ops.load_json("npcs.json")) == before


def test_the_commands(tithonus, ops):
    env = dict(os.environ, GM_WORLD_STATE_BASE=tithonus)

    def run(tool, *words):
        return subprocess.run(["bash", str(ROOT / "tools" / tool), *words],
                              capture_output=True, text=True, env=env)
    r = run("gm-item.sh", "give", "Pry bar", "player", "Pell Mardi", "--concealed")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == '[SUCCESS] "Pry bar" from Noor Halvorsen to Pell Mardi\'s gear (concealed)'
    r = run("gm-item.sh", "give", "Pry bar", "player", "Inspector Maren Solt")
    assert r.returncode == 1 and r.stderr.startswith("[ERROR] No item 'Pry bar'")
    r = run("gm-location.sh", "item", "The Orrery", "add", "a rusted key", "--concealed")
    assert r.returncode == 0 and "is hidden at The Orrery" in r.stdout
    assert json.loads(json.dumps(ops.load_json("locations.json")["The Orrery"]["items"])) == \
        [{"name": "a rusted key", "concealed": True}]


def test_a_new_name_leaves_the_rest_of_the_item_as_it_is(ops):
    """Renamed, not removed and added again, so it stays the one item where it was, hidden
    as it was, with its note."""
    give(ops, "Snap hook", "player", "Pell Mardi", concealed=True)
    assert rename(ops, "snap hook", "Clamp hook") == \
        '[SUCCESS] "Snap hook" is now "Clamp hook" (Pell Mardi\'s gear)'
    assert _npc_items(ops, "Pell Mardi")["gear"] == [{"name": "Clamp hook", "concealed": True}]
    add_to_place(ops, "The Orrery", "a rusted key: opens the gallery", concealed=True, where="under a bench")
    assert rename(ops, "a rusted key", "the gallery key").endswith("(at The Orrery)")
    assert ops.load_json("locations.json")["The Orrery"]["items"] == \
        [{"name": "the gallery key", "note": "opens the gallery", "concealed": True, "where": "under a bench"}]


@pytest.mark.parametrize("name", [
    "Arc wrench (heavy, can stun)", "Override key, new and active",
    "strip of sealant tape holding amber gel", "Riot shells [Saito-Vance issue]"])
def test_a_name_that_says_more_than_what_it_is_is_refused(ops, name):
    """What it does, its state, where it came from: the note's. Nothing is changed."""
    stores = ("character.json", "npcs.json", "locations.json")
    before = [ops.load_json(f) for f in stores]
    for change in (lambda: rename(ops, "Pry bar", name), lambda: add_to_place(ops, HERE, name)):
        with pytest.raises(ItemError, match="name is short.*are its note"):
            change()
    assert [ops.load_json(f) for f in stores] == before


def test_an_item_with_a_long_old_name_still_changes_hands(ops):
    """Only a new name is checked: what is on record moves as it is."""
    char = ops.load_json("character.json")
    char["items"]["gear"].append({"name": "Provenance rig: a battered slate (+2 Netrunning)"})
    ops.save_json("character.json", char)
    give(ops, "Provenance rig", "player", "Pell Mardi")
    assert _names(_npc_items(ops, "Pell Mardi")["inventory"]) == ["Provenance rig: a battered slate (+2 Netrunning)"]


def test_a_rename_is_refused_when_unclear_and_changes_nothing(ops):
    give(ops, "Pry bar", "player", "Pell Mardi")
    add_to_place(ops, "The Orrery", "Pry bar")
    stores = ("character.json", "npcs.json", "locations.json")
    before = [ops.load_json(f) for f in stores]
    for args, message in ((("Pry bar", "Old pry bar"), "More than one has an item called 'Pry bar': "
                           "Pell Mardi's inventory, at The Orrery. Say whose: --of"),
                          (("Lantern", "Lamp"), "No item 'Lantern':"),
                          (("Pry bar", "Old pry bar", "Inspector Maren Solt"), "No item 'Pry bar' with Inspector Maren Solt"),
                          (("Pry bar", "  "), "An item's name is short"),
                          (("Pry bar", "Pry bar", "Pell Mardi"), "called 'Pry bar' already")):
        with pytest.raises(ItemError, match=message):
            rename(ops, *args)
    assert [ops.load_json(f) for f in stores] == before
    assert rename(ops, "Pry bar", "Old pry bar", "The Orrery").endswith("(at The Orrery)")
    assert _names(_npc_items(ops, "Pell Mardi")["inventory"]) == ["Pry bar"]


def test_a_weapons_numbers_go_with_it(tithonus, ops):
    """Wherever it goes; whether it is hidden, and where exactly, is decided anew."""
    from player_manager import PlayerManager
    player = PlayerManager(tithonus)
    player.item("add", "gear", "Slug pistol: four rounds left", True, damage=5)
    player.item("move", "inventory", "Slug pistol")
    pistol = {"name": "Slug pistol", "note": "four rounds left", "damage": 5}
    assert _with(ops, "player", "inventory", "Slug pistol") == {**pistol, "concealed": True}
    give(ops, "Slug pistol", "player", "Inspector Maren Solt", into="gear")
    assert _with(ops, "npc", "gear", "Slug pistol") == pistol
    said = describe(ops, "Slug pistol", bonus=-1, damage=0)
    assert said.endswith("bonus -1 (was: no bonus); damage +0 (was: damage +5)")
    give(ops, "Slug pistol", "Inspector Maren Solt", "The Orrery", where="under a seat")
    [left] = [i for i in ops.load_json("locations.json")["The Orrery"]["items"] if i["name"] == "Slug pistol"]
    assert left == {**pistol, "bonus": -1, "damage": 0, "where": "under a seat"}
    describe(ops, "Slug pistol", bonus=0)
    assert "bonus" not in ops.load_json("locations.json")["The Orrery"]["items"][-1]
    assert "Left here: Slug pistol (damage +0, four rounds left), under a seat" in \
        "\n".join(card_lines(ops.load_json("locations.json")["The Orrery"]))
    with pytest.raises(ItemError, match="already"):
        describe(ops, "Slug pistol", damage=0)


def _with(ops, kind, place, name):
    sheet = ops.load_json("character.json") if kind == "player" else ops.load_json("npcs.json")["Inspector Maren Solt"]
    return next(i for i in sheet["items"][place] if isinstance(i, dict) and i["name"] == name)


def test_the_rename_command(tithonus, ops):
    r = subprocess.run(["bash", str(ROOT / "tools" / "gm-item.sh"), "rename", "Pry bar",
                        "Old pry bar", "--of", "player"], capture_output=True, text=True,
                       env=dict(os.environ, GM_WORLD_STATE_BASE=tithonus))
    assert r.returncode == 0, r.stderr
    assert r.stdout == '[SUCCESS] "Pry bar" is now "Old pry bar" (Noor Halvorsen\'s gear)\n'


def test_an_items_note_is_changed_where_it_is(ops):
    """Its state, or where in a place it lies, changed in place; "" takes it off."""
    add_to_place(ops, "The Orrery", "a rusted key: opens the gallery", concealed=True, where="under a bench")
    assert describe(ops, "a rusted key", "broken off in the lock") == (
        '[SUCCESS] "a rusted key" (at The Orrery): broken off in the lock (was: opens the gallery)')
    assert describe(ops, "a rusted key", where="in the gravel by the door") == (
        '[SUCCESS] "a rusted key" (at The Orrery): in the gravel by the door (was: under a bench)')
    assert ops.load_json("locations.json")["The Orrery"]["items"] == [
        {"name": "a rusted key", "note": "broken off in the lock", "concealed": True,
         "where": "in the gravel by the door"}]
    give(ops, "Pry bar", "player", "Pell Mardi")
    assert describe(ops, "Pry bar", "bent at the tip").endswith("(was: no note)")
    assert describe(ops, "Pry bar", "").endswith(": no note (was: bent at the tip)")
    assert _npc_items(ops, "Pell Mardi")["inventory"] == [{"name": "Pry bar"}]
    with pytest.raises(ItemError, match="nothing was changed"):
        describe(ops, "Pry bar", "")
    with pytest.raises(ItemError, match="A new note, --where"):
        describe(ops, "Pry bar")
