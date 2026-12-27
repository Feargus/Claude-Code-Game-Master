"""on_fact: the GM matches recorded facts to awaited events by judgment.

No script guesses whether a fact fulfils an event. A recorded fact names the
consequences it may trigger (test_recall.py); the GM fires a fitting one with
`fire <id> --because <fact id>`.
"""

import json
from pathlib import Path

from consequence_manager import ConsequenceManager
from note_manager import NoteManager
from tests.campaign_helpers import refused

CAMPAIGN = "tithonus"


def _load(world, name):
    return json.loads((Path(world) / "campaigns" / CAMPAIGN / name).read_text(encoding="utf-8"))


def _clear_consequences(world):
    (Path(world) / "campaigns" / CAMPAIGN / "consequences.json").write_text(
        json.dumps({"active": [], "resolved": []}))


def test_on_fact_never_fires_on_the_scene_check(tithonus):
    cm = ConsequenceManager(tithonus)
    c = {"id": "x", "consequence": "c", "trigger": "t",
         "triggers": [{"type": "on_fact", "match": "alarm"}]}
    assert cm._matches_now(c, {"location": "alarm"}) == ""


def test_fire_by_fact_links_the_fact(tithonus):
    _clear_consequences(tithonus)
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("The Fork bargains", "free text",
                             trigger_type="on_fact", match="someone is alone with the chip")
    fid = NoteManager(tithonus).add_fact("Old Iron kept the chip alone overnight")
    hit = cm.fire(cid, by_fact=fid)
    assert hit["match_reason"] == f"fact {fid}: Old Iron kept the chip alone overnight"
    prov = _load(tithonus, "consequences.json")["provenance"][-1]
    assert prov["id"] == cid and prov["fact"] == fid


def test_fire_by_unknown_fact_is_refused(tithonus):
    _clear_consequences(tithonus)
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("x", "y", trigger_type="on_fact", match="z")
    refused(cm.fire, cid, by_fact="f999")
    assert "provenance" not in _load(tithonus, "consequences.json")
