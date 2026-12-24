"""Consequences fire by themselves (ConsequenceManager.tick, called by gm-session.sh move and
gm-time.sh): each once, with its effects, however many match. `rearm` makes one wait again."""

import json
from pathlib import Path

import pytest

from lib.consequence_manager import ConsequenceManager

AT_THE_PLANT = "c61"      # the campaign's own: waits for the character at the scrubber plant


def test_a_consequence_fires_once(tithonus):
    """Fired is a state: it matches no trigger, so it doesn't fire again when the
    time of day changes at the same place, nor is it reported at every time step."""
    cm = ConsequenceManager(tithonus)
    scene = {"location": "The Keel#Scrubber Plant", "present_npcs": []}
    at_night = cm.add_consequence("Two Wardens check the bunks", trigger_type="on_time", match="night")
    first = cm.tick(scene)
    assert any(c["id"] == AT_THE_PLANT for c in first["fired"])
    assert all("match_reason" in c for c in first["fired"])
    assert cm.tick(scene) == {"fired": []}                     # the same scene again: nothing
    night = cm.tick({"location": "The Keel#Scrubber Plant", "game_time": "2189-10-26T22:00", "present_npcs": []})
    ids = {c["id"] for c in night["fired"]}
    assert at_night in ids and AT_THE_PLANT not in ids         # that one has fired: not again
    stored = cm.json_ops.load_json("consequences.json")["active"]
    assert next(c for c in stored if c["id"] == AT_THE_PLANT).get("fired")
    assert cm.fire(AT_THE_PLANT) == {}                         # not by hand either


def test_one_of_several_triggers_fires_it_for_good(tithonus):
    """"At the junction, or when the clock runs out": after the junction, the
    clock doesn't fire it a second time."""
    from lib.threat_clocks import ThreatClockManager
    tcm = ThreatClockManager(tithonus)
    tcm.add_clock("Patience", 1, advance_on="event")
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("The fence loses patience", "x", triggers=[
        {"type": "on_location", "match": "The Keel#Scrubber Plant"},
        {"type": "on_clock", "match": "Patience"}])
    cm.tick({"location": "The Keel#Scrubber Plant", "present_npcs": []})
    assert all(c["id"] != cid for c in tcm.advance("Patience")["fired"])


def test_rearm_makes_a_fired_consequence_wait_again(tithonus):
    """The GM's veto: the moment was wrong. It can then fire again."""
    cm = ConsequenceManager(tithonus)
    scene = {"location": "The Keel#Scrubber Plant", "present_npcs": []}
    cm.tick(scene)
    with pytest.raises(ValueError, match="No active consequence"):
        cm.rearm("c")                                          # the id, not a prefix of it
    assert "fired" not in cm.rearm("C61")                      # case aside
    assert any(c["id"] == AT_THE_PLANT for c in cm.tick(scene)["fired"])
    cm.resolve(AT_THE_PLANT)
    for wrong in (AT_THE_PLANT, "c60"):                        # resolved; and one still waiting
        try:
            cm.rearm(wrong)
            raise AssertionError("rearm should refuse")
        except ValueError:
            pass


def test_every_match_fires_with_its_effects(tithonus):
    """There is no limit per check: one left waiting would start its clock only on a second visit,
    and never if the player moved on first."""
    cm = ConsequenceManager(tithonus)
    place = "The Keel#Scrubber Plant"
    ids = [cm.add_consequence(f"payoff {i}", "here", trigger_type="on_location", match=place)
           for i in range(2)]
    ids.append(cm.add_consequence(
        "the hunt begins", "here", trigger_type="on_location", match=place,
        effects=[{"type": "start_clock", "name": "The hunt", "segments": 2, "on": "event"}]))
    result = cm.tick({"location": place, "game_time": "2189-10-26T22:00", "present_npcs": []})
    assert set(ids) <= {c["id"] for c in result["fired"]}
    assert all("match_reason" in c for c in result["fired"])
    clocks = Path(tithonus) / "campaigns" / "tithonus" / "threat-clocks.json"
    assert "The hunt" in json.loads(clocks.read_text(encoding="utf-8"))
