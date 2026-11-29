"""Items changing hands (gm-item.sh give): from the character, an NPC or a place to
another, moved whole so each exists once. A person gets it in the inventory unless
--into gear or --concealed (on them, hidden); a place keeps it in sight unless
--concealed. A place holds only what the story left or hid there, and its card
lists it."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.cards import Cards
from lib.items import ItemError, add_to_place, give, remove_from_place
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
    assert give(ops, "Explorer's Pack", "player", "here", note="by the door") == \
        f"[SUCCESS] \"Explorer's Pack\" from Tandy to {HERE} (left there, by the door)"
    give(ops, "Second Chance Coin", "player", HERE, concealed=True, note="under a loose brick")
    place = ops.load_json("locations.json")[HERE]
    assert place["items"] == [{"name": "Explorer's Pack", "note": "by the door"},
                              {"name": "Second Chance Coin", "concealed": True,
                               "note": "under a loose brick"}]
    card = "\n".join(Cards(ops).location_card(HERE, plots=False))
    assert "Left here: Explorer's Pack (by the door)" in card
    assert "Hidden here, found only by looking: Second Chance Coin (under a loose brick)" in card
    give(ops, "Second Chance Coin", "here", "player")         # found: into the inventory
    assert _player_items(ops)["inventory"] == [{"name": "Second Chance Coin",
                                                "note": "under a loose brick"}]
    assert _names(ops.load_json("locations.json")[HERE]["items"]) == ["Explorer's Pack"]


def test_a_place_without_a_hand_over(ops):
    assert add_to_place(ops, "Bone Garden", "a rusted key", concealed=True,
                        note="in the skull") == \
        '[SUCCESS] "a rusted key" is hidden at Bone Garden (in the skull)'
    assert remove_from_place(ops, "Bone Garden", "key") == \
        '[SUCCESS] Removed "a rusted key" from Bone Garden'
    with pytest.raises(ItemError, match="No item 'key' at Bone Garden. Left there: nothing"):
        remove_from_place(ops, "Bone Garden", "key")


@pytest.mark.parametrize("args, message", [
    (("Unicorn", "player", "Carl"), "No item 'Unicorn'. Carried: Maul"),
    (("Maul", "player", "player"), "someone or somewhere else"),
    (("Maul", "player", "Bone Garden", "gear"), "A place has no gear or inventory"),
    (("Maul", "player", "Carl", "inventory", True), "The inventory is hidden anyway"),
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
