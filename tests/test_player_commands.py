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
    path = Path(world) / "campaigns" / "dungeon-crawler-carl" / "character.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _credits(world):
    return _sheet(world)["possessions"].get("credits", 0)


def test_credits_change_with_just_the_amount(dcc_world):
    before = _credits(dcc_world)
    assert _run(dcc_world, "gm-player.sh", "credits", "+50").returncode == 0
    assert _run(dcc_world, "gm-player.sh", "credits", "-5").returncode == 0
    assert _credits(dcc_world) == before + 45


def test_conditions_take_just_the_condition(dcc_world):
    assert _run(dcc_world, "gm-condition.sh", "add", "grappled").returncode == 0
    assert "grappled" in _sheet(dcc_world)["status"]["conditions"]
    assert "grappled" in _run(dcc_world, "gm-condition.sh", "check").stdout
    assert _run(dcc_world, "gm-condition.sh", "remove", "grappled").returncode == 0
    assert "grappled" not in _sheet(dcc_world)["status"]["conditions"]


def test_spending_more_than_there_is_is_refused(dcc_world):
    """A purchase that can't be paid changes nothing, so the GM doesn't narrate it; and loot is
    always a gain."""
    before = _credits(dcc_world)
    result = _run(dcc_world, "gm-player.sh", "credits", f"-{before + 1}")
    assert result.returncode == 1
    assert f"has {before} credits, not the {before + 1}" in result.stdout + result.stderr
    assert _credits(dcc_world) == before
    assert _run(dcc_world, "gm-player.sh", "credits", f"-{before}").returncode == 0   # all of it
    assert _credits(dcc_world) == 0
    result = _run(dcc_world, "gm-player.sh", "loot", "--credits=-5", "--items", "a key")
    assert result.returncode == 1 and "Loot is a gain" in result.stdout + result.stderr
    assert _credits(dcc_world) == 0 and "a key" not in json.dumps(_sheet(dcc_world).get("items", {}))


def test_loot_and_items_take_a_short_name_and_a_note(dcc_world):
    """"<name>: <note>" wherever something is new; a name that says more is refused, and
    then nothing of the loot is kept."""
    result = _run(dcc_world, "gm-player.sh", "loot", "--credits", "3", "--items",
                  "Pump keycard: bent, opens the pump room", "9mm rounds")
    assert result.returncode == 0, result.stderr
    result = _run(dcc_world, "gm-player.sh", "item", "add", "gear", "Arc wrench: heavy, can deliver a shock")
    assert result.returncode == 0 and result.stdout.startswith('[SUCCESS] Added "Arc wrench" to gear')
    sheet = _sheet(dcc_world)
    assert {"name": "Pump keycard", "note": "bent, opens the pump room"} in sheet["items"]["inventory"]
    assert {"name": "9mm rounds"} in sheet["items"]["inventory"]
    assert {"name": "Arc wrench", "note": "heavy, can deliver a shock"} in sheet["items"]["gear"]
    refused = _run(dcc_world, "gm-player.sh", "loot", "--items", "Lighter", "a chip (Kuroda-Brandt, encrypted)")
    assert refused.returncode == 1 and "name is short" in refused.stderr
    assert _sheet(dcc_world) == sheet
