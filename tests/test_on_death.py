"""on_death: an event trigger checked inside the command that makes the change.

gm-npc.sh kill (and gm-player.sh kill) mark the death and fire every active
consequence waiting on it, exactly once. gm-consequence.sh fire does the same
by hand, for conditions no script can see.
"""

import json
from pathlib import Path

from lib.consequence_manager import ConsequenceManager
from lib.entity_manager import npcs_present
from lib.npc_manager import NPCManager

CAMPAIGN = "tithonus"


def _cdir(world):
    return Path(world) / "campaigns" / CAMPAIGN


def _load(world, name):
    return json.loads((_cdir(world) / name).read_text(encoding="utf-8"))


def _an_npc(world):
    """Someone nothing waits on yet."""
    return "Marta Quill"


def _active(world):
    return _load(world, "consequences.json")["active"]


def test_on_death_needs_a_known_npc_or_player(tithonus):
    cm = ConsequenceManager(tithonus)
    npc = _an_npc(tithonus)
    assert cm.add_consequence("x", "y", trigger_type="on_death", match="Nobody Atall") == ""
    cid = cm.add_consequence("x", "y", trigger_type="on_death", match=npc.lower())
    stored = next(c for c in _active(tithonus) if c["id"] == cid)
    assert stored["triggers"] == [{"type": "on_death", "match": f"npc:{npc}"}]  # canonical id
    cid = cm.add_consequence("x", "y", trigger_type="on_death", match="player")
    assert cid


def test_killing_an_npc_fires_its_consequence_once(tithonus):
    npc = _an_npc(tithonus)
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("His secret goes public", "when he dies",
                             trigger_type="on_death", match=npc)
    other = cm.add_consequence("Unrelated", "never", trigger_type="on_death", match="player")

    result = NPCManager(tithonus).kill_npc(npc, cause="shot in the alley")
    assert result["success"]
    assert [c["id"] for c in result["fired"]] == [cid]
    assert npc in result["fired"][0]["match_reason"]

    data = _load(tithonus, "npcs.json")[npc]
    assert data["status"]["state"] == "dead" and data["status"]["cause"] == "shot in the alley"
    # Firing is not resolving: both still active, the fired one logged.
    assert {c["id"] for c in _active(tithonus)} >= {cid, other}
    prov = _load(tithonus, "consequences.json")["provenance"]
    assert prov[-1]["id"] == cid

    again = NPCManager(tithonus).kill_npc(npc)
    assert not again["success"]  # already dead: on_death cannot fire twice


def test_the_dead_are_not_present(tithonus):
    npc = _an_npc(tithonus)
    npcs = _load(tithonus, "npcs.json")
    npcs[npc].get("status", {}).pop("party_member", None)
    scene = {"location": "Alley", "present": [npc]}
    assert npc in npcs_present(npcs, "Alley", scene)
    npcs[npc].setdefault("status", {})["state"] = "dead"
    assert npc not in npcs_present(npcs, "Alley", scene)


def test_a_killed_npc_leaves_the_scene(tithonus):
    from tests.campaign_helpers import put_in_scene
    put_in_scene(_cdir(tithonus), "Pell Mardi")
    NPCManager(tithonus).kill_npc("Pell Mardi")
    assert "Pell Mardi" not in _load(tithonus, "campaign-overview.json")["scene"]["present"]


def test_on_death_is_not_fired_by_the_scene_check(tithonus):
    """Event triggers never match on moves or time steps."""
    npc = _an_npc(tithonus)
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("x", "y", trigger_type="on_death", match=npc)
    c = next(c for c in _active(tithonus) if c["id"] == cid)
    assert cm._matches_now(c, {"location": npc, "present_npcs": [npc]}) == ""


def test_fire_by_hand(tithonus):
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("The Fork bargains", "someone is alone with the chip")
    hit = cm.fire(cid, reason="Old Iron kept the chip alone overnight")
    assert hit["id"] == cid
    assert hit["match_reason"] == "Old Iron kept the chip alone overnight"
    assert cid in {c["id"] for c in _active(tithonus)}  # still active
    assert cm.fire("zzzz") == {}


def test_player_death_fires_on_death_player(tithonus):
    from lib.player_manager import PlayerManager
    cm = ConsequenceManager(tithonus)
    cid = cm.add_consequence("The crew splits the loot", "when he dies",
                             trigger_type="on_death", match="player")
    pm = PlayerManager(tithonus)
    result = pm.kill_character(cause="fell")
    assert result["success"] and _load(tithonus, "character.json")["status"]["state"] == "dead"
    assert [c["id"] for c in result["fired"]] == [cid]
    again = pm.kill_character(cause="fell again")              # a death is recorded once
    assert again["success"] is False and "dead already (fell)" in again["error"]
    deaths = [f for f in _load(tithonus, "facts.json")
              if isinstance(f, dict) and "(the player character) died" in f.get("fact", "")]
    assert len(deaths) == 1


def _fact(world, fid):
    return next(f for f in _load(world, "facts.json")
                if isinstance(f, dict) and f.get("id") == fid)


def test_npc_kill_records_the_death_as_a_fact(tithonus):
    npc = _an_npc(tithonus)
    result = NPCManager(tithonus).kill_npc(npc, cause="shot in the alley")
    fact = _fact(tithonus, result["fact"])
    assert fact["fact"] == f"{npc} died: shot in the alley"
    assert fact in _load(tithonus, "facts.json")


def test_player_kill_records_the_death_as_a_fact(tithonus):
    from lib.player_manager import PlayerManager
    name = _load(tithonus, "character.json")["identity"]["name"]
    result = PlayerManager(tithonus).kill_character()
    assert _fact(tithonus, result["fact"])["fact"] == f"{name} (the player character) died."


def test_a_death_elsewhere_and_earlier_is_recorded_as_such(tithonus):
    """Someone died three weeks before play, elsewhere: the death fact must not say
    "here, now, everyone in the salon saw it"."""
    from lib.note_manager import NoteManager
    from lib.scene_manager import SceneManager
    npc = _an_npc(tithonus)
    place = next(iter(_load(tithonus, "locations.json")))
    SceneManager(tithonus).enter([npc])
    result = NPCManager(tithonus).kill_npc(npc, cause="in his sleep", at=place,
                                            when="2189-06-01 03:00", holders=["player"])
    assert result["success"]
    fact = next(f for f in NoteManager(tithonus)._all() if f["id"] == result["fact"])
    assert fact["fact"] == f"{npc} died: in his sleep"
    assert fact["at"] == f"location:{place}" and fact["holders"] == ["player"]
    assert fact["game_time"].startswith("2189-06-01T03:00")
    status = _load(tithonus, "npcs.json")[npc]["status"]
    assert status["died_game_time"] == fact["game_time"] and status["death_fact"] == fact["id"]
    assert NPCManager(tithonus).set_fields(npc, {"voice": "nobody hears it now"})   # still a sheet


def test_the_dead_hold_no_death_and_a_refused_fact_kills_nobody(tithonus):
    from lib.note_manager import NoteManager
    from lib.scene_manager import SceneManager
    npc = _an_npc(tithonus)
    SceneManager(tithonus).enter([npc])
    refused = NPCManager(tithonus).kill_npc(npc, at="No Such Place")
    assert not refused["success"]
    assert _load(tithonus, "npcs.json")[npc].get("status", {}).get("state") != "dead"
    assert npc in SceneManager(tithonus).present()             # still in the scene
    result = NPCManager(tithonus).kill_npc(npc)
    fact = next(f for f in NoteManager(tithonus)._all() if f["id"] == result["fact"])
    assert f"npc:{npc}" not in fact["holders"]
