"""The ICE of a computer system while somebody is in it (net_run.py): where it goes, what it notices, and
what its bite does.

It moves a node a beat, over every link, locked and hidden ones too. How far the trace has got says where to:

    nets.DIM        on its round, from node to node; now and then it stays a beat where it is (TARRIES)
    nets.FLICKERS   to where the icon last made a noise
    nets.PLAIN      after the icon
    nets.BLAZES     after the icon, two nodes a beat; and only now what stands guard over a node leaves it

In a run each has a place and a state of its own:

    {"name": "watchdog", "at": "Doors", "turn": 1, "holds": false, "still": 0, "lost": 0, "down": false}

`turn`: which node of its round it is at, or on the way back to; `still`, `lost`: for how many more beats it is
stunned, or looks past the icon; `holds`: it has bitten, and the icon can't leave; `down`: gone for this run.
"""

from typing import Any

import nets

BITE = 20                                 # how far the trace jumps
STUNNED, PAST = 2, 3                      # beats, the one of the roll among them: fought off, hidden from
GONE = 10                                 # the quality from which on ICE that is fought is gone for this run
TARRIES = 0.25
SYMPTOM_LASTS = "2h"
SYMPTOMS = (("Tilting room", "AGI", "keeping one's feet is work"),
            ("Jerking hands", "DFT", "the fingers close by themselves"),
            ("Ringing ears", "ITU", "it drowns whatever is soft"),
            ("Dead arms", "STR", "they are somebody else's"),
            ("Pain from nowhere", "NRV", "it wanders"),
            ("Lost words", "PRS", "the right ones don't come, or wrong ones do"),
            ("Broken thoughts", "LOG", "they stop in the middle"))


def begins(net: dict[str, Any], at: str, rng) -> list[dict[str, Any]]:
    """The ICE as a run begins at the node `at`: each somewhere on its round, and not just there if it can be."""
    ice = []
    for kind in net["ice"]:
        turn = rng.randrange(len(kind["round"]))
        turn = (turn + 1) % len(kind["round"]) if kind["round"][turn] == at else turn
        ice.append({"name": kind["name"], "at": kind["round"][turn], "turn": turn, "holds": False, "still": 0, "lost": 0, "down": False})
    return ice


def kind(net: dict[str, Any], ice: dict[str, Any]) -> dict[str, Any]:
    """What the system's record says of it: its kind (`as`) and its round."""
    return next(i for i in net["ice"] if i["name"] == ice["name"])


def awake(net: dict[str, Any], at: str) -> list[dict[str, Any]]:
    """The ICE in a node that finds an icon there; what holds it already first."""
    here = [i for i in net["run"]["ice"] if i["at"] == at and not (i["down"] or i["still"] or i["lost"])]
    return sorted(here, key=lambda i: not i["holds"])


# ---------- where it goes ----------

def _drawn_to(net: dict[str, Any], ice: dict[str, Any]) -> str:
    """The node that draws it away from its round, or ''."""
    run, trace = net["run"], net["trace"]
    guards = len(kind(net, ice)["round"]) == 1
    if ice["lost"] or trace < nets.FLICKERS or (guards and trace < nets.BLAZES):
        return ""
    if trace >= nets.PLAIN:
        return run["node"]
    return run["noise"] if run["noise"] != ice["at"] else ""


def heading(net: dict[str, Any], ice: dict[str, Any]) -> str:
    """The node it goes to next: where it is, for one that stays."""
    round_, turn = kind(net, ice)["round"], ice["turn"]
    on_round = round_[(turn + 1) % len(round_)] if ice["at"] == round_[turn] else round_[turn]
    path = nets.way(nets.links(net, every=True), ice["at"], _drawn_to(net, ice) or on_round)
    return path[0] if path else ice["at"]


def _step(net: dict[str, Any], ice: dict[str, Any], rng) -> None:
    round_, there = kind(net, ice)["round"], heading(net, ice)
    if not _drawn_to(net, ice):
        if len(round_) > 1 and not ice["lost"] and rng.random() < TARRIES:
            return
        if ice["at"] == round_[ice["turn"]]:
            ice["turn"] = (ice["turn"] + 1) % len(round_)
    ice["at"] = there


def beat(net: dict[str, Any], rng) -> list[str]:
    """A beat goes by, and the ICE moves. Returns what the GM needs to know: what has come next door or into the
    icon's node."""
    run = net["run"]
    run["beats"] += 1
    was = {ice["name"]: ice["at"] for ice in run["ice"]}
    for ice in run["ice"]:
        if ice["down"]:
            continue
        if ice["still"]:
            ice["still"] -= 1
            continue
        for _ in range(2 if net["trace"] >= nets.BLAZES else 1):
            if ice["at"] != run["node"] or ice["lost"]:
                _step(net, ice, rng)
        ice["lost"] = max(0, ice["lost"] - 1)
    next_door = nets.links(net)[run["node"]]
    return [f"[NOTE] The {ice['name']} is next door now, at {ice['at']}" for ice in run["ice"]
            if ice["at"] in next_door and ice["at"] != was[ice["name"]] and not ice["down"]] + met(net)


def met(net: dict[str, Any]) -> list[str]:
    """What there is to do about ICE in the icon's node."""
    here, at = awake(net, net["run"]["node"]), net["run"]["node"]
    if not here:
        return []
    who, one = " and the ".join(i["name"] for i in here), len(here) == 1
    if here[0]["holds"]:
        return [f"[DO] The {here[0]['name']} holds the icon at {at}: --net hide or --net fight shakes it off; whatever else the icon "
                f"does, it bites again. Or the plug is torn out, a wound to the head: bash tools/gm-net.sh out --torn"]
    return [f"[DO] The {who} {'is' if one else 'are'} in the icon's node, {at}. A moment to choose: hide (--net hide, or --net hide "
            f"\"<node>\" to slip off there), fight (--net fight), or pull out. Whatever else the icon does here, it is bitten"]


# ---------- what the icon does about it ----------

def shaken(net: dict[str, Any], ice: dict[str, Any], hidden: bool, quality: int) -> str:
    """The icon has hidden from it (then from all that is there), or fought it, with success."""
    if hidden:
        for other in awake(net, ice["at"]):
            other.update(lost=PAST, holds=False)
        return f"[NOTE] The {ice['name']} looks past the icon for a few beats"
    ice["holds"] = False
    if quality >= GONE:
        ice["down"] = True
        return f"[NOTE] The {ice['name']} is gone, for this run"
    ice["still"] = STUNNED
    return f"[NOTE] The {ice['name']} is fought off, and stunned: one beat to use"


def bites(json_ops, net: dict[str, Any], ice: dict[str, Any], quality: int, rng) -> list[str]:
    """It bites, and holds the icon: a symptom, and if it has a weapon (black ICE) wounds to the head, by the rule
    of any hit. `quality`: that of the bite, 0 where nobody defended themselves. The trace: net_run.py."""
    from attack import wounds
    from sheet import weapons
    from skill_contest import find_sheet
    run, said = net["run"], f"[DO] The {ice['name']} bites, and holds the icon"
    ice["holds"] = True
    if black := weapons(find_sheet(json_ops.world_state_dir, kind(net, ice)["as"])):
        count = wounds(quality + black[0].get("bonus", 0), black[0].get("damage", 0))
        said += f". It goes for the brain: bash tools/gm-body.sh hit head {count}{of(run)}"
    return [said, *_symptom(json_ops, run, rng)]


def of(run: dict[str, Any]) -> str:
    """ --of "Wren", for a command about the runner's body; '' for the character's."""
    return "" if run["who"] == "player" else f" --of \"{run['name']}\""


def _symptom(json_ops, run: dict[str, Any], rng) -> list[str]:
    """Nerves that play up: a condition, one of those that the runner doesn't have yet."""
    import conditions
    from game_time import current_time
    whose = None if run["who"] == "player" else run["name"]
    has = {c["name"] for c in conditions.held_by(json_ops, whose)}
    if not (left := [s for s in SYMPTOMS if s[0] not in has]):
        return []
    name, attribute, note = rng.choice(left)
    ends = {"lasts": SYMPTOM_LASTS} if current_time(json_ops) else {"until": "a night's sleep"}
    who, condition, _ = conditions.add(json_ops, conditions.made(name, dis=[attribute], note=note, **ends), whose)
    return [f"[NOTE] {who} has a symptom: {conditions.words(condition)}"]
