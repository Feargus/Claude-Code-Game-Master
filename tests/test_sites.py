"""Sites and their locations (lib/sites.py): "The Gilt House#The Kitchens" is a
location in the site The Gilt House. What is at the site counts in each location;
a move within a site prints only the place's own lines and adds no connection."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib import sites
from lib.consequence_manager import ConsequenceManager
from lib.location_manager import LocationManager
from lib.note_manager import NoteManager

ROOT = Path(__file__).resolve().parent.parent
CAMPAIGN = "dungeon-crawler-carl"
HOUSE = "The Gilt House"
KITCHENS = f"{HOUSE}#The Kitchens"
SALON = f"{HOUSE}#The Salon"


def _camp(world) -> Path:
    return Path(world) / "campaigns" / CAMPAIGN


def _house(world):
    lm = LocationManager(world)
    assert lm.add_location(HOUSE, "off the promenade", "A house of silk and mirrors.")
    assert lm.add_location(KITCHENS, "below the salon", "Copper pots and a scrubbed table.")
    assert lm.add_location(SALON, "the ground floor", "Low couches, a dais.")


def _move(world, *args):
    return subprocess.run(["bash", str(ROOT / "tools" / "gm-session.sh"), "move", *args],
                          capture_output=True, text=True, cwd=ROOT,
                          env={**os.environ, "GM_WORLD_STATE_BASE": str(world), "GM_EMBEDDER": "off"})


def test_the_names():
    assert sites.site_of(KITCHENS) == HOUSE and sites.site_of(HOUSE) == HOUSE
    assert sites.own_name(f"location:{KITCHENS}") == "The Kitchens"
    assert sites.at(KITCHENS, HOUSE) and sites.at(f"location:{KITCHENS}", f"location:{HOUSE}")
    assert not sites.at(HOUSE, KITCHENS) and not sites.at(SALON, KITCHENS)
    assert not sites.at("The Gilt Houseboat", HOUSE)
    assert sites.same_site(SALON, KITCHENS) and not sites.same_site(SALON, "The Docks")
    assert sites.comparable(SALON, KITCHENS) and sites.comparable(HOUSE, "The Docks")
    assert not sites.comparable(SALON, HOUSE) and not sites.comparable(SALON, "The Docks#The Salon")


def test_a_location_needs_its_site_and_one_level(dcc_world, capsys):
    lm = LocationManager(dcc_world)
    assert not lm.add_location("Nowhere#Room", "x", "y")
    assert "No site 'Nowhere'" in capsys.readouterr().err
    _house(dcc_world)
    assert not lm.add_location(f"{KITCHENS}#Pantry", "x", "y")
    assert 'one "#" at most' in capsys.readouterr().err
    assert lm.add_location("The Iron House", "x", "A forge.")
    assert lm.add_location("The Iron House#The Kitchens", "x", "Soot and stew.")  # every House may


def test_locations_of_a_site_are_compared_by_their_own_names(dcc_world, capsys):
    """The site's name in front of each location would make them all look alike, the more
    the longer it is: a hall and an attic are two rooms. One room under two names is
    still refused, and a location is compared only with the others of its site."""
    lm, site = LocationManager(dcc_world), "Warehouse Street Level"
    for room in ("Hall", "Attic", "Cellar", "Vault", "Study", "Loading Dock", "Office"):
        assert lm.add_location(f"{site}#{room}", "inside", f"The {room}."), capsys.readouterr().err
    for again, there in (("Loading Docks", "Loading Dock"), ("Old Cellar", "Cellar")):
        assert not lm.add_location(f"{site}#{again}", "inside", "The same room.")
        assert f"is close to location:{site}#{there}." in capsys.readouterr().err
    assert lm.add_location("Bone Garden#Loading Dock", "inside", "Another dock.")


@pytest.mark.parametrize("a, b, apart", [
    ("Cell 1", "Cell 2", True), ("Cell 1", "Cell 12", True), ("Corridor A", "Corridor B", True),
    ("Lab B2", "Lab B3", True), ("Observation Deck One", "Observation Deck Two", True),
    ("Line II", "Line III", True), ("Third Landing", "2nd Landing", True),
    ("East Wing", "West Wing", True), ("Upper Service Gallery", "Lower Service Gallery", True),
    ("Deck 3 Corridor 4", "Deck 4 Corridor 3", True),
    ("Observation Deck One", "Observation Deck 1", False), ("Line I", "Line 1", False),
    ("Cell", "Cell 2", False), ("Wing", "East Wing", False), ("Kitchen", "Kitchens", False),
    ("East Wing", "East Wing", False), ("Cell 1", "Cellar 2", False),
])
def test_a_number_a_letter_or_a_direction_tells_places_apart(a, b, apart):
    """Two cells of one block are two places, however alike their names. One number in
    two spellings is one place, and so may be a name with a number and the same without."""
    assert sites.told_apart(a, b) is apart and sites.told_apart(b, a) is apart
    assert sites.comparable(f"{HOUSE}#{a}", f"{HOUSE}#{b}") is not apart
    assert sites.comparable(a, b) is not apart


def test_a_location_is_found_by_its_own_name_and_in_a_fact(dcc_world):
    _house(dcc_world)
    nm = NoteManager(dcc_world)
    fid = nm.add_fact("Carl stole a ladle in The Kitchens.", at="The Kitchens")
    fact = json.loads((_camp(dcc_world) / "facts.json").read_text())[-1]
    assert fact["id"] == fid and fact["at"] == f"location:{KITCHENS}"
    assert f"location:{KITCHENS}" in fact["about"]
    assert [f["id"] for f in nm.find(at=HOUSE)] == [fid]                # the site holds it
    assert nm.find(at=SALON) == []


def test_a_move_within_the_site_prints_its_own_lines_and_connects_nothing(dcc_world):
    _house(dcc_world)
    subprocess.run(["bash", str(ROOT / "tools" / "gm-time.sh"), "set", "2187-10-26 22:00"],
                   capture_output=True, cwd=ROOT, env={**os.environ, "GM_WORLD_STATE_BASE": str(dcc_world)})
    r = _move(dcc_world, "The Kitchens")
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith(f"[SUCCESS] Moved to {KITCHENS}\n")
    assert f"\n{HOUSE}: A house of silk and mirrors." in r.stdout        # the site card
    assert r.stdout.rstrip().endswith("The Kitchens: Copper pots and a scrubbed table.")
    r = _move(dcc_world, "The Salon", "--takes", "1m")
    assert r.returncode == 0, r.stderr
    lines = [line for line in r.stdout.splitlines() if line]
    assert lines[0].startswith(f"[SUCCESS] Moved to {SALON}, ")
    assert lines[-1] == "The Salon: Low couches, a dais." and HOUSE + ":" not in r.stdout
    places = json.loads((_camp(dcc_world) / "locations.json").read_text())
    assert places[SALON]["connections"] == [] and places[KITCHENS]["connections"] == []
    assert any(c["to"] == HOUSE for c in places["Warehouse Street Level"]["connections"])


def test_a_trigger_on_the_site_fires_in_its_locations(dcc_world):
    _house(dcc_world)
    cm = ConsequenceManager(dcc_world)
    house = cm.add_consequence("The Matron sends for Carl", trigger_type="on_location", match=HOUSE)
    salon = cm.add_consequence("Music starts", trigger_type="on_location", match=SALON)
    r = _move(dcc_world, "The Kitchens")
    assert f"[FIRED] {house} " in r.stdout and salon not in r.stdout
    assert f"[FIRED] {salon} " in _move(dcc_world, "The Salon").stdout


def test_connect_finds_both_places_as_show_does(dcc_world, capsys):
    """gm-location.sh connect looks both places up: a location in a site by its full or
    its own name, a place by an alias. It joins two locations of a site (its layout),
    a location and a place outside its site, or two sites."""
    _house(dcc_world)
    lm = LocationManager(dcc_world)
    assert lm.add_location("The Iron House", "across the canal", "A forge.", aliases=["the Forge"])
    assert lm.connect_locations(KITCHENS, "The Salon", "a service door")
    assert lm.connect_locations("The Kitchens", "Warehouse Street Level", "the coal chute")
    assert lm.connect_locations("the Forge", SALON, "a bridge over the canal")
    places = json.loads((_camp(dcc_world) / "locations.json").read_text())
    assert {"to": SALON, "path": "a service door"} in places[KITCHENS]["connections"]
    assert {"to": KITCHENS, "path": "a service door"} in places[SALON]["connections"]
    assert {"to": KITCHENS, "path": "the coal chute"} in places["Warehouse Street Level"]["connections"]
    assert {"to": "The Iron House", "path": "a bridge over the canal"} in places[SALON]["connections"]
    capsys.readouterr()
    assert not lm.connect_locations("The Pantry", HOUSE, "a hatch")
    assert "The Pantry" in capsys.readouterr().err
    assert not lm.connect_locations(HOUSE, "the gilt house", "a loop")
    assert "can't be connected to itself" in capsys.readouterr().err
    r = subprocess.run(["bash", str(ROOT / "tools" / "gm-location.sh"), "connections", "The Kitchens"],
                       capture_output=True, text=True, cwd=ROOT,
                       env={**os.environ, "GM_WORLD_STATE_BASE": str(dcc_world)})
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith(f"Exits of {KITCHENS}: {SALON} (a service door); "
                               "Warehouse Street Level (the coal chute)")


def test_a_move_through_a_locations_own_exit_adds_no_traveled_link(dcc_world):
    """A move along a recorded exit adds nothing, a location's own exit too: no second,
    "traveled" link between the two sites."""
    _house(dcc_world)
    lm = LocationManager(dcc_world)
    assert lm.set_description("Warehouse Street Level", "Loading bays and broken crates.")
    assert lm.connect_locations("The Kitchens", "Warehouse Street Level", "the coal chute")
    subprocess.run(["bash", str(ROOT / "tools" / "gm-time.sh"), "set", "2187-10-26 22:00"],
                   capture_output=True, cwd=ROOT, env={**os.environ, "GM_WORLD_STATE_BASE": str(dcc_world)})
    for there in ("The Kitchens", "Warehouse Street Level"):
        r = _move(dcc_world, there, "--takes", "5m")
        assert r.returncode == 0, r.stderr
    places = json.loads((_camp(dcc_world) / "locations.json").read_text())
    assert not any(c["to"] == HOUSE for c in places["Warehouse Street Level"]["connections"])
    assert not places[HOUSE]["connections"]


def test_the_list_shows_each_sites_locations_under_it():
    """Sorted by name without a leading "The", each location indented under its
    site, whatever the order they were recorded in."""
    from lib.location_manager import list_lines
    assert list_lines(["Strand House", SALON, "The Well", HOUSE, KITCHENS, "Ashgate"]) == [
        "  - Ashgate", f"  - {HOUSE}", f"    - {KITCHENS}", f"    - {SALON}",
        "  - Strand House", "  - The Well"]
