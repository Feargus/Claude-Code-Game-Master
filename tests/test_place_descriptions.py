"""A place is on disk before it is narrated.

In the Tidewater playtest the Kettle was added with a position only, while Mama
Seo described it in the story ("coffins they rent by the week, stacked eight
high"): nothing of that was saved, so a later visit would reinvent it. Now a new
place needs a description, a move refuses a place with none (before any travel
time passes), and the brief shows the current place's description to narrate from.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib.location_manager import LocationManager
from lib.session_manager import SessionManager

ROOT = Path(__file__).resolve().parent.parent
CAMP = ("campaigns", "dungeon-crawler-carl")
NEAR = ("Warehouse Street Level", "an alley")            # the way to each place made here


def _tool(dcc_world, tool, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / tool), *args],
                          capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(dcc_world)})


def _load(dcc_world, name):
    return json.loads(Path(dcc_world, *CAMP, name).read_text())


def test_a_place_can_be_bare_until_the_story_goes_there(dcc_world, capsys):
    """A place named in the story but not yet seen is a bare place: where it is,
    no description. A move there is refused until it is described, so a place is
    still on disk before it is narrated."""
    from lib.session_manager import SessionManager
    locations = LocationManager(dcc_world)
    assert locations.add_location("The Kettle", "two streets down", exits=[NEAR])
    assert "(sketch)" in capsys.readouterr().out
    assert _load(dcc_world, "locations.json")["The Kettle"]["description"] == ""
    with pytest.raises(ValueError, match="no description yet"):
        SessionManager(dcc_world).move_party("The Kettle")
    assert locations.add_location("The Annex", "two streets down",
                                  "A capsule hostel, coffins stacked eight high.", exits=[NEAR])
    assert _load(dcc_world, "locations.json")["The Annex"]["description"].startswith("A capsule")


def test_the_command_takes_the_description(dcc_world):
    result = _tool(dcc_world, "gm-location.sh", "add", "The Kettle", "two streets down", "--exit", *NEAR)
    assert result.returncode == 0 and "(sketch)" in result.stdout, result.stdout + result.stderr
    result = _tool(dcc_world, "gm-location.sh", "add", "The Annex", "two streets down",
                   "A capsule hostel.", "--alias", "the hostel", "--exit", *NEAR)
    assert result.returncode == 0, result.stdout + result.stderr
    assert _load(dcc_world, "locations.json")["The Annex"]["description"] == "A capsule hostel."


def test_a_place_takes_no_alias_as_a_person_does(dcc_world):
    """--no-alias, as gm-npc.sh create takes it: a place needs no shorter name, so it
    changes nothing; with --alias as well, it is refused."""
    result = _tool(dcc_world, "gm-location.sh", "add", "The Inquiry Office", "behind the bar",
                   "A narrow office.", "--no-alias", "--exit", *NEAR)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _load(dcc_world, "locations.json")["The Inquiry Office"].get("aliases")
    both = _tool(dcc_world, "gm-location.sh", "add", "The Sensor Room", "behind the bar",
                 "Screens.", "--alias", "the screens", "--no-alias")
    assert both.returncode == 1 and "Give --alias or --no-alias, not both." in both.stderr
    assert "The Sensor Room" not in _load(dcc_world, "locations.json")


def test_describe_replaces_by_alias_and_shows_the_old_text(dcc_world, capsys):
    locations = LocationManager(dcc_world)
    locations.add_location("The Kettle", "two streets down", "A capsule hostel.",
                           aliases=["the Kettle hostel"], exits=[NEAR])
    capsys.readouterr()
    assert not locations.set_description("The Kettle", "")
    assert locations.set_description("the Kettle hostel", "A capsule hostel, eight high.")
    out = capsys.readouterr().out
    assert "It was: A capsule hostel." in out
    assert _load(dcc_world, "locations.json")["The Kettle"]["description"].endswith("eight high.")


def test_a_move_to_an_unknown_place_is_refused_before_time_passes(dcc_world):
    _tool(dcc_world, "gm-time.sh", "set", "2187-10-26 22:00")
    before = _load(dcc_world, "campaign-overview.json")
    result = _tool(dcc_world, "gm-session.sh", "move", "The Kettle", "--takes", "20m")
    assert result.returncode != 0
    assert "gm-location.sh add" in result.stderr
    after = _load(dcc_world, "campaign-overview.json")
    assert after["game_time"] == before["game_time"] == "2187-10-26T22:00"
    assert after["player_position"] == before["player_position"]
    assert "The Kettle" not in _load(dcc_world, "locations.json")


def test_a_move_to_an_undescribed_place_is_refused(dcc_world):
    assert not _load(dcc_world, "locations.json")["Bone Garden"].get("description")
    result = _tool(dcc_world, "gm-session.sh", "move", "Bone Garden", "--takes", "5m")
    assert result.returncode != 0
    assert 'gm-location.sh describe "Bone Garden"' in result.stderr


def test_a_move_by_alias_goes_to_the_place(dcc_world):
    LocationManager(dcc_world).add_location("The Kettle", "two streets down",
                                            "A capsule hostel.", aliases=["the Kettle hostel"],
                                            exits=[NEAR])
    SessionManager(dcc_world).move_party("the Kettle hostel")
    overview = _load(dcc_world, "campaign-overview.json")
    assert overview["player_position"]["current_location"] == "The Kettle"
    assert overview["scene"]["location"] == "The Kettle"
    assert list(_load(dcc_world, "locations.json")).count("the Kettle hostel") == 0


def test_the_brief_shows_the_place_and_its_exits(dcc_world):
    lm = LocationManager(dcc_world)
    lm.add_location("The Kettle", "two streets down", "Coffins rented by the week, stacked eight high.",
                    exits=[NEAR])
    SessionManager(dcc_world).move_party("The Kettle")
    brief = SessionManager(dcc_world).get_full_context()
    assert "The Kettle: Coffins rented by the week, stacked eight high." in brief
    assert "Exits: Warehouse Street Level (an alley)" in brief


def test_the_brief_asks_for_a_missing_description(dcc_world):
    brief = SessionManager(dcc_world).get_full_context()
    assert ': (no description yet: write one before narrating the place' in brief


def test_gm_note_takes_an_optional_add(dcc_world):
    result = _tool(dcc_world, "gm-note.sh", "add", "The Kettle smells of feet.",
                   "--secret")
    assert result.returncode == 0, result.stdout + result.stderr
    facts = _load(dcc_world, "facts.json")
    assert facts[-1]["fact"] == "The Kettle smells of feet."
    assert all(f["fact"] != "add" for f in facts)
