"""What tests change in their copy of the campaign before they start: who is in the scene,
and what of the campaign's own would get in the way. `campaign` is the campaign's folder
(`ops.world_state_dir`).
"""

import json
from pathlib import Path

import pytest


def refused(do, *args, **kwargs) -> str:
    """What is said when something can't be done: the message of its ValueError."""
    with pytest.raises(ValueError) as error:
        do(*args, **kwargs)
    return str(error.value)


def _change(campaign, name, change):
    p = Path(campaign) / name
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
        p.write_text(json.dumps(change(data), indent=2), encoding="utf-8")


def move_to(world, place):
    """The party is somewhere else, without a trip."""
    from session_manager import SessionManager
    session = SessionManager(world)
    session.place_party(session.check_destination(place))


def put_in_scene(campaign, *names):
    """NPCs who are here. Presence is the scene list, not location tags, so it is written
    the way gm-scene.sh enter does (lib/scene_manager.py)."""
    def enter(overview):
        here = (overview.get("player_position") or {}).get("current_location", "")
        scene = overview.get("scene") or {}
        scene = scene if scene.get("location") == here else {}
        present = list(scene.get("present") or [])
        overview["scene"] = {**scene, "location": here, "present": present + [n for n in names if n not in present]}
        return overview
    _change(campaign, "campaign-overview.json", enter)


def site_here(campaign):
    """The site the character is in: a faction's presence is the site's, not the room's."""
    overview = json.loads((Path(campaign) / "campaign-overview.json").read_text(encoding="utf-8"))
    return overview["player_position"]["current_location"].partition("#")[0]


def no_facts(campaign):
    """Nothing has been recorded yet."""
    _change(campaign, "facts.json", lambda facts: [])


def no_time(campaign):
    """The campaign has no game time yet."""
    _change(campaign, "campaign-overview.json",
            lambda overview: {k: v for k, v in overview.items() if k != "game_time"})


def no_plots(campaign):
    """No plot yet, so recall has none to put a fact in."""
    _change(campaign, "plots.json", lambda plots: {})


def still(campaign):
    """Nothing moves by itself: no clock runs, nothing waits, no rule of the world's own."""
    _change(campaign, "threat-clocks.json", lambda clocks: {})
    _change(campaign, "consequences.json", lambda consequences: {"active": [], "resolved": []})
    _change(campaign, "ruleset.json", lambda ruleset: {})
    _change(campaign, "rule-state.json", lambda state: {})


def bare_factions(campaign):
    """The factions are only names yet: no powers, relations or presence, nobody belongs to
    them, and they have no plot, plan or job."""
    def strip(factions):
        return {fid: {"name": f["name"], "description": f["description"]} for fid, f in factions.items()}

    def leave(npcs):
        for sheet in npcs.values():
            sheet["identity"].pop("factions", None)
        return npcs

    def withdraw(places):
        for place in places.values():
            place.pop("presence", None)
        return places
    still(campaign)
    _change(campaign, "factions.json", strip)
    _change(campaign, "npcs.json", leave)
    _change(campaign, "locations.json", withdraw)
    _change(campaign, "plots.json", lambda plots: {
        k: p for k, p in plots.items() if not str(p.get("owner", "")).startswith("faction:")})


def with_standing(json_ops, rule):
    """The world has the rule `Standing`, and every faction has judged the character by all it knew before."""
    import facts
    import regard
    import world_rules
    world_rules.define(json_ops, [rule])
    factions, all_of_it = json_ops.load_json("factions.json"), [f["id"] for f in facts.load(json_ops)]
    for fid, row in factions.items():
        row["regard"] = {"standing": regard.standing(json_ops, fid), "line": "Noor? As always.", "weighed": all_of_it}
    json_ops.save_json("factions.json", factions)


def with_plans(campaign):
    """Every faction is after something already, so none of them is asked for a plan."""
    factions = json.loads((Path(campaign) / "factions.json").read_text(encoding="utf-8"))

    def plan(plots):
        busy = {p.get("owner") for p in plots.values()}
        return {**plots, **{f"Plan of {fid}": {"goal": "to grow", "kind": "background", "status": "open", "involves": [],
                                               "owner": f"faction:{fid}"} for fid in factions if f"faction:{fid}" not in busy}}
    _change(campaign, "plots.json", plan)
