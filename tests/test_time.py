"""Tests for in-game time: durations, derived words, and time clocks following the time."""

import json
import os
import re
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
    assert derive_time_of_day(parse_time(f"2187-10-26 {clock}")) == word


def test_date_reads_like_a_date():
    assert derive_date(datetime(2187, 10, 26)) == "Friday, 26 October 2187"


def test_unreadable_time_is_refused():
    with pytest.raises(TimeError):
        parse_time("late October")


# --- Advancing a campaign ---

def test_advance_needs_a_time_to_start_from(dcc_world):
    with pytest.raises(TimeError, match="no game time yet"):
        TimeManager(dcc_world).advance(10)


def test_only_the_game_time_is_stored_and_the_words_come_from_it(dcc_world):
    TimeManager(dcc_world).set_time(parse_time("2187-10-26 19:30"))
    overview = json.loads((Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"
                           / "campaign-overview.json").read_text())
    assert overview["game_time"] == "2187-10-26T19:30"
    assert "time_of_day" not in overview and "current_date" not in overview
    from lib.session_manager import SessionManager
    assert "| Time: 19:30 (Dusk), Friday, 26 October 2187\n" in SessionManager(dcc_world).get_full_context()


def test_the_brief_says_that_a_campaign_has_no_time_yet(dcc_world):
    from lib.session_manager import SessionManager
    assert "| Time: not set yet (gm-time.sh set" in SessionManager(dcc_world).get_full_context()


def test_a_short_walk_leaves_a_four_day_clock_alone(dcc_world):
    manager = TimeManager(dcc_world)
    manager.set_time(parse_time("2187-10-26 10:00"))
    ThreatClockManager(dcc_world).add_clock("Siege", segments=4, advance_on="time")
    assert manager.advance(parse_duration("1h")) == {}
    assert ThreatClockManager(dcc_world).get_clocks()["Siege"]["current"] == 0


def test_a_day_fills_one_segment_of_a_four_day_clock(dcc_world):
    manager = TimeManager(dcc_world)
    manager.set_time(parse_time("2187-10-26 23:30"))
    ThreatClockManager(dcc_world).add_clock("Siege", segments=4, advance_on="time")
    ThreatClockManager(dcc_world).add_clock("Rumor", segments=4, advance_on="event")
    manager.advance(parse_duration("1h"), through_all=True)  # crossing midnight alone is not a day
    manager.advance(parse_duration("23h"), through_all=True)
    clocks = ThreatClockManager(dcc_world).get_clocks()
    assert clocks["Siege"]["current"] == 1
    assert clocks["Rumor"]["current"] == 0


def test_set_moves_clocks_forward_but_never_back(dcc_world):
    manager = TimeManager(dcc_world)
    manager.set_time(parse_time("2187-10-26 10:00"))
    ThreatClockManager(dcc_world).add_clock("Siege", segments=4, advance_on="time")
    assert "Siege" in manager.set_time(parse_time("2187-10-28 10:00"))
    manager.set_time(parse_time("2187-10-26 10:00"))
    assert ThreatClockManager(dcc_world).get_clocks()["Siege"]["current"] == 2


# --- The real command ---

def _gm_time(dcc_world, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / "gm-time.sh"), *args],
                          capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(dcc_world)})


def test_command_sets_advances_and_shows(dcc_world):
    assert _gm_time(dcc_world, "set", "2187-10-26 04:30").returncode == 0
    result = _gm_time(dcc_world, "advance", "1h", "30m")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "06:00 (Dawn), Friday, 26 October 2187" in result.stdout
    assert "06:00 (Dawn)" in _gm_time(dcc_world).stdout


def test_command_rejects_the_old_form(dcc_world):
    result = _gm_time(dcc_world, "Dusk", "Day of Ash")
    assert result.returncode == 1
    assert "no command 'Dusk'. It has: show, advance, set." in result.stderr


def test_command_explains_a_bad_duration(dcc_world):
    _gm_time(dcc_world, "set", "2187-10-26 04:30")
    result = _gm_time(dcc_world, "advance", "a while")
    assert result.returncode == 1
    assert "Can't read the duration" in result.stderr


# --- Moving with --takes ---

def _move(dcc_world, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / "gm-session.sh"), "move", *args],
                          capture_output=True, text=True,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(dcc_world)})


def _overview(dcc_world):
    return json.loads((Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"
                       / "campaign-overview.json").read_text())


@pytest.fixture
def bridge(dcc_world):
    """A recorded, described place to move to."""
    assert LocationManager(dcc_world).add_location(
        "The Old Spine Bridge", "over the warehouse district", "A cracked span of old rebar.",
        exits=[("Warehouse Street Level", "an alley")])
    return "The Old Spine Bridge"


def test_move_takes_time_then_moves_and_checks_consequences_once(dcc_world, bridge):
    _gm_time(dcc_world, "set", "2187-10-26 22:00")
    ConsequenceManager(dcc_world).add_consequence("A drone circles the bridge",
                                                  trigger_type="on_location",
                                                  match="The Old Spine Bridge")
    result = _move(dcc_world, "The Old Spine Bridge", "--takes", "1h 30m")
    assert result.returncode == 0, result.stdout + result.stderr
    overview = _overview(dcc_world)
    assert overview["game_time"] == "2187-10-26T23:30"
    assert overview["player_position"]["current_location"] == "The Old Spine Bridge"
    assert result.stdout.count("[FIRED] ") == 1                    # on arrival only


def test_move_without_takes_lets_no_time_pass(dcc_world, bridge):
    _gm_time(dcc_world, "set", "2187-10-26 22:00")
    assert _move(dcc_world, "The Old Spine Bridge").returncode == 0
    assert _overview(dcc_world)["game_time"] == "2187-10-26T22:00"


def test_a_bad_travel_time_stops_the_move(dcc_world, bridge):
    _gm_time(dcc_world, "set", "2187-10-26 22:00")
    before = _overview(dcc_world)["player_position"]["current_location"]
    result = _move(dcc_world, "The Old Spine Bridge", "--takes", "a while")
    assert result.returncode != 0
    assert "Can't read the duration" in result.stderr
    assert _overview(dcc_world)["player_position"]["current_location"] == before


def test_the_game_time_is_read_in_one_place():
    """Five scripts each loaded campaign-overview.json and took `game_time` by
    themselves (growth.py with plain json, past the damaged-file check), and
    threat_clocks.py imported the storage format inside seven functions because
    it and time_manager.py import each other. lib/game_time.py is the one reader."""
    lib = Path(__file__).resolve().parent.parent / "lib"
    for module in lib.glob("*.py"):
        text = module.read_text(encoding="utf-8")
        if module.name != "game_time.py":
            assert not re.search(r'campaign-overview\.json"\)[^\n]*\.get\("game_time"\)', text), module.name
            assert "STORED_FORMAT =" not in text, module.name
    clocks = (lib / "threat_clocks.py").read_text(encoding="utf-8")
    assert "import STORED_FORMAT\n        " not in clocks and "    from time_manager import STORED_FORMAT" not in clocks
    import lib.game_time as game_time
    source = (lib / "game_time.py").read_text(encoding="utf-8")
    assert not [ln for ln in source.splitlines()
                if ln.startswith(("import ", "from ")) and "datetime" not in ln and "typing" not in ln]
    assert game_time.STORED_FORMAT == "%Y-%m-%dT%H:%M"


def test_reading_the_game_time(dcc_world):
    from lib.game_time import current_time, stored_time
    from lib.json_ops import JsonOperations
    ops = JsonOperations(str(Path(dcc_world) / "campaigns" / "dungeon-crawler-carl"))
    overview = ops.load_json("campaign-overview.json")
    overview.pop("game_time", None)
    ops.save_json("campaign-overview.json", overview)
    assert stored_time(ops) == "" and current_time(ops) is None
    TimeManager(dcc_world).set_time(parse_time("2187-10-26 04:30"))
    assert stored_time(ops) == "2187-10-26T04:30"
    assert current_time(ops) == datetime(2187, 10, 26, 4, 30)


def test_a_fired_consequence_comes_back_each_time_time_passes(dcc_world):
    _gm_time(dcc_world, "set", "2187-10-26 22:00")
    cm = ConsequenceManager(dcc_world)
    old = cm.add_consequence("Mordecai calls Carl over", "x", trigger_type="on_fact", match="x")
    cm.fire(old, reason="the GM")
    new = cm.add_consequence("The lights go out", trigger_type="on_time", match="midnight")
    out = _gm_time(dcc_world, "advance", "2h", "--through").stdout
    assert (f"[CHECK] {old} fired and isn't resolved: Mordecai calls Carl over\n"
            f"  Play it out; once it is: bash tools/gm-consequence.sh resolve {old}") in out
    assert f"[FIRED] {new} The lights go out" in out and f"[CHECK] {new}" not in out
    assert f"[CHECK] {new} fired and isn't resolved" in _gm_time(dcc_world, "advance", "1m").stdout
    cm.resolve(old)
    assert f"[CHECK] {old}" not in _gm_time(dcc_world, "advance", "1m").stdout
