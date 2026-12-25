"""The player's commands (gm-player.sh, gm-condition.sh). They take no name: a campaign has one
player character."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(world, tool, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / tool), *args], capture_output=True,
                          text=True, env=dict(os.environ, GM_WORLD_STATE_BASE=world))


def _sheet(world):
    path = Path(world) / "campaigns" / "tithonus" / "character.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _credits(world):
    return _sheet(world)["possessions"].get("credits", 0)


def test_credits_change_with_just_the_amount(tithonus):
    before = _credits(tithonus)
    assert _run(tithonus, "gm-player.sh", "credits", "+50").returncode == 0
    assert _run(tithonus, "gm-player.sh", "credits", "-5").returncode == 0
    assert _credits(tithonus) == before + 45


def test_conditions_take_just_the_condition(tithonus):
    assert _run(tithonus, "gm-condition.sh", "add", "grappled").returncode == 0
    assert "grappled" in _sheet(tithonus)["status"]["conditions"]
    assert "grappled" in _run(tithonus, "gm-condition.sh", "check").stdout
    assert _run(tithonus, "gm-condition.sh", "remove", "grappled").returncode == 0
    assert "grappled" not in _sheet(tithonus)["status"]["conditions"]


def test_spending_more_than_there_is_is_refused(tithonus):
    """A purchase that can't be paid changes nothing, so the GM doesn't narrate it; and loot is
    always a gain."""
    before = _credits(tithonus)
    result = _run(tithonus, "gm-player.sh", "credits", f"-{before + 1}")
    assert result.returncode == 1
    assert f"has {before} scrip, not the {before + 1}" in result.stdout + result.stderr
    assert _credits(tithonus) == before
    assert _run(tithonus, "gm-player.sh", "credits", f"-{before}").returncode == 0   # all of it
    assert _credits(tithonus) == 0
    result = _run(tithonus, "gm-player.sh", "loot", "--credits=-5", "--items", "a key")
    assert result.returncode == 1 and "Loot is a gain" in result.stdout + result.stderr
    assert _credits(tithonus) == 0 and "a key" not in json.dumps(_sheet(tithonus).get("items", {}))


def test_loot_and_items_take_a_short_name_and_a_note(tithonus):
    """"<name>: <note>" wherever something is new; a name that says more is refused, and
    then nothing of the loot is kept."""
    result = _run(tithonus, "gm-player.sh", "loot", "--credits", "3", "--items",
                  "Pump keycard: bent, opens the pump room", "9mm rounds")
    assert result.returncode == 0, result.stderr
    result = _run(tithonus, "gm-player.sh", "item", "add", "gear", "Arc wrench: heavy, can deliver a shock")
    assert result.returncode == 0 and result.stdout.startswith('[SUCCESS] Added "Arc wrench" to gear')
    sheet = _sheet(tithonus)
    assert {"name": "Pump keycard", "note": "bent, opens the pump room"} in sheet["items"]["inventory"]
    assert {"name": "9mm rounds"} in sheet["items"]["inventory"]
    assert {"name": "Arc wrench", "note": "heavy, can deliver a shock"} in sheet["items"]["gear"]
    refused = _run(tithonus, "gm-player.sh", "loot", "--items", "Lighter", "a chip (Kuroda-Brandt, encrypted)")
    assert refused.returncode == 1 and "name is short" in refused.stderr
    assert _sheet(tithonus) == sheet


def test_the_character_moves_house(tithonus):
    """What they own without carrying it: each option one thing, and given again the list is new."""
    before = _credits(tithonus)
    assert _run(tithonus, "gm-player.sh", "set", "--lodging", "a room above the Air Bank").returncode == 0
    _run(tithonus, "gm-player.sh", "set", "--stashes", "a locker on Deck Five: spare tools", "--stashes", "Yusra's back room")
    owned = _sheet(tithonus)["possessions"]
    assert owned["lodging"] == ["a room above the Air Bank"] and _credits(tithonus) == before
    assert owned["stashes"] == ["a locker on Deck Five: spare tools", "Yusra's back room"]
    assert "lodging: a room above the Air Bank" in _run(tithonus, "gm-player.sh", "show").stdout
    _run(tithonus, "gm-player.sh", "set", "--lodging", "")
    assert _sheet(tithonus)["possessions"]["lodging"] == []
