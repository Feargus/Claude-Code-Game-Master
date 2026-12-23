"""Consequences fire by themselves (ConsequenceManager.tick, called by gm-session.sh move and
gm-time.sh): each once, with its effects, however many match. `rearm` makes one wait again."""

import json
from pathlib import Path

import pytest

from lib.consequence_manager import ConsequenceManager


def test_a_consequence_fires_once(dcc_world):
    """Fired is a state: it matches no trigger, so it doesn't fire again when the
    time of day changes at the same place, nor is it reported at every time step."""
    cm = ConsequenceManager(dcc_world)
    scene = {"location": "Floor 3 - The Over City", "present_npcs": []}
    first = cm.tick(scene)
    assert any(c["id"] == "c3e61742" for c in first["fired"])  # Sheol on_location, the Over City
    assert all("match_reason" in c for c in first["fired"])
    assert cm.tick(scene) == {"fired": []}                     # the same scene again: nothing
    night = cm.tick({"location": "Floor 3 - The Over City", "game_time": "2187-10-26T22:00", "present_npcs": []})
    ids = {c["id"] for c in night["fired"]}
    assert "a36a02f6" in ids                                   # Nightstalker, on_time night
    assert "c3e61742" not in ids                               # Sheol has fired: not again
    stored = cm.json_ops.load_json("consequences.json")["active"]
    assert next(c for c in stored if c["id"] == "c3e61742").get("fired")
    assert cm.fire("c3e61742") == {}                           # not by hand either


def test_one_of_several_triggers_fires_it_for_good(dcc_world):
    """"At the junction, or when the clock runs out": after the junction, the
    clock doesn't fire it a second time."""
    from lib.threat_clocks import ThreatClockManager
    tcm = ThreatClockManager(dcc_world)
    tcm.add_clock("Patience", 1, advance_on="event")
    cm = ConsequenceManager(dcc_world)
    cid = cm.add_consequence("The fence loses patience", "x", triggers=[
        {"type": "on_location", "match": "Floor 3 - The Over City"},
        {"type": "on_clock", "match": "Patience"}])
    cm.tick({"location": "Floor 3 - The Over City", "present_npcs": []})
    assert all(c["id"] != cid for c in tcm.advance("Patience")["fired"])


def test_rearm_makes_a_fired_consequence_wait_again(dcc_world):
    """The GM's veto: the moment was wrong. It can then fire again."""
    cm = ConsequenceManager(dcc_world)
    scene = {"location": "Floor 3 - The Over City", "present_npcs": []}
    cm.tick(scene)
    with pytest.raises(ValueError, match="No active consequence"):
        cm.rearm("c3e6")                                       # the id, not a prefix of it
    assert "fired" not in cm.rearm("C3E61742")                 # case aside
    assert any(c["id"] == "c3e61742" for c in cm.tick(scene)["fired"])
    cm.resolve("c3e61742")
    for wrong in ("c3e61742", "a36a02f6"):                     # resolved; and one still waiting
        try:
            cm.rearm(wrong)
            raise AssertionError("rearm should refuse")
        except ValueError:
            pass


def test_every_match_fires_with_its_effects(dcc_world):
    """There is no limit per check: one left waiting would start its clock only on a second visit,
    and never if the player moved on first."""
    cm = ConsequenceManager(dcc_world)
    place = "Floor 3 - The Over City"
    ids = [cm.add_consequence(f"payoff {i}", "here", trigger_type="on_location", match=place)
           for i in range(2)]
    ids.append(cm.add_consequence(
        "the hunt begins", "here", trigger_type="on_location", match=place,
        effects=[{"type": "start_clock", "name": "The hunt", "segments": 2, "on": "event"}]))
    result = cm.tick({"location": place, "game_time": "2187-10-26T22:00", "present_npcs": []})
    assert set(ids) <= {c["id"] for c in result["fired"]}
    assert all("match_reason" in c for c in result["fired"])
    clocks = Path(dcc_world) / "campaigns" / "dungeon-crawler-carl" / "threat-clocks.json"
    assert "The hunt" in json.loads(clocks.read_text(encoding="utf-8"))
