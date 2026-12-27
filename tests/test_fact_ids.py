"""Facts carry an id and the in-game time.

Ids let other records point to a fact (a consequence fired by it, later
holders and versions). The in-game time places it in the story, where the
real-world timestamp only says when the session was played.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

from note_manager import NoteManager, fact_file
from tests.campaign_helpers import refused

ROOT = Path(__file__).resolve().parent.parent
CAMPAIGN = "tithonus"


def _campaign_dir(world):
    return Path(world) / "campaigns" / CAMPAIGN


def _load(world, name):
    return json.loads((_campaign_dir(world) / name).read_text())


def _save(world, name, data):
    (_campaign_dir(world) / name).write_text(json.dumps(data))


def _set_game_time(world, value):
    overview = _load(world, "campaign-overview.json")
    if value is None:
        overview.pop("game_time", None)
    else:
        overview["game_time"] = value
    _save(world, "campaign-overview.json", overview)


def test_new_fact_gets_id_and_game_time(tithonus):
    _save(tithonus, "facts.json", [])
    _set_game_time(tithonus, "2189-10-26T05:35")
    fid = NoteManager(tithonus).add_fact("The door was barred")
    entry = _load(tithonus, "facts.json")[0]
    assert fid == "f1"
    assert entry["id"] == "f1"
    assert entry["game_time"] == "2189-10-26T05:35"
    assert entry["timestamp"]


def test_the_file_is_one_list_in_id_order(tithonus):
    """facts.json is a plain list (lib/facts.py); a file made empty is no facts."""
    _save(tithonus, "facts.json", {})
    nm = NoteManager(tithonus)
    assert [nm.add_fact("one"), nm.add_fact("two"), nm.add_fact("three")] == ["f1", "f2", "f3"]
    assert [(f["id"], f["fact"]) for f in _load(tithonus, "facts.json")] == [
        ("f1", "one"), ("f2", "two"), ("f3", "three")]


def test_no_game_time_in_campaign_leaves_it_out(tithonus):
    _save(tithonus, "facts.json", [])
    _set_game_time(tithonus, None)
    NoteManager(tithonus).add_fact("timeless")
    entry = _load(tithonus, "facts.json")[0]
    assert "game_time" not in entry
    assert entry["id"] == "f1"


def test_a_fact_can_say_when_it_happened(tithonus, capsys):
    _set_game_time(tithonus, "2189-10-26T04:30")
    notes = NoteManager(tithonus)
    notes.add_fact("Two more guards were hired.", when="2189-10-25 22:00", nowhere=True)
    assert _load(tithonus, "facts.json")[-1]["game_time"] == "2189-10-25T22:00"
    assert "later than now" in refused(notes.add_fact, "Something that hasn't happened yet.", when="2189-10-27 10:00")
    notes.beat([{"fact": "The guards arrived.", "when": "2189-10-26 01:00", "nowhere": True}])
    assert _load(tithonus, "facts.json")[-1]["game_time"] == "2189-10-26T01:00"


def test_a_new_id_follows_the_highest(tithonus):
    _save(tithonus, "facts.json", [{"id": "f7", "fact": "kept"}, {"id": "f3", "fact": "older"}])
    assert NoteManager(tithonus).add_fact("new") == "f8"


def test_a_file_that_is_no_list_of_facts_is_refused_with_the_reason(tithonus):
    """It doesn't load, is left as it was, and the command says so instead of failing
    somewhere inside."""
    old = {"lore": [{"id": "f1", "fact": "The moon is a ship."}], "session_events": []}
    _save(tithonus, "facts.json", old)
    with pytest.raises(fact_file.FactsError, match="not a list of facts"):
        NoteManager(tithonus).add_fact("A new fact")
    assert _load(tithonus, "facts.json") == old                 # left as it was
    result = subprocess.run(["bash", str(ROOT / "tools" / "gm-session.sh"), "context"],
                            capture_output=True, text=True,
                            env=dict(os.environ, GM_WORLD_STATE_BASE=tithonus))
    assert result.returncode == 1 and "Traceback" not in result.stderr
    assert "[ERROR]" in result.stderr and "not a list of facts" in result.stderr
