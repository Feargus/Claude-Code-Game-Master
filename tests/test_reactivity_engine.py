"""Which consequences match a scene (ConsequenceManager.check_pending): by place, time of day or who
is present, all of them, each with its reason. Without a scene it lists everything that waits."""

import json
from pathlib import Path

import pytest

from lib.consequence_manager import ConsequenceManager

AT_THE_PLANT = "c61"      # the campaign's own: waits for the character at the scrubber plant


@pytest.fixture
def cm(tithonus):
    return ConsequenceManager(tithonus)


@pytest.fixture
def at_night(cm):
    return cm.add_consequence("Two Wardens check the bunks", trigger_type="on_time", match="night")


def test_without_a_scene_it_lists_what_waits(cm, tithonus):
    stored = Path(tithonus) / "campaigns" / "tithonus" / "consequences.json"
    waiting = [c["id"] for c in json.loads(stored.read_text(encoding="utf-8"))["active"]]
    assert [c["id"] for c in cm.check_pending()] == waiting


def test_on_location_fires_with_reason(cm):
    fired = cm.check_pending({"location": "The Keel#Scrubber Plant", "present_npcs": []})
    assert AT_THE_PLANT in {c["id"] for c in fired}
    assert all("match_reason" in c for c in fired)


def test_on_time_fires(cm, at_night):
    fired = cm.check_pending({"location": "Village", "game_time": "2189-10-26T22:00", "present_npcs": []})
    assert at_night in {c["id"] for c in fired}


def test_on_npc_fires(cm):
    cid = cm.add_consequence("Tolland asks for a hand", trigger_type="on_npc", match="Hessa Tolland")
    fired = cm.check_pending({"location": "Inn", "present_npcs": ["Hessa Tolland"]})
    assert cid in {c["id"] for c in fired}


def test_nothing_fires_when_no_match(cm):
    assert cm.check_pending({"location": "Nowhere", "present_npcs": ["Bob"]}) == []


def test_every_match_is_returned(cm, at_night):
    ws = {"location": "The Keel#Scrubber Plant", "game_time": "2189-10-26T22:00", "present_npcs": []}
    assert {AT_THE_PLANT, at_night} <= {c["id"] for c in cm.check_pending(ws)}
