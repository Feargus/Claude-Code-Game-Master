"""Ids for what a fact can be about or held by (lib/world_ids.py).

One resolver for player, npc:, location:, street and public. Input is
forgiving, the stored id is the exact key, and anything unknown is refused
with close matches.
"""

import json
from pathlib import Path

import pytest

from lib.json_ops import JsonOperations
from lib.world_ids import WorldIds
from tests.campaign_helpers import still

CAMPAIGN = "tithonus"


@pytest.fixture
def ids(tithonus):
    return WorldIds(JsonOperations(str(Path(tithonus) / "campaigns" / CAMPAIGN)))


@pytest.mark.parametrize("raw, expected", [
    ("player", "player"),
    ("Noor Halvorsen", "player"),                       # the player character's name
    ("npc:Inspector Maren Solt", "npc:Inspector Maren Solt"),
    ("npc:inspector maren solt", "npc:Inspector Maren Solt"),                  # case
    ("npc:Oduya", "npc:Mother Oduya"),              # an alias
    ("npc:Captain Pell Mardi", "npc:Pell Mardi"),   # a title in front
    ("Pell Mardi", "npc:Pell Mardi"),              # bare name
    ("location:the-orrery", "location:The Orrery"),
    ("The Well", "location:The Well"),
    ("street", "street"),
    ("PUBLIC", "public"),
])
def test_resolves_to_the_exact_key(ids, raw, expected):
    assert ids.resolve(raw) == (expected, "")


def test_unknown_is_refused_with_close_matches(ids):
    cid, error = ids.resolve("npc:Pell Mardy")
    assert cid == "" and "did you mean: npc:Pell Mardi" in error
    cid, error = ids.resolve("The Orery")
    assert cid == "" and "location:The Orrery" in error
    cid, error = ids.resolve("npc:Maren Solt")          # part of a name
    assert cid == "" and "did you mean: npc:Inspector Maren Solt?" in error
    cid, error = ids.resolve("Zzyzx")
    assert cid == "" and "did you mean" not in error


def test_unknown_and_later_kinds_say_so(ids):
    assert "No faction 'Meridian'" in ids.resolve("faction:Meridian")[1]
    assert "items" in ids.resolve("item:chip")[1]
    assert "unknown kind" in ids.resolve("god:Odin")[1]


def test_a_bare_name_that_fits_two_kinds_is_refused(ids, tithonus):
    locs = Path(tithonus) / "campaigns" / CAMPAIGN / "locations.json"
    data = json.loads(locs.read_text(encoding="utf-8"))
    data["Pell Mardi"] = {}
    locs.write_text(json.dumps(data))
    cid, error = ids.resolve("Pell Mardi")
    assert cid == "" and "npc:Pell Mardi" in error and "location:Pell Mardi" in error
    assert ids.resolve("npc:Pell Mardi") == ("npc:Pell Mardi", "")


def test_resolve_all_collapses_duplicates_and_collects_errors(ids):
    got, errors = ids.resolve_all(["Inspector Maren Solt", "npc:inspector maren solt", "player", "Zzyzx", "Noor Halvorsen"])
    assert got == ["npc:Inspector Maren Solt", "player"]
    assert len(errors) == 1


def test_all_ids_lists_everything(ids):
    every = ids.all_ids()
    assert every[0] == "player" and {"street", "public", "faction:tenured"} <= set(every)
    assert "npc:Inspector Maren Solt" in every and "location:The Orrery" in every


def test_a_clock_resolves_only_where_a_clock_is_asked_for(ids, tithonus):
    """clock:<key> goes through the same resolver, but a fact is never about or
    held by a clock, so the general lookups refuse it."""
    from lib.threat_clocks import ThreatClockManager
    still(Path(tithonus) / "campaigns" / CAMPAIGN)
    assert "no clocks yet" in ids.resolve_as("Tracker", ("clock",))[1]
    tcm = ThreatClockManager(tithonus)
    tcm.add_clock("Tracker", 3, advance_on="event", text="The tracker closes in")
    tcm.add_clock("Slow scrub", 4, advance_on="event")
    for raw in ("Tracker", "tracker", "clock:TRACKER", "the tracker closes in"):
        assert ids.resolve_as(raw, ("clock",)) == ("clock:Tracker", "")
    assert ids.resolve_as("Trakcer", ("clock",)) == ("", "No clock 'Trakcer'; did you mean: Tracker?")
    assert ids.resolve_as("scrub", ("clock",))[1] == "No clock 'scrub'; did you mean: Slow scrub?"
    assert ids.resolve_as("Doom", ("clock",))[1] == "No clock 'Doom'. Clocks: Tracker, Slow scrub."
    assert ids.resolve("clock:Tracker")[0] == ""
    assert ids.resolve("Tracker")[0] == ""
    assert ids.resolve_holder("clock:Tracker")[0] == ""
    assert "clock:Tracker" in ids.all_ids()
