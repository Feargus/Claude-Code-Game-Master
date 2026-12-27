"""A place is on disk before it is narrated.

A place added with a position only, but described in the story ("coffins they rent by
the week, stacked eight high"), would be reinvented at the next visit. So a new
place needs a description, a move refuses a place with none (before any travel
time passes), and the brief shows the current place's description to narrate from.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from location_manager import LocationError, LocationManager
from session_manager import SessionManager
from tests.campaign_helpers import move_to

ROOT = Path(__file__).resolve().parent.parent
CAMP = ("campaigns", "tithonus")
NEAR = ("The Helix Wards#Tank Hall", "an alley")            # the way to each place made here


def _tool(tithonus, tool, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / tool), *args],
                          capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(tithonus)})


def _load(tithonus, name):
    return json.loads(Path(tithonus, *CAMP, name).read_text())


def test_a_place_can_be_bare_until_the_story_goes_there(tithonus, capsys):
    """A place named in the story but not yet seen is a bare place: where it is,
    no description. A move there is refused until it is described, so a place is
    still on disk before it is narrated."""
    locations = LocationManager(tithonus)
    assert locations.add_location("The Kettle", "two streets down", exits=[NEAR])
    assert "(sketch)" in capsys.readouterr().out
    assert _load(tithonus, "locations.json")["The Kettle"]["description"] == ""
    with pytest.raises(ValueError, match="is on record already. What it is like: bash tools/gm-location.sh describe"):
        locations.add_location("The Kettle", "two streets down", "Coffins by the week.")
    with pytest.raises(ValueError, match="no description yet"):
        move_to(tithonus, "The Kettle")
    assert locations.add_location("The Annex", "two streets down",
                                  "A capsule hostel, coffins stacked eight high.", exits=[NEAR])
    assert _load(tithonus, "locations.json")["The Annex"]["description"].startswith("A capsule")


def test_the_command_takes_the_description(tithonus):
    result = _tool(tithonus, "gm-location.sh", "add", "The Kettle", "two streets down", "--exit", *NEAR)
    assert result.returncode == 0 and "(sketch)" in result.stdout, result.stdout + result.stderr
    result = _tool(tithonus, "gm-location.sh", "add", "The Annex", "two streets down",
                   "A capsule hostel.", "--alias", "the hostel", "--exit", *NEAR)
    assert result.returncode == 0, result.stdout + result.stderr
    assert _load(tithonus, "locations.json")["The Annex"]["description"] == "A capsule hostel."


def test_a_place_takes_no_alias_as_a_person_does(tithonus):
    """--no-alias, as gm-npc.sh create takes it: a place needs no shorter name, so it
    changes nothing; with --alias as well, it is refused."""
    result = _tool(tithonus, "gm-location.sh", "add", "The Inquiry Office", "behind the bar",
                   "A narrow office.", "--no-alias", "--exit", *NEAR)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not _load(tithonus, "locations.json")["The Inquiry Office"].get("aliases")
    both = _tool(tithonus, "gm-location.sh", "add", "The Sensor Room", "behind the bar",
                 "Screens.", "--alias", "the screens", "--no-alias")
    assert both.returncode == 1 and "Give --alias or --no-alias, not both." in both.stderr
    assert "The Sensor Room" not in _load(tithonus, "locations.json")


def test_describe_replaces_by_alias_and_shows_the_old_text(tithonus, capsys):
    locations = LocationManager(tithonus)
    locations.add_location("The Kettle", "two streets down", "A capsule hostel.",
                           aliases=["the Kettle hostel"], exits=[NEAR])
    with pytest.raises(LocationError, match="empty description"):
        locations.set_description("The Kettle", "")
    result = _tool(tithonus, "gm-location.sh", "describe", "the Kettle hostel", "A capsule hostel, eight high.")
    assert "It was: A capsule hostel." in result.stdout, result.stdout + result.stderr
    assert _load(tithonus, "locations.json")["The Kettle"]["description"].endswith("eight high.")


def test_describe_adds_one_detail(tithonus):
    LocationManager(tithonus).add_location("The Kettle", "two streets down", "A capsule hostel", exits=[NEAR])
    whole = "A capsule hostel. The lift is a hole with a rope in it."
    result = _tool(tithonus, "gm-location.sh", "describe", "The Kettle", "--add",
                   "The lift is a hole with a rope in it.")
    assert f"It is now: {whole}" in result.stdout, result.stdout + result.stderr
    assert _load(tithonus, "locations.json")["The Kettle"]["description"] == whole
    for words in ((), ("All of it.", "--add", "A detail.")):               # one of the two
        result = _tool(tithonus, "gm-location.sh", "describe", "The Kettle", *words)
        assert result.returncode == 1 and "or --add with one more detail" in result.stderr
    assert _load(tithonus, "locations.json")["The Kettle"]["description"] == whole


def test_a_move_to_an_unknown_place_is_refused_before_time_passes(tithonus):
    _tool(tithonus, "gm-time.sh", "set", "2189-10-26 22:00")
    before = _load(tithonus, "campaign-overview.json")
    result = _tool(tithonus, "gm-session.sh", "move", "The Kettle", "--takes", "20m")
    assert result.returncode != 0
    assert "gm-location.sh add" in result.stderr
    after = _load(tithonus, "campaign-overview.json")
    assert after["game_time"] == before["game_time"] == "2189-10-26T22:00"
    assert after["player_position"] == before["player_position"]
    assert "The Kettle" not in _load(tithonus, "locations.json")


def test_a_room_that_is_not_on_record_is_made_before_the_move(tithonus):
    """Going on into a room nobody has recorded: the refusal says how to make it, as a
    location of this site, which needs no exit."""
    LocationManager(tithonus).add_location("The Kettle", "two streets down", "A capsule hostel.", exits=[NEAR])
    move_to(tithonus, "The Kettle")
    by_its_name = _tool(tithonus, "gm-session.sh", "move", "Boiler Room").stderr
    assert '(a room of The Kettle: "The Kettle#Boiler Room", which needs no --exit)' in by_its_name
    in_full = _tool(tithonus, "gm-session.sh", "move", "The Kettle#Boiler Room").stderr
    assert 'gm-location.sh add "The Kettle#Boiler Room"' in in_full and "--exit" not in in_full


def test_a_move_to_an_undescribed_place_is_refused(tithonus):
    LocationManager(tithonus).add_location("The Kettle", "two streets down", exits=[NEAR])
    result = _tool(tithonus, "gm-session.sh", "move", "The Kettle", "--takes", "5m")
    assert result.returncode != 0
    assert 'gm-location.sh describe "The Kettle"' in result.stderr


def test_a_move_by_alias_goes_to_the_place(tithonus):
    LocationManager(tithonus).add_location("The Kettle", "two streets down",
                                            "A capsule hostel.", aliases=["the Kettle hostel"],
                                            exits=[NEAR])
    move_to(tithonus, "the Kettle hostel")
    overview = _load(tithonus, "campaign-overview.json")
    assert overview["player_position"]["current_location"] == "The Kettle"
    assert overview["scene"]["location"] == "The Kettle"
    assert list(_load(tithonus, "locations.json")).count("the Kettle hostel") == 0


def test_the_brief_shows_the_place_and_its_exits(tithonus):
    lm = LocationManager(tithonus)
    lm.add_location("The Kettle", "two streets down", "Coffins rented by the week, stacked eight high.",
                    exits=[NEAR])
    move_to(tithonus, "The Kettle")
    brief = SessionManager(tithonus).get_full_context()
    assert "The Kettle: Coffins rented by the week, stacked eight high." in brief
    assert "Exits: The Helix Wards#Tank Hall (an alley)" in brief


def test_the_brief_asks_for_a_missing_description(tithonus):
    path = Path(tithonus, *CAMP, "locations.json")
    places = _load(tithonus, "locations.json")
    places[NEAR[0]]["description"] = ""
    path.write_text(json.dumps(places))
    brief = SessionManager(tithonus).get_full_context()
    assert ': (no description yet: write one before narrating the place' in brief
