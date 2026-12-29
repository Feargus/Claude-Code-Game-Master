"""Things that have a body: a car, a ship, a walking machine, a house under fire (gm-body.sh build). Its
zones have boxes like a person's, armor and built-in parts lie on them in the same way, and body.py
counts it all. Two things are its own: how it is built, and that it is repaired and doesn't heal.

frames.json, by name:

    {"Night Heron": {"identity": {"name": "Night Heron", "background": "a smuggler's launch"},
                     "body": {"build": {"hull": {"boxes": 8, "needs": []}, "engine": {"boxes": 4, "needs": ["hull"]}},
                              "zones": {"hull": {"wounds": 2}, ...}, "armor": [...], "cyberware": [...]}}}

What a zone needs makes a tree: with the hull gone the engine is out, and with the engine whatever needs
that. A hold that nothing needs takes nothing along.

A thing's body is called like the thing: the place with that name shows it on its card, and the character's
vehicle in the brief. Any other the GM asks for.
"""

from typing import Any

import body
from body import BodyError

FILE = "frames.json"


def known(json_ops) -> dict[str, dict[str, Any]]:
    return json_ops.load_json(FILE) or {}


def built(specs: list[str]) -> dict[str, dict[str, Any]]:
    """The build that "hull:8" and "engine:4:hull" describe: {zone: {"boxes", "needs"}}."""
    made = {}
    for spec in specs:
        zone, _, rest = spec.partition(":")
        boxes, _, needs = rest.partition(":")
        zone = zone.strip().lower().replace(" ", "_")
        if not zone or not boxes.strip().isdigit() or int(boxes) < 1:
            raise BodyError(f"A zone is written <zone>:<boxes>, with what it needs after another colon (engine:4:hull), "
                            f"not '{spec}'.")
        made[zone] = {"boxes": int(boxes), "needs": [n.strip().lower().replace(" ", "_") for n in needs.split(",") if n.strip()]}
    for zone, part in made.items():
        if missing := [need for need in part["needs"] if need not in made or need == zone]:
            raise BodyError(f"{zone} needs {missing[0]}, which is no other zone of it ({', '.join(made)}).")
    return made


def build(json_ops, name: str, specs: list[str], note: str = "") -> tuple[str, dict[str, Any]]:
    """Give a thing a body, or build it anew: the damage of the zones it keeps stays, and so does what lies
    on them. Returns (its name, its sheet)."""
    from validators import SHORT, short_name
    from world_ids import WorldIds
    if not (key := short_name(name)):
        raise BodyError(f"A thing's name is {SHORT} (\"Night Heron\"); what it is goes into --note. Got '{name}'.")
    if WorldIds(json_ops).resolve_as(key, ("player", "npc"))[0]:
        raise BodyError(f"{key} is a person, and has a body already: gm-body.sh show --of \"{key}\".")
    things, made = known(json_ops), built(specs)
    key = next((k for k in things if k.lower() == key.lower()), key)
    sheet = things.setdefault(key, {"identity": {"name": key}, "body": {}})
    if note:
        sheet["identity"]["background"] = " ".join(note.split())
    part = sheet["body"]
    part["build"] = made
    part["zones"] = {zone: {**was, "wounds": min(was["wounds"], made[zone]["boxes"])}
                     for zone, was in (part.get("zones") or {}).items() if zone in made}
    for kind, zones in (("armor", lambda i: set(i["zones"])), ("cyberware", lambda i: {i["zone"]})):
        part[kind] = [item for item in part.get(kind) or [] if zones(item) <= set(made)]
    body.body(sheet)
    json_ops.save_json(FILE, things)
    return key, sheet


def line(name: str, sheet: dict[str, Any]) -> str:
    """ "Night Heron (a smuggler's launch): engine destroyed; out with it: wheelhouse"."""
    note, zones = (sheet.get("identity") or {}).get("background"), body.body(sheet)
    without = [zone for zone in body.out(sheet) if zones[zone]["wounds"] < body.build(sheet)[zone]["boxes"]]
    return (name + (f" ({note})" if note else "") + f": {body.hurt(sheet) or 'whole'}"
            + (f"; out with it: {', '.join(without)}" if without else ""))


def called(json_ops, *names: str) -> list[str]:
    """A line for each thing with a body that is called like one of these, a place or a vehicle
    ("Harrow: an old motorbike"): how it is, and where to see all of it."""
    wanted = {n.partition(":")[0].partition(" (")[0].strip().lower() for n in names if n}
    return [f"{line(name, sheet)} (its body: gm-body.sh show --of \"{name}\")"
            for name, sheet in known(json_ops).items() if name.lower() in wanted]


def run(json_ops, args) -> str:
    if args.action == "list":
        return "\n".join(line(name, sheet) for name, sheet in known(json_ops).items()) or "No thing has a body yet."
    name, sheet = build(json_ops, args.name, args.zones, args.note)
    return "\n".join([f"[SUCCESS] {name} has a body", "", body.show(sheet)])
