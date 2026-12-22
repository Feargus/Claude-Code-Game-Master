"""Aliases: shorter names for NPCs and places ("Ishbel" for "Ishbel Rue", "the Yard"
for "Old Iron's Yard"), so the name check finds them in a fact's text. The GM gives
them; the script refuses one that would point at two things."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from lib.json_ops import JsonOperations
from lib.location_manager import LocationManager
from lib.npc_manager import NPCManager
from lib.world_ids import WorldIds, change_aliases
from tests.sheets import npc, player

ROOT = Path(__file__).resolve().parent.parent
NEAR = ("Lanternside", "an alley")            # the way to each place made here


@pytest.fixture
def world(tmp_path):
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    files = {
        "campaign-overview.json": {"campaign_name": "C",
                                   "player_position": {"current_location": "Old Iron's Yard"}},
        "npcs.json": {"Old Iron": npc("Old Iron", places=["Old Iron's Yard"]),
                      "Brother Erasure": npc("Brother Erasure", places=[])},
        "locations.json": {"Old Iron's Yard": {}, "Lanternside": {}},
        "character.json": player("Fearghas"),
    }
    for name, payload in files.items():
        (camp / name).write_text(json.dumps(payload))
    return str(ws), camp


def _ids(camp):
    return WorldIds(JsonOperations(str(camp)))


def test_create_with_aliases_and_find_them_in_text(world):
    ws, camp = world
    assert NPCManager(ws).create_npc("Ishbel Rue", "a Scrubbed woman", "neutral",
                                     locations=["Old Iron's Yard"], aliases=["Ishbel"])
    npcs = json.loads((camp / "npcs.json").read_text())
    assert npcs["Ishbel Rue"]["identity"]["aliases"] == ["Ishbel"]
    ids = _ids(camp)
    assert ids.mentioned("Erasure took forty years from Ishbel.") == ["npc:Ishbel Rue"]
    assert ids.resolve("Ishbel") == ("npc:Ishbel Rue", "")


def test_a_clashing_alias_refuses_the_npc(world, capsys):
    ws, camp = world
    manager = NPCManager(ws)
    for alias, why in [("Old Iron", "already names npc:Old Iron"),
                       ("Fearghas", "already names player"),
                       ("Lanternside", "already names location:Lanternside"),
                       ("street", "a word ids use")]:
        assert not manager.create_npc("Ishbel Rue", "x", "neutral", nowhere=True, aliases=[alias])
        assert why in capsys.readouterr().err
    assert "Ishbel Rue" not in json.loads((camp / "npcs.json").read_text())


def test_a_common_word_is_no_alias(world, capsys):
    """'the flat' would make 'Dessa's flat' read as the same place (the What Remains
    opening); a short proper name, or a number, is fine. Added later, a common word
    is refused; given when a record is made, it is left out with a note, so the
    record (a whole opening) isn't thrown away for it."""
    ws, camp = world
    ops = JsonOperations(str(camp))
    for alias in ["the flat", "next door", "a ledge"]:
        with pytest.raises(ValueError, match=f"'{alias}' is a common word, not a name"):
            change_aliases(ops, "location", "Lanternside", add=[alias])
    assert change_aliases(ops, "location", "Lanternside", add=["the Lantern", "4419"]) == (
        "Lanternside", ["the Lantern", "4419"])
    assert LocationManager(ws).add_location("Flat 4417", "Level 44", "One room.",
                                            aliases=["Ish's flat", "the flat"], exits=[NEAR])
    assert "'the flat' is not kept as an alias: it is a common word" in capsys.readouterr().out
    assert json.loads((camp / "locations.json").read_text())["Flat 4417"]["aliases"] == ["Ish's flat"]
    assert LocationManager(ws).add_location("Dessa's flat", "next door", "A bigger flat.", exits=[NEAR])


def test_creating_prints_one_line_with_the_aliases(world, capsys):
    """Creating says what was made, in one line, "(sketch)" while no look or
    personality is given; nothing given is read back, and hints wait until the
    record is first used."""
    ws, _ = world
    manager = NPCManager(ws)
    manager.create_npc("Sister Lacuna", "a scrub-priest", nowhere=True, aliases=["Lacuna"])
    out = capsys.readouterr().out.strip().splitlines()
    assert out == ["[SUCCESS] Created NPC Sister Lacuna (sketch)"]
    manager.create_npc("Tally", "a sentry", nowhere=True, fields={"physique": "small"})
    assert "(sketch)" not in capsys.readouterr().out


def test_add_and_remove_aliases_later(world):
    ws, camp = world
    ops = JsonOperations(str(camp))
    assert change_aliases(ops, "npc", "brother erasure", add=["Erasure"]) == (
        "Brother Erasure", ["Erasure"])
    assert _ids(camp).mentioned("Erasure rang his bell.") == ["npc:Brother Erasure"]
    with pytest.raises(ValueError, match="already names npc:Brother Erasure"):
        change_aliases(ops, "npc", "Old Iron", add=["Erasure"])
    with pytest.raises(ValueError, match="has no alias 'Iron'"):
        change_aliases(ops, "npc", "Old Iron", remove=["Iron"])
    assert change_aliases(ops, "npc", "Brother Erasure", remove=["erasure"]) == (
        "Brother Erasure", [])
    assert "aliases" not in json.loads((camp / "npcs.json").read_text())["Brother Erasure"]["identity"]


def test_places_get_aliases_too(world, capsys):
    ws, camp = world
    ops = JsonOperations(str(camp))
    change_aliases(ops, "location", "Old Iron's Yard", add=["the Yard"])
    assert _ids(camp).mentioned("Priests came to the Yard at dawn.") == ["location:Old Iron's Yard"]
    assert LocationManager(ws).add_location("The Mercy Line stairwells", "down from Lanternside", "Wet stairs.",
                                            aliases=["the Mercy Line"], exits=[NEAR])
    assert "also called the Mercy Line" in capsys.readouterr().out
    assert not LocationManager(ws).add_location("Yard Two", "nearby", "A yard.", aliases=["the Yard"])
    assert "already names location:Old Iron's Yard" in capsys.readouterr().err


def test_cli_alias_commands(world):
    ws, camp = world

    def run(script, *args):
        return subprocess.run([sys.executable, str(ROOT / "lib" / script), *args],
                              capture_output=True, text=True, cwd=str(Path(ws).parent))

    r = run("npc_manager.py", "alias", "Brother Erasure", "Erasure")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Brother Erasure: also called Erasure" in r.stdout
    r = run("location_manager.py", "alias", "Old Iron's Yard", "the Yard")
    assert "Old Iron's Yard: also called the Yard" in r.stdout
    r = run("npc_manager.py", "alias", "Old Iron", "the Yard")
    assert r.returncode == 1 and "already names location:Old Iron's Yard" in r.stderr


def test_an_alias_the_name_check_already_finds_is_left_out(world, capsys):
    """An alias the name check finds already ("Ayo's" for Saint Ayo's: titles are
    ignored; "the Underpass" for The Underpass) is left out with a note, and the
    record is made: a refusal would throw away a whole opening."""
    ws, camp = world
    assert LocationManager(ws).add_location("Saint Ayo's", "a clinic", "A clinic.",
                                            aliases=["Ayo's", "the Mercy Clinic"], exits=[NEAR])
    out = capsys.readouterr().out
    assert "[NOTE] 'Ayo's' is not kept as an alias: the name check already finds 'Saint Ayo's'" in out
    assert json.loads((camp / "locations.json").read_text())["Saint Ayo's"]["aliases"] == ["the Mercy Clinic"]
    assert NPCManager(ws).create_npc("Ishbel Rue", "x", nowhere=True, aliases=["ishbel rue"])
    assert "not kept as an alias" in capsys.readouterr().out
    assert "aliases" not in json.loads((camp / "npcs.json").read_text())["Ishbel Rue"]["identity"]


def test_a_new_name_close_to_an_existing_one_is_refused_unless_another(world, capsys):
    """The same person under a second name ("Ilse Varga" beside "Director Ilse
    Varga") splits what is known about them, and a record can't be deleted. So
    a close name is refused; --another says it really is someone else."""
    from lib.world_ids import WorldIds
    ws, camp = world
    manager = NPCManager(ws)
    assert manager.create_npc("Director Ilse Varga", "head of Asset Recovery")
    assert manager.create_npc("Mama Seo", "runs the noodle counter", aliases=["Seo"])
    capsys.readouterr()
    ids = WorldIds(manager.json_ops)
    assert ids.close_names("Ilse Varga", "npc") == ["npc:Director Ilse Varga"]
    assert ids.close_names("Director Ilse Vargas", "npc") == ["npc:Director Ilse Varga"]
    assert ids.close_names("Grandma Seo", "npc") == ["npc:Mama Seo"]       # through the alias
    assert ids.close_names("Juniper", "npc") == [] and ids.close_names("Ilse", "location") == []
    assert not manager.create_npc("Ilse Varga", "a Hesper director")
    out = capsys.readouterr().err
    assert "close to npc:Director Ilse Varga" in out and "--another" in out
    assert 'gm-npc.sh show "Director Ilse Varga"' in out
    assert "Ilse Varga" not in json.loads((camp / "npcs.json").read_text())
    assert manager.create_npc("Ilse Varga", "her niece", another=True)
    assert manager.create_npc("Juniper", "a Lark-series android")
    places = LocationManager(ws)
    assert places.add_location("The Lantern noodle stall", "on Lantern Row", "A stall.", exits=[NEAR])
    capsys.readouterr()
    assert not places.add_location("The Lantern", "on Lantern Row", "A stall.")
    assert "close to location:The Lantern noodle stall" in capsys.readouterr().err
    assert places.add_location("The Lantern", "on Lantern Row", "A bar.", another=True, exits=[NEAR])


def test_a_long_name_needs_a_short_one_on_the_command_line(world):
    """As for the player: `gm-npc.sh create` refuses a name of several words with no
    --alias, unless --no-alias says there is none; aliases given and all left out
    leave a note with the command."""
    ws, camp = world

    def create(*args):
        return subprocess.run([sys.executable, str(ROOT / "lib" / "npc_manager.py"), "create",
                               *args], capture_output=True, text=True, cwd=str(Path(ws).parent))

    r = create("Kelvin Ash", "a corporate scout")
    assert r.returncode == 1
    assert "[ERROR] 'Kelvin Ash' needs --alias" in r.stderr and '--alias "Kelvin"' in r.stderr
    assert "Kelvin Ash" not in json.loads((camp / "npcs.json").read_text())
    assert create("Kelvin Ash", "a scout", "--alias", "Ash", "--no-alias").returncode == 1
    r = create("Kelvin Ash", "a corporate scout", "--alias", "the suit")
    assert r.returncode == 0, r.stderr
    assert ('[NOTE] Kelvin Ash has no short name now, and facts and triggers find people only '
            'by a name they know: bash tools/gm-npc.sh alias "Kelvin Ash" "<short name>"') in r.stdout
    assert create("Ines Calderon", "a sergeant", "--no-alias").returncode == 0
    assert create("Sir Wren", "a knight").returncode == 0       # one word, titles aside


def test_a_place_named_after_a_site_is_offered_the_site_form(world, capsys):
    """'Lanternside Stairwells' beside Lanternside: refused as close, with the site
    form offered beside the alias and --another."""
    ws, camp = world
    assert not LocationManager(ws).add_location("Lanternside Stairwells", "below", "Wet stairs.")
    err = capsys.readouterr().err
    assert ('If it is part of Lanternside (a room, a yard, an alley), it is a location in that '
            'site: "Lanternside#Stairwells".') in err
    assert "add --another" in err
