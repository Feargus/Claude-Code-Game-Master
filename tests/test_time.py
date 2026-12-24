"""Tests for in-game time: durations, derived words, and time clocks following the time."""

import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from lib.consequence_manager import ConsequenceManager
from lib.location_manager import LocationManager
from lib.threat_clocks import ThreatClockManager
from lib.time_manager import (
    TimeError,
    TimeManager,
    derive_date,
    derive_time_of_day,
    parse_duration,
    parse_time,
)
from tests.campaign_helpers import no_time

ROOT = Path(__file__).resolve().parent.parent


# --- Durations ---

@pytest.mark.parametrize("text, minutes", [
    ("10m", 10),
    ("2h", 120),
    ("1h 30m", 90),
    ("2 days", 2880),
    ("1w", 10080),
    ("3 hours and 15 minutes", 195),
])
def test_durations_become_minutes(text, minutes):
    assert parse_duration(text) == minutes


@pytest.mark.parametrize("text", ["", "soon", "10", "5 fortnights", "0m", "2h and a bit"])
def test_unreadable_durations_are_refused_not_guessed(text):
    with pytest.raises(TimeError):
        parse_duration(text)


# --- Derived words ---

@pytest.mark.parametrize("clock, word", [
    ("00:00", "Midnight"),
    ("00:59", "Midnight"),
    ("01:00", "Small hours"),
    ("04:59", "Small hours"),
    ("05:00", "Dawn"),
    ("07:00", "Morning"),
    ("10:59", "Morning"),
    ("11:00", "Noon"),
    ("13:00", "Afternoon"),
    ("17:00", "Evening"),
    ("19:00", "Dusk"),
    ("21:00", "Night"),
    ("22:59", "Night"),
    ("23:00", "Midnight"),
])
def test_time_of_day_words(clock, word):
    assert derive_time_of_day(parse_time(f"2189-10-26 {clock}")) == word


def test_date_reads_like_a_date():
    assert derive_date(datetime(2189, 10, 26)) == "Monday, 26 October 2189"


def test_unreadable_time_is_refused():
    with pytest.raises(TimeError):
        parse_time("late October")


# --- Advancing a campaign ---

def test_advance_needs_a_time_to_start_from(tithonus):
    no_time(Path(tithonus) / "campaigns" / "tithonus")
    with pytest.raises(TimeError, match="no game time yet"):
        TimeManager(tithonus).advance(10)


def test_the_words_for_the_time_come_from_the_stored_one(tithonus):
    TimeManager(tithonus).set_time(parse_time("2189-10-26 19:30"))
    overview = json.loads((Path(tithonus) / "campaigns" / "tithonus"
                           / "campaign-overview.json").read_text())
    assert overview["game_time"] == "2189-10-26T19:30"
    from lib.session_manager import SessionManager
    assert "| Time: 19:30 (Dusk), Monday, 26 October 2189\n" in SessionManager(tithonus).get_full_context()


def test_the_brief_says_that_a_campaign_has_no_time_yet(tithonus):
    no_time(Path(tithonus) / "campaigns" / "tithonus")
    from lib.session_manager import SessionManager
    assert "| Time: not set yet (gm-time.sh set" in SessionManager(tithonus).get_full_context()


def test_a_short_walk_leaves_a_four_day_clock_alone(tithonus):
    manager = TimeManager(tithonus)
    manager.set_time(parse_time("2189-10-26 10:00"))
    ThreatClockManager(tithonus).add_clock("Siege", segments=4, advance_on="time")
    assert manager.advance(parse_duration("1h")) == {}
    assert ThreatClockManager(tithonus).get_clocks()["Siege"]["current"] == 0


def test_a_day_fills_one_segment_of_a_four_day_clock(tithonus):
    manager = TimeManager(tithonus)
    manager.set_time(parse_time("2189-10-26 23:30"))
    ThreatClockManager(tithonus).add_clock("Siege", segments=4, advance_on="time")
    ThreatClockManager(tithonus).add_clock("Rumor", segments=4, advance_on="event")
    manager.advance(parse_duration("1h"), through_all=True)  # crossing midnight alone is not a day
    manager.advance(parse_duration("23h"), through_all=True)
    clocks = ThreatClockManager(tithonus).get_clocks()
    assert clocks["Siege"]["current"] == 1
    assert clocks["Rumor"]["current"] == 0


def test_set_moves_clocks_forward_but_never_back(tithonus):
    manager = TimeManager(tithonus)
    manager.set_time(parse_time("2189-10-26 10:00"))
    ThreatClockManager(tithonus).add_clock("Siege", segments=4, advance_on="time")
    assert "Siege" in manager.set_time(parse_time("2189-10-28 10:00"))
    manager.set_time(parse_time("2189-10-26 10:00"))
    assert ThreatClockManager(tithonus).get_clocks()["Siege"]["current"] == 2


# --- The real command ---

def _gm_time(tithonus, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / "gm-time.sh"), *args],
                          capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(tithonus)})


def test_command_sets_advances_and_shows(tithonus):
    assert _gm_time(tithonus, "set", "2189-10-26 04:30").returncode == 0
    result = _gm_time(tithonus, "advance", "1h", "30m")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "06:00 (Dawn), Monday, 26 October 2189" in result.stdout
    assert "06:00 (Dawn)" in _gm_time(tithonus).stdout


def test_command_explains_a_bad_duration(tithonus):
    _gm_time(tithonus, "set", "2189-10-26 04:30")
    result = _gm_time(tithonus, "advance", "a while")
    assert result.returncode == 1
    assert "Can't read the duration" in result.stderr


# --- Moving with --takes ---

def _move(tithonus, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / "gm-session.sh"), "move", *args],
                          capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(tithonus)})


def _overview(tithonus):
    return json.loads((Path(tithonus) / "campaigns" / "tithonus"
                       / "campaign-overview.json").read_text())


@pytest.fixture
def bridge(tithonus):
    """A recorded, described place to move to."""
    assert LocationManager(tithonus).add_location(
        "The Old Spine Bridge", "over the warehouse district", "A cracked span of old rebar.",
        exits=[("The Helix Wards#Tank Hall", "an alley")])
    return "The Old Spine Bridge"


def test_move_takes_time_then_moves_and_checks_consequences_once(tithonus, bridge):
    _gm_time(tithonus, "set", "2189-10-26 22:00")
    ConsequenceManager(tithonus).add_consequence("A drone circles the bridge",
                                                  trigger_type="on_location",
                                                  match="The Old Spine Bridge")
    result = _move(tithonus, "The Old Spine Bridge", "--takes", "1h 30m")
    assert result.returncode == 0, result.stdout + result.stderr
    overview = _overview(tithonus)
    assert overview["game_time"] == "2189-10-26T23:30"
    assert overview["player_position"]["current_location"] == "The Old Spine Bridge"
    assert result.stdout.count("[FIRED] ") == 1                    # on arrival only


def test_move_without_takes_lets_no_time_pass(tithonus, bridge):
    _gm_time(tithonus, "set", "2189-10-26 22:00")
    assert _move(tithonus, "The Old Spine Bridge").returncode == 0
    assert _overview(tithonus)["game_time"] == "2189-10-26T22:00"


def test_a_bad_travel_time_stops_the_move(tithonus, bridge):
    _gm_time(tithonus, "set", "2189-10-26 22:00")
    before = _overview(tithonus)["player_position"]["current_location"]
    result = _move(tithonus, "The Old Spine Bridge", "--takes", "a while")
    assert result.returncode != 0
    assert "Can't read the duration" in result.stderr
    assert _overview(tithonus)["player_position"]["current_location"] == before


def test_reading_the_game_time(tithonus):
    from lib.game_time import current_time, stored_time
    from lib.json_ops import JsonOperations
    ops = JsonOperations(str(Path(tithonus) / "campaigns" / "tithonus"))
    overview = ops.load_json("campaign-overview.json")
    overview.pop("game_time", None)
    ops.save_json("campaign-overview.json", overview)
    assert stored_time(ops) == "" and current_time(ops) is None
    TimeManager(tithonus).set_time(parse_time("2189-10-26 04:30"))
    assert stored_time(ops) == "2189-10-26T04:30"
    assert current_time(ops) == datetime(2189, 10, 26, 4, 30)


def test_a_fired_consequence_comes_back_each_time_time_passes(tithonus):
    _gm_time(tithonus, "set", "2189-10-26 22:00")
    cm = ConsequenceManager(tithonus)
    old = cm.add_consequence("Pell calls Solt over", "x", trigger_type="on_fact", match="x")
    cm.fire(old, reason="the GM")
    new = cm.add_consequence("The lights go out", trigger_type="on_time", match="midnight")
    out = _gm_time(tithonus, "advance", "2h", "--through").stdout
    assert (f"[CHECK] {old} fired and isn't resolved: Pell calls Solt over\n"
            f"  Play it out; once it is: bash tools/gm-consequence.sh resolve {old}") in out
    assert f"[FIRED] {new} The lights go out" in out and f"[CHECK] {new}" not in out
    assert f"[CHECK] {new} fired and isn't resolved" in _gm_time(tithonus, "advance", "1m").stdout
    cm.resolve(old)
    assert f"[CHECK] {old}" not in _gm_time(tithonus, "advance", "1m").stdout
