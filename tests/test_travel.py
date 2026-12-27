"""A trip from place to place (lib/travel.py, gm-session.sh move) over the exits on
record (lib/ways.py). It goes the shortest way and says which, so that the GM narrates it.
Where something happens on the way it stops: at a place where a consequence waits, at a
blocked exit, or when time stops. Every place has a way to another from the start."""

import json
import os
import subprocess
from pathlib import Path

import pytest

import ways
from consequence_manager import ConsequenceManager
from location_manager import LocationManager
from threat_clocks import ThreatClockManager

ROOT = Path(__file__).resolve().parent.parent
QUAY, STAIR, FLOORS = "Saltmere Quay", "The Stair", "The Upper Floors"
SLUICE, WALK, CISTERN = "The Sluice", "The Walkway", "The Cistern"
BOOTH = f"{STAIR}#Toll Booth"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A quay and the upper floors, joined by a stair and a rope bridge, and the long way
    round by the sluice and the walkway; a cistern below the stair's toll booth."""
    ws = tmp_path / "world-state"
    camp = ws / "campaigns" / "c"
    camp.mkdir(parents=True)
    (ws / "active-campaign.txt").write_text("c")
    (camp / "campaign-overview.json").write_text(json.dumps({
        "campaign_name": "C", "game_time": "2189-11-09T10:00",
        "player_position": {"current_location": QUAY}}))
    (camp / "npcs.json").write_text("{}")
    lm = LocationManager(str(ws))
    for name, description, exits in (
            (QUAY, "Tarred planks.", []),
            (STAIR, "Wet steps between two walls.", [(QUAY, "the tide stair")]),
            (FLOORS, "Dry carpets.", [(STAIR, "a rope bridge")]),
            (SLUICE, "A roaring gate.", [(QUAY, "a ferry")]),
            (WALK, "Gratings over black water.", [(SLUICE, "a ladder"), (FLOORS, "a hatch")]),
            (BOOTH, "A bored man behind glass.", []),
            (CISTERN, "Green dark.", [(BOOTH, "a trapdoor")])):
        assert lm.add_location(name, "in Saltmere", description, exits=exits), name
    monkeypatch.setenv("GM_WORLD_STATE_BASE", str(ws))
    return str(ws), camp


def _places(camp):
    return json.loads((camp / "locations.json").read_text(encoding="utf-8"))


def _stands(camp):
    """(where the party is, the time) on record."""
    overview = json.loads((camp / "campaign-overview.json").read_text(encoding="utf-8"))
    return overview["player_position"]["current_location"], overview["game_time"][11:]


def _run(tool, *words, ok=True):
    done = subprocess.run(["bash", str(ROOT / "tools" / tool), *words], capture_output=True, text=True,
                          env=dict(os.environ))
    assert (done.returncode == 0) is ok, done.stdout + done.stderr
    return done.stdout if ok else done.stderr


def _move(*words, ok=True):
    return _run("gm-session.sh", "move", *words, ok=ok)


def _via(places, here, goal, **how):
    legs = ways.find(places, here, goal, **how)
    return None if legs is None else [leg.end for leg in legs]


# ---------- the way ----------

def test_the_shortest_way_over_the_exits_on_record(world):
    places = _places(world[1])
    assert _via(places, QUAY, FLOORS) == [STAIR, FLOORS]
    assert _via(places, FLOORS, QUAY) == [STAIR, QUAY]
    assert _via(places, BOOTH, STAIR) == [] and _via(places, STAIR, f"{STAIR}#Attic") == []
    assert _via(places, QUAY, CISTERN) == [STAIR, CISTERN]          # by the booth's own exit
    assert ways.words(ways.find(places, QUAY, FLOORS)) == "the tide stair → The Stair → a rope bridge"
    places["The Moon"] = {}
    assert _via(places, QUAY, "The Moon") is None


def test_a_blocked_exit_is_on_the_way_unless_one_goes_around(world):
    ws, camp = world
    LocationManager(ws).block_exit(STAIR, FLOORS, "the ropes are cut")
    places = _places(camp)
    assert _via(places, QUAY, FLOORS) == [STAIR, FLOORS]
    assert ways.find(places, QUAY, FLOORS)[1].blocked == "the ropes are cut"
    assert _via(places, QUAY, FLOORS, around=True) == [SLUICE, WALK, FLOORS]
    assert _via(places, STAIR, FLOORS, around=True) == [QUAY, SLUICE, WALK, FLOORS]


def test_a_hidden_way_is_taken_only_once_it_is_found(world):
    """A secret passage is an exit like any other on the GM's card, but no trip goes by it
    until it has new words."""
    ws, camp = world
    lm = LocationManager(ws)
    assert lm.connect_locations(QUAY, FLOORS, "hidden: a smugglers' shaft")
    assert _via(_places(camp), QUAY, FLOORS) == [STAIR, FLOORS]
    assert "hidden: a smugglers' shaft" in _run("gm-location.sh", "connections", QUAY)
    assert lm.connect_locations(QUAY, FLOORS, "the smugglers' shaft")
    assert _via(_places(camp), QUAY, FLOORS) == [FLOORS]


# ---------- the trip ----------

def test_a_trip_says_the_way_and_what_it_passed(world):
    _, camp = world
    out = _move(FLOORS, "--takes", "40m").splitlines()
    assert out[:3] == [
        f"[SUCCESS] Moved to {FLOORS}, 10:40 (Morning), Monday, 9 November 2189",
        "  The way: the tide stair → The Stair → a rope bridge",
        "  Passed The Stair: Wet steps between two walls."]
    assert "The Upper Floors: Dry carpets." in out and _stands(camp) == (FLOORS, "10:40")
    out = _move(STAIR)
    assert out.splitlines()[:2] == [f"[SUCCESS] Moved to {STAIR}", "  The way: a rope bridge"]
    out = _move(BOOTH, "--takes", "1m")                              # within the site: no way to tell
    assert "The way:" not in out and "Passed" not in out
    assert out.rstrip().endswith("Toll Booth: A bored man behind glass.\n  Exits: The Cistern (a trapdoor)")


def test_a_passed_place_names_the_factions_with_eyes_there(world):
    from factions import FactionManager
    from json_ops import JsonOperations
    ws, camp = world
    m = FactionManager(JsonOperations(str(camp)))
    m.create("The Porters", "They carry everything.", fid="porters")
    m.create("The Choir", "They sing.", fid="choir")
    m.set_presence(STAIR, ["porters=4", "choir=3"], [])
    assert "  Passed The Stair: Wet steps between two walls. Eyes there: The Porters (faction:porters)." \
        in _move(FLOORS).splitlines()


def test_a_consequence_waiting_on_the_way_stops_the_trip_there(world):
    """The party gets as far as that place, with its share of the time; the output says how
    to go on, and that arrives."""
    ws, camp = world
    cid = ConsequenceManager(ws).add_consequence("The toll man wants a word", trigger_type="on_location",
                                                 match=STAIR)
    out = _move(FLOORS, "--takes", "40m")
    lines = out.splitlines()
    assert lines[0] == (f"[STOPPED] At {STAIR}, on the way to {FLOORS}, 10:20 (Morning), Monday, "
                        "9 November 2189: 20m of the journey left")
    assert lines[1] == f'  To go on: bash tools/gm-session.sh move "{FLOORS}" --takes "20m"'
    assert lines[2] == "  The way: the tide stair"
    assert f"[FIRED] {cid} The toll man wants a word" in out
    assert "The Stair: Wet steps between two walls." in lines        # the place's card
    assert _stands(camp) == (STAIR, "10:20")
    assert _move(FLOORS, "--takes", "20m").startswith(f"[SUCCESS] Moved to {FLOORS}, 10:40 ")


def test_one_off_screen_or_gone_through_does_not_stop_it(world):
    ws, camp = world
    cm = ConsequenceManager(ws)
    cm.add_consequence("The toll man counts heads", trigger_type="on_location", match=STAIR, offscreen=True)
    named = cm.add_consequence("A beggar asks for a coin", trigger_type="on_location", match=STAIR)
    out = _move(FLOORS, "--takes", "40m", "--through", named)
    assert out.startswith(f"[SUCCESS] Moved to {FLOORS}, ") and out.count("[FIRED]") == 2


def test_a_blocked_exit_stops_the_trip_before_it(world):
    ws, camp = world
    assert _run("gm-location.sh", "block", FLOORS, STAIR, "the ropes are cut") == (
        f"[SUCCESS] Blocked between {FLOORS} and {STAIR} (a rope bridge): the ropes are cut\n")
    assert f"Exits: {QUAY} (the tide stair); {FLOORS} (a rope bridge; BLOCKED: the ropes are cut)" \
        in _run("gm-location.sh", "show", STAIR)
    lines = _move(FLOORS, "--takes", "40m").splitlines()
    assert lines[0] == (f"[STOPPED] At {STAIR}, on the way to {FLOORS}, 10:20 (Morning), Monday, "
                        "9 November 2189: the way on (a rope bridge) is blocked: the ropes are cut")
    assert lines[1] == (f"  Another way: the tide stair → {QUAY} → a ferry → {SLUICE} → a ladder → {WALK} → "
                        f'a hatch: bash tools/gm-session.sh move "{FLOORS}" --around --takes "<travel time>"')
    assert "The Stair: Wet steps between two walls." in lines and _stands(camp) == (STAIR, "10:20")
    # standing at it: nothing moves, no time passes
    lines = _move(FLOORS, "--takes", "40m").splitlines()
    assert lines[0] == f"[STOPPED] At {STAIR}: the way to {FLOORS} (a rope bridge) is blocked: the ropes are cut"
    assert len(lines) == 2 and _stands(camp) == (STAIR, "10:20")
    assert _move(FLOORS, "--around", "--takes", "2h").startswith(f"[SUCCESS] Moved to {FLOORS}, 12:20 ")


def test_blocked_with_no_other_way(world):
    ws, camp = world
    LocationManager(ws).block_exit(BOOTH, CISTERN, "it is nailed shut")
    out = _move(CISTERN)
    assert out.splitlines()[0] == (f"[STOPPED] At {BOOTH}, on the way to {CISTERN}: the way on (a trapdoor) "
                                   "is blocked: it is nailed shut")
    assert out.splitlines()[1] == (f"  No other way is on record. Once it is open: bash tools/gm-location.sh "
                                   f'unblock "{BOOTH}" "{CISTERN}"')
    assert "every way there is blocked" in _move(CISTERN, "--around", ok=False)
    # the sites name the one exit between them
    assert _run("gm-location.sh", "unblock", STAIR, CISTERN).startswith("[SUCCESS] Open again between ")
    assert _move(CISTERN).startswith(f"[SUCCESS] Moved to {CISTERN}\n")


def test_time_stopping_between_two_places(world):
    """What fires on the way from the stair to the floors finds the party past the stair."""
    ws, camp = world
    ThreatClockManager(ws).add_clock("Tide", 1, due_in_minutes=30)
    lines = _move(FLOORS, "--takes", "40m").splitlines()
    assert lines[0] == (f"[STOPPED] On the way to {FLOORS}, past {STAIR}, at 10:30 (Morning), Monday, "
                        "9 November 2189: 10m of the journey left")
    assert lines[1] == f'  To go on: bash tools/gm-session.sh move "{FLOORS}" --takes "10m"'
    assert lines[2] == "  The way: the tide stair → The Stair → a rope bridge"
    assert _stands(camp) == (STAIR, "10:30")


def test_time_stopping_in_the_minute_of_an_arrival_on_the_way(world):
    """A clock that fills just as the party reaches the stair has to be played there: a
    trip isn't over at the end of one of its legs."""
    ws, camp = world
    ThreatClockManager(ws).add_clock("Tide", 1, due_in_minutes=20)
    out = _move(FLOORS, "--takes", "40m")
    assert out.startswith(f"[STOPPED] At {STAIR}, on the way to {FLOORS}, 10:20 ") and "[DO] Tide is full" in out
    assert _stands(camp) == (STAIR, "10:20")
    ThreatClockManager(ws).add_clock("Bell", 1, due_in_minutes=20)      # as it arrives at the end
    assert _move(FLOORS, "--takes", "20m").startswith(f"[SUCCESS] Moved to {FLOORS}, 10:40 ")


def test_what_refuses_a_trip_does_so_before_it_begins(world):
    ws, camp = world
    before = _stands(camp), _places(camp)
    assert "No location 'The Moon'" in _move("The Moon", "--takes", "20m", ok=False)
    assert "Can't read the duration" in _move(FLOORS, "--takes", "a while", ok=False)
    lm = LocationManager(ws)
    assert lm.add_location("The Attic", "above", exits=[(FLOORS, "a loft ladder")])
    assert lm.add_location("The Roof", "on top", "Wind.", exits=[("The Attic", "a skylight")])
    refused = _move("The Roof", "--takes", "20m", ok=False)          # it leads through a sketch
    assert 'gm-location.sh describe "The Attic"' in refused
    places = _places(camp)
    places["The Moon"] = {"position": "up", "description": "Dust.", "connections": []}
    (camp / "locations.json").write_text(json.dumps(places))
    refused = _move("The Moon", "--takes", "20m", ok=False)
    assert "no way on record" in refused and "gm-location.sh connect" in refused
    assert _stands(camp) == before[0]


def test_together_the_scene_goes_on_in_the_next_place(world):
    """Into the next room, or along on a trip: who was in the scene is in it still, also
    where the trip stops. Listeners stay behind."""
    ws, camp = world
    (camp / "npcs.json").write_text(json.dumps({n: {"identity": {"name": n}} for n in ("Tally", "Osk", "Ro")}))

    def scene():
        now = json.loads((camp / "campaign-overview.json").read_text(encoding="utf-8"))["scene"]
        return {k: v for k, v in now.items() if k != "after"}                    # which facts there were before it

    _run("gm-scene.sh", "enter", "Tally", "Osk")
    ConsequenceManager(ws).add_consequence("The toll man wants a word", trigger_type="on_location", match=STAIR)
    out = _move(FLOORS, "--takes", "20m", "--together")
    assert out.startswith(f"[STOPPED] At {STAIR}") and f'move "{FLOORS}" --takes "10m" --together' in out
    assert scene() == {"location": STAIR, "present": ["Tally", "Osk"]}
    _run("gm-scene.sh", "leave", "Osk")
    _run("gm-scene.sh", "listen", "Ro")
    out = _move(BOOTH, "--together")
    assert out.startswith(f"[SUCCESS] Moved to {BOOTH} with Tally\n")
    assert scene() == {"location": BOOTH, "present": ["Tally"]}
    assert _move(STAIR).startswith(f"[SUCCESS] Moved to {STAIR}\n") and scene()["present"] == []


def test_a_cut_goes_there_without_a_trip(world):
    """A new character, a jump in the story: no way, nothing on it, no time."""
    ws, camp = world
    ConsequenceManager(ws).add_consequence("The toll man wants a word", trigger_type="on_location", match=STAIR)
    out = _move(FLOORS, "--cut")
    assert out.startswith(f"[SUCCESS] Moved to {FLOORS}\n") and "The way" not in out and "[FIRED]" not in out
    assert _stands(camp) == (FLOORS, "10:00")
    assert "--cut has no journey" in _move(QUAY, "--cut", "--takes", "1h", ok=False)


# ---------- a place and its exits ----------

def test_a_new_place_comes_with_its_way(world):
    ws, camp = world
    refused = _run("gm-location.sh", "add", "The Kettle", "by the quay", "A hostel.", ok=False)
    assert refused.startswith("[ERROR] How does one get to The Kettle?") and "--exit" in refused
    assert "The Kettle" not in _places(camp)
    assert "No location 'Ashgate'" in _run("gm-location.sh", "add", "The Kettle", "by the quay",
                                           "--exit", "Ashgate", "an alley", ok=False)
    _run("gm-location.sh", "add", "The Kettle", "by the quay", "A hostel.", "--exit", QUAY, "an alley",
         "--exit", BOOTH, "a back door")
    places = _places(camp)
    assert places["The Kettle"]["connections"] == [{"to": QUAY, "path": "an alley"},
                                                   {"to": BOOTH, "path": "a back door"}]
    assert {"to": "The Kettle", "path": "an alley"} in places[QUAY]["connections"]
    assert {"to": "The Kettle", "path": "a back door"} in places[BOOTH]["connections"]
    _run("gm-location.sh", "add", "The Kettle#Dormitory", "upstairs", "Forty bunks.")   # a room needs none


def test_connect_gives_a_way_new_words(world):
    ws, camp = world
    out = _run("gm-location.sh", "connect", FLOORS, STAIR, "an iron gangway")
    assert out == f"[SUCCESS] Connected {FLOORS} and {STAIR}: an iron gangway (was: a rope bridge)\n"
    places = _places(camp)
    assert places[FLOORS]["connections"][0] == {"to": STAIR, "path": "an iron gangway"}
    assert {"to": FLOORS, "path": "an iron gangway"} in places[STAIR]["connections"]


def test_blocking_needs_an_exit(world):
    ws, _ = world
    refused = _run("gm-location.sh", "block", QUAY, FLOORS, "fog", ok=False)
    assert refused.startswith(f"[ERROR] No exit joins {QUAY} and {FLOORS}. {QUAY}'s exits: ")
    assert "why" in _run("gm-location.sh", "block", QUAY, STAIR, " ", ok=False)
