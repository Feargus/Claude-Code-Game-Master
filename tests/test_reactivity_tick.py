"""Consequences fire by themselves (ConsequenceManager.tick, called by gm-session.sh move and
gm-time.sh): each once, with its effects, however many match. `rearm` sets one back that fired at
the wrong moment."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from lib import facts as fact_file
from lib.consequence_manager import ConsequenceManager, when_words
from lib.note_manager import NoteManager
from lib.session_manager import SessionManager
from tests.campaign_helpers import no_facts, still

ROOT = Path(__file__).resolve().parent.parent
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


def fires_at(tithonus, place: str) -> list[str]:
    """What fires when the character is there."""
    SessionManager(tithonus).place_party(place, False)
    return [c["id"] for c in ConsequenceManager(tithonus).tick_from_session()["fired"]]


def test_set_back_it_waits_until_the_character_has_left(tithonus):
    """The GM's veto: the moment was wrong. What waits at a building is there in each of its rooms,
    so it would go off again at the next step of time; the next room is a new moment."""
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("The hull groans", trigger_type="on_location", match="The Keel")
    assert cid in fires_at(tithonus, "The Keel#Scrubber Plant")
    with pytest.raises(ValueError, match="No active consequence"):
        cm.rearm("c")                                          # the id, not a prefix of it
    c, taken, stay = cm.rearm(cid.upper())                     # case aside
    assert "fired" not in c and (taken, stay) == ([], [])
    assert when_words(c, cm.json_ops) == "at The Keel, once the character has left The Keel#Scrubber Plant"
    assert cid not in fires_at(tithonus, "The Keel#Scrubber Plant")
    assert cid in fires_at(tithonus, "The Keel#Landing Canteen")
    cm.rearm(cid)
    assert cid not in fires_at(tithonus, "The Crown")
    assert cid in fires_at(tithonus, "The Keel#Landing Canteen")
    cm.resolve(cid)
    for wrong in (cid, "c60"):                                 # resolved; and one still waiting
        with pytest.raises(ValueError):
            cm.rearm(wrong)


def test_set_back_it_hasnt_happened(tithonus):
    """The facts it recorded are taken back; one that something else hangs on by now stays, and the
    GM reads why."""
    for clear in (no_facts, still):
        clear(Path(tithonus) / "campaigns" / "tithonus")
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("A crate stands on the counter.", trigger_type="on_location", match="The Crown", effects=[
        {"type": "facts", "facts": [{"fact": "A carter put the crate off here.", "holders": ["faction:heirs"], "sealed": True},
                                    {"fact": "A crate stands on the counter.", "truth": "partial", "version_of": "#1"}]}])
    assert fires_at(tithonus, "The Crown") == [cid]
    recorded = [f["id"] for f in fact_file.load(cm.json_ops)]
    assert len(recorded) == 2
    assert cm.rearm(cid)[1:] == (recorded, []) and fact_file.load(cm.json_ops) == []
    assert fires_at(tithonus, "The Keel") == [] and fires_at(tithonus, "The Crown") == [cid]
    behind, shown = (f["id"] for f in fact_file.load(cm.json_ops))
    NoteManager(tithonus).add_fact("The crate is a gift.", check=False, holders=["player"], truth="wrong", version_of=behind)
    _, taken, [why] = cm.rearm(cid)
    assert taken == [shown] and why.startswith(f"{behind} can't be removed")


def test_one_in_full(tithonus):
    """What it waits for, why it fired and what that recorded; a resolved one is still there."""
    still(Path(tithonus) / "campaigns" / "tithonus")
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("The bolts are new.", trigger_type="on_location", match="The Crown", effects=[{"type": "fact"}])

    def show(*ids):
        done = subprocess.run(["bash", str(ROOT / "tools" / "gm-consequence.sh"), "show", *ids], capture_output=True, text=True,
                              env=dict(os.environ, GM_WORLD_STATE_BASE=str(tithonus)))
        return done.stdout + done.stderr
    assert show(cid) == (f"{cid} (waits): The bolts are new.\n  Waits for: at The Crown\n"
                         "  When it fires, it also becomes a fact, known to whoever is there\n")
    fires_at(tithonus, "The Crown")
    fid = fact_file.newest_first(fact_file.load(cm.json_ops))[0]["id"]
    assert show(cid) == f"{cid} (FIRED, not resolved yet): The bolts are new.\n  Because: at The Crown; recorded {fid}\n"
    cm.resolve(cid)
    assert show(cid.upper()).startswith(f"{cid} (resolved): ")
    several = show(cid, "c999")                              # those found, then what is wrong with the rest
    assert several.startswith(f"{cid} (resolved): ") and "[ERROR] No consequence 'c999'" in several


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
